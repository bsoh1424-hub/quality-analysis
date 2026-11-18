"""MariaDB 연결 (Phase 6: 분석 DB를 SQLite에서 MariaDB로 이전).

- get_conn()은 기존 sqlite3 연결과 같은 모양으로 동작한다:
  conn.execute(sql, params)로 커서를 돌려주고, with 문으로 쓸 수 있다.
  그래서 app.py·cause.py의 호출부는 그대로 두고, 이 파일만 바꾸면 된다.
- 행은 dict로 나온다 (sqlite3.Row와 같이 row["컬럼"]으로 읽는다).
  단, sqlite3.Row와 달리 순서 접근(row[0])은 안 된다.
- SQL의 ? 플레이스홀더는 이 래퍼가 실행할 때 MariaDB용 %s로 바꿔준다.
  (이 코드베이스의 ?는 전부 플레이스홀더라 안전하다. SQL 문자열 리터럴
  안에 ?가 들어간 쿼리는 없다.)
- 연결 정보는 환경변수 MES_DB_HOST(기본 localhost)·MES_DB_USER(기본 mes)·
  MES_DB_PASSWORD(기본 1234)·MES_DB_NAME(기본 mes_quality_v14, v14 서빙).
  롤백은 MES_DB_NAME=mes_quality 로 기동하면 된다.
  VM에서는 MES_DB_HOST=::1 로 띄운다 (MariaDB가 :: 로 바인딩됨).
"""

import os

import pymysql
import pymysql.cursors


class _Conn:
    """pymysql 연결을 sqlite3 연결처럼 보이게 하는 얇은 래퍼."""

    def __init__(self, conn):
        self._conn = conn

    def execute(self, sql, params=None):
        cur = self._conn.cursor()
        cur.execute(sql.replace("?", "%s"), params)
        return cur

    def close(self):
        self._conn.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        if exc_type is None:
            self._conn.commit()
        else:
            self._conn.rollback()
        self.close()
        return False


def get_conn():
    conn = pymysql.connect(
        host=os.environ.get("MES_DB_HOST", "localhost"),
        user=os.environ.get("MES_DB_USER", "mes"),
        password=os.environ.get("MES_DB_PASSWORD", "1234"),
        database=os.environ.get("MES_DB_NAME", "mes_quality_v14"),
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
    )
    return _Conn(conn)
