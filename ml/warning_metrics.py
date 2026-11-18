"""경고 재현율·정밀도 측정 (ml/warning_metrics.py, v13)
===========================================================
예측의 용도는 "랩 결과 전에 경고를 줄 것인가"이므로, 회귀 R²이 아니라
결정 성능을 잰다 (1장 교안: 불량 검출에는 재현율이 중요).
OOF 예측값(학습용)과 테스트 예측값에 기존 Phase 7 경고 규칙을 적용해
LOT별 경고 여부를 정한다. 규칙은 backend.app.warning_for()를 그대로
재사용한다 (규칙이 두 곳에 생기지 않게).

- LOT 경고 정의: R²<0.05 "신뢰도 낮음" 항목을 제외하고, 어느 한 항목이라도
  status가 alert이면 경고 (조합 (2), 2026-11-15 적용 — warn은 LOT 경고에서
  제외한다. warn까지 세면 헛경고가 많아 정확도가 0.663까지 떨어졌고,
  alert만 쓰면 정확도 0.816·정밀도 0.547이 된다). 예측 d50이 3.5~4.0을
  벗어나면 항목 판정과 무관하게 경고 (d50 마진 규칙, 조합 (2)에서도 유지).
- 지표: 재현율 = 경고를 받은 FAIL LOT / 전체 FAIL LOT,
  정밀도 = FAIL인 경고 LOT / 경고 받은 전체 LOT,
  거짓 경고율 = 경고를 받은 PASS LOT / 전체 PASS LOT.
  결함 유형별 재현율도 낸다 (5건 미만 유형은 n/m 원수 표기).
- 실제 FAIL의 정의: lots.result='FAIL'.
- 출력: backend/warning_metrics_v13.json.
  v14는 PREDICT_TAG=v14 + MES_DB_PATH/MES_SPLIT_PATH로 실행하면
  warning_metrics_v14.json을 만든다 (OOF·테스트 예측 파일도 v14).
- 정답키는 쓰지 않는다 (defect_type은 실제 불량 유형이지 정답키가 아니다).
"""
import json
import os
import statistics
import sys
import warnings
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd

from backend.app import warning_for  # noqa: E402
from backend.app import (D50_MARGIN_HIGH, D50_MARGIN_LOW,  # noqa: E402
                         R2_EXCLUDE_THRESHOLD)
import backend.app as app_module  # noqa: E402
from ml import model_pipeline as mp  # noqa: E402

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parent.parent
PANEL_ORDER = mp.TARGETS


def train_quality_stats():
    """학습용 PASS LOT의 품질 항목별 (평균, 표준편차) + 규격.
    backend/app.py의 _pass_quality_stats()와 같은 식
    (표준편차는 표본 표준편차 stdev)이나, 오프라인 SQLite에서 계산한다.
    v13부터 학습용 PASS LOT으로만 계산한다."""
    train_ids, _test_ids = mp.load_split()
    train_set = set(train_ids)
    con = mp.sqlite_conn()
    cols = ", ".join(PANEL_ORDER)
    rows = con.execute(
        f"""SELECT l.lot_id, {cols} FROM quality_results q
            JOIN lots l ON l.lot_id = q.lot_id
            WHERE l.result = 'PASS'""").fetchall()
    rows = [r for r in rows if r["lot_id"] in train_set]
    specs = {r["test_item"]: (r["spec_min"], r["spec_max"],
                              r["warn_min"], r["warn_max"])
             for r in con.execute("SELECT * FROM quality_specs")}
    con.close()
    stats = {}
    for item in PANEL_ORDER:
        vals = [r[item] for r in rows if r[item] is not None]
        stats[item] = (statistics.mean(vals),
                       statistics.stdev(vals) if len(vals) > 1 else 0.0)
    return stats, specs


def load_predictions(path):
    preds = defaultdict(dict)
    df = pd.read_csv(path)
    for r in df.itertuples(index=False):
        preds[r.lot_id][r.test_item] = float(r.predicted)
    return preds


def compute(preds, actuals, r2_by_item):
    """한 평가 집합의 경고 지표. actuals: {lot_id: (result, defect_type)}.
    반환: {counts, recall, precision, false_warning_rate, per_defect}."""
    tp = fp = fn = tn = 0
    per_defect = defaultdict(lambda: [0, 0])  # defect_type -> [warned, total]
    for lot_id, (result, defect) in actuals.items():
        lot_preds = preds.get(lot_id)
        if lot_preds is None:
            continue
        warned = False
        for item, pred in lot_preds.items():
            r2 = r2_by_item.get(item)
            if r2 is not None and r2 < R2_EXCLUDE_THRESHOLD:
                continue  # 신뢰도 낮음 항목은 경고에서 제외
            status = warning_for(item, pred, r2)["status"]
            if status == "alert":
                warned = True
                break
        if not warned:
            # d50 마진 규칙 (조합 (2)에서도 유지): 예측 d50이 3.5~4.0 밖이면 경고.
            d50 = lot_preds.get("d50_um")
            if d50 is not None and (
                    d50 > D50_MARGIN_HIGH or d50 < D50_MARGIN_LOW):
                warned = True
        if result == "FAIL":
            per_defect[defect][1] += 1
            if warned:
                tp += 1
                per_defect[defect][0] += 1
            else:
                fn += 1
        else:
            if warned:
                fp += 1
            else:
                tn += 1
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    fwr = fp / (fp + tn) if (fp + tn) else 0.0
    per_defect_out = {}
    for defect, (w, t) in sorted(per_defect.items()):
        per_defect_out[defect] = {"warned": w, "total": t,
                                  "recall": round(w / t, 3) if t else 0.0}
    return {"counts": {"tp": tp, "fp": fp, "fn": fn, "tn": tn},
            "recall": round(recall, 3),
            "precision": round(precision, 3),
            "false_warning_rate": round(fwr, 3),
            "per_defect_recall": per_defect_out}


def main():
    tag = os.environ.get("PREDICT_TAG", "v13")
    # 경고 판정의 기준선(PASS 품질 평균·표준편차)을 학습용으로 고정한다.
    stats, specs = train_quality_stats()
    app_module._PASS_QUALITY_STATS = (stats, specs)

    with open(ROOT / "backend" / f"predict_metrics_{tag}.json",
              encoding="utf-8") as f:
        oof_meta = json.load(f)
    r2_by_item = {k: v["r2"] for k, v in oof_meta["items"].items()}

    con = mp.sqlite_conn()
    actuals = {r["lot_id"]: (r["result"], r["defect_type"])
               for r in con.execute(
                   "SELECT lot_id, result, defect_type FROM lots")}
    con.close()

    train_ids, test_ids = mp.load_split()
    oof_preds = load_predictions(
        ROOT / "backend" / f"predictions_oof_{tag}.csv")
    test_preds = load_predictions(
        ROOT / "backend" / f"predictions_test_{tag}.csv")
    train_actuals = {lot: actuals[lot] for lot in train_ids}
    test_actuals = {lot: actuals[lot] for lot in test_ids}

    oof_m = compute(oof_preds, train_actuals, r2_by_item)
    test_m = compute(test_preds, test_actuals, r2_by_item)
    print(f"OOF-학습용: 재현율 {oof_m['recall']} · "
          f"정밀도 {oof_m['precision']} · "
          f"거짓 경고율 {oof_m['false_warning_rate']} "
          f"(TP {oof_m['counts']['tp']} FP {oof_m['counts']['fp']} "
          f"FN {oof_m['counts']['fn']} TN {oof_m['counts']['tn']})")
    print(f"테스트: 재현율 {test_m['recall']} · "
          f"정밀도 {test_m['precision']} · "
          f"거짓 경고율 {test_m['false_warning_rate']} "
          f"(TP {test_m['counts']['tp']} FP {test_m['counts']['fp']} "
          f"FN {test_m['counts']['fn']} TN {test_m['counts']['tn']})")

    out = {
        "definition": "LOT 경고 = R²<0.05 항목 제외, 어느 한 항목이라도 "
                      "alert, 또는 예측 d50이 3.5~4.0 밖이면 경고 "
                      "(조합 (2), 2026-11-15 적용 — warn은 LOT 경고에서 제외). "
                      "재현율 = 경고받은 FAIL / 전체 FAIL, 정밀도 = FAIL인 경고 LOT / "
                      "경고받은 전체 LOT, 거짓 경고율 = 경고받은 PASS / 전체 PASS.",
        "oof_train": oof_m,
        "test": test_m,
    }
    (ROOT / "backend" / f"warning_metrics_{tag}.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"저장 → backend/warning_metrics_{tag}.json")


if __name__ == "__main__":
    main()
