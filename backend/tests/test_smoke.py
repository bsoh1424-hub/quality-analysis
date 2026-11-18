"""API 회귀 테스트 — 스모크 기준값을 고정한다 (Phase 8).

기준값 출처: Phase 4~7 검증 기록 (PHASE8_REGRESSION_TESTS_DESIGN.md §4).
데이터(덤프)가 바뀌면 기준값도 함께 바꿔야 한다.
v14 기준값은 2026-11-15 라이브 v14 데이터(MariaDB mes_quality_v14 +
predictions_oof_v14.csv)에서 TestClient로 직접 재계산한 값이다.
v13 기준값은 model_versions/v13.0/에 백업돼 있다.
"""
import pytest

from backend import cause as cause_module


def test_stats_baseline(client, admin_headers):
    r = client.get("/api/stats", headers=admin_headers)
    assert r.status_code == 200
    d = r.json()
    assert d["total"] == 2000
    assert d["pass"] == 1589
    assert d["fail"] == 411
    assert d["fail_rate"] == pytest.approx(20.6)
    assert d["yield_rate"] == pytest.approx(79.4)
    assert d["top_defect"]["defect_type"] == "EXLI_HIGH"
    assert d["top_defect"]["count"] == 68
    assert d["top_defect_share"] == pytest.approx(16.5)
    assert d["estimated"] == 377
    assert d["unestimated"] == 34
    assert d["coverage"] == pytest.approx(91.7)


def test_stats_requires_auth(client):
    assert client.get("/api/stats").status_code == 401
    assert client.get("/api/stats", headers={
        "Authorization": "Bearer fake-token"}).status_code == 401


def test_cause_lot0141(client, admin_headers):
    # v13의 LOT-0606은 v14에서 PASS가 됐다. v14 첫 EXLI_HIGH LOT인
    # LOT-0141로 교체 (LI_EXCESS 1위, margin 0.84).
    r = client.get("/api/lots/LOT-0141/cause", headers=admin_headers)
    assert r.status_code == 200
    d = r.json()
    assert d["defect_type"] == "EXLI_HIGH"
    assert d["mode"] == "ranking"
    assert d["verdict"] == "유력"
    top = d["candidates"][0]
    assert top["code"] == "LI_EXCESS"
    assert top["score"] == pytest.approx(2.84, abs=0.05)
    assert d["margin"] == pytest.approx(0.84, abs=0.05)


def test_cause_unsupported_lot0019(client, admin_headers):
    # v13의 LOT-0055는 v14에서 PASS가 됐다. v14 첫 UNKNOWN LOT인
    # LOT-0019로 교체 (UNKNOWN은 원인추정 미지원).
    r = client.get("/api/lots/LOT-0019/cause", headers=admin_headers)
    assert r.status_code == 200
    assert r.json()["supported"] is False


def test_predict_lot0606(client, admin_headers):
    # v13의 LOT-1101은 v14에서 warn 2건이 생겼다. 전부 ok({22,0,0})로
    # 안정적인 LOT-0606을 예측 테스트용으로 쓴다 (v14에서는 PASS LOT).
    # v14 최종 설정(200/63/2) 기준 예측값.
    r = client.get("/api/lots/LOT-0606/predict", headers=admin_headers)
    assert r.status_code == 200
    d = r.json()
    assert d["summary"] == {"ok": 22, "warn": 0, "alert": 0}
    assert len(d["items"]) == 22
    li2co3 = next(i for i in d["items"] if i["test_item"] == "li2co3_ppm")
    assert li2co3["predicted"] == pytest.approx(877.56, abs=1.0)
    assert li2co3["actual"] == 834
    assert li2co3["status"] == "ok"
    lioh = next(i for i in d["items"] if i["test_item"] == "lioh_ppm")
    assert lioh["predicted"] == pytest.approx(899.00, abs=1.0)
    assert lioh["actual"] == 826
    assert lioh["status"] == "ok"
    moisture = next(i for i in d["items"] if i["test_item"] == "moisture_ppm")
    assert moisture["predicted"] == pytest.approx(214.49, abs=1.0)
    assert moisture["actual"] == pytest.approx(243.0, abs=0.1)
    assert moisture["status"] == "ok"


def test_predict_lot1101_warn(client, admin_headers):
    # v14의 LOT-1101은 li2co3·lioh 예측이 경고 밴드(2000) 밖으로 나가
    # warn 2건이다 (둘 다 "규격 경고 상한 이탈 예상").
    # v13 때는 전부 ok였던 LOT이라 경고 예시로 용도를 바꾼다.
    r = client.get("/api/lots/LOT-1101/predict", headers=admin_headers)
    assert r.status_code == 200
    d = r.json()
    assert d["summary"] == {"ok": 20, "warn": 2, "alert": 0}
    warns = {i["test_item"]: i for i in d["items"] if i["status"] == "warn"}
    assert set(warns) == {"li2co3_ppm", "lioh_ppm"}
    assert warns["li2co3_ppm"]["reason"] == "규격 경고 상한 이탈 예상"
    assert warns["lioh_ppm"]["reason"] == "규격 경고 상한 이탈 예상"
    assert warns["lioh_ppm"]["predicted"] == pytest.approx(2675.83, abs=1.0)


def test_spc_d50(client, admin_headers):
    r = client.get("/api/spc?test_item=d50_um", headers=admin_headers)
    assert r.status_code == 200
    d = r.json()
    assert d["center"] == pytest.approx(3.7962, abs=0.001)
    assert d["ucl"] == pytest.approx(4.3447, abs=0.001)
    assert d["lcl"] == pytest.approx(3.2478, abs=0.001)
    assert d["spec_min"] == pytest.approx(3.4)
    assert d["spec_max"] == pytest.approx(4.2)
    assert len(d["violations"]) == 42


def test_unestimated_queue(client, admin_headers):
    r = client.get("/api/lots/unestimated", headers=admin_headers)
    assert r.status_code == 200
    d = r.json()
    assert d["total"] == 34
    assert d["items"][0]["lot_id"] == "LOT-0019"


def test_features_lot0606(client, admin_headers):
    r = client.get("/api/lots/LOT-0606/features", headers=admin_headers)
    assert r.status_code == 200
    d = r.json()
    feats = d["features"]
    assert len(feats) == 24
    assert set(feats) == set(cause_module.FEATURES)
    # 상세 페이지 공정 파라미터 표시용 확장분 (features 원본은 그대로 유지)
    evidence = d["evidence"]
    assert len(evidence) == 24
    assert [abs(e["z"]) for e in evidence] == sorted(
        (abs(e["z"]) for e in evidence), reverse=True)
    assert set(d["sets"]) == {"temp_offset", "o2_set", "li_ratio_set",
                              "speed_factor", "feed_set", "mixer_set",
                              "jm_pressure", "jm_feed", "jm_bed", "jm_rpm",
                              "jm_airflow", "jm_time"}


def test_features_lot0068_sets(client, admin_headers):
    # LOT-0068 (PASS 대표, li2co3/lioh 1471ppm, mixing 3.04%, d50 3.76)의
    # Li 투입비 설정값이 DOE 값 그대로 나오는지 확인.
    # v14에서는 Li 투입비 DOE 값이 1.05다 (v13 1.03).
    r = client.get("/api/lots/LOT-0068/features", headers=admin_headers)
    assert r.status_code == 200
    d = r.json()
    assert d["sets"]["li_ratio_set"] == pytest.approx(1.05, abs=0.001)
    assert d["features"]["doe_li"] == pytest.approx(1.05, abs=0.001)


def test_similar_lot0019(client, admin_headers):
    # 느림 (전체 2,000 LOT 스캔, 약 12초). 특징값 미리 계산이 다음 단계다.
    # v13의 LOT-0055는 v14에서 PASS가 됐으므로 첫 UNKNOWN인 LOT-0019로 교체.
    # v14: 1위 LOT-0505 (PASS), 거리 2.52.
    r = client.get("/api/lots/LOT-0019/similar", headers=admin_headers)
    assert r.status_code == 200
    sim = r.json()["similar"]
    assert sim[0]["lot_id"] == "LOT-0505"
    assert sim[0]["result"] == "PASS"
    assert sim[0]["distance"] == pytest.approx(2.52, abs=0.01)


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
