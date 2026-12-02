"""
슬라이스 1 — FastAPI 서버 (SLICE1_DESIGN.md 계약 구현)
====================================================================
- 엔드포인트: GET /api/lots, GET /api/lots/{lot_id}, GET /api/stats,
  GET /api/lots/{lot_id}/cause, GET /api/lots/{lot_id}/predict,
  GET /api/predict/meta, POST /api/predict (데이터 예측 페이지용)
- DB: MariaDB mes_quality_v14 (v14 서빙, 2026-11-15).
  SQLite mes_quality_v9.db는 백업·작업 사본으로 남겨둔다.
- 정답키(answer_key)는 DB에 없으며, 어떤 API로도 노출하지 않는다.
- 실행: .venv/bin/python -m uvicorn backend.app:app --port 8000
  (프로젝트 루트에서 실행, 문서: http://127.0.0.1:8000/docs)
"""
import hashlib
import os
from pathlib import Path

import jwt
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from backend import cause as cause_module
from backend import rag as rag_module
from backend.db import get_conn

# --- JWT 인증 (Spring auth-service와 같은 토큰) ---
# Spring JwtUtil과 같은 방식: 시크릿을 SHA-256으로 유도해 HS256 키로 쓴다.
# 시크릿은 환경변수 JWT_SECRET으로 공유한다. 아래 값은 개발용 기본값이다.
# 실배포 시 반드시 환경변수로 교체할 것.
JWT_SECRET = os.environ.get(
    "JWT_SECRET", "dev-secret-change-me-in-production-0123456789abcdef")
JWT_KEY = hashlib.sha256(JWT_SECRET.encode("utf-8")).digest()


def get_current_user(request: Request):
    """Authorization: Bearer 토큰을 검증한다. 모든 /api/* 엔드포인트의 전제."""
    auth = request.headers.get("Authorization")
    if not auth or not auth.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="로그인이 필요합니다")
    try:
        claims = jwt.decode(auth[7:], JWT_KEY, algorithms=["HS256"])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="토큰이 만료되었습니다")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="유효하지 않은 토큰입니다")
    return {"username": claims.get("sub"), "role": claims.get("role")}


def require_role(*roles: str):
    """특정 역할만 허용한다 (예: POST /api/predict는 OPERATOR 이상)."""
    def checker(user: dict = Depends(get_current_user)):
        if user["role"] not in roles:
            raise HTTPException(status_code=403, detail="권한이 없습니다")
        return user
    return checker

ROOT = Path(__file__).resolve().parent.parent

# 품질 패널 표시 순서 (wide 행의 컬럼을 화면 순서로 나열) — v11: 22개 항목.
# ex_li_ppm은 li2co3_ppm·lioh_ppm·moisture_ppm으로 분리됐다.
PANEL_ORDER = [
    "pre_mill_d50_um", "d50_um", "fines_pct", "bet_m2g",
    "li2co3_ppm", "lioh_ppm", "moisture_ppm",
    "xrd_a_axis", "xrd_c_axis", "xrd_i003_i104", "li_ni_mixing_pct",
    "grain_size_nm", "eds_ni_pct", "eds_co_pct", "eds_mn_pct",
    "eds_ni_std", "sem_single_pct", "fe_mag_ppb", "cu_ppb",
    "psd_span", "discharge_capacity_mah_g", "initial_efficiency_pct",
]

# 품질 위반 유형 표시명 (v13 표시 패치). 보고서 형식(명사형).
QUALITY_DEFECT_NAMES = {
    "PSD_D50_LOW": "D50 하한 이탈",
    "PSD_D50_HIGH": "D50 상한 이탈",
    "PSD_BET_FINES": "미분 과다",
    "EXLI_HIGH": "잔류리튬 과다",
    "MOISTURE_HIGH": "수분 과다",
    "XRD_CATION_MIXING": "양이온 혼합 과다",
    "MAGNETIC_FOREIGN_MATTER": "금속 이물",
}

# 불량 유형(품질 쪽) 표시명 — defect_type 코드 전체 매핑 (불량 유형 정립 정정,
# V13_DESIGN.md §18). quality_defect_types와 겹치는 코드는 같은 표시명을 쓴다.
# 겹치지 않는 4개 코드는 기존 프론트엔드/백엔드 매핑이 없어 보고서 형식
# 명사형으로 추가한다 (2026-11-10 확인): PSD_SPAN_WIDE "입도 분포 확산",
# EDS_RATIO_OFF "조성 비율 이탈", XRD_GRAIN_SIZE_UP "결정립 크기 증가",
# CAPACITY_LOW "방전 용량 저하". UNKNOWN은 불량 유형이 아니라 원인 쪽
# 판정이라 매핑에 넣지 않는다 (None으로 나온다).
DEFECT_TYPE_NAMES = {
    **QUALITY_DEFECT_NAMES,
    "PSD_SPAN_WIDE": "입도 분포 확산",
    "EDS_RATIO_OFF": "조성 비율 이탈",
    "XRD_GRAIN_SIZE_UP": "결정립 크기 증가",
    "CAPACITY_LOW": "방전 용량 저하",
}

# MME 요인 표시명 (UNKNOWN 원인 판정용). 코드베이스에 기존 표시명이 없어
# 새로 정한다 (V13_DESIGN.md §18): MAN "인적 요인", METHOD "작업 방법",
# ENVIRONMENT "환경 요인". DB event_type 실제 값은 ENVIRONMENT이다
# ("ENV"가 아님 — 2026-11-10 실측).
MME_FACTOR_NAMES = {
    "MAN": "인적 요인",
    "METHOD": "작업 방법",
    "ENVIRONMENT": "환경 요인",
}


def cause_estimate_for(lot_id, result, defect_type, event_types=()):
    """LOT별 원인 판정 (정정된 정의, V13_DESIGN.md §18).
    - PASS → None (표시 없음).
    - 특정 defect_type → estimate() 1위 후보 {code, name, score,
      source: "estimate"}. 로직은 estimate()를 재사용한다 (중복 구현 금지).
    - UNKNOWN (또는 추정 불가) → equipment_events에 MME 이벤트가 있으면
      그 요인 {code: event_type, name: MME 표시명, score: None,
      source: "mme"}, 없으면 {code: "COMPOUND", name: "복합원인",
      score: None, source: "compound"}.
    반환은 dict 또는 None이다."""
    if result == "PASS":
        return None
    if defect_type in cause_module.SUPPORTED_TYPES:
        try:
            est = cause_module.estimate(lot_id, defect_type)
        except ValueError:
            pass
        else:
            cands = est.get("candidates") or []
            if cands:
                top = cands[0]
                return {"code": top["code"], "name": top["name"],
                        "score": top["score"], "source": "estimate"}
    for event_type in event_types:
        if event_type in MME_FACTOR_NAMES:
            return {"code": event_type, "name": MME_FACTOR_NAMES[event_type],
                    "score": None, "source": "mme"}
    return {"code": "COMPOUND", "name": "복합원인", "score": None,
            "source": "compound"}


def _cause_estimates_for_page(conn, rows):
    """페이지 내 FAIL LOT의 원인 판정을 한 번에 조회한다.
    - MME 판정용 equipment_events를 lot_id IN 한 번으로 가져온다
      (행마다 쿼리하지 않음 — quality_defect_types 방식과 같은 패턴).
    - estimate()는 LOT별 특징 계산이 필요해 FAIL LOT마다 호출한다
      (추정 로직 재사용, 중복 구현 금지). pass_stats는 프로세스당 1회
      캐시된다. PASS 행은 None이라 호출하지 않는다.
    반환: {lot_id: cause_estimate dict 또는 None}."""
    fail_rows = [r for r in rows if r["result"] == "FAIL"]
    if not fail_rows:
        return {}
    ids = [r["lot_id"] for r in fail_rows]
    placeholders = ",".join("?" * len(ids))
    events: dict[str, list] = {}
    for e in conn.execute(
            "SELECT lot_id, event_type FROM equipment_events "
            f"WHERE lot_id IN ({placeholders}) ORDER BY ts", ids):
        events.setdefault(e["lot_id"], []).append(e["event_type"])
    return {r["lot_id"]: cause_estimate_for(
        r["lot_id"], r["result"], r["defect_type"],
        events.get(r["lot_id"], ())) for r in fail_rows}


def quality_defect_types(qrow, specs):
    """품질 패널 실측값(qrow)과 규격(specs)으로 품질 위반 유형을 유도한다.
    규격 이탈(spec_min/spec_max 위반)만 보고 경고 밴드(warn_min/warn_max)는
    제외한다. 임계값은 DB quality_specs 값을 그대로 쓴다 (새로 만들지 않음).
    specs는 lot_detail과 같은 형태: {test_item: {spec_min, spec_max, ...}}.
    psd_span·EDS·용량·grain·bet은 quality_specs에 규격이 없어 매핑에서
    제외한다. qrow가 없으면 빈 목록. 반환 순서는 PANEL_ORDER 순
    (d50 → fines → 잔류리튬 → 수분 → 혼합 → 자성)."""
    if qrow is None:
        return []

    def val(item):
        try:
            return qrow[item]
        except (KeyError, IndexError, TypeError):
            return None

    def below(item):
        s = specs.get(item)
        v = val(item)
        return (v is not None and s is not None
                and s.get("spec_min") is not None and v < s["spec_min"])

    def above(item):
        s = specs.get(item)
        v = val(item)
        return (v is not None and s is not None
                and s.get("spec_max") is not None and v > s["spec_max"])

    codes = []
    if below("d50_um"):
        codes.append("PSD_D50_LOW")
    if above("d50_um"):
        codes.append("PSD_D50_HIGH")
    if above("fines_pct"):
        codes.append("PSD_BET_FINES")
    if above("li2co3_ppm") or above("lioh_ppm"):
        codes.append("EXLI_HIGH")
    if above("moisture_ppm"):
        codes.append("MOISTURE_HIGH")
    if above("li_ni_mixing_pct") or below("xrd_i003_i104"):
        codes.append("XRD_CATION_MIXING")
    if above("fe_mag_ppb") or above("cu_ppb"):
        codes.append("MAGNETIC_FOREIGN_MATTER")
    return [{"code": c, "name": QUALITY_DEFECT_NAMES[c]} for c in codes]

app = FastAPI(title="불량 원인 추정 및 품질 예측 분석 API (슬라이스 1)")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173", "http://127.0.0.1:5173",  # 구 Vite 버전 (백업)
        "http://localhost:3000", "http://127.0.0.1:3000",  # Next.js 버전
    ],
    allow_methods=["GET", "POST"],
    # 슬라이스 1부터 모든 API 호출에 Authorization 헤더를 붙이는데,
    # 기본 허용 헤더에는 Authorization이 없어 프리플라이트가 400으로 떨어졌다.
    # (브라우저에서 "예측 폼 정보를 불러올 수 없습니다"로 드러남)
    allow_headers=["Authorization", "Content-Type"],
)


@app.get("/api/lots")
def list_lots(result: str | None = None,
              defect_type: str | None = None,
              limit: int = Query(50, ge=1, le=500),
              offset: int = Query(0, ge=0),
              user: dict = Depends(get_current_user)):
    where, params = [], []
    if result:
        where.append("result = ?")
        params.append(result)
    if defect_type:
        where.append("defect_type = ?")
        params.append(defect_type)
    clause = ("WHERE " + " AND ".join(where)) if where else ""
    with get_conn() as conn:
        total = conn.execute(
            f"SELECT COUNT(*) AS n FROM lots {clause}", params).fetchone()["n"]
        rows = conn.execute(
            f"""SELECT lot_id, product, started_at, ended_at, result, defect_type
                FROM lots {clause}
                ORDER BY started_at DESC LIMIT ? OFFSET ?""",
            params + [limit, offset]).fetchall()
        # 품질 위반 유형: /api/lots/unestimated과 같은 방식으로 한 번에 조회
        # (행마다 쿼리하지 않음). PASS 행도 계산해서 붙이고, 화면 표시 여부
        # (PASS는 "-")는 프론트엔드에서 정한다.
        specs = {r["test_item"]: {"spec_min": r["spec_min"],
                                  "spec_max": r["spec_max"]}
                 for r in conn.execute("SELECT * FROM quality_specs")}
        qrows = {}
        if rows:
            ids = [r["lot_id"] for r in rows]
            placeholders_q = ",".join("?" * len(ids))
            for qr in conn.execute(
                    f"SELECT * FROM quality_results WHERE lot_id IN ({placeholders_q})",
                    ids):
                qrows[qr["lot_id"]] = qr
        cause_map = _cause_estimates_for_page(conn, rows)
    return {"total": total,
            "items": [{**dict(r),
                       "defect_type_name": DEFECT_TYPE_NAMES.get(
                           r["defect_type"]),
                       "quality_defect_types": quality_defect_types(
                           qrows.get(r["lot_id"]), specs),
                       "cause_estimate": cause_map.get(r["lot_id"])}
                      for r in rows]}


@app.get("/api/lots/unestimated")
def unestimated_lots(limit: int = Query(50, ge=1, le=500),
                     offset: int = Query(0, ge=0),
                     user: dict = Depends(get_current_user)):
    """원인추정을 지원하지 않는 LOT 목록 (UNKNOWN 큐용). 오래된 순.
    주의: /api/lots/{lot_id}보다 먼저 등록해야 한다
    ('unestimated'가 lot_id로 잡히지 않게)."""
    supported = list(cause_module.SUPPORTED_TYPES)
    placeholders = ",".join("?" * len(supported))
    with get_conn() as conn:
        total = conn.execute(
            f"SELECT COUNT(*) AS n FROM lots WHERE defect_type NOT IN ({placeholders})",
            supported).fetchone()["n"]
        rows = conn.execute(
            f"""SELECT lot_id, defect_type, result, ended_at FROM lots
                WHERE defect_type NOT IN ({placeholders})
                ORDER BY ended_at ASC LIMIT ? OFFSET ?""",
            supported + [limit, offset]).fetchall()
        specs = {r["test_item"]: {"spec_min": r["spec_min"],
                                  "spec_max": r["spec_max"]}
                 for r in conn.execute("SELECT * FROM quality_specs")}
        qrows = {}
        if rows:
            ids = [r["lot_id"] for r in rows]
            placeholders_q = ",".join("?" * len(ids))
            for qr in conn.execute(
                    f"SELECT * FROM quality_results WHERE lot_id IN ({placeholders_q})",
                    ids):
                qrows[qr["lot_id"]] = qr
        cause_map = _cause_estimates_for_page(conn, rows)
    return {"total": total,
            "items": [{**dict(r),
                       "defect_type_name": DEFECT_TYPE_NAMES.get(
                           r["defect_type"]),
                       "quality_defect_types": quality_defect_types(
                           qrows.get(r["lot_id"]), specs),
                       "cause_estimate": cause_map.get(r["lot_id"])}
                      for r in rows]}


@app.get("/api/lots/{lot_id}")
def lot_detail(lot_id: str, user: dict = Depends(get_current_user)):
    with get_conn() as conn:
        lot = conn.execute(
            "SELECT * FROM lots WHERE lot_id = ?", (lot_id,)).fetchone()
        if lot is None:
            raise HTTPException(status_code=404, detail="lot not found")
        prow = conn.execute(
            "SELECT * FROM process_params WHERE lot_id = ?", (lot_id,)).fetchone()
        qrow = conn.execute(
            "SELECT * FROM quality_results WHERE lot_id = ?", (lot_id,)).fetchone()
        specs = {r["test_item"]: {"spec_min": r["spec_min"],
                                  "spec_max": r["spec_max"],
                                  "warn_min": r["warn_min"],
                                  "warn_max": r["warn_max"]}
                 for r in conn.execute("SELECT * FROM quality_specs")}
        events = conn.execute(
            """SELECT ts, equipment_id, event_type, code, message
               FROM equipment_events WHERE lot_id = ? ORDER BY ts""",
            (lot_id,)).fetchall()
    ordered = [{"test_item": k, "value": qrow[k],
                "spec_min": specs[k]["spec_min"],
                "spec_max": specs[k]["spec_max"],
                "warn_min": specs[k]["warn_min"],
                "warn_max": specs[k]["warn_max"]}
               for k in PANEL_ORDER if qrow is not None and qrow[k] is not None]
    if prow is None:
        hold = {"temp_avg": None, "temp_max": None, "o2_avg": None}
    else:
        temps = [prow[f"furnace_temp_z{z:02d}"] for z in range(15, 23)]
        o2s = [prow[f"o2_conc_z{z:02d}"] for z in range(15, 23)]
        hold = {"temp_avg": round(sum(temps) / len(temps), 1),
                "temp_max": round(max(temps), 1),
                "o2_avg": round(sum(o2s) / len(o2s), 1)}
    return {"lot": {**dict(lot),
                     "defect_type_name": DEFECT_TYPE_NAMES.get(
                         lot["defect_type"])},
            "quality": ordered,
            "quality_defect_types": quality_defect_types(qrow, specs),
            "cause_estimate": cause_estimate_for(
                lot["lot_id"], lot["result"], lot["defect_type"],
                [e["event_type"] for e in events]),
            "hold_zone": hold,
            "events": [dict(e) for e in events]}


@app.get("/api/lots/{lot_id}/cause")
def lot_cause(lot_id: str, user: dict = Depends(get_current_user)):
    """Phase 3 원인추정. 정답키는 읽지 않는다."""
    with get_conn() as conn:
        lot = conn.execute(
            "SELECT defect_type FROM lots WHERE lot_id = ?", (lot_id,)).fetchone()
        if lot is None:
            raise HTTPException(status_code=404, detail="lot not found")
    if lot["defect_type"] not in cause_module.SUPPORTED_TYPES:
        return {"lot_id": lot_id, "defect_type": lot["defect_type"],
                "supported": False,
                "message": "이 불량 유형은 아직 원인추정을 지원하지 않습니다."}
    return cause_module.estimate(lot_id, lot["defect_type"])


@app.get("/api/lots/{lot_id}/features")
def lot_features(lot_id: str, user: dict = Depends(get_current_user)):
    """한 LOT의 실측 집계 특징 26개 (/predict 자동 입력용 + 상세 페이지 공정 파라미터 표시용).
    원인추정과 같은 규칙: MES 데이터(process_params + lot_doe_settings)만 읽고
    품질 패널은 읽지 않는다.
    features: 기존 자동 입력용 원본 값 (키 그대로 유지).
    evidence: 특징별 LOT 값·PASS 평균·PASS 표준편차·z (|z| 내림차순).
    sets: DOE 설정값 12개."""
    with get_conn() as conn:
        try:
            features = cause_module.lot_features(conn, lot_id)
        except ValueError:
            raise HTTPException(status_code=404, detail="lot not found")
        doe = conn.execute(
            "SELECT * FROM lot_doe_settings WHERE lot_id = ?", (lot_id,)).fetchone()
    stats = cause_module.pass_stats()
    evidence = []
    for key, (label, unit, digits) in cause_module.FEATURES.items():
        mean, std = stats[key]
        z = (features[key] - mean) / std if std else 0.0
        evidence.append({"key": key, "feature": label, "unit": unit,
                         "lot_value": round(features[key], digits),
                         "pass_mean": round(mean, digits),
                         "pass_std": round(std, digits),
                         "z": round(z, 2)})
    evidence.sort(key=lambda e: abs(e["z"]), reverse=True)
    sets = {}
    if doe is not None:
        sets = {k: (round(doe[k], 3) if doe[k] is not None else None)
                for k in DOE_SET_KEYS}
    return {"lot_id": lot_id, "features": features,
            "evidence": evidence, "sets": sets}


# DOE 설정값 12개 (lot_doe_settings 컬럼 순서대로).
DOE_SET_KEYS = [
    "temp_offset", "o2_set", "li_ratio_set", "speed_factor", "feed_set",
    "mixer_set", "jm_pressure", "jm_feed", "jm_bed", "jm_rpm",
    "jm_airflow", "jm_time",
]


@app.get("/api/lots/{lot_id}/similar")
def similar_lots(lot_id: str, limit: int = Query(5, ge=1, le=20),
                 user: dict = Depends(get_current_user)):
    """가장 비슷한 LOT. 26개 특징을 PASS 기준 z-score로 바꾸고
    유클리드 거리로 잰다 (원인추정과 같은 정규화). 자기 자신은 제외한다."""
    import math
    keys = list(cause_module.FEATURES.keys())
    with get_conn() as conn:
        exists = conn.execute(
            "SELECT lot_id FROM lots WHERE lot_id = ?", (lot_id,)).fetchone()
        if exists is None:
            raise HTTPException(status_code=404, detail="lot not found")
        stats = cause_module.pass_stats()

        def zvec(feats):
            return [((feats[k] - stats[k][0]) / stats[k][1] if stats[k][1] else 0.0)
                    for k in keys]

        target_feats = cause_module.lot_features(conn, lot_id)
        target_z = zvec(target_feats)
        lots = conn.execute(
            "SELECT lot_id, result, defect_type FROM lots").fetchall()
        scored = []
        for row in lots:
            if row["lot_id"] == lot_id:
                continue
            feats = cause_module.lot_features(conn, row["lot_id"])
            z = zvec(feats)
            dist = math.sqrt(sum((a - b) ** 2 for a, b in zip(target_z, z)))
            diffs = sorted(
                ((abs(a - b), k, feats[k]) for k, a, b in zip(keys, target_z, z)),
                reverse=True)[:3]
            top_diffs = []
            for z_diff, k, similar_value in diffs:
                label, unit, digits = cause_module.FEATURES[k]
                top_diffs.append({
                    "feature": label, "unit": unit,
                    "target_value": round(target_feats[k], digits),
                    "similar_value": round(similar_value, digits),
                    "z_diff": round(z_diff, 2)})
            scored.append({
                "lot_id": row["lot_id"], "result": row["result"],
                "defect_type": row["defect_type"],
                "distance": round(dist, 3), "top_diffs": top_diffs})
    scored.sort(key=lambda s: s["distance"])
    return {"lot_id": lot_id, "similar": scored[:limit]}


@app.get("/api/spc")
def spc_chart(test_item: str = Query("d50_um"),
              limit: int = Query(2000, ge=1, le=2000),
              user: dict = Depends(get_current_user)):
    """개별값 관리도(I-chart). PASS LOT 평균이 중심선, 평균 ± 3σ가 관리한계다
    (원인추정의 기준선과 같은 잣대). 이탈 규칙 2가지: 관리한계 벗어남,
    중심선 같은 쪽에 8개 연속."""
    import statistics
    with get_conn() as conn:
        # PRAGMA는 SQLite 전용이라 MariaDB에서는 INFORMATION_SCHEMA로 조회한다.
        cols = {r["COLUMN_NAME"] for r in conn.execute(
            "SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS "
            "WHERE TABLE_SCHEMA = DATABASE() "
            "AND TABLE_NAME = 'quality_results'")}
        if test_item not in cols or test_item == "lot_id":
            raise HTTPException(status_code=400, detail="unknown test_item")
        spec = conn.execute(
            "SELECT spec_min, spec_max FROM quality_specs WHERE test_item = ?",
            (test_item,)).fetchone()
        rows = conn.execute(
            f"""SELECT l.lot_id, l.result, q.{test_item} AS value
                FROM lots l JOIN quality_results q ON l.lot_id = q.lot_id
                ORDER BY l.ended_at ASC LIMIT ?""",
            (limit,)).fetchall()
    pass_vals = [r["value"] for r in rows
                 if r["result"] == "PASS" and r["value"] is not None]
    center = statistics.mean(pass_vals)
    sd = statistics.stdev(pass_vals) if len(pass_vals) > 1 else 0.0
    ucl = center + 3 * sd
    lcl = center - 3 * sd
    points, violations = [], []
    run_side, run_count = 0, 0
    for i, r in enumerate(rows):
        value = r["value"]
        if value is None:
            continue
        rules = []
        if value > ucl or value < lcl:
            rules.append("beyond_3sigma")
        side = 1 if value > center else (-1 if value < center else 0)
        if side != 0 and side == run_side:
            run_count += 1
        elif side != 0:
            run_side, run_count = side, 1
        else:
            run_side, run_count = 0, 0
        if run_count == 8:
            rules.append("run_8")
        points.append({"lot_id": r["lot_id"], "index": i,
                       "value": value, "result": r["result"],
                       "out_of_control": bool(rules), "rules": rules})
        for rule in rules:
            violations.append({"lot_id": r["lot_id"], "index": i,
                               "value": value, "rule": rule})
    return {"test_item": test_item, "n": len(points),
            "center": round(center, 4), "ucl": round(ucl, 4),
            "lcl": round(lcl, 4),
            "spec_min": spec["spec_min"] if spec else None,
            "spec_max": spec["spec_max"] if spec else None,
            "points": points, "violations": violations}


# OOF·테스트 예측 파일은 첫 요청 때 한 번만 읽어 메모리에 둔다 (48,400행 규모).
_OOF_CACHE = None


def load_oof():
    """v13: OOF 예측(학습용 1,600건) + 테스트 1회 측정(400건)을 함께 읽는다.
    각 LOT의 예측 출처("oof" | "test")를 함께 기록한다. 반환:
    ({lot_id: {test_item: (predicted, source)}}, oof_meta)."""
    global _OOF_CACHE
    if _OOF_CACHE is None:
        import csv
        import json
        preds: dict[str, dict[str, tuple[float, str]]] = {}
        for source, name in (("oof", "predictions_oof_v13.csv"),
                             ("test", "predictions_test_v13.csv")):
            path = ROOT / "backend" / name
            if not path.exists():
                continue
            with open(path, encoding="utf-8") as f:
                for row in csv.DictReader(f):
                    preds.setdefault(row["lot_id"], {})[row["test_item"]] = (
                        float(row["predicted"]), source)
        with open(ROOT / "backend" / "predict_metrics_v13.json",
                  encoding="utf-8") as f:
            meta = json.load(f)
        _OOF_CACHE = (preds, meta)
    return _OOF_CACHE


def load_test_metrics():
    """테스트셋 1회 측정값. 없으면 빈 dict."""
    import json
    path = ROOT / "backend" / "test_metrics_v13.json"
    if not path.exists():
        return {}
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load_warning_metrics():
    """경고 재현율·정밀도. 없으면 빈 dict."""
    import json
    path = ROOT / "backend" / "warning_metrics_v13.json"
    if not path.exists():
        return {}
    with open(path, encoding="utf-8") as f:
        return json.load(f)


@app.get("/api/lots/{lot_id}/predict")
def lot_predict(lot_id: str, user: dict = Depends(get_current_user)):
    """랩 결과 사전 예측 (Phase 4 예측 모듈).
    v13: OOF 예측값은 학습용 1,600건(5-fold, 학습에 쓰이지 않은 모델),
    테스트 LOT은 1,600건으로 학습한 모델의 1회 측정값이다.
    prediction_source로 출처를 구분한다. 실제 랩 값과 함께 반환한다.
    정답키는 쓰지 않는다."""
    with get_conn() as conn:
        lot = conn.execute(
            "SELECT lot_id FROM lots WHERE lot_id = ?", (lot_id,)).fetchone()
        if lot is None:
            raise HTTPException(status_code=404, detail="lot not found")
        qrow = conn.execute(
            "SELECT * FROM quality_results WHERE lot_id = ?", (lot_id,)).fetchone()
    preds, meta = load_oof()
    lot_preds = preds.get(lot_id)
    if lot_preds is None:
        raise HTTPException(status_code=404, detail="predictions not found")
    pmeta = load_predict_meta()
    importances = pmeta.get("importances", {})
    items = []
    for item in PANEL_ORDER:
        if qrow is None or qrow[item] is None:
            continue
        m = meta["items"].get(item, {})
        pred_entry = lot_preds.get(item)
        pred = pred_entry[0] if pred_entry else None
        source = pred_entry[1] if pred_entry else None
        it = {"test_item": item, "predicted": pred,
              "prediction_source": source,
              "actual": qrow[item], "r2": m.get("r2"),
              "mae": m.get("mae"), "train_r2": m.get("train_r2"),
              "gap": m.get("gap"),
              "importances": importances.get(item, [])[:2]}
        if pred is not None:
            it.update(warning_for(item, pred, m.get("r2")))
        items.append(it)
    summary = {"ok": 0, "warn": 0, "alert": 0}
    for it in items:
        if "status" in it:
            summary[it["status"]] += 1
    return {"lot_id": lot_id, "model": meta["model"],
            "model_version": pmeta.get("model_version"),
            "mean_r2": meta["mean_r2"],
            "mean_r2_excl_fe_cu": meta["mean_r2_excl_fe_cu"],
            "mean_train_r2": meta.get("mean_train_r2"),
            "mean_train_r2_excl_fe_cu": meta.get("mean_train_r2_excl_fe_cu"),
            "note": meta["note"], "items": items, "summary": summary}


_PASS_QUALITY_STATS = None


def _pass_quality_stats():
    """PASS LOT의 품질 항목별 (평균, 표준편차) + 규격. 프로세스당 1회만 계산한다.
    SPC 관리도와 같은 잣대다 (중심선 = PASS 평균, 관리한계 = 평균 ± 3σ)."""
    global _PASS_QUALITY_STATS
    if _PASS_QUALITY_STATS is not None:
        return _PASS_QUALITY_STATS
    import statistics
    with get_conn() as conn:
        cols = ", ".join(f"q.{item}" for item in PANEL_ORDER)
        rows = conn.execute(
            f"""SELECT l.lot_id, {cols} FROM quality_results q
                JOIN lots l ON l.lot_id = q.lot_id
                WHERE l.result = 'PASS'""").fetchall()
        # v13: 테스트 분할이 있으면 학습용 PASS LOT으로만 계산한다
        # (원인추정 기준선과 같은 잣대).
        train_ids = cause_module.train_lot_ids(conn)
        if train_ids is not None:
            rows = [r for r in rows if r["lot_id"] in train_ids]
        specs = {r["test_item"]: (r["spec_min"], r["spec_max"],
                                  r["warn_min"], r["warn_max"])
                 for r in conn.execute("SELECT * FROM quality_specs")}
    stats = {}
    for item in PANEL_ORDER:
        vals = [r[item] for r in rows if r[item] is not None]
        stats[item] = (statistics.mean(vals),
                       statistics.stdev(vals) if len(vals) > 1 else 0.0)
    _PASS_QUALITY_STATS = (stats, specs)
    return _PASS_QUALITY_STATS


# 경고 규칙 (조합 (2), 2026-11-15 적용): R² 임계값 0.05 + d50 마진 규칙.
# v13까지 R² 임계값은 0.2였다. R²이 임계값 미만인 항목은 경고에서 제외하고,
# 예측 d50이 3.5~4.0을 벗어나면 LOT 경고다. ml/warning_metrics.py도
# 이 상수를 그대로 쓴다 (규칙이 두 곳에 생기지 않게).
# 조합 (2): LOT 경고는 alert(규격 이탈·|z|>6)만 센다. warn(약한 신호)은
# LOT 경고에서 제외한다 — warn까지 세면 헛경고가 많아 정확도가 0.663까지
# 떨어졌고, alert만 쓰면 정확도 0.816·정밀도 0.547이 된다 (재현율 0.605).
# per-item 판정(warning_for) 자체는 그대로 둔다 (warn 배지는 화면에 표시).
R2_EXCLUDE_THRESHOLD = 0.05
D50_MARGIN_LOW = 3.5
D50_MARGIN_HIGH = 4.0


def warning_for(item, predicted, r2):
    """예측값의 경고 판정. 3σ·6σ·규격 3단계 + 규격 경고 밴드 (v11).
    판정은 예측값에 대해서만 한다. 우선순위: 규격(fail) 밖 → alert,
    경고 밴드 밖 → warn, |z|>6 → alert, |z|>3 → warn, 그 외 ok.
    low_confidence: R²이 임계값 미만이면 신뢰도 낮음 (조합 (1) 기준 0.05)."""
    stats, specs = _pass_quality_stats()
    mean, sd = stats[item]
    spec_min, spec_max, warn_min, warn_max = specs.get(
        item, (None, None, None, None))
    z = (predicted - mean) / sd if sd else 0.0
    # 사유는 SPC 말로 쓴다. "3σ/6σ 초과"로 쓰면 식스시그마 수준(6σ가 더 좋은 것)과
    # 헷갈린다 (2026-11-06 사용자 지적). 3σ 선은 SPC 관리한계와 같은 값이다.
    if spec_min is not None and predicted < spec_min:
        status, reason = "alert", "규격 하한 이탈 예상"
    elif spec_max is not None and predicted > spec_max:
        status, reason = "alert", "규격 상한 이탈 예상"
    elif warn_min is not None and predicted < warn_min:
        status, reason = "warn", "규격 경고 하한 이탈 예상"
    elif warn_max is not None and predicted > warn_max:
        status, reason = "warn", "규격 경고 상한 이탈 예상"
    elif abs(z) > 6:
        status, reason = "alert", "관리한계 2배 초과"
    elif abs(z) > 3:
        status, reason = "warn", "관리한계 이탈"
    else:
        status, reason = "ok", None
    return {"status": status, "z": round(z, 2), "target": round(mean, 4),
            "sigma": round(sd, 4), "spec_min": spec_min,
            "spec_max": spec_max, "warn_min": warn_min,
            "warn_max": warn_max, "reason": reason,
            "low_confidence": r2 is not None and r2 < R2_EXCLUDE_THRESHOLD}


_PREDICT_CACHE = None
_PREDICT_META_CACHE = None


def load_predict_models():
    """데이터 예측 페이지용 전체 학습 모델 (lazy load).
    scikit-learn이 없어도 다른 API는 동작한다 — 예측 호출 때만 503을 낸다."""
    global _PREDICT_CACHE
    if _PREDICT_CACHE is None:
        import pickle
        try:
            with open(ROOT / "backend" / "predict_models.pkl", "rb") as f:
                _PREDICT_CACHE = pickle.load(f)
        except FileNotFoundError:
            raise HTTPException(
                status_code=503,
                detail="예측 모델 파일이 없습니다. "
                       "ml/train_predict_full.py를 먼저 실행하세요.")
        except ImportError:
            raise HTTPException(
                status_code=503,
                detail="scikit-learn이 설치되지 않았습니다. "
                       "pip install scikit-learn 후 다시 시도하세요.")
    return _PREDICT_CACHE


def load_predict_meta():
    global _PREDICT_META_CACHE
    if _PREDICT_META_CACHE is None:
        import json
        with open(ROOT / "backend" / "predict_meta.json",
                  encoding="utf-8") as f:
            _PREDICT_META_CACHE = json.load(f)
    return _PREDICT_META_CACHE


@app.get("/api/predict/meta")
def predict_meta(user: dict = Depends(get_current_user)):
    """예측 폼용: 특징 목록(라벨·단위·PASS 평균 기본값·학습 범위) + 항목별 신뢰도."""
    stats = cause_module.pass_stats()
    meta = load_predict_meta()
    features = []
    for key, (label, unit, _digits) in cause_module.FEATURES.items():
        mean, _std = stats[key]
        rng = meta["feature_ranges"][key]
        features.append({"key": key, "label": label, "unit": unit,
                         "default": round(mean, 4),
                         "min": rng["min"], "max": rng["max"]})
    items = [{"test_item": it, "r2": v["r2"], "mae": v["mae"],
              "train_r2": v.get("train_r2"), "gap": v.get("gap"),
              "importances": meta.get("importances", {}).get(it, [])[:2]}
             for it, v in meta["items"].items()]
    return {"model": meta["model"], "features": features,
            "items": items, "note": meta["note"],
            "model_version": meta.get("model_version"),
            "importances_mean_top5": meta.get("importances_mean_top5", []),
            "importances_note": "특성 중요도는 MDI(불순도 감소) 기준이다. "
                                "연속형·분할이 많은 특성에 유리하게 나올 수 "
                                "있어 순위는 참고용이다."}


class PredictRequest(BaseModel):
    features: dict[str, float] = {}


@app.post("/api/predict")
def predict_custom(req: PredictRequest,
                   user: dict = Depends(require_role("OPERATOR", "ADMIN"))):
    """사용자 입력 실측 집계값 → 품질 20개 항목 예측.
    빠진 특징은 PASS LOT 평균으로 채우고, 학습 범위를 벗어난 입력은 경고한다."""
    import numpy as np

    artifact = load_predict_models()
    meta = load_predict_meta()
    stats = cause_module.pass_stats()
    values = {}
    warnings = []
    for key in artifact["feature_keys"]:
        if key in req.features:
            v = req.features[key]
            rng = meta["feature_ranges"][key]
            if v < rng["min"] or v > rng["max"]:
                label = cause_module.FEATURES[key][0]
                warnings.append(
                    f"{label}({key}) 입력값 {v}이 학습 범위 "
                    f"({rng['min']}~{rng['max']})를 벗어났습니다. "
                    "범위 밖에서는 예측이 평평해질 수 있습니다.")
            values[key] = v
        else:
            values[key] = stats[key][0]
    X = np.array([[values[k] for k in artifact["feature_keys"]]])
    X_scaled = artifact["scaler"].transform(X)
    items = []
    for item in artifact["targets"]:
        pred = float(artifact["models"][item].predict(X_scaled)[0])
        m = meta["items"].get(item, {})
        it = {"test_item": item, "predicted": round(pred, 4),
              "r2": m.get("r2"), "mae": m.get("mae"),
              "train_r2": m.get("train_r2"), "gap": m.get("gap"),
              "importances": meta.get("importances", {}).get(item, [])[:2]}
        it.update(warning_for(item, pred, m.get("r2")))
        items.append(it)
    summary = {"ok": 0, "warn": 0, "alert": 0}
    for it in items:
        summary[it["status"]] += 1
    return {"model": meta["model"], "items": items, "warnings": warnings,
            "summary": summary}


# ---------------------------------------------------------------------------
# v13 MLOps — 모델 모니터링 + 재학습 (예측 RF만 대상)
# 트리거는 수동 ADMIN 버튼. 학습은 FastAPI, 제어/이력/감사는 Spring.
# 교체 전 OOF 게이트: 새 모델의 OOF 평균 R²(Fe/Cu 제외)과 테스트 평균 R²이
# 기존보다 0.02 이상 떨어지면 교체 거부. 버전은 v13.0부터 minor +1.
# ---------------------------------------------------------------------------
import shutil
import threading
import uuid

MODEL_VERSION_FILES = ["predict_models.pkl", "predict_meta.json",
                       "predict_metrics_v13.json", "test_metrics_v13.json",
                       "predictions_oof_v13.csv", "predictions_test_v13.csv",
                       "warning_metrics_v13.json"]
MODEL_VERSIONS_DIR = ROOT / "backend" / "model_versions"
RETRAIN_GATE_TOLERANCE = 0.02
_retrain_jobs: dict[str, dict] = {}


def _current_model_version():
    return load_predict_meta().get("model_version", "v13.0")


def _bump_version(version):
    base, _, minor = version.partition(".")
    try:
        return f"{base}.{int(minor) + 1}"
    except ValueError:
        return version + ".1"


def _clear_model_caches():
    global _PREDICT_CACHE, _PREDICT_META_CACHE, _OOF_CACHE
    _PREDICT_CACHE = None
    _PREDICT_META_CACHE = None
    _OOF_CACHE = None


def _gate_passes(new_oof_excl, old_oof_excl, new_test_excl, old_test_excl):
    """OOF 게이트: 새 모델의 OOF·테스트 평균 R²(Fe/Cu 제외)이 기존보다
    RETRAIN_GATE_TOLERANCE(0.02) 이상 떨어지면 교체 거부."""
    return (new_oof_excl >= old_oof_excl - RETRAIN_GATE_TOLERANCE
            and new_test_excl >= old_test_excl - RETRAIN_GATE_TOLERANCE)


def _run_retrain(job_id):
    """재학습 스레드. OOF + 테스트 평가 → 게이트 → 교체/거부.
    FastAPI 메모리 한정의 잡 상태라 재시작 시 소실된다.
    durable 기록은 Spring model_version 테이블이 맡는다."""
    from ml import model_pipeline as mp
    from ml.train_predict_full import build_serving_model
    import json
    import numpy as np
    job = _retrain_jobs[job_id]
    try:
        config = mp.selected_config()
        old_oof = json.loads((ROOT / "backend" / "predict_metrics_v13.json")
                             .read_text(encoding="utf-8"))
        old_test = load_test_metrics()
        new_version = _bump_version(_current_model_version())
        job["new_version"] = new_version

        with get_conn() as conn:
            train_ids, test_ids = mp.load_split()
            _tr, X_tr, y_tr, results_tr, _d = mp.load_data(conn, train_ids)
            oof = mp.run_oof(X_tr, y_tr, results_tr, config)
            scaler, models, train_r2 = mp.train_full(X_tr, y_tr, config)
            _te, X_te, y_te, _r, _d2 = mp.load_data(conn, test_ids)
            test_preds = mp.predict_with(models, scaler, X_te)
        oof_m = mp.item_metrics(y_tr, oof)
        test_m = mp.item_metrics(y_te, test_preds)

        # 게이트: 새 OOF·테스트 평균 R²(Fe/Cu 제외)이 기존보다 0.02 이상
        # 떨어지면 교체 거부.
        gate_oof = (oof_m["mean_r2_excl_fe_cu"]
                    >= old_oof["mean_r2_excl_fe_cu"] - RETRAIN_GATE_TOLERANCE)
        gate_test = (test_m["mean_r2_excl_fe_cu"]
                     >= old_test.get("mean_r2_excl_fe_cu", 0)
                     - RETRAIN_GATE_TOLERANCE)
        gate_ok = _gate_passes(oof_m["mean_r2_excl_fe_cu"],
                               old_oof["mean_r2_excl_fe_cu"],
                               test_m["mean_r2_excl_fe_cu"],
                               old_test.get("mean_r2_excl_fe_cu", 0))
        job["gate"] = {
            "oof_excl": oof_m["mean_r2_excl_fe_cu"],
            "oof_excl_old": old_oof["mean_r2_excl_fe_cu"],
            "test_excl": test_m["mean_r2_excl_fe_cu"],
            "test_excl_old": old_test.get("mean_r2_excl_fe_cu"),
            "passed": gate_ok,
        }
        if not gate_ok:
            # 거부: 후보 pkl은 남기고 현행 모델은 유지한다.
            with get_conn() as conn:
                build_serving_model(new_version, config, conn)
            cand = ROOT / "backend" / \
                f"predict_models_candidate_{new_version}.pkl"
            shutil.move(ROOT / "backend" / "predict_models.pkl", cand)
            # build_serving_model이 predict_meta.json을 새 버전으로 덮었으니
            # 현행 메타를 복원한다.
            _clear_model_caches()
            job["status"] = "REJECTED"
            job["message"] = (f"게이트 거부 (OOF {gate_oof}, "
                              f"테스트 {gate_test}). 후보 pkl은 "
                              f"{cand.name}으로 보존, 현행 모델 유지.")
            return

        # 통과: 현행 파일을 백업한 뒤 새 파일로 교체한다.
        current = _current_model_version()
        backup_dir = MODEL_VERSIONS_DIR / current
        backup_dir.mkdir(parents=True, exist_ok=True)
        for name in MODEL_VERSION_FILES:
            src = ROOT / "backend" / name
            if src.exists():
                shutil.copy2(src, backup_dir / name)
        # 새 OOF·테스트 예측/메트릭 파일을 쓴다.
        import pandas as pd
        rows = []
        for i, lot in enumerate(train_ids):
            for j, item in enumerate(mp.TARGETS):
                rows.append({"lot_id": lot, "test_item": item,
                             "predicted": round(float(oof[i, j]), 4)})
        pd.DataFrame(rows).to_csv(
            ROOT / "backend" / "predictions_oof_v13.csv", index=False)
        rows = []
        for i, lot in enumerate(test_ids):
            for j, item in enumerate(mp.TARGETS):
                rows.append({"lot_id": lot, "test_item": item,
                             "predicted": round(float(test_preds[i, j]), 4)})
        pd.DataFrame(rows).to_csv(
            ROOT / "backend" / "predictions_test_v13.csv", index=False)
        items = {}
        for item in mp.TARGETS:
            items[item] = {
                "r2": oof_m["items"][item]["r2"],
                "mae": oof_m["items"][item]["mae"],
                "train_r2": train_r2[item],
                "gap": round(train_r2[item] - oof_m["items"][item]["r2"], 3),
            }
        mean_train = float(np.mean([v["train_r2"] for v in items.values()]))
        mean_train_excl = float(np.mean(
            [v["train_r2"] for k, v in items.items()
             if k not in mp.CIRCULAR]))
        (ROOT / "backend" / "predict_metrics_v13.json").write_text(
            json.dumps({
                "model": old_oof["model"],
                "inputs": old_oof["inputs"],
                "mean_r2": oof_m["mean_r2"],
                "mean_r2_excl_fe_cu": oof_m["mean_r2_excl_fe_cu"],
                "mean_train_r2": round(mean_train, 3),
                "mean_train_r2_excl_fe_cu": round(mean_train_excl, 3),
                "note": old_oof["note"], "items": items},
                ensure_ascii=False, indent=2), encoding="utf-8")
        (ROOT / "backend" / "test_metrics_v13.json").write_text(
            json.dumps({
                "model": "RandomForest 항목별 (재학습, 학습용 1,600건 → "
                         "테스트 400건 1회 평가)",
                "inputs": old_oof["inputs"],
                "mean_r2": test_m["mean_r2"],
                "mean_r2_excl_fe_cu": test_m["mean_r2_excl_fe_cu"],
                "mean_mae": test_m["mean_mae"],
                "note": old_test.get("note", ""), "items": test_m["items"]},
                ensure_ascii=False, indent=2), encoding="utf-8")
        with get_conn() as conn:
            build_serving_model(new_version, config, conn)
        _clear_model_caches()
        job["status"] = "APPROVED"
        job["message"] = (f"게이트 통과. 모델 {current} → {new_version}로 "
                          f"교체 완료. 이전 버전은 model_versions/{current}/"
                          f"에 백업.")
    except Exception as e:  # noqa: BLE001 — 잡 상태를 FAILED로 남긴다
        job["status"] = "FAILED"
        job["message"] = f"재학습 실패: {e}"


@app.get("/api/model/metrics")
def model_metrics(user: dict = Depends(get_current_user)):
    """모델 성능 요약: OOF(학습용 1,600건) + 테스트 1회 측정 + 경고 지표."""
    _preds, oof_meta = load_oof()
    return {"model_version": _current_model_version(),
            "oof": {"mean_r2": oof_meta["mean_r2"],
                    "mean_r2_excl_fe_cu": oof_meta["mean_r2_excl_fe_cu"],
                    "mean_train_r2": oof_meta.get("mean_train_r2"),
                    "mean_train_r2_excl_fe_cu":
                        oof_meta.get("mean_train_r2_excl_fe_cu"),
                    "items": oof_meta["items"]},
            "test": load_test_metrics(),
            "warnings": load_warning_metrics()}


@app.get("/api/model/warnings")
def model_warnings(user: dict = Depends(get_current_user)):
    """경고 재현율·정밀도·거짓 경고율 (OOF-학습용 + 테스트)."""
    return load_warning_metrics()


@app.get("/api/model/monitoring")
def model_monitoring(user: dict = Depends(get_current_user)):
    """모니터링: 최근 LOT 100건 드리프트(학습 범위 밖 비율),
    예측 커버리지, OOF 경고율. 정적 가상 데이터라 드리프트는
    0에 가깝게 나올 수밖에 없다 — "동작" 검증이 목적이다."""
    meta = load_predict_meta()
    ranges = meta["feature_ranges"]
    with get_conn() as conn:
        recent = conn.execute(
            """SELECT lot_id FROM lots ORDER BY ended_at DESC LIMIT 100"""
        ).fetchall()
        total_row = conn.execute(
            """SELECT COUNT(*) AS total,
                      SUM(result = 'PASS') AS passed,
                      SUM(result = 'FAIL') AS failed FROM lots""").fetchone()
        by_defect = conn.execute(
            """SELECT defect_type, COUNT(*) AS count FROM lots
               WHERE result = 'FAIL' GROUP BY defect_type""").fetchall()
    return _monitoring_body(meta, ranges, recent, total_row, by_defect)


def _monitoring_body(meta, ranges, recent, total_row, by_defect):
    """모니터링 본문 계산. lot_features는 cause 모듈이 환경변수로 정한
    DB(MariaDB)를 직접 열어서 계산한다."""
    drift_counts = {k: 0 for k in ranges}
    for r in recent:
        feats = _lot_features_direct(r["lot_id"])
        for key, rng in ranges.items():
            if feats[key] < rng["min"] or feats[key] > rng["max"]:
                drift_counts[key] += 1
    n_recent = len(recent)
    drift_top = sorted(
        ((k, v) for k, v in drift_counts.items() if v > 0),
        key=lambda kv: -kv[1])[:5]
    out_ratio = (sum(drift_counts.values())
                 / max(1, n_recent * len(ranges)))
    total = int(total_row["total"])
    failed = int(total_row["failed"])
    estimated = sum(r["count"] for r in by_defect
                    if r["defect_type"] in cause_module.SUPPORTED_TYPES)
    # OOF 경고율: 학습용 LOT 예측값에 경고 규칙을 적용한다.
    preds, oof_meta = load_oof()
    warned = 0
    warned_fail = 0
    n_oof = 0
    with get_conn() as conn:
        results = {r["lot_id"]: r["result"] for r in conn.execute(
            "SELECT lot_id, result FROM lots")}
    for lot_id, lot_preds in preds.items():
        if all(s == "test" for _p, s in lot_preds.values()):
            continue  # 테스트 LOT은 OOF 경고율에서 제외
        n_oof += 1
        is_warn = False
        for item, (pred, _s) in lot_preds.items():
            r2 = oof_meta["items"].get(item, {}).get("r2")
            if r2 is not None and r2 < R2_EXCLUDE_THRESHOLD:
                continue
            if warning_for(item, pred, r2)["status"] == "alert":
                is_warn = True
                break
        if not is_warn:
            # d50 마진 규칙 (조합 (2)에서도 유지): 예측 d50이 3.5~4.0 밖이면 경고.
            d50_entry = lot_preds.get("d50_um")
            d50_pred = d50_entry[0] if d50_entry else None
            if d50_pred is not None and (
                    d50_pred > D50_MARGIN_HIGH or d50_pred < D50_MARGIN_LOW):
                is_warn = True
        if is_warn:
            warned += 1
            if results.get(lot_id) == "FAIL":
                warned_fail += 1
    return {
        "model_version": meta.get("model_version"),
        "recent_lots": n_recent,
        "drift": {"out_of_range_ratio": round(out_ratio, 4),
                  "top_features": [{"feature": k, "count": v,
                                    "rate": round(v / max(1, n_recent), 3)}
                                   for k, v in drift_top]},
        "coverage": {"total": total, "failed": failed,
                     "estimated": estimated,
                     "coverage_rate": round(100.0 * estimated / failed, 1)
                                      if failed else 0},
        "warning_rate_oof": {"warned_lots": warned, "n": n_oof,
                             "rate": round(warned / max(1, n_oof), 3),
                             "warned_fail": warned_fail},
        "oof_mean_r2_excl_fe_cu": oof_meta["mean_r2_excl_fe_cu"],
        "test_mean_r2_excl_fe_cu":
            load_test_metrics().get("mean_r2_excl_fe_cu"),
    }


def _lot_features_direct(lot_id):
    """cause.lot_features는 conn을 받아 DB를 조회한다. FastAPI에서는
    MariaDB 연결을 열어 넘긴다."""
    with get_conn() as conn:
        return cause_module.lot_features(conn, lot_id)


@app.get("/api/model/versions")
def model_versions(user: dict = Depends(get_current_user)):
    """모델 버전 목록: 현행 + 백업된 이전 버전."""
    versions = []
    if MODEL_VERSIONS_DIR.exists():
        versions = sorted(p.name for p in MODEL_VERSIONS_DIR.iterdir()
                          if p.is_dir())
    return {"current": _current_model_version(), "backups": versions}


class RetrainRequest(BaseModel):
    note: str = ""


@app.post("/api/model/retrain", status_code=202)
def model_retrain(req: RetrainRequest,
                  user: dict = Depends(require_role("ADMIN"))):
    """재학습 트리거 (ADMIN 수동). 백그라운드 스레드로 실행하고
    즉시 202 {job_id, status: RUNNING}을 돌려준다.
    Spring이 이 job_id로 상태를 폴링해 model_version 이력을 남긴다."""
    job_id = str(uuid.uuid4())
    _retrain_jobs[job_id] = {"job_id": job_id, "status": "RUNNING",
                             "note": req.note, "gate": None,
                             "new_version": None, "message": ""}
    t = threading.Thread(target=_run_retrain, args=(job_id,), daemon=True)
    t.start()
    return {"job_id": job_id, "status": "RUNNING"}


@app.get("/api/model/retrain/{job_id}")
def model_retrain_status(job_id: str,
                         user: dict = Depends(get_current_user)):
    job = _retrain_jobs.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    return job


class RollbackRequest(BaseModel):
    version: str


@app.post("/api/model/rollback")
def model_rollback(req: RollbackRequest,
                   user: dict = Depends(require_role("ADMIN"))):
    """이전 버전으로 롤백 (ADMIN). 백업 디렉토리의 파일을 현행으로 복원한다."""
    backup_dir = MODEL_VERSIONS_DIR / req.version
    if not backup_dir.is_dir():
        raise HTTPException(status_code=404, detail="version not found")
    for name in MODEL_VERSION_FILES:
        src = backup_dir / name
        if src.exists():
            shutil.copy2(src, ROOT / "backend" / name)
    _clear_model_caches()
    return {"current": _current_model_version(),
            "message": f"{req.version}로 롤백 완료"}


@app.get("/api/stats")
def stats(user: dict = Depends(get_current_user)):
    with get_conn() as conn:
        row = conn.execute(
            """SELECT COUNT(*) AS total,
                      SUM(result = 'PASS') AS passed,
                      SUM(result = 'FAIL') AS failed FROM lots""").fetchone()
        # SUM()은 MariaDB에서 Decimal로 나오니 int로 바꾼다.
        total, passed, failed = int(row["total"]), int(row["passed"]), int(row["failed"])
        by_defect = conn.execute(
            """SELECT defect_type, COUNT(*) AS count FROM lots
               WHERE result = 'FAIL' GROUP BY defect_type
               ORDER BY count DESC""").fetchall()
    by_defect = [dict(r) for r in by_defect]
    fail_rate = round(100.0 * failed / total, 1) if total else 0
    # 품질 현황 지표: 정답키를 쓰지 않고 lots 집계만으로 계산한다.
    # UNKNOWN은 불량 유형이 아니라 원인 미특정이라 최다 유형에서 제외한다.
    top = next((r for r in by_defect if r["defect_type"] != "UNKNOWN"), None)
    estimated = sum(r["count"] for r in by_defect
                    if r["defect_type"] in cause_module.SUPPORTED_TYPES)
    return {"total": total, "pass": passed, "fail": failed,
            "fail_rate": fail_rate,
            "yield_rate": round(100.0 - fail_rate, 1),
            "top_defect": top,
            "top_defect_share": round(100.0 * top["count"] / failed, 1)
                                if top and failed else 0,
            "estimated": estimated,
            "unestimated": failed - estimated,
            "coverage": round(100.0 * estimated / failed, 1) if failed else 0,
            "by_defect": by_defect}


# --- RAG: 양극재 Q&A (가벼운 방식, 벡터 DB 없음) ---
# 인덱스(data/rag_index.json) + Ollama(bge-m3 임베딩·exaone3.5:2.4b 생성).
# 문서가 바뀌면 scripts/build_rag_index.py로 인덱스를 다시 만든다.

class RagAskRequest(BaseModel):
    question: str = ""


@app.get("/api/rag/documents")
def rag_documents(user: dict = Depends(get_current_user)):
    """인덱스된 문서 목록 (문서 제목·출처·청크 수). Ollama 호출 없음."""
    try:
        docs = rag_module.list_documents()
    except rag_module.RagUnavailable as e:
        raise HTTPException(status_code=503, detail=str(e))
    return {"documents": docs}


@app.post("/api/rag/ask")
def rag_ask(req: RagAskRequest,
            user: dict = Depends(get_current_user)):
    """양극재 질문 → 검색(top-3) → Ollama 생성. 답 + 출처를 반환한다.
    질문은 로그인한 누구나 할 수 있다 (읽기 전용)."""
    question = (req.question or "").strip()
    if not question:
        raise HTTPException(status_code=400, detail="질문을 입력하세요")
    if len(question) > 500:
        raise HTTPException(status_code=400, detail="질문은 500자 이내로 입력하세요")
    try:
        result = rag_module.ask(question)
    except rag_module.RagUnavailable as e:
        raise HTTPException(status_code=503, detail=str(e))
    return result
