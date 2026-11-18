"""
v14 데이터 적재 (SQLite) — V14_DATA_MODEL_REDESIGN.md
====================================================================
- 입력: data_v14/의 v14 CSV 6종 (mes_synthetic, lot_results, doe_design,
  equipment_events, lot_lab). answer_key는 정답이라 적재하지 않는다.
- 출력: 프로젝트 루트의 mes_quality_v14.db (SQLite, v14 스키마)
- 스키마: backend/schema.sql (gen_wide_schema.py에서 재생성한 v14 스키마).
- 타임스탬프 복원: load_data.py와 같은 시간 모델
    started_at = BASE + i*12분, ended_at = started_at + 96분(32존×3분),
    존 z 측정 시각 = BASE + i*12 + (z-0.5)*3분. BASE = 2026-01-05 06:00.
- quality_results 매핑 (v12와 동일 규칙):
    pre_mill_d50_um ← feed_d50_um (이름만 변경),
    li2co3_ppm / lioh_ppm ← ex_li_ppm을 45~55% 비율로 분할
      (v12 실측: li2co3==lioh인 경우가 979/2000 — 단순 절반 분할이 아님),
    moisture_ppm ← 생성기가 dose_hum에서 유도한 값 (1:1),
    나머지 19개 항목은 1:1.
  분할 난수는 seed 20261115로 고정해 재현 가능하게 한다.
- quality_specs: v12 DB의 22행 상수 그대로 이식
  (li_ni_mixing_pct spec_max 5.0 / warn_max 4.0 포함 — v12 실측값).
- v13 DB(mes_quality_v12.db)는 건드리지 않는다. 이 로더는 v14 전용이다.
"""
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data_v14"
DB_PATH = ROOT / "mes_quality_v14.db"
BASE = datetime(2026, 1, 5, 6, 0, 0)

CHANNELS = ["furnace_temp", "o2_conc", "line_speed", "ambient_humidity", "pressure"]
# process_params의 set_* 컬럼 10개 (gen_wide_schema.py SET_COLS와 동일).
# li_ratio_set/mixer_set은 process_params에 없고 lot_doe_settings에만 있다.
PP_SET_COLS = ["set_temp_offset", "set_o2", "set_speed_factor", "set_feed_rate",
               "set_jm_pressure", "set_jm_feed", "set_jm_bed", "set_jm_rpm",
               "set_jm_airflow", "set_jm_time"]

# v12 DB quality_specs 22행 그대로 (test_item, spec_min, spec_max, warn_min, warn_max)
SPECS = [
    ("bet_m2g", None, None, None, None),
    ("cu_ppb", None, 300.0, None, None),
    ("d50_um", 3.4, 4.2, None, None),
    ("discharge_capacity_mah_g", None, None, None, None),
    ("eds_co_pct", None, None, None, None),
    ("eds_mn_pct", None, None, None, None),
    ("eds_ni_pct", None, None, None, None),
    ("eds_ni_std", None, None, None, None),
    ("fe_mag_ppb", None, 300.0, None, None),
    ("fines_pct", None, 11.0, None, None),
    ("grain_size_nm", None, None, None, None),
    ("initial_efficiency_pct", None, None, None, None),
    ("li2co3_ppm", None, 3000.0, None, 2000.0),
    ("li_ni_mixing_pct", None, 5.0, None, 4.0),
    ("lioh_ppm", None, 3000.0, None, 2000.0),
    ("moisture_ppm", None, 300.0, None, None),
    ("pre_mill_d50_um", None, None, None, None),
    ("psd_span", None, None, None, None),
    ("sem_single_pct", None, None, None, None),
    ("xrd_a_axis", None, None, None, None),
    ("xrd_c_axis", None, None, None, None),
    ("xrd_i003_i104", 1.2, None, None, None),
]


def lot_idx(lot_id: str) -> int:
    return int(lot_id.split("-")[1]) - 1


def ts(base_min: float) -> str:
    return (BASE + timedelta(minutes=base_min)).strftime("%Y-%m-%d %H:%M:%S")


def main():
    lots_csv = pd.read_csv(DATA / "lot_results_v14.csv")
    params_csv = pd.read_csv(DATA / "mes_synthetic_v14.csv")
    doe_csv = pd.read_csv(DATA / "doe_design_v14.csv")
    lab_csv = pd.read_csv(DATA / "lot_lab_v14.csv")
    events_csv = pd.read_csv(DATA / "equipment_events_v14.csv")

    if DB_PATH.exists():
        DB_PATH.unlink()
    con = sqlite3.connect(DB_PATH)
    con.execute("PRAGMA foreign_keys = ON")
    con.executescript((ROOT / "backend" / "schema.sql").read_text(encoding="utf-8"))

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

    # --- process_params (wide) ---
    firsts = params_csv.groupby("lot_id").first(numeric_only=True)
    pp = pd.DataFrame({"lot_id": firsts.index, "equipment_id": "KILN-01"})
    pp = pp.set_index("lot_id")
    for c in PP_SET_COLS:
        pp[c] = firsts[c]
    for ch in CHANNELS:
        wide = params_csv.pivot(index="lot_id", columns="zone", values=ch)
        wide.columns = [f"{ch}_z{z:02d}" for z in wide.columns]
        pp = pp.join(wide)
    pp = pp.reset_index()
    pp = pp.reindex(columns=["lot_id", "equipment_id"] + PP_SET_COLS
                    + [f"{ch}_z{z:02d}" for ch in CHANNELS for z in range(1, 33)])
    pp.to_sql("process_params", con, if_exists="append", index=False)

    # --- lot_doe_settings (fault 컬럼은 제외 — 실제 MES에 없는 정보) ---
    doe_csv.drop(columns=["fault"]).to_sql(
        "lot_doe_settings", con, if_exists="append", index=False)

    # --- lot_lab (v14 신규) ---
    lab_csv.to_sql("lot_lab", con, if_exists="append", index=False)

    # --- quality_results (wide) ---
    np.random.seed(20261115)
    share = np.random.uniform(0.45, 0.55, size=len(lots_csv))
    li2co3 = np.round(lots_csv["ex_li_ppm"].to_numpy() * share).astype(int)
    qr = pd.DataFrame({"lot_id": lots_csv["lot_id"]})
    qr["pre_mill_d50_um"] = lots_csv["feed_d50_um"]
    qr["d50_um"] = lots_csv["d50_um"]
    qr["fines_pct"] = lots_csv["fines_pct"]
    qr["bet_m2g"] = lots_csv["bet_m2g"]
    qr["li2co3_ppm"] = li2co3
    qr["lioh_ppm"] = lots_csv["ex_li_ppm"].to_numpy() - li2co3
    qr["moisture_ppm"] = lots_csv["moisture_ppm"]
    for col in ["xrd_a_axis", "xrd_c_axis", "xrd_i003_i104", "li_ni_mixing_pct",
                "grain_size_nm", "eds_ni_pct", "eds_co_pct", "eds_mn_pct",
                "eds_ni_std", "sem_single_pct", "fe_mag_ppb", "cu_ppb",
                "psd_span", "discharge_capacity_mah_g", "initial_efficiency_pct"]:
        qr[col] = lots_csv[col]
    qr.to_sql("quality_results", con, if_exists="append", index=False)

    # --- quality_specs (v12 상수 22행) ---
    pd.DataFrame(SPECS, columns=["test_item", "spec_min", "spec_max",
                                 "warn_min", "warn_max"]).to_sql(
        "quality_specs", con, if_exists="append", index=False)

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
    for t in ["lots", "process_params", "lot_doe_settings", "lot_lab",
              "quality_results", "quality_specs", "equipment_events"]:
        n = con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        print(f"  {t}: {n}행")
    con.close()


if __name__ == "__main__":
    main()
