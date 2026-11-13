"""
Phase 2 (MariaDB판) — 가상 MES 데이터(v8)를 MariaDB에 적재
====================================================================
- 2026-11-05 wide 스키마로 전환됐다 (schema_mariadb.sql 참조).
  존별 시각(ts)과 판정시각(judged_at)은 유도 가능한 값이라 적재하지 않는다.
- load_data.py(SQLite판)와 데이터 준비 로직은 동일하고, 접속 대상만 다르다.
- 접속 정보는 환경변수로 받는다 (기본값은 matgipv1 학습 환경과 같은 포트):
    MES_DB_HOST=localhost  MES_DB_PORT=3307
    MES_DB_USER=root       MES_DB_PASSWORD=<비밀번호>
    MES_DB_NAME=mes_quality
- 필요 패키지: pip install sqlalchemy pymysql pandas
- 실행하면 DB 생성 → schema_mariadb.sql 적용 → CSV 4종 적재까지 수행한다.
  (이 스크립트는 MariaDB 서버가 있는 환경에서 실행할 것 —
   Muse 작업 VM에는 MariaDB 서버가 없어 여기서 실행 검증은 하지 않았다.)
"""
import os
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine, text

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
BASE = datetime(2026, 1, 5, 6, 0, 0)
VER = "v8"

HOST = os.getenv("MES_DB_HOST", "localhost")
PORT = os.getenv("MES_DB_PORT", "3307")
USER = os.getenv("MES_DB_USER", "root")
PASSWORD = os.getenv("MES_DB_PASSWORD", "")
DBNAME = os.getenv("MES_DB_NAME", "mes_quality")

SPECS = {
    "d50_um": (3.4, 4.2), "ex_li_ppm": (None, 4000),
    "xrd_i003_i104": (1.2, None), "li_ni_mixing_pct": (None, 3.0),
    "fe_mag_ppb": (None, 300), "cu_ppb": (None, 300),
    "fines_pct": (None, 11),
}
PANEL_ITEMS = [
    "pre_mill_d50_um", "d50_um", "fines_pct", "bet_m2g", "ex_li_ppm",
    "xrd_a_axis", "xrd_c_axis", "xrd_i003_i104", "li_ni_mixing_pct",
    "grain_size_nm", "eds_ni_pct", "eds_co_pct", "eds_mn_pct",
    "eds_ni_std", "sem_single_pct", "fe_mag_ppb", "cu_ppb",
    "psd_span", "discharge_capacity_mah_g", "initial_efficiency_pct",
]
CELL_ITEMS = {"discharge_capacity_mah_g", "initial_efficiency_pct"}


def lot_idx(lot_id: str) -> int:
    return int(lot_id.split("-")[1]) - 1


def ts(base_min: float) -> str:
    return (BASE + timedelta(minutes=base_min)).strftime("%Y-%m-%d %H:%M:%S")


def run_schema(engine, schema_path: Path):
    raw = schema_path.read_text(encoding="utf-8")
    lines = [ln for ln in raw.splitlines() if not ln.strip().startswith("--")]
    statements = [s.strip() for s in "\n".join(lines).split(";") if s.strip()]
    with engine.begin() as conn:
        for stmt in statements:
            conn.execute(text(stmt))


def main():
    lots_csv = pd.read_csv(DATA / f"lot_results_{VER}.csv")
    params_csv = pd.read_csv(DATA / f"mes_synthetic_{VER}.csv")
    doe_csv = pd.read_csv(DATA / f"doe_design_{VER}.csv")
    events_csv = pd.read_csv(DATA / f"equipment_events_{VER}.csv")

    server_url = f"mysql+pymysql://{USER}:{PASSWORD}@{HOST}:{PORT}/"
    server = create_engine(server_url)
    with server.begin() as conn:
        conn.execute(text(
            f"CREATE DATABASE IF NOT EXISTS {DBNAME} DEFAULT CHARSET utf8mb4"))
    engine = create_engine(server_url + DBNAME)
    run_schema(engine, ROOT / "backend" / "schema_mariadb.sql")

    lots = pd.DataFrame({
        "lot_id": lots_csv["lot_id"], "product": "NCM811",
        "equipment_id": "DEV-LINE-1",
        "started_at": [ts(lot_idx(x) * 12) for x in lots_csv["lot_id"]],
        "ended_at": [ts(lot_idx(x) * 12 + 96) for x in lots_csv["lot_id"]],
        "result": lots_csv["result"], "defect_type": lots_csv["defect_type"],
    })
    lots.to_sql("lots", engine, if_exists="append", index=False)

    # 공정 wide: long CSV(존 행)를 LOT당 1행으로 피벗한다.
    channels = ["furnace_temp", "o2_conc", "line_speed", "ambient_temp",
                "ambient_humidity", "li_ratio", "feed_rate", "mixer_load",
                "na_ppm", "fe_ppb", "cu_ppb"]
    set_cols = ["set_temp_offset", "set_o2", "set_speed_factor", "set_feed_rate",
                "set_jm_pressure", "set_jm_feed", "set_jm_bed", "set_jm_rpm",
                "set_jm_airflow", "set_jm_time"]
    pp_wide = pd.DataFrame({"lot_id": lots["lot_id"]})
    for ch in channels:
        piv = params_csv.pivot_table(index="lot_id", columns="zone", values=ch)
        piv.columns = [f"{ch}_z{z:02d}" for z in piv.columns]
        pp_wide = pp_wide.join(piv, on="lot_id")
    pp_wide = pp_wide.join(params_csv.groupby("lot_id")[set_cols].first(),
                           on="lot_id")
    pp_wide["equipment_id"] = "KILN-01"
    pp_wide = pp_wide[["lot_id", "equipment_id"] + set_cols +
                      [f"{ch}_z{z:02d}" for ch in channels for z in range(1, 33)]]
    pp_wide.to_sql("process_params", engine, if_exists="append", index=False)

    doe_csv.drop(columns=["fault"]).to_sql(
        "lot_doe_settings", engine, if_exists="append", index=False)

    # 품질 wide: lot_results CSV는 이미 항목 컬럼 형태라 그대로 적재한다.
    lots_csv[["lot_id"] + PANEL_ITEMS].to_sql(
        "quality_results", engine, if_exists="append", index=False)
    pd.DataFrame([{"test_item": it,
                   "spec_min": SPECS.get(it, (None, None))[0],
                   "spec_max": SPECS.get(it, (None, None))[1]}
                  for it in PANEL_ITEMS]).to_sql(
        "quality_specs", engine, if_exists="append", index=False)

    ev = events_csv.copy()
    ev["ts"] = [ts(lot_idx(l) * 12 + (z - 0.5) * 3)
                for l, z in zip(ev["lot_id"], ev["zone"])]
    ev["released_by"] = None
    ev["released_at"] = None
    ev = ev[["lot_id", "equipment_id", "zone", "ts", "event_type", "code",
             "message", "released_by", "released_at"]]
    ev.to_sql("equipment_events", engine, if_exists="append", index=False)

    with engine.connect() as conn:
        print(f"적재 완료 → MariaDB {DBNAME}@{HOST}:{PORT}")
        for t in ["lots", "process_params", "lot_doe_settings",
                  "quality_results", "quality_specs", "equipment_events"]:
            n = conn.execute(text(f"SELECT COUNT(*) FROM {t}")).scalar()
            print(f"  {t}: {n}행")


if __name__ == "__main__":
    main()
