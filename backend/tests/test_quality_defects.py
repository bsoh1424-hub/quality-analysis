"""품질 위반 유형 유도 (v13 표시 패치 + 불량 유형 정립) 회귀 테스트.

- 헬퍼 단위 테스트: 제작한 품질값·규격으로 매핑·경계·경고 밴드 제외를 확인한다.
  수분은 MOISTURE_HIGH으로 매핑한다 (300 초과, 경계 300은 위반 아님).
- 라이브 API 테스트: 실측 LOT 5건(COMPOUND) + 일반 FAIL LOT 1건 + UNKNOWN 큐
  + 목록(/api/lots, defect_type·result 필터).
  기준값 출처: 2026-11-15 DB 실측 (LOT-0010 d50 3.38, LOT-0154 fe_mag 628,
  LOT-0019·0093·0289는 품질 패널 규격 위반 없음, LOT-0170 moisture 327).
  v14 데이터는 재생성돼 v13 대표 LOT이 바뀌었다 (LOT-0606·0055·0355·0545·
  0032·0107·0471·0252·0359·0361 전부 v14에서 PASS거나 다른 유형).
  v13 기준값은 model_versions/v13.0/에 백업돼 있다.
- v14 주의: equipment_events의 event_type이 전부 ALARM이라 MME 요인
  (MAN/METHOD/ENVIRONMENT)이 없다. UNKNOWN LOT은 전부 COMPOUND다.
  MME 테스트는 COMPOUND 테스트로 교체했다.
"""
import pytest

from backend.app import quality_defect_types

# DB quality_specs 값 그대로 (테스트용 사본 — 임계값을 새로 만들지 않는다).
SPECS = {
    "d50_um": {"spec_min": 3.4, "spec_max": 4.2},
    "fines_pct": {"spec_min": None, "spec_max": 11},
    "li2co3_ppm": {"spec_min": None, "spec_max": 3000},
    "lioh_ppm": {"spec_min": None, "spec_max": 3000},
    "li_ni_mixing_pct": {"spec_min": None, "spec_max": 5},
    "xrd_i003_i104": {"spec_min": 1.2, "spec_max": None},
    "fe_mag_ppb": {"spec_min": None, "spec_max": 300},
    "cu_ppb": {"spec_min": None, "spec_max": 300},
    "moisture_ppm": {"spec_min": None, "spec_max": 300},
}

# 전부 정상인 품질값 (규격 안).
NORMAL = {
    "d50_um": 3.8, "fines_pct": 3.0, "li2co3_ppm": 1500,
    "lioh_ppm": 1500, "li_ni_mixing_pct": 3.0, "xrd_i003_i104": 1.5,
    "fe_mag_ppb": 60, "cu_ppb": 20, "moisture_ppm": 200,
}


def codes(qrow, specs=SPECS):
    return [d["code"] for d in quality_defect_types(qrow, specs)]


def test_all_normal_is_empty():
    assert quality_defect_types(dict(NORMAL), SPECS) == []


def test_no_quality_row_is_empty():
    assert quality_defect_types(None, SPECS) == []


def test_d50_low_and_high():
    assert codes({**NORMAL, "d50_um": 3.27}) == ["PSD_D50_LOW"]
    assert codes({**NORMAL, "d50_um": 4.5}) == ["PSD_D50_HIGH"]
    assert codes({**NORMAL, "d50_um": 3.4}) == []  # 경계값은 위반 아님
    assert codes({**NORMAL, "d50_um": 4.2}) == []


def test_fines_excess():
    assert codes({**NORMAL, "fines_pct": 12.7}) == ["PSD_BET_FINES"]
    assert codes({**NORMAL, "fines_pct": 11}) == []


def test_residual_lithium_spec_only_not_warn_band():
    # 경고 밴드(2000~3000)만 걸리면 유형을 유도하지 않는다.
    assert codes({**NORMAL, "li2co3_ppm": 2500}) == []
    assert codes({**NORMAL, "lioh_ppm": 2500}) == []
    assert codes({**NORMAL, "li2co3_ppm": 3100}) == ["EXLI_HIGH"]
    assert codes({**NORMAL, "lioh_ppm": 3100}) == ["EXLI_HIGH"]
    # 둘 다 초과해도 유형은 1개로 합친다.
    assert codes({**NORMAL, "li2co3_ppm": 3100, "lioh_ppm": 3200}) == ["EXLI_HIGH"]


def test_cation_mixing_merges_two_signals():
    assert codes({**NORMAL, "li_ni_mixing_pct": 5.44}) == ["XRD_CATION_MIXING"]
    assert codes({**NORMAL, "xrd_i003_i104": 1.1}) == ["XRD_CATION_MIXING"]
    assert codes({**NORMAL, "li_ni_mixing_pct": 5.44,
                  "xrd_i003_i104": 1.1}) == ["XRD_CATION_MIXING"]


def test_magnetic_merges_fe_and_cu():
    assert codes({**NORMAL, "fe_mag_ppb": 669}) == ["MAGNETIC_FOREIGN_MATTER"]
    assert codes({**NORMAL, "cu_ppb": 350}) == ["MAGNETIC_FOREIGN_MATTER"]
    assert codes({**NORMAL, "fe_mag_ppb": 669,
                  "cu_ppb": 350}) == ["MAGNETIC_FOREIGN_MATTER"]


def test_moisture_high():
    # 수분은 MOISTURE_HIGH으로 매핑한다 (불량 유형 정립 — 300 초과만).
    assert codes({**NORMAL, "moisture_ppm": 300}) == []  # 경계값은 위반 아님
    assert codes({**NORMAL, "moisture_ppm": 301}) == ["MOISTURE_HIGH"]
    assert codes({**NORMAL, "moisture_ppm": 418.4}) == ["MOISTURE_HIGH"]


def test_all_six_in_panel_order():
    # 6개 유형 전부가 PANEL_ORDER 순으로 나온다 (수분은 잔류리튬 다음, 혼합 전).
    assert codes({**NORMAL, "d50_um": 4.5, "fines_pct": 12.0,
                  "li2co3_ppm": 3100, "moisture_ppm": 350,
                  "li_ni_mixing_pct": 5.5, "fe_mag_ppb": 400}) == [
        "PSD_D50_HIGH", "PSD_BET_FINES", "EXLI_HIGH", "MOISTURE_HIGH",
        "XRD_CATION_MIXING", "MAGNETIC_FOREIGN_MATTER"]


def test_multiple_violations_in_panel_order():
    assert codes({**NORMAL, "d50_um": 3.27, "fe_mag_ppb": 669}) == [
        "PSD_D50_LOW", "MAGNETIC_FOREIGN_MATTER"]
    assert codes({**NORMAL, "d50_um": 4.5, "fines_pct": 12.0,
                  "li2co3_ppm": 3100, "li_ni_mixing_pct": 5.5,
                  "fe_mag_ppb": 400}) == [
        "PSD_D50_HIGH", "PSD_BET_FINES", "EXLI_HIGH",
        "XRD_CATION_MIXING", "MAGNETIC_FOREIGN_MATTER"]


def test_names_are_noun_form():
    out = quality_defect_types({**NORMAL, "d50_um": 3.27}, SPECS)
    assert out == [{"code": "PSD_D50_LOW", "name": "D50 하한 이탈"}]


# --- 라이브 API (실측 LOT) ---

def _detail(client, headers, lot_id):
    r = client.get(f"/api/lots/{lot_id}", headers=headers)
    assert r.status_code == 200
    return r.json()["quality_defect_types"]


def test_detail_lot0010_d50_low(client, admin_headers):
    assert _detail(client, admin_headers, "LOT-0010") == [
        {"code": "PSD_D50_LOW", "name": "D50 하한 이탈"}]


def test_detail_lot0154_magnetic(client, admin_headers):
    assert _detail(client, admin_headers, "LOT-0154") == [
        {"code": "MAGNETIC_FOREIGN_MATTER", "name": "금속 이물"}]


@pytest.mark.parametrize("lot_id", ["LOT-0019", "LOT-0093", "LOT-0289"])
def test_detail_compound_without_violation_is_empty(client, admin_headers, lot_id):
    assert _detail(client, admin_headers, lot_id) == []


def test_detail_lot0170_moisture(client, admin_headers):
    # FAIL LOT-0170 (CAPACITY_LOW, moisture 327) → 수분 과다.
    assert _detail(client, admin_headers, "LOT-0170") == [
        {"code": "MOISTURE_HIGH", "name": "수분 과다"}]


def test_detail_normal_fail_lot_has_defect_type(client, admin_headers):
    # 일반 FAIL LOT sanity check: LOT-0016는 PSD_D50_HIGH.
    out = _detail(client, admin_headers, "LOT-0016")
    assert {"code": "PSD_D50_HIGH", "name": "D50 상한 이탈"} in out


def test_unestimated_queue_carries_quality_defect_types(client, admin_headers):
    # UNKNOWN 큐에는 UNKNOWN LOT만 있다 (34건). v14에는 UNKNOWN이면서
    # 품질 위반이 있는 LOT이 없어 전부 빈 목록이다.
    r = client.get("/api/lots/unestimated?limit=500", headers=admin_headers)
    assert r.status_code == 200
    d = r.json()
    assert d["total"] == 34
    by_id = {it["lot_id"]: it for it in d["items"]}
    for lot_id in ("LOT-0019", "LOT-0093", "LOT-0289", "LOT-0350"):
        assert by_id[lot_id]["quality_defect_types"] == []


def test_list_carries_quality_defect_types(client, admin_headers):
    # 목록(/api/lots)에도 LOT별 품질 위반 유형을 붙인다.
    # PSD_D50_LOW 필터(55건)에서 LOT-0010, MAGNETIC 필터(18건)에서
    # LOT-0154, UNKNOWN 필터(34건)에서 COMPOUND LOT 3건을 확인한다.
    r = client.get("/api/lots?defect_type=PSD_D50_LOW&limit=500",
                   headers=admin_headers)
    assert r.status_code == 200
    d = r.json()
    assert d["total"] == 55
    by_id = {it["lot_id"]: it for it in d["items"]}
    assert by_id["LOT-0010"]["quality_defect_types"] == [
        {"code": "PSD_D50_LOW", "name": "D50 하한 이탈"}]
    r = client.get("/api/lots?defect_type=MAGNETIC_FOREIGN_MATTER&limit=500",
                   headers=admin_headers)
    assert r.status_code == 200
    d = r.json()
    assert d["total"] == 18
    by_id = {it["lot_id"]: it for it in d["items"]}
    assert by_id["LOT-0154"]["quality_defect_types"] == [
        {"code": "MAGNETIC_FOREIGN_MATTER", "name": "금속 이물"}]
    r = client.get("/api/lots?defect_type=UNKNOWN&limit=500",
                   headers=admin_headers)
    assert r.status_code == 200
    d = r.json()
    assert d["total"] == 34
    by_id = {it["lot_id"]: it for it in d["items"]}
    assert by_id["LOT-0019"]["quality_defect_types"] == []
    assert by_id["LOT-0093"]["quality_defect_types"] == []
    assert by_id["LOT-0289"]["quality_defect_types"] == []


def test_list_pass_rows_carry_empty_defect_types(client, admin_headers):
    # PASS 행도 quality_defect_types 필드를 갖고 있다 (화면에서는 "-"로 표시).
    # PASS LOT이 규격 위반 값을 가질 수도 있어 비어 있음까지는 단정하지 않는다.
    r = client.get("/api/lots?result=PASS&limit=500", headers=admin_headers)
    assert r.status_code == 200
    d = r.json()
    assert d["total"] == 1589
    assert all("quality_defect_types" in it for it in d["items"])
    assert all(isinstance(it["quality_defect_types"], list)
               for it in d["items"])


# --- 원인 판정 (불량 유형 정립 정정, V13_DESIGN.md §18) ---
#
# 정정된 정의: 불량 유형 = defect_type 표시명(특정됐을 때).
# UNKNOWN이면 quality_defect_types(측정 유도), 비어 있으면 "규격 위반 없음".
# 원인추정 = 추정기 1위 후보 표시명. UNKNOWN은 MME 요인 또는 "복합원인".
# PASS는 표시 없음 (cause_estimate None).
#
# 주의: LOT-0154는 defect_type이 MAGNETIC_FOREIGN_MATTER다 (품질 위반이
# MAGNETIC_FOREIGN_MATTER일 뿐). 그래서 LOT-0154 자체의 원인추정은
# "금속 이물"(METAL_CONTAM)이다. v13의 LOT-0545는 defect_type이 UNKNOWN이라
# 원인추정이 "복합원인"이었는데, v14에는 UNKNOWN이면서 품질 위반이 있는
# LOT이 없어 그 대조 테스트는 COMPOUND 테스트로 바꿨다. D50은 원인 후보
# 코드와 불량 유형 코드가 겹치는 경우라 (PSD_D50_HIGH), 코드 집합이 서로
# 겹치지 않는다고 단언하지 않고 표시명 수준("D50 과대 (분쇄·유입 기여)"
# vs "D50 상한 이탈")으로 확인한다.

def _cause(client, headers, lot_id):
    r = client.get(f"/api/lots/{lot_id}", headers=headers)
    assert r.status_code == 200
    return r.json()["cause_estimate"]


def test_cause_specific_magnetic_is_metal_contam(client, admin_headers):
    # 특정 MAGNETIC LOT → 추정기 1위 METAL_CONTAM "금속 이물".
    assert _cause(client, admin_headers, "LOT-0154") == {
        "code": "METAL_CONTAM", "name": "금속 이물",
        "score": 62.19, "source": "estimate"}


def test_cause_lot0093_is_compound(client, admin_headers):
    # LOT-0093은 UNKNOWN + MME 이벤트 없음 → "복합원인".
    # v14에는 MME 이벤트가 없어 UNKNOWN은 전부 복합원인이다.
    assert _cause(client, admin_headers, "LOT-0093") == {
        "code": "COMPOUND", "name": "복합원인", "score": None,
        "source": "compound"}


def test_estimate_direct_magnetic_lot0154(client, admin_headers):
    # 추정기 직접 호출: MAGNETIC_FOREIGN_MATTER 유형이면 1위 METAL_CONTAM.
    # (부모 에이전트 실측: score 62.19, 후보 1개 — 코드는 실측값과 대조한다.)
    from backend import cause as cause_module
    est = cause_module.estimate("LOT-0154", "MAGNETIC_FOREIGN_MATTER")
    assert len(est["candidates"]) == 1
    top = est["candidates"][0]
    assert top["code"] == "METAL_CONTAM"
    assert top["name"] == "금속 이물"
    assert top["score"] == 62.19


def test_cause_exli_lot0141_is_li_excess(client, admin_headers):
    # EXLI_HIGH LOT-0141 → 1위 LI_EXCESS "Li 과잉 투입" (실측, 하드코딩 아님 —
    # 아래에서 /cause 응답과 대조해 1위 후보임을 확인한다).
    cause = _cause(client, admin_headers, "LOT-0141")
    r = client.get("/api/lots/LOT-0141/cause", headers=admin_headers)
    assert r.status_code == 200
    top = r.json()["candidates"][0]
    assert cause["code"] == top["code"] == "LI_EXCESS"
    assert cause["name"] == top["name"] == "Li 과잉 투입"
    assert cause["score"] == top["score"] == 2.84
    assert cause["source"] == "estimate"


def test_cause_compound_lot0019(client, admin_headers):
    # UNKNOWN + 이벤트 없음 → "복합원인" (estimate()는 ValueError — 설계대로).
    from backend import cause as cause_module
    with pytest.raises(ValueError):
        cause_module.estimate("LOT-0019", "UNKNOWN")
    assert _cause(client, admin_headers, "LOT-0019") == {
        "code": "COMPOUND", "name": "복합원인", "score": None,
        "source": "compound"}


@pytest.mark.parametrize("lot_id", ["LOT-0019", "LOT-0093", "LOT-0289"])
def test_cause_unknown_is_compound_no_mme(client, admin_headers, lot_id):
    # v14에는 MME 이벤트가 없다 (equipment_events의 event_type이 전부
    # ALARM). UNKNOWN LOT은 ALARM 이벤트가 있어도 MME 요인이 아니라
    # 전부 "복합원인"이다. v13의 MME 요인 테스트를 이 테스트로 교체한다.
    assert _cause(client, admin_headers, lot_id) == {
        "code": "COMPOUND", "name": "복합원인", "score": None,
        "source": "compound"}


def test_cause_d50_overlap_is_name_level(client, admin_headers):
    # D50 겹침: 원인 후보 코드(PSD_D50_HIGH)와 불량 유형 코드가 같다.
    # 그래서 코드가 다르다고 단언하지 않고 표시명으로 구분한다.
    r = client.get("/api/lots/LOT-0016", headers=admin_headers)
    assert r.status_code == 200
    d = r.json()
    assert d["lot"]["defect_type_name"] == "D50 상한 이탈"
    assert d["cause_estimate"]["code"] == "PSD_D50_HIGH"
    assert d["cause_estimate"]["name"] == "D50 과대 (분쇄·유입 기여)"
    assert d["cause_estimate"]["name"] != d["lot"]["defect_type_name"]


def test_defect_type_names_cover_all_codes(client, admin_headers):
    # defect_type 표시명 매핑이 DB의 모든 코드에 있다 (UNKNOWN은 불량 유형이
    # 아니라 매핑 없음 — None).
    from backend.app import DEFECT_TYPE_NAMES
    assert set(DEFECT_TYPE_NAMES) == {
        "PSD_D50_LOW", "PSD_D50_HIGH", "PSD_BET_FINES", "EXLI_HIGH",
        "MOISTURE_HIGH", "XRD_CATION_MIXING", "MAGNETIC_FOREIGN_MATTER",
        "PSD_SPAN_WIDE", "EDS_RATIO_OFF", "XRD_GRAIN_SIZE_UP",
        "CAPACITY_LOW"}
    # quality_defect_types와 겹치는 코드는 같은 표시명을 쓴다.
    from backend.app import QUALITY_DEFECT_NAMES
    for code, name in QUALITY_DEFECT_NAMES.items():
        assert DEFECT_TYPE_NAMES[code] == name
    r = client.get("/api/lots/LOT-0016", headers=admin_headers)
    assert r.json()["lot"]["defect_type_name"] == "D50 상한 이탈"
    r = client.get("/api/lots/LOT-0019", headers=admin_headers)
    assert r.json()["lot"]["defect_type_name"] is None


def test_list_carries_cause_estimate(client, admin_headers):
    # 목록(/api/lots)에도 LOT별 원인 판정을 붙인다. PASS 행은 None.
    r = client.get("/api/lots?defect_type=MAGNETIC_FOREIGN_MATTER&limit=500",
                   headers=admin_headers)
    assert r.status_code == 200
    d = r.json()
    assert d["total"] == 18
    by_id = {it["lot_id"]: it for it in d["items"]}
    assert by_id["LOT-0154"]["cause_estimate"]["code"] == "METAL_CONTAM"
    assert by_id["LOT-0154"]["cause_estimate"]["name"] == "금속 이물"
    assert by_id["LOT-0154"]["defect_type_name"] == "금속 이물"
    r = client.get("/api/lots?result=PASS&limit=50", headers=admin_headers)
    assert r.status_code == 200
    assert all(it["cause_estimate"] is None for it in r.json()["items"])


def test_unestimated_queue_carries_cause_estimate(client, admin_headers):
    # UNKNOWN 큐(/api/lots/unestimated)에도 MME 요인/복합원인을 붙인다.
    # v14에는 MME 이벤트가 없어 전부 복합원인이다.
    r = client.get("/api/lots/unestimated?limit=500", headers=admin_headers)
    assert r.status_code == 200
    d = r.json()
    assert d["total"] == 34
    by_id = {it["lot_id"]: it for it in d["items"]}
    assert by_id["LOT-0019"]["cause_estimate"] == {
        "code": "COMPOUND", "name": "복합원인", "score": None,
        "source": "compound"}
    assert by_id["LOT-0093"]["cause_estimate"] == {
        "code": "COMPOUND", "name": "복합원인", "score": None,
        "source": "compound"}
    assert by_id["LOT-0289"]["cause_estimate"] == {
        "code": "COMPOUND", "name": "복합원인", "score": None,
        "source": "compound"}
    assert by_id["LOT-0350"]["cause_estimate"] == {
        "code": "COMPOUND", "name": "복합원인", "score": None,
        "source": "compound"}
