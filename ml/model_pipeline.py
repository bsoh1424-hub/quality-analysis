"""v13 공유 예측 파이프라인 (ml/model_pipeline.py)
====================================================
1장 교안 기준 부족점을 고치는 v13의 예측 파이프라인을 한 곳에 모은다.
스크립트(predict_oof.py·train_predict_full.py·hparam_search.py·
evaluate_test.py·warning_metrics.py)와 FastAPI 재학습이 같은 모듈을 써서,
스크립트와 API가 따로 노는 것을 막는다.

- 데이터: 기본값은 v12 (mes_quality_v12.db, LOT 2,000건). 재생성하지 않는다.
  v14는 환경변수 MES_DB_PATH/MES_SPLIT_PATH로 DB·분할을 고른다.
- 분할: data_v13/test_split.csv (train 1,600 / test 400, 층화·시드 고정).
  v14는 MES_SPLIT_PATH=data_v14/test_split.csv (train 1,600 / test 400, 시드 20261115).
  OOF·학습·기준선·평가는 테스트 분할을 절대 쓰지 않는다.
- 설정: DEFAULT_CONFIG = 100/127/5 (v12와 동일). 하이퍼파라미터 탐색이
  바꾸면 selected_config_v13.json에 기록하고, 이후 모든 단계가 그 설정을 쓴다.
- 정답키는 쓰지 않는다. 품질 패널 값은 목표(y)로만 쓰고, 특징(X)은
  MES 데이터(process_params + lot_doe_settings)만으로 만든다 (cause.py).
"""
import json
import os
import sqlite3
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.model_selection import StratifiedKFold
from sklearn.preprocessing import StandardScaler

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.cause import FEATURES, lot_features  # noqa: E402

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parent.parent
# v14: DB·분할은 환경변수로 고른다. 기본값은 v13 (mes_quality_v12.db +
# data_v13/test_split.csv). v14는 MES_DB_PATH=mes_quality_v14.db
# MES_SPLIT_PATH=data_v14/test_split.csv 로 실행한다.
_env_db = os.environ.get("MES_DB_PATH")
DB_PATH = (Path(_env_db) if Path(_env_db).is_absolute()
           else (ROOT / _env_db).resolve()) if _env_db else ROOT / "mes_quality_v12.db"
_env_split = os.environ.get("MES_SPLIT_PATH")
SPLIT_PATH = (Path(_env_split) if Path(_env_split).is_absolute()
              else (ROOT / _env_split).resolve()) if _env_split else ROOT / "data_v13" / "test_split.csv"

FEATURE_KEYS = list(FEATURES)
TARGETS = ["pre_mill_d50_um", "d50_um", "fines_pct", "bet_m2g",
           "li2co3_ppm", "lioh_ppm", "moisture_ppm",
           "xrd_a_axis", "xrd_c_axis", "xrd_i003_i104", "li_ni_mixing_pct",
           "grain_size_nm", "eds_ni_pct", "eds_co_pct", "eds_mn_pct",
           "eds_ni_std", "sem_single_pct", "fe_mag_ppb", "cu_ppb",
           "psd_span", "discharge_capacity_mah_g", "initial_efficiency_pct"]
# Fe/Cu는 공정 채널과 품질 패널이 같은 물질을 잰 값이라, R²가 높아도
# 실력으로 세지 않는다. 평균에서 따로 계산해 표기한다.
CIRCULAR = {"fe_mag_ppb", "cu_ppb"}
DEFAULT_CONFIG = {"n_estimators": 100, "max_leaf_nodes": 127,
                  "min_samples_leaf": 5}
RANDOM_STATE = 42
N_SPLITS = 5


def load_split():
    """data_v13/test_split.csv를 읽어 (train_ids, test_ids)를 돌려준다.
    lot_id 순서대로 정렬한다. 파일이 없으면 FileNotFoundError."""
    df = pd.read_csv(SPLIT_PATH, dtype={"lot_id": str, "split": str})
    train = sorted(df.loc[df["split"] == "train", "lot_id"].tolist())
    test = sorted(df.loc[df["split"] == "test", "lot_id"].tolist())
    return train, test


def split_of(lot_id):
    """한 LOT의 분할. 파일이 없거나 파일에 없으면 None."""
    if not SPLIT_PATH.exists():
        return None
    df = pd.read_csv(SPLIT_PATH, dtype={"lot_id": str, "split": str})
    row = df.loc[df["lot_id"] == lot_id]
    return row.iloc[0]["split"] if len(row) else None


def load_data(conn, lot_ids=None):
    """특징·목표·결과를 읽는다. conn은 sqlite3 연결 또는 MariaDB 래퍼
    (둘 다 conn.execute(sql, params)로 dict 형태 행을 돌려준다).
    lot_ids가 None이면 전체 LOT. 반환: (lot_ids, X, y, results, defect_types).
    X는 cause.lot_features()로 만든 실측 집계값 (FEATURES 순서, v13 26개·v14 24개)."""
    if lot_ids is None:
        lot_ids = [r["lot_id"] for r in conn.execute(
            "SELECT lot_id FROM lots ORDER BY lot_id")]
    feats = [lot_features(conn, lot) for lot in lot_ids]
    placeholders = ", ".join("?" for _ in lot_ids)
    wide = {}
    for r in conn.execute(
            f"SELECT lot_id, {', '.join(TARGETS)} FROM quality_results "
            f"WHERE lot_id IN ({placeholders})", tuple(lot_ids)):
        wide[r["lot_id"]] = r
    res = {}
    for r in conn.execute(
            f"SELECT lot_id, result, defect_type FROM lots "
            f"WHERE lot_id IN ({placeholders})", tuple(lot_ids)):
        res[r["lot_id"]] = r
    X = np.array([[f[k] for k in FEATURE_KEYS] for f in feats])
    y = np.array([[wide[lot][t] for t in TARGETS] for lot in lot_ids])
    results = [res[lot]["result"] for lot in lot_ids]
    defects = [res[lot]["defect_type"] for lot in lot_ids]
    return lot_ids, X, y, results, defects


def make_model(config):
    return RandomForestRegressor(
        n_estimators=config["n_estimators"],
        max_leaf_nodes=config["max_leaf_nodes"],
        min_samples_leaf=config["min_samples_leaf"],
        random_state=RANDOM_STATE, n_jobs=-1)


def run_oof(X, y, strat_labels, config, n_splits=N_SPLITS):
    """5-fold 교차적합 (StratifiedKFold, result 기준 층화).
    스케일러는 폴드별 훈련분으로만 적합한다 (전처리 누수 없음).
    반환: OOF 예측 배열 (X와 같은 shape)."""
    oof = np.zeros_like(y, dtype=float)
    skf = StratifiedKFold(n_splits=n_splits, shuffle=True,
                          random_state=RANDOM_STATE)
    for fold, (tr, te) in enumerate(skf.split(X, strat_labels), 1):
        scaler = StandardScaler().fit(X[tr])
        X_tr, X_te = scaler.transform(X[tr]), scaler.transform(X[te])
        for j in range(y.shape[1]):
            model = make_model(config)
            model.fit(X_tr, y[tr, j])
            oof[te, j] = model.predict(X_te)
        print(f"fold {fold}/{n_splits} 완료", flush=True)
    return oof


def train_full(X, y, config):
    """전체 학습 데이터로 항목별 모델을 학습한다. 스케일러는 학습 데이터로만
    적합한다 (최종 재적합은 평가가 아니라서, 모델이 학습하는 데이터와 같은
    데이터로 적합하는 것이 맞다 — v13 설계서 §9(a) 참조).
    반환: (scaler, models dict, train_r2 dict)."""
    scaler = StandardScaler().fit(X)
    X_scaled = scaler.transform(X)
    models = {}
    train_r2 = {}
    for j, item in enumerate(TARGETS):
        model = make_model(config)
        model.fit(X_scaled, y[:, j])
        models[item] = model
        train_r2[item] = round(float(r2_score(
            y[:, j], model.predict(X_scaled))), 3)
    return scaler, models, train_r2


def predict_with(models, scaler, X):
    """학습된 모델들로 예측한다. 반환: (n, 22) 배열 (TARGETS 순서)."""
    X_scaled = scaler.transform(X)
    return np.array([models[item].predict(X_scaled)
                     for item in TARGETS]).T


def item_metrics(y_true, y_pred):
    """항목별 R²/MAE + 평균 (전체·Fe/Cu 제외)."""
    items = {}
    for j, item in enumerate(TARGETS):
        items[item] = {
            "r2": round(float(r2_score(y_true[:, j], y_pred[:, j])), 3),
            "mae": round(float(mean_absolute_error(
                y_true[:, j], y_pred[:, j])), 3),
        }
    mean_r2 = float(np.mean([m["r2"] for m in items.values()]))
    mean_r2_excl = float(np.mean([m["r2"] for k, m in items.items()
                                  if k not in CIRCULAR]))
    mean_mae = float(np.mean([m["mae"] for m in items.values()]))
    return {"items": items, "mean_r2": round(mean_r2, 3),
            "mean_r2_excl_fe_cu": round(mean_r2_excl, 3),
            "mean_mae": round(mean_mae, 3)}


def feature_importances(models):
    """MDI 특성 중요도. 항목별 상위 5개 + 전체 평균 상위 5개.
    MDI는 연속형·분할이 많은 특성에 유리하게 나올 수 있어 순위는 참고용이다."""
    per_item = {}
    all_imp = np.zeros(len(FEATURE_KEYS))
    for item, model in models.items():
        imp = model.feature_importances_
        all_imp += imp
        order = np.argsort(imp)[::-1][:5]
        per_item[item] = [{"feature": FEATURE_KEYS[i],
                           "importance": round(float(imp[i]), 4)}
                          for i in order]
    mean_imp = all_imp / len(models)
    order = np.argsort(mean_imp)[::-1][:5]
    mean_top = [{"feature": FEATURE_KEYS[i],
                 "importance": round(float(mean_imp[i]), 4)} for i in order]
    return {"items": per_item, "mean_top5": mean_top}


def selected_config():
    """하이퍼파라미터 탐색이 정한 설정. 파일이 없으면 기본 설정(100/127/5).
    v14는 PREDICT_CONFIG=ml/selected_config_v14.json (v13 설정 재사용)."""
    cfg = os.environ.get("PREDICT_CONFIG")
    path = ((Path(cfg) if Path(cfg).is_absolute()
             else (ROOT / cfg).resolve()) if cfg
            else ROOT / "ml" / "selected_config_v13.json")
    if path.exists():
        with open(path, encoding="utf-8") as f:
            return json.load(f)["config"]
    return dict(DEFAULT_CONFIG)


def sqlite_conn():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con
