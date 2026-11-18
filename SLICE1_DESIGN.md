# 슬라이스 1 설계 — LOT 조회 한 줄기 (API → 화면)

> **슬라이스 1 (v8 기준) 기록 — 현재 상태는 ARCHITECTURE.md §33 이후·RUN_ON_PC.md 참조**

> 목적: 코드 작성 전에 첫 조각의 계약(인터페이스)을 먼저 고정한다.
> 큰 설계는 `ARCHITECTURE.md`에 이미 있다 (§4 스키마, §8 API 표, §9 화면).
> 테이블 관계도는 `ERD.html` (브라우저로 열면 그림으로 보인다).
> 이 문서는 그중 첫 번째로 만들 조각의 세부 계약만 정한다.
> 범위: LOT 목록·상세 조회가 API부터 화면까지 실제로 동작하는 것.
> 범위 외: Phase 3 분석, 이상 패턴 라이브러리, 알람, 인증 (다음 조각).

## 1. 기술 스택 (결정済)

- API: FastAPI (Python) — Phase 3 ML 코드와 같은 스택
- 화면: React + Recharts (Vite)
- DB: 이 환경에서는 SQLite 사본(`mes_quality.db`), 나중에 MariaDB로 접속 정보만 교체
- 실행 순서: API 서버를 먼저 띄우고, 화면은 그 API를 호출한다 (가짜 데이터 없음)

## 2. API 계약

### GET /api/lots — LOT 목록
- 쿼리: `result` (PASS / FAIL, 선택), `defect_type` (선택),
  `limit` (기본 50), `offset` (기본 0)
- 정렬: `started_at` 내림차순 (최신 LOT부터)
- 응답:
```json
{
  "total": 500,
  "items": [
    {
      "lot_id": "LOT-0170",
      "product": "NCM811",
      "started_at": "2026-01-06 10:00:00",
      "ended_at": "2026-01-06 11:36:00",
      "result": "FAIL",
      "defect_type": "XRD_GRAIN_SIZE_UP"
    }
  ]
}
```

### GET /api/lots/{lot_id} — LOT 상세
- 응답: LOT 기본 정보 + 품질 패널 + 유지존 요약 + 이벤트 목록
```json
{
  "lot": { "lot_id": "LOT-0170", "result": "FAIL",
           "defect_type": "XRD_GRAIN_SIZE_UP",
           "started_at": "…", "ended_at": "…" },
  "quality": [
    { "test_item": "d50_um", "value": 3.8,
      "spec_min": 3.4, "spec_max": 4.2 }
  ],
  "hold_zone": { "temp_avg": 903.7, "temp_max": 910.2, "o2_avg": 91.5 },
  "events": [
    { "ts": "…", "equipment_id": "FURNACE", "code": "O2-SUPPLY-LOW",
      "message": "산소 공급 저하 알람" }
  ]
}
```
- 품질 패널은 `quality_panel_wide` 뷰를 long 형태로 되돌려 제공한다.
- 없는 lot_id → 404 + `{ "detail": "lot not found" }`
- **정답키(answer_key)는 어떤 API로도 노출하지 않는다** (누수 방지).

### GET /api/stats — KPI 화면용 집계 (작은 추가 1개)
- 응답: `{ "total": 500, "pass": 377, "fail": 123,
  "fail_rate": 24.6, "by_defect": [{ "defect_type": "…", "count": 31 }] }`

## 3. 화면 구성

| 화면 | 보여줄 것 | 데이터 출처 |
|---|---|---|
| KPI (홈) | 전체 LOT 수, 불량률, 불량 유형별 건수 | GET /api/stats |
| LOT 목록 | 필터(result) + 표(lot_id, 기간, 결과, 불량 유형), 클릭 시 상세 이동 | GET /api/lots |
| LOT 상세 | 기본 정보, 품질 패널 표(항목/값/규격), 유지존 요약, 이벤트 목록 | GET /api/lots/{id} |

## 4. Ex-Li 처리 (결정 대기 중인 항목의 임시 규칙)
- Ex-Li 문턱(3구간 플래그안)은 아직 사용자 결정 전이므로,
  상세 화면에서는 **값과 규격선만 표시하고 판정 색상은 붙이지 않는다.**
- 최종 판정 표시는 PASS/FAIL로만 한다. 문턱이 정해지면 플래그 열을 추가한다.

## 5. 검증 기준 (이 조각의 완료 조건)
1. API 3개가 실제 DB 데이터로 응답한다 (curl로 확인).
2. 화면 3개가 가짜 데이터 없이 API 응답으로 렌더링된다.
3. LOT 목록에서 LOT 하나를 눌렀을 때 그 LOT의 상세·품질 패널이 뜬다.
4. 정답키 관련 정보가 화면·API 응답 어디에도 노출되지 않는다.

## 6. 실행 방법 (2026-11-03 확인 — 슬라이스 1 완료, Next.js 이전 완료)
- API: 프로젝트 루트에서 `.venv/bin/python -m uvicorn backend.app:app --port 8000`
  (문서: http://127.0.0.1:8000/docs)
- 화면: `frontend/`에서 `npm run dev -- --port 3000 --hostname 127.0.0.1`
  → http://127.0.0.1:3000 (호스트 미지정 시 IPv6에만 붙어 127.0.0.1로 안 열림)
- 스택 변경 이력: 처음엔 Vite + React로 만들었으나, 사용자가 주로 Next.js로 배웠다고
  확인돼 2026-11-03 Next.js 16.4.4(App Router, TypeScript)로 이전. 구 Vite 버전은
  `frontend-vite-backup/`에 보관. FastAPI 백엔드·API 계약은 그대로, CORS에 3000번 추가.
  구조: `app/`(page·layout·lots/[id]) + `components/`(Kpi·LotList·LotDetail)
  + `lib/api.ts`, Recharts는 "use client" 컴포넌트에서만 사용.
- Next 16 주의점: 상세 페이지(`/lots/[id]`)는 빌드 시 프리렌더가 안 돼
  `export const instant = false`로 요청마다 렌더링한다.
  (구 방식 `dynamic = "force-dynamic"`은 cacheComponents와 충돌해 빌드 실패)
- 검증 완료: stats 500/377/123·불량률 24.6%, LOT-0170 상세, 없는 LOT 404,
  화면 빌드 및 개발 서버 200 응답 확인. VM 교체 시 서버 프로세스는 사라지므로
  위 두 명령어로 다시 띄운다.
