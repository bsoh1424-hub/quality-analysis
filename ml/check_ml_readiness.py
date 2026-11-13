"""
ML 수행 가능성 점검 — 가상 MES 데이터 v2
==========================================
질문: "이 데이터로 ML을 수행할 수 있는 조건이 되는가?"

점검 포인트:
1. 집계 방식 비교 — 전체 60분 평균(Set A) vs 전반 30분 구간 분리(Set B).
   심어둔 원인은 전반 30분에만 작용하므로, 뭉개면 신호가 희석돼야 정상.
2. 숨은 원인(습도×분쇄 전류) 규칙 복원 — 전반 구간 통계만으로
   PSD_BET_FINES 12건을 얼마나 되찾고, 오탐은 얼마나 나오는가.
3. 특징 중요도 — 교란변수(room_temp)·무관계 채널(mixer_load,
   cooling_water_temp)을 범인으로 지목하지 않는가.
"""
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import cross_val_score, StratifiedKFold

DATA = "../data/"
CHANNELS = ["furnace_temp", "pressure", "flow_rate", "vibration",
            "mixer_load", "crusher_current", "room_temp",
            "room_humidity", "cooling_water_temp"]

df = pd.read_csv(DATA + "mes_synthetic_v2.csv")
lots = pd.read_csv(DATA + "lot_results_v2.csv").set_index("lot_id")
y = (lots["result"] == "FAIL").astype(int)
defect_type = lots["defect_type"].fillna("")


def build_features(first_half_only: bool) -> pd.DataFrame:
    """LOT별 집계 특징. ML의 샘플 단위는 분(分)이 아니라 LOT다."""
    src = df[df["t_min"] < 30] if first_half_only else df
    g = src.groupby("lot_id")[CHANNELS]
    feats = pd.concat(
        [g.mean().add_suffix("_mean"), g.std().add_suffix("_std")], axis=1
    )
    if first_half_only:
        # 교호작용 후보를 곱 특징으로 명시 (DOE의 교호작용 항과 같은 발상)
        feats["temp_x_press"] = feats["furnace_temp_mean"] * (5.0 - feats["pressure_mean"])
        feats["hum_x_crusher"] = feats["room_humidity_mean"] * feats["crusher_current_mean"]
    return feats.loc[y.index]


def evaluate(feats: pd.DataFrame, label: str):
    X = feats.fillna(0)
    cv = StratifiedKFold(5, shuffle=True, random_state=0)
    model = RandomForestClassifier(n_estimators=300, random_state=0, n_jobs=-1)
    acc = cross_val_score(model, X, y, cv=cv, scoring="accuracy")
    bal = cross_val_score(model, X, y, cv=cv, scoring="balanced_accuracy")
    model.fit(X, y)
    imp = pd.Series(model.feature_importances_, index=X.columns).sort_values(ascending=False)
    print(f"\n[{label}] 특징 {X.shape[1]}개")
    print(f"  정확도 {acc.mean():.3f} (±{acc.std():.3f}) | 균형정확도 {bal.mean():.3f}")
    print(f"  중요도 TOP5: {', '.join(f'{k} {v:.2f}' for k, v in imp.head(5).items())}")
    return imp


print(f"샘플: LOT {len(y)}개 (FAIL {int(y.sum())} / PASS {int((1 - y).sum())})")
print("기준선: 전부 PASS로 찍으면 정확도", round(1 - y.mean(), 3))

imp_a = evaluate(build_features(False), "Set A — 전체 60분 집계 (뭉개기)")
imp_b = evaluate(build_features(True), "Set B — 전반 30분 구간 분리 + 교호작용 항")

# --- 숨은 원인 규칙 복원 ---
first = df[df["t_min"] < 30].groupby("lot_id")[CHANNELS].mean()
rule = (first["room_humidity"] > 65) & (first["crusher_current"] > 25)
fines = defect_type == "PSD_BET_FINES"
print("\n[숨은 원인 규칙 복원] 전반30분 습도>65 AND 분쇄전류>25")
print(f"  FINES 12건 중 복원: {int((rule & fines).sum())}건")
print(f"  규칙에 걸린 전체: {int(rule.sum())}건 (그중 FINES {int((rule & fines).sum())}, "
      f"다른 불량 {int((rule & (y == 1) & ~fines).sum())}, PASS 오탐 {int((rule & (y == 0)).sum())})")

# --- 교란변수 점검 ---
print("\n[교란변수 점검] room_temp 중요도 순위")
for name, imp in [("Set A", imp_a), ("Set B", imp_b)]:
    rank = list(imp.index).index("room_temp_mean") + 1
    print(f"  {name}: {rank}위 / {len(imp)}개 특징 중 (하위권일수록 좋음 — 상관만 있고 인과 없음)")
