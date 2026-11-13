"""PPT용 v9 예시 LOT 찾기: 강한 EXLI 1건 + 근소한 차이(마진<0.5) 1건.
pass_stats는 프로세스당 1회만 계산되므로, 한 프로세스에서 전건을 돌린다."""
import os
import sqlite3
import sys
from pathlib import Path

os.environ["MES_DB_PATH"] = "mes_quality_v9.db"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend import cause

con = sqlite3.connect("mes_quality_v9.db")
con.row_factory = sqlite3.Row
lots = con.execute(
    """SELECT lot_id, defect_type FROM lots WHERE defect_type IN
       ('EXLI_HIGH', 'XRD_CATION_MIXING', 'CAPACITY_LOW')
       ORDER BY lot_id""").fetchall()
con.close()

for lot in lots:
    try:
        r = cause.estimate(lot["lot_id"], lot["defect_type"])
    except Exception as e:  # noqa: BLE001 - 예시 찾기용, 실패는 건너뛴다.
        print(f"{lot['lot_id']} {lot['defect_type']} ERROR {e}")
        continue
    cands = r.get("candidates", [])
    top = cands[0] if cands else {}
    print(f"{lot['lot_id']} {lot['defect_type']} verdict={r.get('verdict')} "
          f"level={r.get('verdict_level')} margin={r.get('margin')} "
          f"top={top.get('name')} score={top.get('score')}")
