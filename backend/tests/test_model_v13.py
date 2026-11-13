"""v13 회귀 테스트 — 테스트셋·학습 R²·경고 지표·MLOps 게이트·특성 중요도.
- DB는 라이브 mes_quality(MariaDB)를 읽기만 한다.
- 재학습 전체 흐름은 느려서(수 분) pytest에서는 돌리지 않는다.
  게이트 판정 로직만 단위 테스트하고, 전체 흐름은 curl + DB 확인으로
  따로 검증한다 (V13_DESIGN.md §11).
"""
import pytest

from backend import app as app_module


def test_model_metrics(client, admin_headers):
    # OOF(학습용 1,600건) + 테스트 1회 측정 + 학습 R².
    # v13 최종 설정 200/63/2 기준 실측값.
    r = client.get("/api/model/metrics", headers=admin_headers)
    assert r.status_code == 200
    d = r.json()
    assert d["model_version"] == "v13.0"
    assert d["oof"]["mean_r2"] == pytest.approx(0.410, abs=0.005)
    assert d["oof"]["mean_r2_excl_fe_cu"] == pytest.approx(0.356, abs=0.005)
    assert d["oof"]["mean_train_r2"] == pytest.approx(0.704, abs=0.005)
    assert d["oof"]["mean_train_r2_excl_fe_cu"] == pytest.approx(
        0.676, abs=0.005)
    # 학습 R²이 OOF R²보다 크다 (과적합 간격이 양수).
    assert d["oof"]["mean_train_r2"] > d["oof"]["mean_r2"]
    # 테스트 메트릭 (1회 측정 고정값).
    assert d["test"]["mean_r2"] == pytest.approx(0.390, abs=0.005)
    assert d["test"]["mean_r2_excl_fe_cu"] == pytest.approx(0.333, abs=0.005)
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
    # 학습용 FAIL은 202건, 테스트 FAIL은 50건이다.
    oof = d["oof_train"]["counts"]
    assert oof["tp"] + oof["fn"] == 202
    test = d["test"]["counts"]
    assert test["tp"] + test["fn"] == 50
    # v13 최종 설정(200/63/2) 기준 실측값.
    assert d["oof_train"]["recall"] == pytest.approx(0.371, abs=0.005)
    assert d["oof_train"]["precision"] == pytest.approx(0.824, abs=0.005)
    assert d["oof_train"]["false_warning_rate"] == pytest.approx(
        0.011, abs=0.005)
    assert d["test"]["recall"] == pytest.approx(0.32, abs=0.005)
    assert d["test"]["precision"] == pytest.approx(0.571, abs=0.005)
    assert d["test"]["false_warning_rate"] == pytest.approx(0.034, abs=0.005)


def test_predict_source(client, admin_headers):
    # LOT-1101은 학습용 → OOF, LOT-0055는 테스트용 → test.
    r = client.get("/api/lots/LOT-1101/predict", headers=admin_headers)
    assert r.status_code == 200
    d = r.json()
    assert d["model_version"] == "v13.0"
    assert all(i["prediction_source"] == "oof" for i in d["items"])
    assert d["mean_train_r2"] == pytest.approx(0.704, abs=0.005)
    # MAE·학습 R²·주요 동인이 있다.
    d50 = next(i for i in d["items"] if i["test_item"] == "d50_um")
    assert d50["mae"] is not None and d50["mae"] > 0
    assert d50["train_r2"] is not None
    assert len(d50["importances"]) == 2
    r = client.get("/api/lots/LOT-0055/predict", headers=admin_headers)
    assert r.status_code == 200
    d = r.json()
    assert all(i["prediction_source"] == "test" for i in d["items"])


def test_predict_meta_importances(client, admin_headers):
    r = client.get("/api/predict/meta", headers=admin_headers)
    assert r.status_code == 200
    d = r.json()
    assert d["model_version"] == "v13.0"
    assert len(d["importances_mean_top5"]) == 5
    # 전체 평균 상위 동인 1위는 Li 투입비 실측 또는 습도 노출이다
    # (두 항목이 근소한 차이로 1·2위 — 설정에 따라 바뀔 수 있어 둘 다 허용).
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
    assert d["current"] == "v13.0"
    assert isinstance(d["backups"], list)


def test_model_monitoring(client, admin_headers):
    r = client.get("/api/model/monitoring", headers=admin_headers)
    assert r.status_code == 200
    d = r.json()
    assert d["model_version"] == "v13.0"
    assert d["recent_lots"] == 100
    assert 0 <= d["drift"]["out_of_range_ratio"] <= 1
    assert d["coverage"]["total"] == 2000
    assert d["coverage"]["failed"] == 252
    assert d["warning_rate_oof"]["n"] == 1600
