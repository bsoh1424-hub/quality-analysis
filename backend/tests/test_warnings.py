"""warning_for() 단위 테스트 (Phase 7 판정, Phase 8에서 고정).

- bet_m2g는 규격이 없어 σ 판정만 본다. d50_um은 규격(3.4~4.2)이 있다.
- 사유는 SPC 말이다 ("관리한계 이탈"·"관리한계 2배 초과").
  2026-11-06 사용자 지적: "3σ/6σ 초과"는 식스시그마 수준과 헷갈린다.
"""
import pytest

from backend.app import _pass_quality_stats, warning_for


@pytest.fixture(scope="module")
def stats():
    stats, _specs = _pass_quality_stats()
    return stats


def test_d50_ok(stats):
    w = warning_for("d50_um", 4.0, 0.6)
    assert w["status"] == "ok"
    assert w["reason"] is None


def test_d50_spec_high(stats):
    # 규격이 σ보다 먼저 본다. 4.3은 z 3σ 안쪽이어도 규격 상한(4.2) 이탈이다.
    w = warning_for("d50_um", 4.3, 0.6)
    assert w["status"] == "alert"
    assert w["reason"] == "규격 상한 이탈 예상"


def test_d50_spec_low(stats):
    w = warning_for("d50_um", 3.0, 0.6)
    assert w["status"] == "alert"
    assert w["reason"] == "규격 하한 이탈 예상"


def test_bet_warn(stats):
    mean, sd = stats["bet_m2g"]
    w = warning_for("bet_m2g", mean + 4 * sd, 0.5)
    assert w["status"] == "warn"
    assert w["reason"] == "관리한계 이탈"
    assert w["z"] == pytest.approx(4.0, abs=0.05)


def test_bet_alert(stats):
    mean, sd = stats["bet_m2g"]
    w = warning_for("bet_m2g", mean + 7 * sd, 0.5)
    assert w["status"] == "alert"
    assert w["reason"] == "관리한계 2배 초과"


def test_eds_ni_extreme_low_confidence(stats):
    # Phase 7 검증 케이스: eds_ni 60은 6σ를 크게 벗어나고 R²가 음수라 신뢰도 낮음.
    w = warning_for("eds_ni_pct", 60, -0.06)
    assert w["status"] == "alert"
    assert w["reason"] == "관리한계 2배 초과"
    assert w["low_confidence"] is True


def test_low_confidence_flag():
    # 조합 (1): R²<0.05이면 신뢰도 낮음. 0.1은 임계값 위라 False다.
    w = warning_for("bet_m2g", 1.0, 0.03)
    assert w["low_confidence"] is True
    w = warning_for("bet_m2g", 1.0, 0.1)
    assert w["low_confidence"] is False
    w = warning_for("bet_m2g", 1.0, 0.5)
    assert w["low_confidence"] is False
    w = warning_for("bet_m2g", 1.0, None)
    assert w["low_confidence"] is False


# --- v11 규격 경고 밴드 (warn_min·warn_max) ---

def test_li2co3_warn_band(stats):
    # 예측 2500ppm은 불량 상한(3000) 안쪽이지만 경고 상한(2000) 밖이다.
    # |z|가 6을 넘어도 경고 밴드 판정이 먼저라 warn이다 (fail 밖이 아니므로).
    w = warning_for("li2co3_ppm", 2500, 0.6)
    assert w["status"] == "warn"
    assert w["reason"] == "규격 경고 상한 이탈 예상"


def test_li2co3_spec_high_beats_warn_band(stats):
    # 불량 상한(3000) 밖이면 경고 밴드보다 fail 판정이 우선한다.
    w = warning_for("li2co3_ppm", 3200, 0.6)
    assert w["status"] == "alert"
    assert w["reason"] == "규격 상한 이탈 예상"


def test_mixing_warn_band(stats):
    # li_ni_mixing_pct 예측 4.5%는 불량(5%) 안쪽, 경고(4%) 밖이다.
    w = warning_for("li_ni_mixing_pct", 4.5, 0.3)
    assert w["status"] == "warn"
    assert w["reason"] == "규격 경고 상한 이탈 예상"


def test_moisture_spec_high_no_warn_band(stats):
    # moisture_ppm은 경고 밴드가 없어 규격 상한(300) 밖이면 바로 alert다.
    w = warning_for("moisture_ppm", 350, 0.7)
    assert w["status"] == "alert"
    assert w["reason"] == "규격 상한 이탈 예상"
