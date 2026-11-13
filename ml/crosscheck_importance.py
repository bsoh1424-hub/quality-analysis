"""
ML 교차검증 실험 — 규칙 기반 원인추정과 ML 중요도를 대조한다 (오프라인 전용).

    .venv/bin/python ml/crosscheck_importance.py   (프로젝트 루트에서)

설계 (사전에 정한 방식, 결과 보고 바꾸지 않는다):
- 입력은 MES 특징만 (backend/cause.py의 lot_features와 동일). 품질 패널은 누수라 제외.
- 상관 제거: 특징 간 |r| > 0.9인 쌍은, 다른 특징들과 평균 상관이 높은 쪽을 제거.
  라벨을 보지 않으므로 정답키를 이용한 선정이 아니다.
- 과제: (a) FAIL/PASS 이진 (500건, 층화 5-fold),
  (b) 유형 내 원인 2분류 (EXLI 31건, CATION 14건, CAPACITY 14건, 층화 3-fold).
  11개 유형 다중분류는 소수 유형(2~3건) 때문에 하지 않는다.
- 모델: RandomForest 고정 파라미터 (n_estimators=300, random_state=42,
  class_weight='balanced_subsample'). 하이퍼파라미터 튜닝을 하지 않는다.
- 중요도: MDI(참고용) + permutation importance(검증 폴드, 5회 반복).
  폴드별 평균·표준편차를 함께 보고, 표준편차가 큰 특징은 신뢰하지 않는다.
- 이 실험의 ML은 제품을 대체하는 추정기가 아니라 규칙을 대조하는 용도다.
  유형 내 과제는 정답 파일(data/answer_key_v8.csv)이 있어야 돌아가며,
  파일이 없으면 해당 과제는 건너뛰고 FAIL/PASS만 수행한다.
  어떤 API로도 연결하지 않는다.
"""
import csv
import sqlite3
import sys
from pathlib import Path

import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.inspection import permutation_importance
from sklearn.model_selection import StratifiedKFold

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend import cause  # noqa: E402

CORR_THRESHOLD = 0.9
N_REPEATS = 5


def build_matrix():
    """전체 LOT의 MES 특징 행렬. (X, lot_ids, defect_types, feature_names)"""
    conn = sqlite3.connect(ROOT / "mes_quality.db")
    rows = conn.execute(
        "SELECT lot_id, result, defect_type FROM lots ORDER BY lot_id").fetchall()
    conn.close()
    names = list(cause.FEATURES)
    X, ids, results, defects = [], [], [], []
    # lot_features는 컬럼명으로 접근하므로 Row 팩토리가 필요하다
    conn = sqlite3.connect(ROOT / "mes_quality.db")
    conn.row_factory = sqlite3.Row
    for lot_id, result, defect in rows:
        feats = cause.lot_features(conn, lot_id)
        X.append([feats[k] for k in names])
        ids.append(lot_id)
        results.append(1 if result == "FAIL" else 0)
        defects.append(defect)
    conn.close()
    return np.array(X), ids, np.array(results), defects, names


def prune_correlated(X, names):
    """|r| > 0.9 쌍 제거. 라벨 미사용."""
    corr = np.corrcoef(X, rowvar=False)
    n = len(names)
    mean_abs = np.mean(np.abs(corr) - np.eye(n), axis=1)
    dropped = []
    keep = list(range(n))
    for i in range(n):
        for j in range(i + 1, n):
            if i in keep and j in keep and abs(corr[i, j]) > CORR_THRESHOLD:
                drop = i if mean_abs[i] >= mean_abs[j] else j
                keep.remove(drop)
                dropped.append((names[drop], names[i if drop == j else j],
                                round(float(corr[i, j]), 3)))
    return keep, dropped


def run_task(title, X, y, names, n_splits, rule_features):
    """한 과제 실행: 폴드별 MDI + permutation 중요도 집계."""
    print(f"\n=== {title} (n={len(y)}, 양성={int(y.sum())}) ===")
    skf = StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=42)
    mdi_all, perm_all, scores = [], [], []
    for train_idx, test_idx in skf.split(X, y):
        clf = RandomForestClassifier(n_estimators=300, random_state=42,
                                     class_weight="balanced_subsample")
        clf.fit(X[train_idx], y[train_idx])
        scores.append(clf.score(X[test_idx], y[test_idx]))
        mdi_all.append(clf.feature_importances_)
        perm = permutation_importance(clf, X[test_idx], y[test_idx],
                                      n_repeats=N_REPEATS, random_state=42)
        perm_all.append(perm.importances_mean)
    mdi_all, perm_all = np.array(mdi_all), np.array(perm_all)
    print(f"  검증 정확도: {np.mean(scores):.3f} ± {np.std(scores):.3f}")
    order = np.argsort(-perm_all.mean(axis=0))
    print("  permutation 중요도 상위 8 (평균 ± 표준편차):")
    for rank, idx in enumerate(order[:8], 1):
        print(f"    {rank}. {names[idx]}: "
              f"{perm_all.mean(axis=0)[idx]:.3f} ± {perm_all.std(axis=0)[idx]:.3f} "
              f"(MDI {mdi_all.mean(axis=0)[idx]:.3f})")
    top_perm = {names[idx] for idx in order[:5]}
    top_perm8 = {names[idx] for idx in order[:8]}
    # 상관 제거로 대표 특징으로 바뀐 경우 표기 중복을 제거한다
    disp = lambda keys: list(dict.fromkeys(cause.FEATURES[k][0] for k in keys))
    print(f"  규칙 근거 특징: {disp(rule_features)}")
    print(f"  규칙 특징 중 permutation 상위 5 포함: "
          f"{disp(sorted(set(rule_features) & top_perm)) if set(rule_features) & top_perm else '없음'}")
    print(f"  규칙 특징 중 permutation 상위 8 포함: "
          f"{disp(sorted(set(rule_features) & top_perm8)) if set(rule_features) & top_perm8 else '없음'}")


def main():
    X, ids, y_fail, defects, names = build_matrix()
    keep, dropped = prune_correlated(X, names)
    print(f"특징 {len(names)}개 → 상관 제거 후 {len(keep)}개")
    print("제거된 특징 (제거된 것, 남긴 것, 상관계수):")
    for d in dropped:
        print(f"  {d}")
    Xk = X[:, keep]
    namesk = [names[i] for i in keep]
    # 제거된 규칙 특징은 남긴 대표 특징으로 대조한다 (상관 쌍이라 같은 신호)
    represent = {d: k for d, k, _ in dropped}

    def mapped(keys):
        return [represent.get(k, k) for k in keys]

    run_task("FAIL/PASS 이진", Xk, y_fail, namesk, 5,
             mapped(["hold_t", "hum_exposure", "na_mean", "fe_max"]))

    # 유형 내 원인 2분류 — 정답 파일이 있을 때만
    key_path = ROOT / "data" / "answer_key_v8.csv"
    if not key_path.exists():
        print("\n정답 파일(data/answer_key_v8.csv)이 없어 유형 내 과제는 건너뜁니다.")
        return
    truth = {}
    with open(key_path) as f:
        for row in csv.DictReader(f):
            truth[row["lot_id"]] = row["cause_code"]
    tasks = [
        ("EXLI_HIGH: LI_EXCESS vs MOISTURE_EXPOSURE", "EXLI_HIGH",
         {"LI_EXCESS": 0, "MOISTURE_EXPOSURE": 1},
         ["doe_li", "li_mean", "hum_exposure", "hum_max"]),
        ("XRD_CATION_MIXING: O2_LOW vs UNDER_TEMP", "XRD_CATION_MIXING",
         {"O2_LOW": 0, "UNDER_TEMP": 1},
         ["o2_mean", "hold_t", "hold_max"]),
        ("CAPACITY_LOW: LI_DEF_VOLAT vs HOLD_SHORT", "CAPACITY_LOW",
         {"LI_DEF_VOLAT": 0, "HOLD_SHORT": 1},
         ["doe_li", "li_mean", "hold_t", "hold_speed"]),
    ]
    id_index = {lot: i for i, lot in enumerate(ids)}
    for title, defect, mapping, rule_keys in tasks:
        lots = [lot for lot, d in zip(ids, defects)
                if d == defect and lot in truth and truth[lot] in mapping]
        idx = [id_index[lot] for lot in lots]
        y = np.array([mapping[truth[lot]] for lot in lots])
        run_task(title, Xk[idx], y, namesk, 3, mapped(rule_keys))


if __name__ == "__main__":
    main()
