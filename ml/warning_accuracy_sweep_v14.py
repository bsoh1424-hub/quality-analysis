"""경고 정확도 개선안 스윕 (v14, 2026-11-15).
현행 조합 (1)의 정확도(OOF 0.663·테스트 0.682)가 낮아, 정확도를 올리는
규칙 변형을 측정한다. 정확도 = (TP+TN)/전체. FP(헛경고)가 정확도를
깎는 주범이므로, FP를 줄이는 변형 위주로 잰다. 규칙을 바꾸는 것이
아니라 측정만 한다 — 적용 여부는 사용자가 결정한다.
실행: MES_DB_PATH=mes_quality_v14.db MES_SPLIT_PATH=data_v14/test_split.csv
      PREDICT_TAG=v14 .venv/bin/python ml/warning_accuracy_sweep_v14.py
"""
import json
import os
import statistics
import sys
import warnings
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd

from backend.app import warning_for  # noqa: E402
import backend.app as app_module  # noqa: E402
from ml import model_pipeline as mp  # noqa: E402
from ml.warning_metrics import load_predictions, train_quality_stats  # noqa: E402

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parent.parent
PANEL_ORDER = mp.TARGETS


def lot_signals(preds, r2_by_item, r2_min):
    """LOT별 (경고 항목 수, alert 항목 수, d50 예측값).
    r2_min 미만 항목은 경고 판정에서 제외한다."""
    out = {}
    for lot_id, lot_preds in preds.items():
        n_warn = 0
        n_alert = 0
        for item, pred in lot_preds.items():
            r2 = r2_by_item.get(item)
            if r2 is not None and r2 < r2_min:
                continue
            status = warning_for(item, pred, r2)["status"]
            if status == "warn":
                n_warn += 1
            elif status == "alert":
                n_warn += 1
                n_alert += 1
        out[lot_id] = (n_warn, n_alert, lot_preds.get("d50_um"))
    return out


def metrics(signals, actuals, rule):
    """rule(lot_signals) -> warned 여부. 지표 + 정확도를 낸다."""
    tp = fp = fn = tn = 0
    for lot_id, (result, _defect) in actuals.items():
        sig = signals.get(lot_id)
        if sig is None:
            continue
        warned = rule(sig)
        if result == "FAIL":
            if warned:
                tp += 1
            else:
                fn += 1
        else:
            if warned:
                fp += 1
            else:
                tn += 1
    total = tp + fp + fn + tn
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    fwr = fp / (fp + tn) if (fp + tn) else 0.0
    acc = (tp + tn) / total if total else 0.0
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "recall": round(recall, 3), "precision": round(precision, 3),
            "fwr": round(fwr, 3), "accuracy": round(acc, 3)}


def d50_out(d50, lo, hi):
    return d50 is not None and (d50 < lo or d50 > hi)


def main():
    tag = os.environ.get("PREDICT_TAG", "v14")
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
    oof_preds = load_predictions(ROOT / "backend" / f"predictions_oof_{tag}.csv")
    test_preds = load_predictions(ROOT / "backend" / f"predictions_test_{tag}.csv")
    oof_actuals = {lot: actuals[lot] for lot in train_ids}
    test_actuals = {lot: actuals[lot] for lot in test_ids}

    # 변형 정의: (이름, r2_min, rule)
    variants = [
        ("현행 조합(1): 1개 항목 경고 or d50 3.5-4.0 밖", 0.05,
         lambda s: s[0] >= 1 or d50_out(s[2], 3.5, 4.0)),
        ("2개 이상 항목 경고 (d50 포함해 2개)", 0.05,
         lambda s: (s[0] + (1 if d50_out(s[2], 3.5, 4.0) else 0)) >= 2),
        ("d50 규칙 제거 (항목 경고만, d50 마진 없음)", 0.05,
         lambda s: s[0] >= 1),
        ("d50 마진 축소 3.6-3.9 (1개 항목 규칙 유지)", 0.05,
         lambda s: s[0] >= 1 or d50_out(s[2], 3.6, 3.9)),
        ("R² 0.2 미만 제외 (1개 항목 + d50 3.5-4.0)", 0.2,
         lambda s: s[0] >= 1 or d50_out(s[2], 3.5, 4.0)),
        ("R² 0.3 미만 제외 (1개 항목 + d50 3.5-4.0)", 0.3,
         lambda s: s[0] >= 1 or d50_out(s[2], 3.5, 4.0)),
        ("alert만 경고 (warn은 무시) + d50 3.5-4.0", 0.05,
         lambda s: s[1] >= 1 or d50_out(s[2], 3.5, 4.0)),
        ("alert 또는 2개 이상 warn (d50 포함)", 0.05,
         lambda s: s[1] >= 1 or (s[0] + (1 if d50_out(s[2], 3.5, 4.0) else 0)) >= 2),
        ("alert 또는 d50 마진 (warn 항목 무시)", 0.05,
         lambda s: s[1] >= 1 or d50_out(s[2], 3.5, 4.0)),
        ("alert만, d50 마진 없음", 0.05,
         lambda s: s[1] >= 1),
        ("2개 이상 + R² 0.2 미만 제외", 0.2,
         lambda s: (s[0] + (1 if d50_out(s[2], 3.5, 4.0) else 0)) >= 2),
        ("경고 없음 (기준선: 전부 PASS로 판정)", 0.05,
         lambda s: False),
    ]
    print(f"{'변형':<42} {'OOF 재현율':>10} {'OOF 정밀도':>10} "
          f"{'OOF 정확도':>10} {'테스트 재현율':>12} {'테스트 정밀도':>11} {'테스트 정확도':>11}")
    results = {}
    for name, r2_min, rule in variants:
        oof_sig = lot_signals(oof_preds, r2_by_item, r2_min)
        test_sig = lot_signals(test_preds, r2_by_item, r2_min)
        om = metrics(oof_sig, oof_actuals, rule)
        tm = metrics(test_sig, test_actuals, rule)
        results[name] = {"oof": om, "test": tm}
        print(f"{name:<42} {om['recall']:>10.3f} {om['precision']:>10.3f} "
              f"{om['accuracy']:>10.3f} {tm['recall']:>12.3f} "
              f"{tm['precision']:>11.3f} {tm['accuracy']:>11.3f}  "
              f"(OOF TP{om['tp']} FP{om['fp']} FN{om['fn']} TN{om['tn']} / "
              f"테스트 TP{tm['tp']} FP{tm['fp']} FN{tm['fn']} TN{tm['tn']})")
    out_path = ROOT / "warning_accuracy_sweep_v14.json"
    out_path.write_text(json.dumps(results, ensure_ascii=False, indent=2),
                        encoding="utf-8")
    print(f"저장 → {out_path}")


if __name__ == "__main__":
    main()
