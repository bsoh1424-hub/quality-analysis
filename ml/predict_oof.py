"""예측 OOF 생성 — 대시보드 예측 카드용 (v13, 항목별 RandomForest)
====================================================================
학습용 1,600건에 대해 "학습에 쓰이지 않은 모델"의 예측값을 만든다
(5-fold 교차적합, StratifiedKFold — result 기준 층화).
테스트 400건은 OOF에 쓰지 않는다 (테스트는 evaluate_test.py에서 한 번만 잰다).

- 입력: cause.py의 실측 집계값 26개 (원인추정과 같은 특징).
- 모델: 항목별 RandomForest — 설정은 ml/selected_config_v13.json
  (없으면 100/127/5). OOF는 서빙 모델과 같은 구성으로 평가한다.
- 학습 R²도 함께 계산한다 (1,600건 전체로 학습한 모델의 in-sample R²).
  간격(train−OOF)이 과적합의 크기다 (1장 교안: 훈련 ↑ 검증 ↓ = 과적합).
- 출력: backend/predictions_oof_v13.csv (lot_id, test_item, predicted),
  backend/predict_metrics_v13.json (항목별 OOF R²/MAE/학습 R²/간격 + 평균).
  v14는 PREDICT_TAG=v14 + MES_DB_PATH/MES_SPLIT_PATH로 실행하면
  predictions_oof_v14.csv / predict_metrics_v14.json을 만든다.
- 정답키는 쓰지 않는다. 실제 랩 값은 API가 DB에서 가져와 함께 보여준다.
"""
import json
import os
import sys
import warnings
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np
import pandas as pd

from ml import model_pipeline as mp  # noqa: E402

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parent.parent


def main():
    tag = os.environ.get("PREDICT_TAG", "v13")
    config = mp.selected_config()
    print(f"설정: {config}")
    train_ids, _test_ids = mp.load_split()
    con = mp.sqlite_conn()
    lot_ids, X, y, results, _defects = mp.load_data(con, train_ids)
    con.close()
    print(f"데이터: 학습 {len(lot_ids)}건, 입력 {X.shape[1]}개, "
          f"출력 {y.shape[1]}개")

    oof = mp.run_oof(X, y, results, config)
    _scaler, _models, train_r2 = mp.train_full(X, y, config)
    print("학습 R² 계산 완료")

    rows = []
    for i, lot in enumerate(lot_ids):
        for j, item in enumerate(mp.TARGETS):
            rows.append({"lot_id": lot, "test_item": item,
                         "predicted": round(float(oof[i, j]), 4)})
    pd.DataFrame(rows).to_csv(
        ROOT / "backend" / f"predictions_oof_{tag}.csv", index=False)

    m = mp.item_metrics(y, oof)
    items = {}
    for item in mp.TARGETS:
        items[item] = {
            "r2": m["items"][item]["r2"],
            "mae": m["items"][item]["mae"],
            "train_r2": train_r2[item],
            "gap": round(train_r2[item] - m["items"][item]["r2"], 3),
        }
    mean_train = float(np.mean([v["train_r2"] for v in items.values()]))
    mean_train_excl = float(np.mean([v["train_r2"] for k, v in items.items()
                                     if k not in mp.CIRCULAR]))
    meta = {
        "model": "RandomForest 항목별 "
                 f"(n_estimators={config['n_estimators']}, "
                 f"max_leaf_nodes={config['max_leaf_nodes']}, "
                 f"min_samples_leaf={config['min_samples_leaf']}), "
                 "5-fold OOF (학습용 1,600건, StratifiedKFold)",
        "inputs": f"실측 집계값 {len(mp.FEATURE_KEYS)}개 (cause.py FEATURES)",
        "mean_r2": m["mean_r2"],
        "mean_r2_excl_fe_cu": m["mean_r2_excl_fe_cu"],
        "mean_train_r2": round(mean_train, 3),
        "mean_train_r2_excl_fe_cu": round(mean_train_excl, 3),
        "note": "fe_mag_ppb·cu_ppb는 공정 채널과 같은 물질을 잰 값이라 "
                "R²가 높아도 실력으로 세지 않음",
        "items": items,
    }
    (ROOT / "backend" / f"predict_metrics_{tag}.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"평균 OOF R² = {m['mean_r2']:.3f} "
          f"(Fe/Cu 제외 {m['mean_r2_excl_fe_cu']:.3f})")
    print(f"평균 학습 R² = {mean_train:.3f} "
          f"(Fe/Cu 제외 {mean_train_excl:.3f}), "
          f"평균 간격 = {mean_train - m['mean_r2']:.3f}")
    print(f"저장 → backend/predictions_oof_{tag}.csv, "
          f"backend/predict_metrics_{tag}.json")


if __name__ == "__main__":
    main()
