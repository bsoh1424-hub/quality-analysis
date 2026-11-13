"""하이퍼파라미터 검증 기반 선택 (ml/hparam_search.py, v13)
=============================================================
현행 설정(100/127/5)은 파일 크기 기준 프로브로 정해진 것(성능 기준 아님).
검증 기반 탐색으로 바꾼다 (1장 교안: 하이퍼파라미터는 검증셋으로 고른다).

- 탐색 공간 (12개 조합): n_estimators ∈ {100, 200} ×
  max_leaf_nodes ∈ {63, 127, 255} × min_samples_leaf ∈ {2, 5}.
  현행 100/127/5는 격자에 포함된다.
- 평가: 학습용 1,600건의 5-fold OOF(StratifiedKFold), 기존 프로브와 같은
  4개 항목(li2co3/d50/grain/eds_ni). 선택 기준은 4개 항목 평균 OOF R².
  동점이면 pkl 크기가 작은 쪽.
- 검증: 선택된 설정으로 전체 22개 항목 OOF를 다시 계산해 평균 OOF R²
  (Fe/Cu 제외)을 확인하고, pkl 크기가 약 50MB 상한 안에 드는지 확인한다
  (이 확인은 predict_oof.py·train_predict_full.py 재실행으로 한다).
- 출력: ml/hparam_search_v13.json (조합별 평균 R²·선택) +
  ml/selected_config_v13.json (선택된 설정 — 이후 모든 단계가 이 설정을 쓴다).
"""
import itertools
import json
import sys
import warnings
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np
from sklearn.metrics import r2_score

from ml import model_pipeline as mp  # noqa: E402

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parent.parent
PROBE_ITEMS = ["li2co3_ppm", "d50_um", "grain_size_nm", "eds_ni_pct"]
GRID = {
    "n_estimators": [100, 200],
    "max_leaf_nodes": [63, 127, 255],
    "min_samples_leaf": [2, 5],
}


def main():
    train_ids, _test_ids = mp.load_split()
    con = mp.sqlite_conn()
    _ids, X, y, results, _d = mp.load_data(con, train_ids)
    con.close()
    probe_idx = [mp.TARGETS.index(t) for t in PROBE_ITEMS]
    print(f"데이터: 학습 {len(train_ids)}건, 프로브 항목 {PROBE_ITEMS}")

    results_table = []
    for n_est, leaf, min_leaf in itertools.product(
            GRID["n_estimators"], GRID["max_leaf_nodes"],
            GRID["min_samples_leaf"]):
        config = {"n_estimators": n_est, "max_leaf_nodes": leaf,
                  "min_samples_leaf": min_leaf}
        oof = mp.run_oof(X, y, results, config)
        r2s = [r2_score(y[:, j], oof[:, j]) for j in probe_idx]
        mean_r2 = float(np.mean(r2s))
        results_table.append({"config": config,
                              "probe_items": {t: round(float(r), 3)
                                              for t, r in
                                              zip(PROBE_ITEMS, r2s)},
                              "mean_r2": round(mean_r2, 3)})
        print(f"  {config} → 프로브 평균 R² {mean_r2:.3f}", flush=True)
        # 중간 저장: 런타임 재시작으로 중단돼도 지금까지의 조합은 남는다.
        with open(ROOT / "ml" / "hparam_search_v13.json", "w",
                  encoding="utf-8") as f:
            json.dump({"probe_items": PROBE_ITEMS, "grid": GRID,
                       "results": results_table, "selected": None,
                       "partial": True},
                      f, ensure_ascii=False, indent=2)

    # 선택: 프로브 평균 R² 최고. 동점(소수점 3자리 기준)이면 작은 모델 쪽.
    # pkl 크기는 n_estimators와 max_leaf_nodes에 비례하므로, 동점 시
    # (n_estimators, max_leaf_nodes)가 작은 조합을 고른다.
    best = max(results_table,
               key=lambda r: (r["mean_r2"],
                              -r["config"]["n_estimators"],
                              -r["config"]["max_leaf_nodes"]))
    print(f"선택: {best['config']} (프로브 평균 R² {best['mean_r2']:.3f})")

    with open(ROOT / "ml" / "hparam_search_v13.json", "w",
              encoding="utf-8") as f:
        json.dump({"probe_items": PROBE_ITEMS, "grid": GRID,
                   "results": results_table, "selected": best,
                   "partial": False},
                  f, ensure_ascii=False, indent=2)
    with open(ROOT / "ml" / "selected_config_v13.json", "w",
              encoding="utf-8") as f:
        json.dump({"config": best["config"],
                   "probe_mean_r2": best["mean_r2"],
                   "note": "v13 검증 기반 선택 (학습용 1,600건 5-fold OOF, "
                           "프로브 4개 항목 평균 R²)"},
                  f, ensure_ascii=False, indent=2)
    print("저장 → ml/hparam_search_v13.json, ml/selected_config_v13.json")


if __name__ == "__main__":
    main()
