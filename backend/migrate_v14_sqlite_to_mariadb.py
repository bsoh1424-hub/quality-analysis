"""SQLite mes_quality_v14.db를 MariaDB mes_quality_v14로 옮긴다 (v14).

migrate_sqlite_to_mariadb.py(Phase 6)의 v14판이다. 차이점:
- 테이블 7개(lot_lab 추가).
- 기본값: MES_SQLITE_PATH=mes_quality_v14.db, MES_DB_NAME=mes_quality_v14.
- 대조 쿼리를 v14 스키마에 맞게 조정 (ex_li_ppm 없음 → li2co3_ppm,
  lot_lab·pressure 대조 추가).
- v13 DB(mes_quality)나 SQLite v13 파일은 건드리지 않는다.

실행: .venv/bin/python backend/migrate_v14_sqlite_to_mariadb.py
환경변수: MES_DB_HOST(기본 ::1 — VM에서 MariaDB가 :: 로 바인딩됨)
          MES_DB_USER(기본 mes) MES_DB_PASSWORD(기본 1234)
          MES_DB_NAME(기본 mes_quality_v14)
          MES_SQLITE_PATH(기본 mes_quality_v14.db)
"""

import os
import sqlite3

import pymysql

TABLES = ["lots", "lot_doe_settings", "process_params", "quality_results",
          "quality_specs", "equipment_events", "lot_lab"]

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
    sqlite_path = os.environ.get("MES_SQLITE_PATH", "mes_quality_v14.db")
    conn_args = {
        "host": os.environ.get("MES_DB_HOST", "::1"),
        "user": os.environ.get("MES_DB_USER", "mes"),
        "password": os.environ.get("MES_DB_PASSWORD", "1234"),
        "database": os.environ.get("MES_DB_NAME", "mes_quality_v14"),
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
        # 값 대조: LOT-1348(공정·품질), LOT-0069(lot_lab), LOT-0926(압력 고장)
        with dst.cursor() as cur:
            checks = [
                "SELECT set_o2 FROM process_params WHERE lot_id='LOT-1348'",
                "SELECT d50_um, li2co3_ppm FROM quality_results WHERE lot_id='LOT-1348'",
                "SELECT defect_type FROM lots WHERE lot_id='LOT-1348'",
                "SELECT na_ppm, mix_li_std FROM lot_lab WHERE lot_id='LOT-0069'",
                "SELECT pressure_z15, pressure_z16 FROM process_params WHERE lot_id='LOT-0926'",
            ]
            for q in checks:
                v_sqlite = src.execute(q).fetchone()
                cur.execute(q)
                v_maria = cur.fetchone()
                assert tuple(v_sqlite) == tuple(v_maria), (q, v_sqlite, v_maria)
                print("대조 OK:", v_sqlite)
        print("이전 완료: 모든 테이블 행 수와 대조 값이 일치한다.")
    finally:
        src.close()
        dst.close()


if __name__ == "__main__":
    main()
