"""데이터 예측 페이지용 전체 학습 모델 생성 (v13, 항목별 RandomForest)
====================================================================
/predict 페이지에서 사용자가 직접 입력한 실측 집계값으로 품질을 예측할 때
쓰는 모델이다. LOT 상세 카드의 OOF 예측(5-fold, 학습에 쓰이지 않은 모델)과
달리, 신규 입력에는 전체 2,000 LOT로 학습한 모델이 맞다.

- 입력: cause.py의 실측 집계값 26개 (원인추정·OOF와 같은 특징, 같은 순서).
- 전처리: StandardScaler는 모델이 학습하는 데이터로 적합한다 (전체 2,000건).
  "전처리 규칙은 훈련 데이터에서만 계산" 원칙은 평가에 적용되는 것이고,
  최종 재적합은 평가가 아니다 — OOF는 폴드별 훈련분으로만 적합해 깨끗하다
  (v13 설계서 §9(a) 참조). RandomForest는 단조 변환에 불변이라 스케일링
  유무가 예측을 바꾸지 않지만, 파이프라인 일치를 위해 저장한다.
- 모델: 항목별 RandomForestRegressor — 설정은 ml/selected_config_v13.json
  (없으면 100/127/5). 하이퍼파라미터 탐색이 정한 설정이다 (v13 item 4).
- 출력: backend/predict_models.pkl (스케일러 + 항목별 모델 + 특징/항목 목록
  + 버전 + 설정), backend/predict_meta.json (항목별 OOF R²/MAE/학습 R² +
  특성 중요도 + 특징별 학습 범위 + 버전).
  v14는 PREDICT_TAG=v14 + MODEL_VERSION=v14.0 + MES_DB_PATH/MES_SPLIT_PATH로
  실행하면 backend/predict_models_v14.pkl / backend/predict_meta_v14.json을
  만든다. 환경변수가 없으면 v13 동작 그대로라 API 재학습 경로도 그대로다.
  OOF R²/MAE는 신뢰도 표기용으로, 전체 학습 모델의 성능이 아니다.
  보고하는 성능 숫자는 테스트셋 1회 측정값(test_metrics_v13.json)이다.
- 정답키는 쓰지 않는다.
- build_serving_model()은 FastAPI 재학습(POST /api/model/retrain)에서도
  쓴다. conn을 주면 그 연결(MariaDB)로 학습하고, 안 주면 SQLite로 학습한다.
"""
import json
import os
import pickle
import sys
import warnings
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np  # noqa: F401  (재학습 스레드에서 같은 모듈을 쓰기 위한 import)

from ml import model_pipeline as mp  # noqa: E402

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parent.parent
# v14: MODEL_VERSION=v14.0 + PREDICT_TAG=v14로 실행하면 v14 산출물을 만든다.
# 기본값은 v13.0/v13이라 API 재학습 경로(환경변수 없음)는 그대로다.
MODEL_VERSION = os.environ.get("MODEL_VERSION", "v13.0")


def build_serving_model(version, config=None, conn=None):
    """전체 2,000 LOT로 서빙 모델을 학습해 pkl + meta를 저장한다.
    OOF 메트릭 파일(backend/predict_metrics_v13.json)은 이미 있어야 한다
    (재학습이면 새 OOF 메트릭을 먼저 쓴 뒤 호출한다).
    v14는 PREDICT_TAG=v14로 실행하면 predict_models_v14.pkl /
    predict_meta_v14.json을 만들고 predict_metrics_v14.json을 읽는다."""
    tag = os.environ.get("PREDICT_TAG", "v13")
    if config is None:
        config = mp.selected_config()
    print(f"서빙 모델 학습: 버전 {version}, 설정 {config}")
    own_conn = conn is None
    if own_conn:
        conn = mp.sqlite_conn()
    lot_ids, X, y, _results, _defects = mp.load_data(conn)
    if own_conn:
        conn.close()
    print(f"데이터: {len(lot_ids)}건, 입력 {X.shape[1]}개, 출력 {y.shape[1]}개")

    scaler, models, _train_r2 = mp.train_full(X, y, config)
    importances = mp.feature_importances(models)

    import sklearn
    artifact = {"scaler": scaler, "models": models,
                "feature_keys": mp.FEATURE_KEYS, "targets": mp.TARGETS,
                "sklearn_version": sklearn.__version__,
                "model_version": version, "config": config}
    pkl_name = ("predict_models.pkl" if tag == "v13"
                else f"predict_models_{tag}.pkl")
    pkl_path = ROOT / "backend" / pkl_name
    with open(pkl_path, "wb") as f:
        pickle.dump(artifact, f)

    with open(ROOT / "backend" / f"predict_metrics_{tag}.json",
              encoding="utf-8") as f:
        oof_meta = json.load(f)
    train_ids, test_ids = mp.load_split()
    meta_name = ("predict_meta.json" if tag == "v13"
                 else f"predict_meta_{tag}.json")
    meta = {
        "model": "RandomForest 항목별 "
                 f"(n_estimators={config['n_estimators']}, "
                 f"leaf {config['max_leaf_nodes']}, "
                 f"leaf샘플 {config['min_samples_leaf']}), "
                 "전체 2,000 LOT 학습",
        "model_version": version,
        "inputs": f"실측 집계값 {len(mp.FEATURE_KEYS)}개 (cause.py FEATURES)",
        "items": oof_meta["items"],
        "mean_r2": oof_meta["mean_r2"],
        "mean_r2_excl_fe_cu": oof_meta["mean_r2_excl_fe_cu"],
        "mean_train_r2": oof_meta["mean_train_r2"],
        "mean_train_r2_excl_fe_cu": oof_meta["mean_train_r2_excl_fe_cu"],
        "note": oof_meta["note"],
        "importances": importances["items"],
        "importances_mean_top5": importances["mean_top5"],
        "feature_ranges": {k: {"min": float(X[:, i].min()),
                               "max": float(X[:, i].max())}
                           for i, k in enumerate(mp.FEATURE_KEYS)},
        "split": {"train": len(train_ids), "test": len(test_ids),
                  "seed": int(os.environ.get("PREDICT_SPLIT_SEED", "20261113"))},
    }
    with open(ROOT / "backend" / meta_name,
              "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    print(f"저장: {pkl_path} ({pkl_path.stat().st_size / 1e6:.1f}MB)")
    print(f"저장: backend/{meta_name}")
    return pkl_path


def main():
    build_serving_model(MODEL_VERSION)


if __name__ == "__main__":
    main()
