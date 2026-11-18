"""테스트셋 1회 평가 (ml/evaluate_test.py, v13)
===============================================
학습용 1,600건으로 학습한 모델(선택된 설정)로 테스트 400건을 한 번만
평가한다. 이 숫자가 최종 성능이며, 고정한다. 이후 어떤 결정에도
테스트셋을 다시 쓰지 않는다 (1장 교안: 테스트는 학습이 끝난 뒤 단 한 번).

- 설정: ml/selected_config_v13.json (없으면 100/127/5).
- 출력: backend/predictions_test_v13.csv (lot_id, test_item, predicted),
  backend/test_metrics_v13.json (항목별 R²/MAE + 평균).
  v14는 PREDICT_TAG=v14 + MES_DB_PATH/MES_SPLIT_PATH로 실행하면
  predictions_test_v14.csv / test_metrics_v14.json을 만든다.
- 정답키는 쓰지 않는다.
"""
import json
import os
import sys
import warnings
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd

from ml import model_pipeline as mp  # noqa: E402

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parent.parent


def main():
    tag = os.environ.get("PREDICT_TAG", "v13")
    config = mp.selected_config()
    print(f"설정: {config}")
    train_ids, test_ids = mp.load_split()
    con = mp.sqlite_conn()
    _tr_ids, X_tr, y_tr, _r, _d = mp.load_data(con, train_ids)
    _te_ids, X_te, y_te, _r2, _d2 = mp.load_data(con, test_ids)
    con.close()
    print(f"학습 {len(train_ids)}건 → 테스트 {len(test_ids)}건 1회 평가")

    scaler, models, _train_r2 = mp.train_full(X_tr, y_tr, config)
    preds = mp.predict_with(models, scaler, X_te)

    rows = []
    for i, lot in enumerate(test_ids):
        for j, item in enumerate(mp.TARGETS):
            rows.append({"lot_id": lot, "test_item": item,
                         "predicted": round(float(preds[i, j]), 4)})
    pd.DataFrame(rows).to_csv(
        ROOT / "backend" / f"predictions_test_{tag}.csv", index=False)

    m = mp.item_metrics(y_te, preds)
    meta = {
        "model": "RandomForest 항목별 "
                 f"(n_estimators={config['n_estimators']}, "
                 f"max_leaf_nodes={config['max_leaf_nodes']}, "
                 f"min_samples_leaf={config['min_samples_leaf']}), "
                 "학습용 1,600건 학습 → 테스트 400건 1회 평가",
        "inputs": f"실측 집계값 {len(mp.FEATURE_KEYS)}개 (cause.py FEATURES)",
        "mean_r2": m["mean_r2"],
        "mean_r2_excl_fe_cu": m["mean_r2_excl_fe_cu"],
        "mean_mae": m["mean_mae"],
        "note": "fe_mag_ppb·cu_ppb는 공정 채널과 같은 물질을 잰 값이라 "
                "R²가 높아도 실력으로 세지 않음. 이 숫자는 고정한다 — "
                "어떤 결정에도 테스트셋을 다시 쓰지 않는다.",
        "items": m["items"],
    }
    (ROOT / "backend" / f"test_metrics_{tag}.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"테스트 평균 R² = {m['mean_r2']:.3f} "
          f"(Fe/Cu 제외 {m['mean_r2_excl_fe_cu']:.3f})")
    print(f"저장 → backend/predictions_test_{tag}.csv, "
          f"backend/test_metrics_{tag}.json")


if __name__ == "__main__":
    main()
