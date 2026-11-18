"""v14 회귀 테스트 — 테스트셋·학습 R²·경고 지표·MLOps 게이트·특성 중요도.
- DB는 라이브 mes_quality_v14(MariaDB)를 읽기만 한다.
- 재학습 전체 흐름은 느려서(수 분) pytest에서는 돌리지 않는다.
  게이트 판정 로직만 단위 테스트하고, 전체 흐름은 curl + DB 확인으로
  따로 검증한다 (V13_DESIGN.md §11).
- v13 테스트는 backend/tests/test_model_v13.py였고, v14로 기준값을
  갱신하면서 test_model_v14.py로 이름을 바꿨다.
  v13 기준값은 model_versions/v13.0/에 백업돼 있다.
"""
import pytest

from backend import app as app_module


def test_model_metrics(client, admin_headers):
    # OOF(학습용 1,600건) + 테스트 1회 측정 + 학습 R².
    # v14 최종 설정 200/63/2 기준 실측값.
    r = client.get("/api/model/metrics", headers=admin_headers)
    assert r.status_code == 200
    d = r.json()
    assert d["model_version"] == "v14.0"
    assert d["oof"]["mean_r2"] == pytest.approx(0.553, abs=0.005)
    assert d["oof"]["mean_r2_excl_fe_cu"] == pytest.approx(0.513, abs=0.005)
    assert d["oof"]["mean_train_r2"] == pytest.approx(0.755, abs=0.005)
    assert d["oof"]["mean_train_r2_excl_fe_cu"] == pytest.approx(
        0.731, abs=0.005)
    # 학습 R²이 OOF R²보다 크다 (과적합 간격이 양수).
    assert d["oof"]["mean_train_r2"] > d["oof"]["mean_r2"]
    # 테스트 메트릭 (1회 측정 고정값).
    assert d["test"]["mean_r2"] == pytest.approx(0.529, abs=0.005)
    assert d["test"]["mean_r2_excl_fe_cu"] == pytest.approx(0.484, abs=0.005)
    assert len(d["test"]["items"]) == 22
    # 항목별 학습 R²·간격이 있다.
    d50 = d["oof"]["items"]["d50_um"]
    assert d50["train_r2"] is not None
    assert d50["gap"] == pytest.approx(d50["train_r2"] - d50["r2"], abs=0.01)


def test_model_warnings(client, admin_headers):
    r = client.get("/api/model/warnings", headers=admin_headers)
    assert r.status_code == 200
    d = r.json()
    for key in ("oof_train", "test"):
        m = d[key]
        # 재현율·정밀도·거짓 경고율은 0~1 사이.
        assert 0 <= m["recall"] <= 1
        assert 0 <= m["precision"] <= 1
        assert 0 <= m["false_warning_rate"] <= 1
        c = m["counts"]
        assert c["tp"] + c["fn"] > 0  # FAIL이 있다
        assert c["tp"] + c["fp"] + c["fn"] + c["tn"] > 0
    # 학습용 FAIL은 329건, 테스트 FAIL은 82건이다 (v14 FAIL 411건).
    oof = d["oof_train"]["counts"]
    assert oof["tp"] + oof["fn"] == 329
    test = d["test"]["counts"]
    assert test["tp"] + test["fn"] == 82
    # 조합 (2) 적용 후 실측값 (2026-11-15, alert만 + R²<0.05 + d50 마진 규칙).
    assert d["oof_train"]["recall"] == pytest.approx(0.605, abs=0.005)
    assert d["oof_train"]["precision"] == pytest.approx(0.547, abs=0.005)
    assert d["oof_train"]["false_warning_rate"] == pytest.approx(
        0.13, abs=0.005)
    assert d["test"]["recall"] == pytest.approx(0.683, abs=0.005)
    assert d["test"]["precision"] == pytest.approx(0.589, abs=0.005)
    assert d["test"]["false_warning_rate"] == pytest.approx(
        0.123, abs=0.005)


def test_predict_source(client, admin_headers):
    # v13의 LOT-1101은 v14에서 테스트용이 됐다. OOF 예시는 LOT-0002,
    # 테스트 예시는 LOT-1101로 교체한다.
    r = client.get("/api/lots/LOT-0002/predict", headers=admin_headers)
    assert r.status_code == 200
    d = r.json()
    assert d["model_version"] == "v14.0"
    assert all(i["prediction_source"] == "oof" for i in d["items"])
    assert d["mean_train_r2"] == pytest.approx(0.755, abs=0.005)
    # MAE·학습 R²·주요 동인이 있다.
    d50 = next(i for i in d["items"] if i["test_item"] == "d50_um")
    assert d50["mae"] is not None and d50["mae"] > 0
    assert d50["train_r2"] is not None
    assert len(d50["importances"]) == 2
    r = client.get("/api/lots/LOT-1101/predict", headers=admin_headers)
    assert r.status_code == 200
    d = r.json()
    assert all(i["prediction_source"] == "test" for i in d["items"])


def test_predict_meta_importances(client, admin_headers):
    r = client.get("/api/predict/meta", headers=admin_headers)
    assert r.status_code == 200
    d = r.json()
    assert d["model_version"] == "v14.0"
    assert len(d["importances_mean_top5"]) == 5
    # 전체 평균 상위 동인 1위는 Li 투입비 실측 또는 습도 노출이다
    # (두 항목이 근소한 차이로 1·2위 — 설정에 따라 바뀔 수 있어 둘 다 허용).
    # v14 실측 1위는 li_mean (0.2162), hum_exposure는 top5 밖이다.
    assert d["importances_mean_top5"][0]["feature"] in (
        "li_mean", "hum_exposure")
    assert "li_mean" in {im["feature"]
                         for im in d["importances_mean_top5"]}
    # 항목별 동인이 있다.
    d50 = next(i for i in d["items"] if i["test_item"] == "d50_um")
    assert len(d50["importances"]) == 2


def test_retrain_gate_unit():
    # 게이트: 새 OOF·테스트 평균 R²이 기존보다 0.02 이상 떨어지면 거부.
    assert app_module._gate_passes(0.40, 0.40, 0.38, 0.38) is True
    assert app_module._gate_passes(0.38, 0.40, 0.38, 0.38) is True  # 경계(-0.02)
    assert app_module._gate_passes(0.37, 0.40, 0.38, 0.38) is False  # OOF 탈락
    assert app_module._gate_passes(0.40, 0.40, 0.35, 0.38) is False  # 테스트 탈락


def test_retrain_status_not_found(client, admin_headers):
    r = client.get("/api/model/retrain/no-such-job", headers=admin_headers)
    assert r.status_code == 404


def test_retrain_requires_admin(client, viewer_headers):
    # VIEWER는 재학습을 트리거할 수 없다 (Spring과 같은 규칙).
    r = client.post("/api/model/retrain", json={}, headers=viewer_headers)
    assert r.status_code == 403


def test_rollback_requires_admin(client, viewer_headers):
    r = client.post("/api/model/rollback", json={"version": "v13.0"},
                    headers=viewer_headers)
    assert r.status_code == 403


def test_model_versions(client, admin_headers):
    r = client.get("/api/model/versions", headers=admin_headers)
    assert r.status_code == 200
    d = r.json()
    assert d["current"] == "v14.0"
    assert isinstance(d["backups"], list)


def test_model_monitoring(client, admin_headers):
    r = client.get("/api/model/monitoring", headers=admin_headers)
    assert r.status_code == 200
    d = r.json()
    assert d["model_version"] == "v14.0"
    assert d["recent_lots"] == 100
    assert 0 <= d["drift"]["out_of_range_ratio"] <= 1
    assert d["coverage"]["total"] == 2000
    assert d["coverage"]["failed"] == 411
    assert d["warning_rate_oof"]["n"] == 1600
    # 조합 (2): 경고 LOT 364건(경고받은 FAIL 199건), 경고율 0.228.
    assert d["warning_rate_oof"]["warned_lots"] == 364
    assert d["warning_rate_oof"]["warned_fail"] == 199
    assert d["warning_rate_oof"]["rate"] == pytest.approx(0.228, abs=0.001)
