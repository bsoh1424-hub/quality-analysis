"""
Phase 3 원인추정 (PHASE3_SLICE1_DESIGN.md, PHASE3_SLICE2_DESIGN.md)

- 입력은 MES 데이터만: 설정값·실측·구간 습도·유지존 온도. 품질 패널 값은 누수라 쓰지 않는다.
- 기준선은 학습용 PASS LOT의 특징 평균·표준편차. z-score로 환산한다.
- 두 가지 모드:
  - ranking (EXLI_HIGH): 원인 후보 2개의 점수를 비교해 순위 매김.
  - contribution (PSD_D50_HIGH/LOW): 단일 원인이라 순위 대신, 이 유형 쪽으로
    미는 기여도 순으로 근거 특징을 정렬해 보여준다.
- 정답키(answer_key)는 이 모듈이 절대 읽지 않는다. 검증은 validate_cause.py(오프라인)로만 한다.
- v14 (V14_DATA_MODEL_REDESIGN.md): 특징 24개. 존별 채널은 온도·습도·
  산소·이송속도·압력 5개만 쓰고, Li 실측·Na/Fe/Cu·mix_li_std는
  lot_lab 테이블(LOT 단위 랩값)에서 읽는다. na_max/fe_max/cu_max/
  feed_std 특징은 폐기했다. 압력 특징 atm_min(유지존 최저 압력)은
  EXLI_HIGH의 MOISTURE_EXPOSURE 후보 방향으로 들어간다 — 임계 보너스
  +10(atm_min < 10 mmH2O일 때만, 사용자 결정 2026-11-15). 연속 z-score
  (계수 -1)는 EXLI_HIGH 61/68로 떨어져 폐기했다.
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

# 특징 정의: (화면 표기, 단위, 소수점 자릿수) — v14: 24개
FEATURES = {
    # 슬라이스 1 (Ex-Li)
    "doe_li": ("Li 투입비 설정값", "", 3),
    # v14: Li 실측은 존별이 아니라 LOT 단위 랩값 (lot_lab.li_ratio).
    "li_mean": ("Li 투입비 실측값", "", 3),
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
    # 슬라이스 3 (SPAN·BET — 이물 모니터, LOT 단위 ICP 단일값)
    "na_mean": ("Na 농도 (ICP)", "ppm", 1),
    # 슬라이스 4 (XRD·CAPACITY·EDS·자성)
    "o2_mean": ("산소 평균", "%", 1),
    "hold_max": ("유지존 최고 온도", "℃", 1),
    "hold_speed": ("유지 구간 이송속도", "", 3),
    # v14: Fe/Cu는 존별이 아니라 LOT 단위 ICP 단일값 (lot_lab).
    "fe_mean": ("Fe 농도 (ICP)", "ppb", 1),
    "cu_mean": ("Cu 농도 (ICP)", "ppb", 1),
    # v14 신규: 편석 근거 (혼합품 5회 샘플링 Li/메탈비 표준편차),
    # 유지존 최저 압력 (10 mmH2O 밑이면 외기 유입).
    "mix_li_std": ("혼합품 Li/메탈비 산포", "", 4),
    "atm_min": ("유지존 최저 압력", "mmH2O", 1),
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
        # v14: atm_min(유지존 최저 압력)은 연속 z-score가 아니라 임계 보너스
        # (+10, atm_min < 10 mmH2O일 때만 — _estimate_ranking에서 적용).
        # 압력이 10 mmH2O 밑으로 떨어지면 외기가 유입돼 수분이 LiOH와
        # 반응한다 (실제론 희귀 케이스). 연속 z-score(계수 -1)는
        # EXLI_HIGH 61/68로 떨어져 폐기했다 (사용자 결정, 2026-11-15).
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
            if k not in ("doe_li", "li_mean", "hum_exposure", "hum_max", "atm_min")}


CONTRIBUTION_SETS = {
    "PSD_D50_HIGH": ("PSD_D50_HIGH", "D50 과대 (분쇄·유입 기여)",
                     _coeff({"jm_feed": 1, "jm_pressure": -1, "jm_rpm": -1, "hold_t": 1})),
    "PSD_D50_LOW": ("PSD_D50_LOW", "D50 과소 (분쇄·유입 기여)",
                    _coeff({"jm_feed": -1, "jm_pressure": 1, "jm_rpm": 1, "hold_t": -1})),
    # Na 이물: LOT 단위 ICP 단일값 (v14 — na_max 폐기)
    "PSD_SPAN_WIDE": ("IMPURITY_NA_S", "Na/S 이물 (입도 분포 확산)",
                      _coeff({"na_mean": 1})),
    # 과분쇄: 분급↑ + 공급↓ 조합 (2건이라 방향은 메커니즘 근거 2개로만 한정)
    "PSD_BET_FINES": ("FINES_EXCESS", "미분 과다 (과분쇄)",
                      _coeff({"jm_rpm": 1, "jm_feed": -1})),
    # 슬라이스 4
    "XRD_GRAIN_SIZE_UP": ("OVER_TEMP", "결정립 조대화 (고온 유지)",
                          _coeff({"hold_t": 1, "hold_max": 1})),
    # v14: 편석 근거를 feed_std에서 mix_li_std(혼합품 Li/메탈비 산포)로 교체.
    "EDS_RATIO_OFF": ("SEGREGATION", "편석 (혼합 산포)",
                      _coeff({"mix_li_std": 1})),
    # v14: 금속 이물은 LOT 단위 ICP 단일값 (fe_max/cu_max 폐기)
    "MAGNETIC_FOREIGN_MATTER": ("METAL_CONTAM", "금속 이물",
                                _coeff({"fe_mean": 1, "cu_mean": 1})),
}

SUPPORTED_TYPES = set(RANKING_SETS) | set(CONTRIBUTION_SETS)

# 설계 시 고정한 상수 (검증 결과 보고 바꾸지 않는다) — 순위 모드 전용
STRONG_SCORE = 2.0   # 1위 점수가 이 값을 넘으면 "유력"
CLOSE_MARGIN = 0.5   # 1·2위 점수 차가 이 값 미만이면 "근소한 차이"
# v14: 압력 임계 보너스 — atm_min이 10 mmH2O 밑이면 외기 유입이 확실해
# 수분 노출 후보에 +10을 더한다. 이진 사건이라 연속 z-score 대신 임계
# 보너스를 쓴다 (사용자 결정, 2026-11-15: +6 측정 시 68/68, +10은 여유를 둔 값).
ATM_MIN_THRESHOLD = 10.0   # mmH2O — 밑으로 떨어지면 외기 유입
ATM_MIN_BONUS = 10.0       # 임계 보너스 (atm_min < 10일 때만)

_pass_stats = None

# v13: 테스트 분할 — 기준선은 학습용 PASS LOT으로만 계산한다.
# DB가 v14 스키마(lot_lab 테이블 존재)면 data_v14/test_split.csv를,
# 아니면 v13 스키마면 data_v13/test_split.csv를 쓴다. 파일이 없거나
# 옛 DB면 전체 PASS로 계산한다 (하위 호환). 추정 로직 자체는 바꾸지 않는다.
_SPLIT_PATH_V13 = ROOT / "data_v13" / "test_split.csv"
_SPLIT_PATH_V14 = ROOT / "data_v14" / "test_split.csv"
_split_train_ids = None  # None = 아직 안 읽음, False = 적용 안 함, set = 학습용 id


def train_lot_ids(conn):
    """학습용 LOT id 집합. 분할을 적용할 수 없으면 None (= 전체)."""
    global _split_train_ids
    if _split_train_ids is None:
        _split_train_ids = False
        # 스키마 게이트: lot_lab 테이블이 있으면 v14 분할, 없으면 v13 분할.
        try:
            conn.execute("SELECT lot_id FROM lot_lab LIMIT 1").fetchone()
            split_path = _SPLIT_PATH_V14
        except Exception:
            split_path = _SPLIT_PATH_V13
        if split_path.exists():
            try:
                # 스키마 게이트: v12/v14 스키마인지 확인 (옛 DB에는 li2co3_ppm이 없음).
                conn.execute(
                    "SELECT li2co3_ppm FROM quality_results LIMIT 1").fetchone()
            except Exception:
                return None
            import csv
            with open(split_path, encoding="utf-8") as f:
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
    특징값이 바뀌지 않는다.
    v14: Li 실측·Na/Fe/Cu·mix_li_std는 lot_lab 테이블(LOT 단위 랩값)에서
    읽는다. atm_min은 유지존(15~22존) pressure 컬럼의 최소값이다
    (유지존 밖 존은 측정하지 않아 NULL)."""
    doe = conn.execute(
        "SELECT * FROM lot_doe_settings WHERE lot_id = ?", (lot_id,)).fetchone()
    try:
        lab = conn.execute(
            "SELECT * FROM lot_lab WHERE lot_id = ?", (lot_id,)).fetchone()
    except Exception:
        raise ValueError("lot_lab 테이블이 없다 — v14 cause.py는 v14 스키마 DB에서만 동작한다")
    row = conn.execute(
        "SELECT * FROM process_params WHERE lot_id = ?", (lot_id,)).fetchone()
    if row is None:
        raise ValueError(f"lot not found: {lot_id}")
    if lab is None:
        raise ValueError(f"lot_lab not found: {lot_id}")

    def ch(name, zones=range(1, 33)):
        return [row[f"{name}_z{z:02d}"] for z in zones]

    hum = ch("ambient_humidity")
    hold = ch("furnace_temp", range(15, 23))
    o2 = ch("o2_conc")
    hold_speed = ch("line_speed", range(14, 23))
    # v10 형상·열량 특징 (저장된 채널만으로 계산 — 품질 패널은 쓰지 않음)
    temps = ch("furnace_temp")          # 1–32존
    speeds = ch("line_speed")           # 1–32존
    # v14: 유지존 최저 압력 (유지존 밖은 NULL이라 제외하고 최소값)
    press_hold = [p for p in ch("pressure", range(15, 23)) if p is not None]
    atm_min = min(press_hold) if press_hold else None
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
        # v14: Li 실측·Na/Fe/Cu·mix_li_std는 lot_lab (LOT 단위 랩값)
        "li_mean": lab["li_ratio"],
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
        "na_mean": lab["na_ppm"],
        "o2_mean": statistics.mean(o2),
        "hold_max": max(hold),
        "hold_speed": statistics.mean(hold_speed),
        "fe_mean": lab["fe_ppb"],
        "cu_mean": lab["cu_ppb"],
        "mix_li_std": lab["mix_li_std"],
        "atm_min": atm_min,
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
        score = sum(coeff[k] * z(k) for k in coeff)
        keys = list(coeff)
        # v14: atm_min 임계 보너스 — MOISTURE_EXPOSURE 후보에만 적용.
        # atm_min이 10 mmH2O 밑이면 외기 유입이 확실하므로 +10.
        # 정상 LOT의 atm_min 최소값은 10.00이라 이 보너스는 진짜
        # 압력 고장에만 터진다.
        if code == "MOISTURE_EXPOSURE":
            atm = feats.get("atm_min")
            if atm is not None and atm < ATM_MIN_THRESHOLD:
                score += ATM_MIN_BONUS
                keys.append("atm_min")  # 근거 표에도 압력을 보여준다
        ranked.append({"code": code, "name": name,
                       "score": round(score, 2),
                       "evidence": _evidence(stats, feats, keys)})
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
