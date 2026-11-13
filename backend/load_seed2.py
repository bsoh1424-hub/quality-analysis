"""
seed2 검증용 DB 적재 — load_data.py와 같은 규칙으로 별도 DB를 만든다.

    .venv/bin/python backend/load_seed2.py   (프로젝트 루트에서)

- 입력: validation_seed2/의 v8 CSV 4종 (새 시드 1234로 생성, 원본 v8과 동명).
- 출력: 프로젝트 루트의 mes_quality_seed2.db (원본 mes_quality.db는 건드리지 않는다).
- answer_key는 적재하지 않는다. 타임스탬프 복원·판정 시각 규칙은 load_data.py와 동일.
"""
import sqlite3
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.load_data import (  # noqa: E402
    CELL_ITEMS, PANEL_ITEMS, SPECS, lot_idx, ts)

DATA = ROOT / "validation_seed2"
DB_PATH = ROOT / "mes_quality_seed2.db"


def main():
    lots_csv = pd.read_csv(DATA / "lot_results_v8.csv")
    params_csv = pd.read_csv(DATA / "mes_synthetic_v8.csv")
    doe_csv = pd.read_csv(DATA / "doe_design_v8.csv")
    events_csv = pd.read_csv(DATA / "equipment_events_v8.csv")

    if DB_PATH.exists():
        DB_PATH.unlink()
    con = sqlite3.connect(DB_PATH)
    con.execute("PRAGMA foreign_keys = ON")
    con.executescript((ROOT / "backend" / "schema_long_legacy.sql").read_text(encoding="utf-8"))

    lots = pd.DataFrame({
        "lot_id": lots_csv["lot_id"],
        "product": "NCM811",
        "equipment_id": "DEV-LINE-1",
        "started_at": [ts(lot_idx(x) * 12) for x in lots_csv["lot_id"]],
        "ended_at": [ts(lot_idx(x) * 12 + 96) for x in lots_csv["lot_id"]],
        "result": lots_csv["result"],
        "defect_type": lots_csv["defect_type"],
    })
    lots.to_sql("lots", con, if_exists="append", index=False)

    pp = params_csv.copy()
    pp["equipment_id"] = "KILN-01"
    pp["ts"] = [ts(lot_idx(l) * 12 + (z - 0.5) * 3)
                for l, z in zip(pp["lot_id"], pp["zone"])]
    pp = pp[["lot_id", "equipment_id", "zone", "ts", "furnace_temp", "o2_conc",
             "line_speed", "ambient_temp", "ambient_humidity", "li_ratio",
             "feed_rate", "mixer_load", "na_ppm", "fe_ppb", "cu_ppb",
             "set_temp_offset", "set_o2", "set_speed_factor", "set_feed_rate",
             "set_jm_pressure", "set_jm_feed", "set_jm_bed", "set_jm_rpm",
             "set_jm_airflow", "set_jm_time"]]
    pp.to_sql("process_params", con, if_exists="append", index=False)

    doe = doe_csv.drop(columns=["fault"])
    doe.to_sql("lot_doe_settings", con, if_exists="append", index=False)

    long_rows = []
    ended = dict(zip(lots["lot_id"], lots["ended_at"]))
    for _, row in lots_csv.iterrows():
        end_dt = datetime.strptime(ended[row["lot_id"]], "%Y-%m-%d %H:%M:%S")
        for item in PANEL_ITEMS:
            smin, smax = SPECS.get(item, (None, None))
            lag = 30 if item in CELL_ITEMS else 24
            long_rows.append({
                "lot_id": row["lot_id"], "test_item": item,
                "value": row[item], "spec_min": smin, "spec_max": smax,
                "judged_at": (end_dt + timedelta(hours=lag)).strftime("%Y-%m-%d %H:%M:%S"),
            })
    pd.DataFrame(long_rows).to_sql("quality_results", con, if_exists="append", index=False)

    ev = events_csv.copy()
    ev["ts"] = [ts(lot_idx(l) * 12 + (z - 0.5) * 3)
                for l, z in zip(ev["lot_id"], ev["zone"])]
    ev["released_by"] = None
    ev["released_at"] = None
    ev = ev[["lot_id", "equipment_id", "zone", "ts", "event_type", "code",
             "message", "released_by", "released_at"]]
    ev.to_sql("equipment_events", con, if_exists="append", index=False)

    con.commit()
    print(f"적재 완료 → {DB_PATH}")
    for t in ["lots", "process_params", "lot_doe_settings",
              "quality_results", "equipment_events"]:
        n = con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        print(f"  {t}: {n}행")
    bad = con.execute(
        """SELECT COUNT(*) FROM (
             SELECT lot_id FROM process_params GROUP BY lot_id HAVING COUNT(*) != 32
           )""").fetchone()[0]
    print(f"  공정 행 32개가 아닌 LOT: {bad}건 (0이어야 정상)")
    con.close()


if __name__ == "__main__":
    main()
