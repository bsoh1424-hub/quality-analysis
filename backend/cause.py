"""
Phase 3 원인추정 (PHASE3_SLICE1_DESIGN.md, PHASE3_SLICE2_DESIGN.md)

- 입력은 MES 데이터만: 설정값·실측·구간 습도·유지존 온도. 품질 패널 값은 누수라 쓰지 않는다.
- 기준선은 PASS LOT(377건)의 특징 평균·표준편차. z-score로 환산한다.
- 두 가지 모드:
  - ranking (EXLI_HIGH): 원인 후보 2개의 점수를 비교해 순위 매김.
  - contribution (PSD_D50_HIGH/LOW): 단일 원인이라 순위 대신, 이 유형 쪽으로
    미는 기여도 순으로 근거 특징을 정렬해 보여준다.
- 정답키(answer_key)는 이 모듈이 절대 읽지 않는다. 검증은 validate_cause.py(오프라인)로만 한다.
"""
import os
import math
import sqlite3
import statistics
from pathlib import Path

from backend.db import get_conn as maria_get_conn

ROOT = Path(__file__).resolve().parent.parent
# 기본 DB는 mes_quality.db. seed2 검증 등 다른 DB로 돌릴 때는 환경변수 MES_DB_PATH
# (절대 경로 또는 프로젝트 루트 기준 상대 경로)로 지정한다. API 기본 동작은 그대로다.
_env_db = os.environ.get("MES_DB_PATH")
DB_PATH = (Path(_env_db) if Path(_env_db).is_absolute()
           else (ROOT / _env_db).resolve()) if _env_db else ROOT / "mes_quality.db"

# 특징 정의: (화면 표기, 단위, 소수점 자릿수)
FEATURES = {
    # 슬라이스 1 (Ex-Li)
    "doe_li": ("Li 투입비 설정값", "", 3),
    "li_mean": ("Li 투입비 실측 평균", "", 3),
    # v11: hum_mean(전 구간 평균 습도) → hum_exposure(투입 단계 습도 노출).
    # 외부 습기 투입 공정은 없고, 투입 과정에서 혼합품이 대기 수분에
    # 노출되는 것이 본질이다. 투입기 자체의 습도 채널이 없어 진입 구간
    # (1~5존) 주위 습도 평균을 대용으로 쓴다 (가정).
    "hum_exposure": ("습도 노출량", "%", 1),
    "hum_max": ("구간 최대 습도", "%", 1),
    # 슬라이스 2 (D50 — 분쇄 레시피 + 유지존 온도)
    "jm_pressure": ("분쇄 압력", "bar", 2),
    "jm_feed": ("분체 공급속도", "kg/min", 2),
    "jm_bed": ("베드량", "kg", 1),
    "jm_rpm": ("분급휠 속도", "rpm", 0),
    "jm_airflow": ("에어 유량", "m³/min", 1),
    "jm_time": ("분쇄 시간", "분", 0),
    "hold_t": ("유지존 평균 온도", "℃", 1),
    # 슬라이스 3 (SPAN·BET — 이물 모니터 채널, 공정 중 측정값이라 패널이 아님)
    "na_mean": ("Na 평균", "ppm", 1),
    "na_max": ("Na 최대", "ppm", 1),
    # 슬라이스 4 (XRD·CAPACITY·EDS·자성)
    "o2_mean": ("산소 평균", "%", 1),
    "hold_max": ("유지존 최고 온도", "℃", 1),
    "hold_speed": ("유지 구간 이송속도", "", 3),
    "feed_std": ("공급속도 산포", "kg/min", 2),
    "fe_mean": ("Fe 평균", "ppb", 1),
    "fe_max": ("Fe 최대", "ppb", 1),
    "cu_mean": ("Cu 평균", "ppb", 1),
    "cu_max": ("Cu 최대", "ppb", 1),
    # v10 (형상·열량 — 기존 21개는 그대로, 순서·계수 변경 없음)
    "ramp_slope": ("승온 기울기", "℃/존", 2),
    "theta": ("열일량 Θ", "", 2),
    "log_theta": ("열일량 ln Θ", "", 3),
    "trip_flag": ("롤러 트립", "", 0),
    "residence_time": ("체류 시간", "", 1),
}

# 순위 모드 후보: (코드, 화면 표기, 특징별 계수)
# 계수 -1은 "낮을수록 그 후보"라는 뜻 (예: 산소 낮음 → O2_LOW).
RANKING_SETS = {
    "EXLI_HIGH": [
        ("LI_EXCESS", "Li 과잉 투입", {"doe_li": 1, "li_mean": 1}),
        ("MOISTURE_EXPOSURE", "수분 노출", {"hum_exposure": 1, "hum_max": 1}),
    ],
    "XRD_CATION_MIXING": [
        ("O2_LOW", "산소 부족", {"o2_mean": -1}),
        ("UNDER_TEMP", "유지 온도 부족", {"hold_t": -1, "hold_max": -1}),
    ],
    "CAPACITY_LOW": [
        ("LI_DEF_VOLAT", "Li 부족·휘발", {"doe_li": -1, "li_mean": -1, "hold_t": 1}),
        ("HOLD_SHORT", "유지 시간 부족", {"hold_speed": 1}),
    ],
}

# 기여도 모드: (원인 코드, 화면 표기, 유형 쪽으로 미는 계수)
# 계수 부호는 메커니즘 근거로 고정 (슬라이스 2·3 설계 참조). 0인 특징은 참고용으로만 표시.
def _coeff(directed):
    """지정하지 않은 특징은 전부 참고용(0)으로 채운다."""
    return {k: directed.get(k, 0) for k in FEATURES
            if k not in ("doe_li", "li_mean", "hum_exposure", "hum_max")}


CONTRIBUTION_SETS = {
    "PSD_D50_HIGH": ("PSD_D50_HIGH", "D50 과대 (분쇄·유입 기여)",
                     _coeff({"jm_feed": 1, "jm_pressure": -1, "jm_rpm": -1, "hold_t": 1})),
    "PSD_D50_LOW": ("PSD_D50_LOW", "D50 과소 (분쇄·유입 기여)",
                    _coeff({"jm_feed": -1, "jm_pressure": 1, "jm_rpm": 1, "hold_t": -1})),
    # Na 이물: 공정 중 모니터 채널이 PASS 대비 15σ 이상 높음 (슬라이스 3)
    "PSD_SPAN_WIDE": ("IMPURITY_NA_S", "Na/S 이물 (입도 분포 확산)",
                      _coeff({"na_mean": 1, "na_max": 1})),
    # 과분쇄: 분급↑ + 공급↓ 조합 (2건이라 방향은 메커니즘 근거 2개로만 한정)
    "PSD_BET_FINES": ("FINES_EXCESS", "미분 과다 (과분쇄)",
                      _coeff({"jm_rpm": 1, "jm_feed": -1})),
    # 슬라이스 4
    "XRD_GRAIN_SIZE_UP": ("OVER_TEMP", "결정립 조대화 (고온 유지)",
                          _coeff({"hold_t": 1, "hold_max": 1})),
    "EDS_RATIO_OFF": ("SEGREGATION", "편석 (공급 산포)",
                      _coeff({"feed_std": 1})),
    "MAGNETIC_FOREIGN_MATTER": ("METAL_CONTAM", "금속 이물",
                                _coeff({"fe_max": 1, "cu_max": 1})),
}

SUPPORTED_TYPES = set(RANKING_SETS) | set(CONTRIBUTION_SETS)

# 설계 시 고정한 상수 (검증 결과 보고 바꾸지 않는다) — 순위 모드 전용
STRONG_SCORE = 2.0   # 1위 점수가 이 값을 넘으면 "유력"
CLOSE_MARGIN = 0.5   # 1·2위 점수 차가 이 값 미만이면 "근소한 차이"

_pass_stats = None

# v13: 테스트 분할 — 기준선은 학습용 PASS LOT으로만 계산한다.
# data_v13/test_split.csv가 있고, DB가 v12 스키마(quality_results에
# li2co3_ppm 컬럼 존재)면 분할을 적용한다. 파일이 없거나 옛 DB면 전체
# PASS로 계산한다 (하위 호환). 추정 로직 자체는 바꾸지 않는다.
_SPLIT_PATH = ROOT / "data_v13" / "test_split.csv"
_split_train_ids = None  # None = 아직 안 읽음, False = 적용 안 함, set = 학습용 id


def train_lot_ids(conn):
    """학습용 LOT id 집합. 분할을 적용할 수 없으면 None (= 전체)."""
    global _split_train_ids
    if _split_train_ids is None:
        _split_train_ids = False
        if _SPLIT_PATH.exists():
            try:
                # 스키마 게이트: v12 스키마인지 확인 (옛 DB에는 li2co3_ppm이 없음).
                conn.execute(
                    "SELECT li2co3_ppm FROM quality_results LIMIT 1").fetchone()
            except Exception:
                return None
            import csv
            with open(_SPLIT_PATH, encoding="utf-8") as f:
                _split_train_ids = {r["lot_id"] for r in csv.DictReader(f)
                                    if r["split"] == "train"}
    return _split_train_ids or None


def _get_conn():
    # 오프라인 검증·학습 스크립트가 MES_DB_PATH로 SQLite 파일을 가리키면
    # 그 파일을 쓴다. 아니면 런타임 기본값인 MariaDB를 쓴다.
    # (SQL의 ?는 MariaDB 래퍼가 %s로 바꿔주니 양쪽에서 그대로 쓴다.)
    if os.environ.get("MES_DB_PATH"):
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        return conn
    return maria_get_conn()


def pass_stats():
    """PASS LOT 기준선: 특징별 (평균, 표준편차). 프로세스당 1회만 계산한다.
    v13부터 테스트 분할이 있으면 학습용 PASS LOT으로만 계산한다."""
    global _pass_stats
    if _pass_stats is not None:
        return _pass_stats
    with _get_conn() as conn:
        lots = [r["lot_id"] for r in conn.execute(
            "SELECT lot_id FROM lots WHERE result = 'PASS'")]
        train_ids = train_lot_ids(conn)
        if train_ids is not None:
            lots = [lot for lot in lots if lot in train_ids]
        feats = [lot_features(conn, lot) for lot in lots]
    stats = {}
    for key in FEATURES:
        vals = [f[key] for f in feats]
        stats[key] = (statistics.mean(vals), statistics.pstdev(vals))
    _pass_stats = stats
    return stats


def lot_features(conn, lot_id):
    """한 LOT의 MES 특징. (quality_results는 일절 읽지 않는다)
    process_params는 wide 형태(LOT당 1행, 존별 컬럼)라 한 행에서
    존별 값을 뽑는다. 집계(평균·최대·표준편차)는 long 시절과 동일해
    특징값이 바뀌지 않는다."""
    doe = conn.execute(
        "SELECT * FROM lot_doe_settings WHERE lot_id = ?", (lot_id,)).fetchone()
    row = conn.execute(
        "SELECT * FROM process_params WHERE lot_id = ?", (lot_id,)).fetchone()
    if row is None:
        raise ValueError(f"lot not found: {lot_id}")

    def ch(name, zones=range(1, 33)):
        return [row[f"{name}_z{z:02d}"] for z in zones]

    li = ch("li_ratio")
    hum = ch("ambient_humidity")
    hold = ch("furnace_temp", range(15, 23))
    na = ch("na_ppm")
    o2 = ch("o2_conc")
    hold_speed = ch("line_speed", range(14, 23))
    feed = ch("feed_rate")
    fe = ch("fe_ppb")
    cu = ch("cu_ppb")
    # v10 형상·열량 특징 (저장된 채널만으로 계산 — 품질 패널은 쓰지 않음)
    temps = ch("furnace_temp")          # 1–32존
    speeds = ch("line_speed")           # 1–32존
    # ramp_slope: 1–14존 온도의 최소제곱 기울기
    xs = list(range(1, 15))
    ys = temps[:14]
    mx = statistics.mean(xs)
    my = statistics.mean(ys)
    ramp_slope = (sum((x - mx) * (y - my) for x, y in zip(xs, ys))
                  / sum((x - mx) ** 2 for x in xs))
    # dwell_z = 3.0 / line_speed_z, 상한 6.0(= 2×ZONE_TIME)으로 클립.
    # 트립 존의 line_speed ≈ 0.02라 클립 없이 계산하면 dwell ≈ 150이 돼
    # Θ가 생성기의 실제 추가 체류(6–18단위)를 훨씬 넘어 폭발한다.
    # 클립하면 트립 2존의 체류 합계는 최대 12단위(존당 6)로, 실제 추가
    # 체류 범위(6–18)의 중간값 수준에 머문다.
    dwell = [min(3.0 / s, 6.0) if s > 0 else 6.0 for s in speeds]
    # Θ = Σ (dwell_z / T_z)·exp(−Q/(R·T_z)), Q = 485 kJ/mol (Chen et al.
    # 2025, NCM 맞춤 경험식 — 협소 구간이라 보편 상수가 아님), R = 8.314,
    # T는 켈빈, 실현된 furnace_temp 기준.
    _Q = 485000.0
    _R = 8.314
    theta = sum((d / (t + 273.15)) * math.exp(-_Q / (_R * (t + 273.15)))
                for d, t in zip(dwell, temps))
    log_theta = math.log(theta)
    trip_flag = 1 if statistics.mean(speeds[16:18]) < 0.1 else 0
    residence_time = sum(dwell)
    return {
        "doe_li": doe["li_ratio_set"],
        "li_mean": statistics.mean(li),
        # v11: 투입 단계 노출 = 진입 구간(1~5존) 주위 습도 평균.
        # hum[0:5]는 1~5존 값이다 (ch()는 1존부터 32존까지 순서대로 반환).
        "hum_exposure": statistics.mean(hum[0:5]),
        "hum_max": max(hum),
        "jm_pressure": doe["jm_pressure"],
        "jm_feed": doe["jm_feed"],
        "jm_bed": doe["jm_bed"],
        "jm_rpm": doe["jm_rpm"],
        "jm_airflow": doe["jm_airflow"],
        "jm_time": doe["jm_time"],
        "hold_t": statistics.mean(hold),
        "na_mean": statistics.mean(na),
        "na_max": max(na),
        "o2_mean": statistics.mean(o2),
        "hold_max": max(hold),
        "hold_speed": statistics.mean(hold_speed),
        "feed_std": statistics.pstdev(feed),
        "fe_mean": statistics.mean(fe),
        "fe_max": max(fe),
        "cu_mean": statistics.mean(cu),
        "cu_max": max(cu),
        "ramp_slope": ramp_slope,
        "theta": theta,
        "log_theta": log_theta,
        "trip_flag": trip_flag,
        "residence_time": residence_time,
    }


def _evidence(stats, feats, keys, contributions=None):
    """근거 표 행. contributions가 주어지면 기여도 순으로 정렬한다."""
    out = []
    for key in keys:
        label, unit, digits = FEATURES[key]
        mean, std = stats[key]
        z = (feats[key] - mean) / std if std else 0.0
        row = {"feature": label, "unit": unit,
               "lot_value": round(feats[key], digits),
               "pass_mean": round(mean, digits),
               "pass_std": round(std, digits),
               "z": round(z, 2)}
        if contributions is not None:
            row["contribution"] = round(contributions[key], 2)
            row["_key"] = key
        out.append(row)
    if contributions is not None:
        # 기여 특징은 기여도 내림차순, 참고 특징(계수 0)은 |z| 내림차순으로 뒤에
        directed = sorted([r for r in out if contributions[r["_key"]] != 0],
                          key=lambda r: r["contribution"], reverse=True)
        reference = sorted([r for r in out if contributions[r["_key"]] == 0],
                           key=lambda r: abs(r["z"]), reverse=True)
        out = directed + reference
        for r in out:
            del r["_key"]
    return out


def _estimate_ranking(lot_id, defect_type, stats, feats):
    def z(key):
        mean, std = stats[key]
        return (feats[key] - mean) / std if std else 0.0

    ranked = []
    for code, name, coeff in RANKING_SETS[defect_type]:
        ranked.append({"code": code, "name": name,
                       "score": round(sum(coeff[k] * z(k) for k in coeff), 2),
                       "evidence": _evidence(stats, feats, list(coeff))})
    ranked.sort(key=lambda c: c["score"], reverse=True)
    top, second = ranked[0], ranked[1]
    margin = round(top["score"] - second["score"], 2)
    verdict = "유력" if top["score"] > STRONG_SCORE else "불확실"
    level = "strong" if top["score"] > STRONG_SCORE else "uncertain"
    if margin < CLOSE_MARGIN:
        verdict += " (근소한 차이)"
    return {"lot_id": lot_id, "defect_type": defect_type, "supported": True,
            "mode": "ranking", "verdict": verdict, "verdict_level": level,
            "margin": margin, "candidates": ranked}


def _estimate_contribution(lot_id, defect_type, stats, feats):
    code, name, coeff = CONTRIBUTION_SETS[defect_type]

    def z(key):
        mean, std = stats[key]
        return (feats[key] - mean) / std if std else 0.0

    contributions = {k: coeff[k] * z(k) for k in coeff}
    score = round(sum(v for k, v in contributions.items() if coeff[k] != 0), 2)
    keys = list(coeff)
    evidence = _evidence(stats, feats, keys, contributions)
    candidate = {"code": code, "name": name, "score": score, "evidence": evidence}
    return {"lot_id": lot_id, "defect_type": defect_type, "supported": True,
            "mode": "contribution", "verdict": "기여 요인 분석",
            "verdict_level": "info", "margin": None, "candidates": [candidate],
            "note": "단일 원인 유형이라 후보 순위가 아니라, "
                    "이 유형 쪽으로 미는 기여도 순으로 정렬했습니다."}


def estimate(lot_id, defect_type):
    """원인 추정. defect_type이 지원 유형이 아니면 ValueError."""
    if defect_type not in SUPPORTED_TYPES:
        raise ValueError(f"unsupported defect_type: {defect_type}")
    stats = pass_stats()
    with _get_conn() as conn:
        feats = lot_features(conn, lot_id)
    if defect_type in RANKING_SETS:
        return _estimate_ranking(lot_id, defect_type, stats, feats)
    return _estimate_contribution(lot_id, defect_type, stats, feats)
