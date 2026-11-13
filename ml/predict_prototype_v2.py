"""
예측 프로토타입 v2 — 실측 집계값 입력 → 품질 항목 예측
====================================================================
v1(설정값 12개만 입력)은 평균 R² 0.14~0.17로 대부분 항목이 안 맞았다.
v2는 원인추정과 같은 실측 집계값 21개(cause.py의 FEATURES)를 입력으로 쓴다.
즉 "이 LOT의 공정 실측 상태가 이렇다면 품질은 어떻게 나올까"를 묻는 것이다.
조건은 v1과 동일하게 맞춘다: v9 2,000건 80/20 분할(random_state=42),
모델 Ridge/RF/MLP × 따로/전체, 지표 테스트 R².
주의: fe_max·cu_max(공정 채널)와 fe_mag·cu_ppb(품질 패널)는 같은 물질을
  잰 값이라, 이 두 항목의 R²는 높게 나와도 실력이라기보다 같은 측정이다.
  보고서에서 따로 표기한다.
"""
import os
import sqlite3
import sys
import warnings
from pathlib import Path

# cause.py가 읽는 DB를 v9로 지정한다 (import 전에 설정해야 적용된다).
os.environ["MES_DB_PATH"] = "mes_quality_v9.db"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.model_selection import train_test_split
from sklearn.neural_network import MLPRegressor
from sklearn.preprocessing import StandardScaler

from backend.cause import FEATURES, lot_features

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "mes_quality_v9.db"
FEATURE_KEYS = list(FEATURES)
TARGETS = ["pre_mill_d50_um", "d50_um", "fines_pct", "bet_m2g", "ex_li_ppm",
           "xrd_a_axis", "xrd_c_axis", "xrd_i003_i104", "li_ni_mixing_pct",
           "grain_size_nm", "eds_ni_pct", "eds_co_pct", "eds_mn_pct",
           "eds_ni_std", "sem_single_pct", "fe_mag_ppb", "cu_ppb",
           "psd_span", "discharge_capacity_mah_g", "initial_efficiency_pct"]


def load():
    """v9 DB에서 실측 집계값(X)·품질 패널(Y)을 합쳐 가져온다."""
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row  # cause.py의 lot_features가 Row 접근을 쓴다.
    lot_ids = [r[0] for r in con.execute("SELECT lot_id FROM lots ORDER BY lot_id")]
    feats = [lot_features(con, lot) for lot in lot_ids]
    wide = pd.read_sql_query(
        f"SELECT lot_id, {', '.join(TARGETS)} FROM quality_results", con)
    con.close()
    wide = wide.set_index("lot_id").loc[lot_ids]
    X = np.array([[f[k] for k in FEATURE_KEYS] for f in feats])
    return X, wide[TARGETS].to_numpy()


def fit_predict(make_model, X_tr, y_tr, X_te, multi):
    if multi:
        model = make_model()
        model.fit(X_tr, y_tr)
        return model.predict(X_te)
    preds = np.zeros((X_te.shape[0], y_tr.shape[1]))
    for j in range(y_tr.shape[1]):
        model = make_model()
        model.fit(X_tr, y_tr[:, j])
        preds[:, j] = model.predict(X_te)
    return preds


def main():
    X, y = load()
    print(f"데이터: {X.shape[0]}건, 입력 {X.shape[1]}개, 출력 {y.shape[1]}개")
    X_tr, X_te, y_tr, y_te = train_test_split(
        X, y, test_size=0.2, random_state=42)
    print(f"학습 {X_tr.shape[0]}건 / 테스트 {X_te.shape[0]}건")

    scaler = StandardScaler().fit(X_tr)
    X_tr_s, X_te_s = scaler.transform(X_tr), scaler.transform(X_te)
    y_scaler = StandardScaler().fit(y_tr)
    y_tr_s = y_scaler.transform(y_tr)

    configs = [
        ("Ridge 따로", lambda: Ridge(alpha=1.0), False, False),
        ("Ridge 전체", lambda: Ridge(alpha=1.0), True, False),
        ("RF 따로", lambda: RandomForestRegressor(
            n_estimators=300, random_state=42, n_jobs=-1), False, False),
        ("RF 전체", lambda: RandomForestRegressor(
            n_estimators=300, random_state=42, n_jobs=-1), True, False),
        ("MLP 따로", lambda: MLPRegressor(
            hidden_layer_sizes=(32,), early_stopping=True,
            max_iter=1000, random_state=42), False, True),
        ("MLP 전체", lambda: MLPRegressor(
            hidden_layer_sizes=(64, 32), early_stopping=True,
            max_iter=1000, random_state=42), True, True),
    ]
    rows, preds = {}, {}
    for name, make_model, multi, scale_y in configs:
        if scale_y:
            pred_s = fit_predict(make_model, X_tr_s, y_tr_s, X_te_s, multi)
            pred = y_scaler.inverse_transform(pred_s)
        else:
            pred = fit_predict(make_model, X_tr_s, y_tr, X_te_s, multi)
        preds[name] = pred
        r2 = [r2_score(y_te[:, j], pred[:, j]) for j in range(y.shape[1])]
        rows[name] = r2
        print(f"{name}: 평균 R² = {np.mean(r2):.3f}")

    table = pd.DataFrame(rows, index=TARGETS)
    print("\n[항목별 테스트 R²]")
    print(table.round(3).to_string())
    best = max(rows, key=lambda k: np.mean(rows[k]))
    print(f"\n[대표 항목 MAE — 최고 설정: {best}]")
    for item in ["ex_li_ppm", "grain_size_nm", "d50_um"]:
        j = TARGETS.index(item)
        print(f"  {item}: MAE = {mean_absolute_error(y_te[:, j], preds[best][:, j]):.2f}")
    print("\n설정별 평균 R² 순위:")
    for name, r2 in sorted(rows.items(), key=lambda kv: -np.mean(kv[1])):
        print(f"  {name}: {np.mean(r2):.3f}")
    table.to_csv(ROOT / "ml" / "predict_prototype_v2_r2.csv")
    print("\n표 저장 → ml/predict_prototype_v2_r2.csv")


if __name__ == "__main__":
    main()
