"""
Phase 2 — 가상 MES 데이터(v8)를 DB에 적재
====================================================================
- 입력: data/의 v8 CSV 4종 (mes_synthetic, lot_results, doe_design,
  equipment_events). answer_key는 정답이라 적재하지 않는다.
- 출력: 프로젝트 루트의 mes_quality.db (SQLite)
- 타임스탬프 복원: CSV에는 시각이 없고 생성기의 시간 모델만 있다.
  LOT i는 12분 간격으로 투입되고 존 통과에 3분씩 걸리므로
    started_at = BASE + i*12분,  존 z(1-based) 측정 시각 = BASE + i*12 + (z-0.5)*3분
  으로 복원한다. 이 복원이 아키텍처 §5의 "LOT-시간 매칭"을 성립시킨다.
- 판정 시각 judged_at: 공정 종료 + 24h (셀 평가 항목은 +30h) —
  ARCHITECTURE §13의 불량 확정 리드타임(단위 20~24h, 최종 ~30h) 반영.
"""
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
DB_PATH = ROOT / "mes_quality.db"
BASE = datetime(2026, 1, 5, 6, 0, 0)
VER = "v8"

# 규격 (있는 항목만): (spec_min, spec_max) — 근거는 GROUND_TRUTH_V7/V8
SPECS = {
    "d50_um": (3.4, 4.2),            # 사용자 스펙
    "ex_li_ppm": (None, 4000),       # 가정 규격
    "xrd_i003_i104": (1.2, None),    # 문헌 판정선
    "li_ni_mixing_pct": (None, 3.0), # 가정 규격 (문헌 경계 2~3.5%)
    "fe_mag_ppb": (None, 300),       # 산업 자료 (자성 이물)
    "cu_ppb": (None, 300),           # 금속이물 300 ppb 프레임
    "fines_pct": (None, 11),         # 내부 기준
}
PANEL_ITEMS = [
    "feed_d50_um", "d50_um", "fines_pct", "bet_m2g", "ex_li_ppm",
    "xrd_a_axis", "xrd_c_axis", "xrd_i003_i104", "li_ni_mixing_pct",
    "grain_size_nm", "eds_ni_pct", "eds_co_pct", "eds_mn_pct",
    "eds_ni_std", "sem_single_pct", "fe_mag_ppb", "cu_ppb",
    "psd_span", "discharge_capacity_mah_g", "initial_efficiency_pct",
]
CELL_ITEMS = {"discharge_capacity_mah_g", "initial_efficiency_pct"}  # +30h


def lot_idx(lot_id: str) -> int:
    return int(lot_id.split("-")[1]) - 1


def ts(base_min: float) -> str:
    return (BASE + timedelta(minutes=base_min)).strftime("%Y-%m-%d %H:%M:%S")


def main():
    lots_csv = pd.read_csv(DATA / f"lot_results_{VER}.csv")
    params_csv = pd.read_csv(DATA / f"mes_synthetic_{VER}.csv")
    doe_csv = pd.read_csv(DATA / f"doe_design_{VER}.csv")
    events_csv = pd.read_csv(DATA / f"equipment_events_{VER}.csv")

    if DB_PATH.exists():
        DB_PATH.unlink()
    con = sqlite3.connect(DB_PATH)
    con.execute("PRAGMA foreign_keys = ON")
    con.executescript((ROOT / "backend" / "schema_long_legacy.sql").read_text(encoding="utf-8"))

    # --- lots ---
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

    # --- process_params ---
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

    # --- lot_doe_settings (fault 컬럼은 제외 — 실제 MES에 없는 정보) ---
    doe = doe_csv.drop(columns=["fault"])
    doe.to_sql("lot_doe_settings", con, if_exists="append", index=False)

    # --- quality_results (long format으로 변환) ---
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

    # --- equipment_events ---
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
    con.close()


if __name__ == "__main__":
    main()
