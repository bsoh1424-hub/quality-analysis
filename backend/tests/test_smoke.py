"""API 회귀 테스트 — 스모크 기준값을 고정한다 (Phase 8).

기준값 출처: Phase 4~7 검증 기록 (PHASE8_REGRESSION_TESTS_DESIGN.md §4).
데이터(덤프)가 바뀌면 기준값도 함께 바꿔야 한다.
v12 기준값은 2026-11-10 라이브 v12 데이터(MariaDB mes_quality +
predictions_oof_v12.csv)에서 TestClient로 직접 재계산한 값이다.
"""
import pytest

from backend import cause as cause_module


def test_stats_baseline(client, admin_headers):
    r = client.get("/api/stats", headers=admin_headers)
    assert r.status_code == 200
    d = r.json()
    assert d["total"] == 2000
    assert d["pass"] == 1748
    assert d["fail"] == 252
    assert d["fail_rate"] == pytest.approx(12.6)
    assert d["yield_rate"] == pytest.approx(87.4)
    assert d["top_defect"]["defect_type"] == "PSD_D50_HIGH"
    assert d["top_defect"]["count"] == 42
    assert d["top_defect_share"] == pytest.approx(16.7)
    assert d["estimated"] == 197
    assert d["unestimated"] == 55
    assert d["coverage"] == pytest.approx(78.2)


def test_stats_requires_auth(client):
    assert client.get("/api/stats").status_code == 401
    assert client.get("/api/stats", headers={
        "Authorization": "Bearer fake-token"}).status_code == 401


def test_cause_lot0606(client, admin_headers):
    # v11의 LOT-0606은 v12에서도 EXLI_HIGH + LI_EXCESS 1위 그대로다.
    # PASS 기준선이 바뀌어 margin만 2.91 → 2.93으로 소폭 이동했다.
    r = client.get("/api/lots/LOT-0606/cause", headers=admin_headers)
    assert r.status_code == 200
    d = r.json()
    assert d["defect_type"] == "EXLI_HIGH"
    assert d["mode"] == "ranking"
    assert d["verdict"] == "유력"
    top = d["candidates"][0]
    assert top["code"] == "LI_EXCESS"
    assert top["score"] == pytest.approx(3.34, abs=0.05)
    assert d["margin"] == pytest.approx(2.93, abs=0.05)


def test_cause_unsupported_lot0055(client, admin_headers):
    # v11의 LOT-0008은 v12에서 PASS가 됐다. v12 첫 UNKNOWN LOT인
    # LOT-0055(METHOD)로 교체.
    r = client.get("/api/lots/LOT-0055/cause", headers=admin_headers)
    assert r.status_code == 200
    assert r.json()["supported"] is False


def test_predict_lot1101(client, admin_headers):
    # v10의 LOT-0489는 v11에 없다. v11 LI_EXCESS 2위 LOT-1101로 교체.
    # LOT-0606(1위)은 bet_m2g 예측이 z=3.01로 경계에 걸려 요약이 흔들리므로
    # 전부 ok({22,0,0})로 안정적인 LOT-1101을 예측 테스트용으로 쓴다.
    # 원인추정 테스트는 LOT-0606 그대로 둔다.
    # v13 최종 설정(200/63/2) 기준 예측값.
    r = client.get("/api/lots/LOT-1101/predict", headers=admin_headers)
    assert r.status_code == 200
    d = r.json()
    assert d["summary"] == {"ok": 22, "warn": 0, "alert": 0}
    assert len(d["items"]) == 22
    li2co3 = next(i for i in d["items"] if i["test_item"] == "li2co3_ppm")
    assert li2co3["predicted"] == pytest.approx(1741.77, abs=1.0)
    assert li2co3["actual"] == 2036
    assert li2co3["status"] == "ok"
    lioh = next(i for i in d["items"] if i["test_item"] == "lioh_ppm")
    assert lioh["predicted"] == pytest.approx(1503.12, abs=1.0)
    assert lioh["actual"] == 1766
    assert lioh["status"] == "ok"
    moisture = next(i for i in d["items"] if i["test_item"] == "moisture_ppm")
    assert moisture["predicted"] == pytest.approx(244.94, abs=1.0)
    assert moisture["actual"] == pytest.approx(278.7, abs=0.1)
    assert moisture["status"] == "ok"


def test_predict_lot0606_warn(client, admin_headers):
    # v13 최종 설정(200/63/2)에서는 LOT-0118의 경고가 사라졌다
    # (li_ni_mixing 예측 4.10→3.39, 경고 밴드 4 미만). 경고 예시는
    # LOT-0606으로 교체: bet_m2g z=3.31, lioh_ppm z=3.61, 둘 다
    # "관리한계 이탈" warn (v11 때는 bet z=3.01로 경계에 걸렸던 LOT).
    r = client.get("/api/lots/LOT-0606/predict", headers=admin_headers)
    assert r.status_code == 200
    d = r.json()
    assert d["summary"] == {"ok": 20, "warn": 2, "alert": 0}
    warns = {i["test_item"]: i for i in d["items"] if i["status"] == "warn"}
    assert set(warns) == {"bet_m2g", "lioh_ppm"}
    assert warns["bet_m2g"]["reason"] == "관리한계 이탈"
    assert warns["lioh_ppm"]["reason"] == "관리한계 이탈"
    assert warns["lioh_ppm"]["predicted"] == pytest.approx(1767.95, abs=1.0)


def test_spc_d50(client, admin_headers):
    r = client.get("/api/spc?test_item=d50_um", headers=admin_headers)
    assert r.status_code == 200
    d = r.json()
    assert d["center"] == pytest.approx(3.8005, abs=0.001)
    assert d["ucl"] == pytest.approx(4.2994, abs=0.001)
    assert d["lcl"] == pytest.approx(3.3016, abs=0.001)
    assert d["spec_min"] == pytest.approx(3.4)
    assert d["spec_max"] == pytest.approx(4.2)
    assert len(d["violations"]) == 34


def test_unestimated_queue(client, admin_headers):
    r = client.get("/api/lots/unestimated", headers=admin_headers)
    assert r.status_code == 200
    d = r.json()
    assert d["total"] == 55
    assert d["items"][0]["lot_id"] == "LOT-0055"


def test_features_lot0606(client, admin_headers):
    r = client.get("/api/lots/LOT-0606/features", headers=admin_headers)
    assert r.status_code == 200
    d = r.json()
    feats = d["features"]
    assert len(feats) == 26
    assert set(feats) == set(cause_module.FEATURES)
    # 상세 페이지 공정 파라미터 표시용 확장분 (features 원본은 그대로 유지)
    evidence = d["evidence"]
    assert len(evidence) == 26
    assert [abs(e["z"]) for e in evidence] == sorted(
        (abs(e["z"]) for e in evidence), reverse=True)
    assert set(d["sets"]) == {"temp_offset", "o2_set", "li_ratio_set",
                              "speed_factor", "feed_set", "mixer_set",
                              "jm_pressure", "jm_feed", "jm_bed", "jm_rpm",
                              "jm_airflow", "jm_time"}


def test_features_lot0068_sets(client, admin_headers):
    # LOT-0068 (PASS 대표, li2co3/lioh 1471ppm, mixing 3.04%, d50 3.76)의
    # Li 투입비 설정값이 DOE 값 그대로 나오는지 확인.
    r = client.get("/api/lots/LOT-0068/features", headers=admin_headers)
    assert r.status_code == 200
    d = r.json()
    assert d["sets"]["li_ratio_set"] == pytest.approx(1.03, abs=0.001)
    assert d["features"]["doe_li"] == pytest.approx(1.03, abs=0.001)


def test_similar_lot0055(client, admin_headers):
    # 느림 (전체 2,000 LOT 스캔, 약 12초). 특징값 미리 계산이 다음 단계다.
    # v11의 LOT-0008은 v12에서 PASS가 됐으므로 첫 UNKNOWN인 LOT-0055로 교체.
    # v13: 원인추정 기준선이 학습용 PASS 1,398건으로 바뀌어 거리만
    # 3.23 → 3.24로 소폭 이동했다 (1위 LOT-0411은 그대로).
    r = client.get("/api/lots/LOT-0055/similar", headers=admin_headers)
    assert r.status_code == 200
    sim = r.json()["similar"]
    assert sim[0]["lot_id"] == "LOT-0411"
    assert sim[0]["result"] == "PASS"
    assert sim[0]["distance"] == pytest.approx(3.24, abs=0.01)


def test_predict_post_roles(client, admin_headers, viewer_headers):
    r = client.post("/api/predict", json={"features": {}},
                    headers=viewer_headers)
    assert r.status_code == 403
    r = client.post("/api/predict", json={"features": {}},
                    headers=admin_headers)
    assert r.status_code == 200
    d = r.json()
    assert len(d["items"]) == 22
    assert sum(d["summary"].values()) == 22


def test_predict_post_out_of_range(client, admin_headers):
    r = client.post("/api/predict",
                    json={"features": {"hold_t": 9999}},
                    headers=admin_headers)
    assert r.status_code == 200
    assert r.json()["warnings"]  # 범위 밖 경고가 뜬다


def test_lot_not_found(client, admin_headers):
    assert client.get("/api/lots/LOT-9999",
                      headers=admin_headers).status_code == 404
    assert client.get("/api/lots/LOT-9999/cause",
                      headers=admin_headers).status_code == 404
