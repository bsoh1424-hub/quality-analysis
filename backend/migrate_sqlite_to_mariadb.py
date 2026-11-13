"""SQLite mes_quality_v9.db를 MariaDB mes_quality로 옮긴다 (Phase 6).

- 테이블 5개(lots, process_params, quality_results, quality_specs,
  equipment_events)를 SQLite 스키마에서 읽어 MariaDB에 만든다.
- 타입 매핑: VARCHAR -> VARCHAR(255), FLOAT -> DOUBLE,
  INTEGER -> BIGINT, TIMESTAMP -> VARCHAR(32).
  TIMESTAMP를 VARCHAR로 두는 이유: 앱이 시작·종료 시각을 문자열 그대로
  주고받기 때문이다 (DATETIME으로 바꾸면 API 출력이 '2026-01-05T13:48:00'
  꼴로 바뀌어 버린다).
- 옮긴 뒤 테이블별 행 수와 LOT-1348 값 몇 개를 SQLite와 대조한다.
- 다시 돌려도 된다 (테이블을 지우고 다시 만든다).

실행: .venv/bin/python backend/migrate_sqlite_to_mariadb.py
환경변수: MES_DB_HOST(기본 localhost) MES_DB_USER(기본 mes)
          MES_DB_PASSWORD(기본 1234) MES_DB_NAME(기본 mes_quality)
          MES_SQLITE_PATH(기본 mes_quality_v9.db)
VM에서는 MES_DB_HOST=::1 로 띄운다 (MariaDB가 :: 로 바인딩됨).
"""

import os
import sqlite3

import pymysql

TABLES = ["lots", "lot_doe_settings", "process_params", "quality_results",
          "quality_specs", "equipment_events"]

TYPE_MAP = {
    "VARCHAR": "VARCHAR(255)",
    "FLOAT": "DOUBLE",
    "INTEGER": "BIGINT",
    "TIMESTAMP": "VARCHAR(32)",
}

BATCH = 200


def maria_type(sqlite_type):
    return TYPE_MAP[sqlite_type.upper()]


def main():
    sqlite_path = os.environ.get("MES_SQLITE_PATH", "mes_quality_v9.db")
    conn_args = {
        "host": os.environ.get("MES_DB_HOST", "localhost"),
        "user": os.environ.get("MES_DB_USER", "mes"),
        "password": os.environ.get("MES_DB_PASSWORD", "1234"),
        "database": os.environ.get("MES_DB_NAME", "mes_quality"),
        "charset": "utf8mb4",
    }
    src = sqlite3.connect(sqlite_path)
    dst = pymysql.connect(**conn_args)
    try:
        with dst.cursor() as cur:
            for table in TABLES:
                cols = src.execute(f"PRAGMA table_info({table})").fetchall()
                # cols: (cid, name, type, notnull, default, pk)
                defs = []
                for _, name, ctype, _, _, pk in cols:
                    if table == "equipment_events" and name == "id":
                        defs.append("id INT AUTO_INCREMENT PRIMARY KEY")
                        continue
                    coldef = f"`{name}` {maria_type(ctype)}"
                    if pk:
                        coldef += " PRIMARY KEY"
                    defs.append(coldef)
                cur.execute(f"DROP TABLE IF EXISTS `{table}`")
                cur.execute(
                    f"CREATE TABLE `{table}` ({', '.join(defs)}) "
                    "ENGINE=InnoDB DEFAULT CHARSET=utf8mb4")
                rows = src.execute(f"SELECT * FROM `{table}`").fetchall()
                colnames = [c[1] for c in cols]
                placeholders = ", ".join(["%s"] * len(colnames))
                collist = ", ".join(f"`{c}`" for c in colnames)
                for i in range(0, len(rows), BATCH):
                    cur.executemany(
                        f"INSERT INTO `{table}` ({collist}) "
                        f"VALUES ({placeholders})", rows[i:i + BATCH])
                dst.commit()
                n_dst = cur.execute(f"SELECT COUNT(*) FROM `{table}`")
                n_dst = cur.fetchone()[0]
                print(f"{table}: SQLite {len(rows)}행 -> MariaDB {n_dst}행")
                assert len(rows) == n_dst, f"{table} 행 수 불일치"
        # 값 대조: LOT-1348의 공정·품질 값 몇 개를 양쪽에서 읽어 비교한다.
        with dst.cursor() as cur:
            checks = [
                ("SELECT set_o2 FROM process_params WHERE lot_id='LOT-1348'",
                 "SELECT set_o2 FROM process_params WHERE lot_id='LOT-1348'"),
                ("SELECT d50_um, ex_li_ppm FROM quality_results WHERE lot_id='LOT-1348'",
                 "SELECT d50_um, ex_li_ppm FROM quality_results WHERE lot_id='LOT-1348'"),
                ("SELECT defect_type FROM lots WHERE lot_id='LOT-1348'",
                 "SELECT defect_type FROM lots WHERE lot_id='LOT-1348'"),
            ]
            for q_sqlite, q_maria in checks:
                v_sqlite = src.execute(q_sqlite).fetchone()
                cur.execute(q_maria)
                v_maria = cur.fetchone()
                assert tuple(v_sqlite) == tuple(v_maria), (q_sqlite, v_sqlite, v_maria)
                print("대조 OK:", v_sqlite)
        print("이전 완료: 모든 테이블 행 수와 LOT-1348 값이 일치한다.")
    finally:
        src.close()
        dst.close()


if __name__ == "__main__":
    main()
