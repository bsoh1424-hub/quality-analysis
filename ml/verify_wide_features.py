"""wide 전환 검증: 구 long DB의 특징값과 신 wide DB의 특징값이
전건 일치하는지 대조한다 (2026-11-05 마이그레이션 증명용).

    .venv/bin/python ml/verify_wide_features.py   (프로젝트 루트에서)

- old_lot_features는 전환 전 backend/cause.py의 lot_features를 그대로
  옮긴 것이다 (long 행 집계 로직 동결본).
- new_lot_features는 전환 후 backend/cause.py의 lot_features다.
- 구 DB: ~/workspace/mes-quality-v9-long-backup.db (마이그레이션 전 백업).
- 신 DB: mes_quality_v9.db (wide 전환 후).
- 판정: 2,000 LOT 전건, 특징 21개 전 항목, 허용오차 1e-9 상대오차.
"""
import sqlite3
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.cause import lot_features as new_lot_features  # noqa: E402

OLD_DB = Path.home() / "workspace" / "mes-quality-v9-long-backup.db"
NEW_DB = ROOT / "mes_quality_v9.db"


def old_lot_features(conn, lot_id):
    """전환 전 lot_features (long 행 집계) — 동결본."""
    doe = conn.execute(
        "SELECT * FROM lot_doe_settings WHERE lot_id = ?", (lot_id,)).fetchone()
    rows = conn.execute(
        """SELECT zone, li_ratio, ambient_humidity, furnace_temp, na_ppm,
                  o2_conc, line_speed, feed_rate, fe_ppb, cu_ppb
           FROM process_params WHERE lot_id = ?""", (lot_id,)).fetchall()
    li = [r[1] for r in rows]
    hum = [r[2] for r in rows]
    hold = [r[3] for r in rows if 15 <= r[0] <= 22]
    na = [r[4] for r in rows]
    o2 = [r[5] for r in rows]
    hold_speed = [r[6] for r in rows if 14 <= r[0] <= 22]
    feed = [r[7] for r in rows]
    fe = [r[8] for r in rows]
    cu = [r[9] for r in rows]
    return {
        "doe_li": doe["li_ratio_set"],
        "li_mean": statistics.mean(li),
        "hum_mean": statistics.mean(hum),
        "hum_max": max(hum),
        "jm_pressure": doe["jm_pressure"],
        "jm_feed": doe["jm_feed"],
        "jm_bed": doe["jm_bed"],
        "jm_rpm": doe["jm_rpm"],
        "jm_airflow": doe["jm_airflow"],
        "jm_time": doe["jm_time"],
        "hold_t": statistics.mean(hold),
        "na_mean": statistics.mean(na),
        "na_max": max(na),
        "o2_mean": statistics.mean(o2),
        "hold_max": max(hold),
        "hold_speed": statistics.mean(hold_speed),
        "feed_std": statistics.pstdev(feed),
        "fe_mean": statistics.mean(fe),
        "fe_max": max(fe),
        "cu_mean": statistics.mean(cu),
        "cu_max": max(cu),
    }


def main():
    con_old = sqlite3.connect(OLD_DB)
    con_old.row_factory = sqlite3.Row
    con_new = sqlite3.connect(NEW_DB)
    con_new.row_factory = sqlite3.Row
    lots = [r[0] for r in con_new.execute("SELECT lot_id FROM lots ORDER BY lot_id")]
    mismatches = 0
    max_diff = 0.0
    worst = None
    for lot_id in lots:
        old = old_lot_features(con_old, lot_id)
        new = new_lot_features(con_new, lot_id)
        assert set(old) == set(new), f"{lot_id} 특징 키 불일치"
        for key in old:
            a, b = old[key], new[key]
            diff = abs(a - b)
            if diff > max_diff:
                max_diff, worst = diff, (lot_id, key, a, b)
            if diff > 1e-9 * max(1.0, abs(a)):
                mismatches += 1
                if mismatches <= 5:
                    print(f"불일치: {lot_id} {key} 구={a} 신={b}")
    print(f"LOT {len(lots)}건 × 특징 {len(old)}개 대조 완료")
    print(f"불일치: {mismatches}건, 최대 차이: {max_diff} (최대: {worst})")
    print("판정:", "통과 (특징값 동일)" if mismatches == 0 else "실패")


if __name__ == "__main__":
    main()
