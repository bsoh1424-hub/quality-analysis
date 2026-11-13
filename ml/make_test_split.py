"""v13 테스트 분할 생성 (ml/make_test_split.py)
================================================
2,000 LOT 중 400건(20%)을 테스트셋으로 떼어둔다. 층화 추출 —
FAIL/PASS 비율(12.6%)이 유지되도록 StratifiedShuffleSplit을 쓴다.
시드 20261113 고정으로 재현 가능하다. 결함 유형별 층화는 작은 유형
(FINES_EXCESS 2건 등)이 있어 안 하고, 유형 분포는 메타 파일에 기록만 한다.

출력: data_v13/test_split.csv (lot_id, split) +
      data_v13/test_split_meta.json (seed·건수·분포).
이 파일이 이후 모든 파이프라인의 기준이다. 다시 실행하면 같은 파일이
나와야 한다 (결정론적).
"""
import json
import sqlite3
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd
from sklearn.model_selection import StratifiedShuffleSplit

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "mes_quality_v12.db"
OUT_DIR = ROOT / "data_v13"
SEED = 20261113
TEST_SIZE = 400


def main():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    rows = con.execute(
        "SELECT lot_id, result, defect_type FROM lots ORDER BY lot_id"
    ).fetchall()
    con.close()
    df = pd.DataFrame([dict(r) for r in rows])
    print(f"전체: {len(df)}건, "
          f"PASS {(df['result'] == 'PASS').sum()} / "
          f"FAIL {(df['result'] == 'FAIL').sum()}")

    sss = StratifiedShuffleSplit(n_splits=1, test_size=TEST_SIZE,
                                 random_state=SEED)
    train_idx, test_idx = next(sss.split(df, df["result"]))
    df["split"] = "train"
    df.loc[test_idx, "split"] = "test"

    OUT_DIR.mkdir(exist_ok=True)
    df[["lot_id", "split"]].to_csv(OUT_DIR / "test_split.csv", index=False)

    def dist(sub):
        return {"n": int(len(sub)),
                "pass": int((sub["result"] == "PASS").sum()),
                "fail": int((sub["result"] == "FAIL").sum()),
                "fail_rate": round(100.0 * (sub["result"] == "FAIL").mean(), 2),
                "defect_types": dict(Counter(
                    sub.loc[sub["result"] == "FAIL", "defect_type"]))}

    meta = {"seed": SEED, "test_size": TEST_SIZE,
            "train": dist(df[df["split"] == "train"]),
            "test": dist(df[df["split"] == "test"])}
    with open(OUT_DIR / "test_split_meta.json", "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    print(f"학습: {meta['train']['n']}건 "
          f"(PASS {meta['train']['pass']} / FAIL {meta['train']['fail']}, "
          f"불량률 {meta['train']['fail_rate']}%)")
    print(f"테스트: {meta['test']['n']}건 "
          f"(PASS {meta['test']['pass']} / FAIL {meta['test']['fail']}, "
          f"불량률 {meta['test']['fail_rate']}%)")
    print(f"저장: {OUT_DIR / 'test_split.csv'}")
    print(f"저장: {OUT_DIR / 'test_split_meta.json'}")


if __name__ == "__main__":
    main()
