"""
예측 프로토타입 — v9 데이터로 공정 설정값 → 품질 항목 예측 비교
====================================================================
질문: 항목별 따로 20개 모델 vs 전체 1개 모델, 어느 쪽이 더 정확한가?
입력(X): DOE 설정값 12개 (사용자가 임의로 넣을 수 있는 값만 쓴다.
  실측값(유지존 온도 등)은 결과이지 입력이 아니라서 제외한다.)
출력(Y): 품질 항목 20개 (quality_results).
학습/검증: v9 2,000건을 80/20으로 나눈다 (random_state=42 고정).
모델: Ridge(선형) / RandomForest(트리) / MLP(작은 신경망) × 따로/전체.
지표: 테스트 R² (1에 가까울수록 예측이 실제와 가깝고, 0이면 평균만
  맞추는 것과 같고, 음수면 평균보다 못하다).
주의: fe_mag_ppb·cu_ppb는 결함 주입(원료/설비 이상)에서 오지 설정값에서
  오지 않으므로, 설정값만으로는 예측이 안 되는 것이 정상이다.
"""
import sqlite3
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.model_selection import train_test_split
from sklearn.neural_network import MLPRegressor
from sklearn.preprocessing import StandardScaler

warnings.filterwarnings("ignore")  # MLP 수렴 경고는 출력에서 제외한다.

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "mes_quality_v9.db"

FEATURES = ["temp_offset", "o2_set", "li_ratio_set", "speed_factor",
            "feed_set", "mixer_set", "jm_pressure", "jm_feed", "jm_bed",
            "jm_rpm", "jm_airflow", "jm_time"]
TARGETS = ["pre_mill_d50_um", "d50_um", "fines_pct", "bet_m2g", "ex_li_ppm",
           "xrd_a_axis", "xrd_c_axis", "xrd_i003_i104", "li_ni_mixing_pct",
           "grain_size_nm", "eds_ni_pct", "eds_co_pct", "eds_mn_pct",
           "eds_ni_std", "sem_single_pct", "fe_mag_ppb", "cu_ppb",
           "psd_span", "discharge_capacity_mah_g", "initial_efficiency_pct"]


def load():
    """v9 DB에서 입력(X)·출력(Y)을 합쳐 가져온다."""
    con = sqlite3.connect(DB_PATH)
    doe = pd.read_sql_query(f"SELECT lot_id, {', '.join(FEATURES)}"
                            " FROM lot_doe_settings", con)
    wide = pd.read_sql_query(f"SELECT lot_id, {', '.join(TARGETS)}"
                             " FROM quality_results", con)
    con.close()
    df = doe.merge(wide, on="lot_id", how="inner")
    return df[FEATURES].to_numpy(), df[TARGETS].to_numpy()


def fit_predict(make_model, X_tr, y_tr, X_te, multi):
    """따로(multi=False, 항목마다 1개씩) 또는 전체(multi=True, 1개) 학습·예측."""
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

    # 입력 스케일링 (학습 데이터 기준으로만 맞춘다 — 테스트 정보 누수 방지).
    scaler = StandardScaler().fit(X_tr)
    X_tr_s, X_te_s = scaler.transform(X_tr), scaler.transform(X_te)
    # MLP용 출력 스케일링 (학습 기준, 예측 후 되돌린다).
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
        mae = mean_absolute_error(y_te[:, j], preds[best][:, j])
        print(f"  {item}: MAE = {mae:.2f}")
    print("\n설정별 평균 R² 순위:")
    for name, r2 in sorted(rows.items(), key=lambda kv: -np.mean(kv[1])):
        print(f"  {name}: {np.mean(r2):.3f}")
    table.to_csv(ROOT / "ml" / "predict_prototype_r2.csv")
    print("\n표 저장 → ml/predict_prototype_r2.csv")


if __name__ == "__main__":
    main()
