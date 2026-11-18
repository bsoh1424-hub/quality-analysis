# MES 기반 불량 원인 분석 시스템 — 아키텍처

> **현재 상태 (2026-11-13, v13)** — 이 문서는 2026-10-16~11-11 연대기 로그다.
> 아래 §1~§38의 숫자는 당시 기록이라 최신값과 다를 수 있다. 최신값은 여기:
> LOT 2,000건 (PASS 1,748 / FAIL 252), 원인추정 197/197 (추정 가능 LOT 기준,
> UNKNOWN 55건, 커버리지 78.2%), 예측 OOF R² 0.410 · 테스트 R² 0.390,
> 경고 정확도 OOF 0.911 / 테스트 0.885, pytest 68/68,
> RAG 문서 5개·청크 164개, 재평가 v3 검색 8/8·키워드 8/8·거절 2/2,
> 채팅 타임아웃 600초. 아키텍처: Next.js 16 + FastAPI + Spring Boot 4 + MariaDB.
> 데이터는 가상(시뮬레이션)이며 실라인 데이터가 아니다. 상세는 §39 참조.

> 작성일: 2026-10-16
> 목적: 공정 종료 후 불량이 확정된 LOT에 대해, 그 LOT이 생산되던 당시 구간의
> 설비 MES 데이터를 확보해 설비 이상이 있었는지를 사후 감지하는 시스템.
> 감지된 이상 패턴을 축적해, 유사한 설비 이상이 재발하면 빠르게 감지·조치함으로써
> 대량 불량 생산을 막고 수율을 높이는 것이 최종 목표다.
> 회사 데이터 없이도 공개 데이터셋 + 가상 데이터로 전체 루프를 경험하기 위한 설계.
> (2026-10-21 사용자 설명으로 목적 정정: 불량 "예측"이 아니라 사후 추적 + 이상 감지)

## 1. 문제 정의

- 불량은 공정이 다 끝난 뒤, 제품 분석 결과에서 뒤늦게 확정된다.
  그 시점에는 이미 후속 LOT들이 같은 설비에서 생산되고 있을 수 있다 (노출 구간).
- 정작 필요한 것은 "그 불량 LOT이 만들어지던 당시 설비 상태"인데,
  MES 데이터는 어떤 데이터가 품질에 영향을 주는지 몰라 대부분 버려짐 (다크 데이터).
- 품질 분석 결과는 LOT 단위로 따로 존재해서 공정 데이터와 연결되지 않음.
- 결과: 당시 설비에 이상이 있었는지 확인하려면 사람의 경험과 감에 의존하고,
  같은 이상이 재발해도 알아차리기까지 또 대량의 불량이 생산된다.

## 2. 목표

1. 불량 LOT이 확정되면, 그 LOT의 생산 구간(started_at~ended_at) MES 데이터를
   자동으로 확보하는 추적(trace-back) 파이프라인 구축
2. 확보한 구간 데이터를 정상 LOT 기준(baseline)과 비교해 설비 이상 패턴을 탐지
3. 탐지된 이상 패턴을 "이상 패턴 라이브러리"로 축적 — 재발 시 패턴 매칭으로 즉시 식별
4. 이상 감지 시 알람 + 노출 구간(이상 시작~감지 사이 생산된 LOT) 자동 산정으로
   격리·조치 범위를 빠르게 결정
5. 엔지니어가 매일 보는 대시보드로 서빙

## 3. 전체 아키텍처

```
┌─────────────┐     ┌──────────────┐     ┌──────────────┐
│ 데이터 소스   │────▶│ 적재 (DB)    │────▶│ 전처리        │
│ - 가상 MES   │     │ - lots       │     │ - 결측/이상치 │
│  (2,000 LOT) │     │ - params     │     │ - 시간 정렬   │
│  생성기      │     │ - quality    │     │ - LOT 매칭    │
└─────────────┘     └──────────────┘     └──────┬───────┘
                                               │
                                               ▼
┌─────────────┐     ┌──────────────┐     ┌──────────────┐
│ Next.js 16   │◀────│ API 서버     │◀────│ ML 파이프라인 │
│  대시보드    │     │ - FastAPI    │     │ - EDA        │
│ - LOT 상세   │     │ - Spring 4   │     │ - 특징 중요도 │
│ - 원인추정   │     │  (인증)      │     │ - 불량 분류   │
└─────────────┘     └──────────────┘     └──────────────┘
```

### 계층별 역할

| 계층 | 역할 | 기술 |
|---|---|---|
| 데이터 소스 | 학습용 데이터 확보 | Python 생성기 (가상 MES 2,000 LOT) |
| 적재 | LOT 단위 저장 | MariaDB (2026-10-23 결정) |
| 전처리 | 분석 가능한 형태로 다듬기 | Python pandas, SQL |
| ML | 영향 변수 학습 | scikit-learn |
| API | 데이터/결과 제공 | FastAPI (분석) + Spring Boot 4 (인증·권한) |
| 대시보드 | 엔지니어용 화면 | Next.js 16 (App Router, TypeScript) |

## 4. DB 스키마

### 4.1 lots — LOT 마스터

| 컬럼 | 타입 | 설명 |
|---|---|---|
| lot_id | VARCHAR PK | LOT 번호 |
| product | VARCHAR | 제품명/모델 |
| equipment_id | VARCHAR | 생산 설비 |
| started_at | TIMESTAMP | 투입 시각 |
| ended_at | TIMESTAMP | 완료 시각 |
| result | VARCHAR | PASS / FAIL |
| defect_type | VARCHAR | 불량 유형 (FAIL인 경우) |

### 4.2 process_params — 공정 파라미터 (MES, wide)

LOT당 1행이다 (2026-11-05 long → wide 전환). 한 행의 정체는 "어떤 LOT"이라
`lot_id`가 PK다 (대리 id 없음).

| 컬럼 | 타입 | 설명 |
|---|---|---|
| lot_id | VARCHAR PK/FK | lots 참조 |
| equipment_id | VARCHAR | 설비 (KILN-01) |
| set_* (10개) | FLOAT | 그 LOT의 DOE 설정값 (LOT 내내 일정) |
| {channel}_z01..z32 (11종 × 32존) | FLOAT | 존별 실측값 — furnace_temp, o2_conc, line_speed, ambient_temp, ambient_humidity, li_ratio, feed_rate, mixer_load, na_ppm, fe_ppb, cu_ppb |

존별 시각(ts)은 시작시각 + (존-0.5)*3분으로 전건 유도돼서 컬럼으로 두지
않는다 (2026-11-05 확인, 불일치 0건).

### 4.3 quality_results — 제품 분석 결과 (wide)

LOT당 1행이다 (2026-11-05 long → wide 전환). 한 행의 정체는 "어떤 LOT"이라
`lot_id`가 PK다 (대리 id 없음).

| 컬럼 | 타입 | 설명 |
|---|---|---|
| lot_id | VARCHAR PK/FK | lots 참조 |
| 항목 컬럼 22개 | FLOAT | pre_mill_d50_um, d50_um, fines_pct, bet_m2g, li2co3_ppm, lioh_ppm, moisture_ppm, xrd_a_axis, xrd_c_axis, xrd_i003_i104, li_ni_mixing_pct, grain_size_nm, eds_ni_pct, eds_co_pct, eds_mn_pct, eds_ni_std, sem_single_pct, fe_mag_ppb, cu_ppb, psd_span, discharge_capacity_mah_g, initial_efficiency_pct |

규격(spec)은 항목마다 고정값이라 `quality_specs` 테이블(22행, test_item PK,
spec_min, spec_max, warn_min, warn_max)로 분리했다. 판정시각(judged_at)은 종료시각 + 리드타임
(24h, 셀 평가 항목 +30h) 규칙으로 유도되고 어떤 리더도 쓰지 않아서 컬럼으로
두지 않는다.

### 4.4 equipment_events — 설비 알람/이벤트 이력

| 컬럼 | 타입 | 설명 |
|---|---|---|
| id | BIGINT PK | |
| equipment_id | VARCHAR | 설비 |
| ts | TIMESTAMP | 발생 시각 |
| event_type | VARCHAR | 알람 / 정지 / 해제 등 |
| code | VARCHAR | 알람 코드 |
| message | VARCHAR | 내용 |
| released_by | VARCHAR | 해제 담당자 (수동 해제 시) |
| released_at | TIMESTAMP | 해제 시각 |

## 5. 데이터 연결 (핵심 — 전체 난이도의 80%)

- **Join key**: `lot_id`가 공정 데이터와 품질 데이터를 잇는 다리.
- **시간 기준 매칭**: 센서 데이터의 측정 시각(ts)이 LOT의 started_at ~ ended_at 구간에
  속하면 해당 LOT에 귀속시키는 로직.
- **실무 함정** (연습 단계에서는 단순화, 개념만 잡기):
  - 설비 간 시계 오차
  - LOT 분할/합병
  - 재작업(rework) LOT의 이력 추적

## 6. 전처리

1. 결측치 처리 (센서 끊김 구간)
2. 이상치 제거 / 표시
3. LOT별 집계 — 특징 엔지니어링:
   - 각 변수별 평균, 최대, 최소, 표준편차
   - 예: `temp_mean`, `temp_max`, `temp_std`, `pressure_std` ...
4. 타겟 변수 정의: `result` → PASS=0, FAIL=1

## 7. ML 파이프라인

1. **EDA**: 변수별 분포, PASS/FAIL 그룹 비교 (Minitab 감각 그대로)
2. **구간 이상 탐지 (핵심)**: 불량 LOT의 생산 구간 시계열을 정상 LOT 분포와 비교.
   - 구간 통계(평균/최대/표준편차) 이탈, 임계 조건 지속 시간, 패턴 매칭
   - 전역 특징 중요도는 "어느 변수를 볼지" 좁혀주는 보조 수단
3. **특징 중요도 (feature importance)**: 전체 LOT 대상으로 "어떤 변수가 불량과
   연관되는가"를 파악. DOE에서 인자 효과(effect)를 보는 것과 같은 질문의 현대판.
   단, 최종 판정은 개별 LOT의 구간 분석으로 내린다.
4. **이상 패턴 라이브러리**: 확인된 이상(예: 온도>78 & 압력<4.2 동시 지속)을
   규칙/서명으로 등록해 두고, 이후 LOT 구간에서 같은 패턴을 자동 탐색.
5. **검증**: 가상 데이터에 심어둔 진짜 인과를 탐지가 찾아내는지 확인.
5. **주의**: 상관관계 ≠ 인과관계. 모델이 뽑은 후보는 도메인 지식으로 검증할 것.

## 8. API 설계 (예시)

| 메서드 | 경로 | 설명 |
|---|---|---|
| GET | /api/lots?result=FAIL | LOT 목록 (불량 필터) |
| GET | /api/lots/{lot_id} | LOT 상세 + 공정 파라미터 시계열 |
| GET | /api/analysis/feature-importance | 변수 중요도 순위 (미구현 — 설계 예시) |
| GET | /api/analysis/lot/{lot_id}/suspects | 해당 LOT의 의심 변수 TOP N (미구현 — 설계 예시) |
| GET | /api/lots/{lot_id}/anomaly | 해당 LOT 생산 구간의 이상 탐지 결과 |
| GET | /api/signatures | 등록된 이상 패턴 라이브러리 (미구현 — 설계 예시) |

위 표는 설계 당시 예시이며, `/api/analysis/feature-importance`,
`/api/analysis/lot/{id}/suspects`, `/api/signatures`는 구현되지 않았다.
실제 API는 `/cause`·`/predict`·`/spc`·`/unestimated`·`/model` 등 수십 개
(`backend/app.py` 참조).

## 9. React 대시보드 화면

1. **홈**: KPI (전체 LOT 수, 불량률, 최근 알람)
2. **변수 중요도**: 막대 차트로 "불량에 영향을 주는 변수 순위" (Recharts)
3. **LOT 상세**: 선택한 LOT의 공정 파라미터 시계열 그래프 + 품질 결과
4. **의심 원인**: 불량 LOT 선택 시 의심 변수 하이라이트

컴포넌트 구조 (지금 배우는 방식 그대로):

```
App
├── Dashboard      (KPI)
├── FeatureImportance  (차트)
├── LotDetail      (시계열 그래프)
└── SuspectList    (의심 변수)
```

## 10. 기술 스택

| 영역 | 기술 | 비고 |
|---|---|---|
| 화면 | React, Recharts | 지금 공부 중 |
| API | Spring Boot 또는 FastAPI | 둘 중 선택 |
| DB | MariaDB | 2026-10-23 결정 — 학습 스택(matgipv1)과 통일, 무료·경량 |
| 데이터/ML | Python, pandas, scikit-learn | ML은 Python이 표준 |
| 형상관리 | Git, GitHub | 포트폴리오 공개용 |

## 11. 단계별 로드맵

- **Phase 0 (지금)**: React 기초 다지기 — 진행 중
- **Phase 1**: Python 기초 + pandas, 가상 MES 데이터 생성기 만들기
- **Phase 2**: DB 스키마대로 적재, SQL로 LOT-시간 매칭 쿼리 연습
- **Phase 3**: 불량 LOT 구간 이상 탐지 + RandomForest 특징 중요도, GROUND_TRUTH 대조 검증
- **Phase 4**: API + React 대시보드 연결 (풀 루프 완성)
- **Phase 5**: GitHub 정리, README·시연 화면으로 포트폴리오화

## 12. 함정과 주의점

1. **데이터 누수 (leakage)**: 불량 판정 이후의 정보를 특징에 넣으면
   모델이 "맞히는 척"만 함. 시점을 엄격히 구분할 것.
2. **불량 샘플 부족**: 불량이 너무 없으면 학습 불가.
   가상 데이터에서는 불량률을 일부러 높여 연습.
3. **시간-로트 매칭이 전부**: 모델보다 매칭 로직이 먼저.
4. **모델은 후보를 주고, 판단은 사람이**: 공정 지식이 검증자 역할.

## 13. 현장 조건 (2026-10-21 사용자 확인)

- **불량 확정 리드타임**: 단위 샘플 20~24시간, 최종 제품 약 30시간.
  불량은 항상 사후에 확정되며, 그 사이 같은 라인에서 후속 생산이 진행될 수 있다.
- **MES 데이터 보관 기간: 3일 (가정)**. 판정 시점(20~30h)에는 데이터가 남아 있지만
  여유는 약 42~52시간뿐. 따라서 **LOT 종료 시점에 구간 데이터를 장기 저장소로
  자동 스냅샷**하는 것이 필수 기능이다. 수동 확보에 의존하면 증거가 소실된다.
- **전용 개발라인**: 라인 하나를 통째로 개발라인으로 사용하므로 LOT 간 혼합 없음.
  추적 구간이 다른 LOT와 섞이지 않아 구간 분석이 깨끗하다.
- **설비 체인 (5단계)**: 혼합기(LiOH + precursor 혼합) → 투입기(혼합품 투입)
  → 소성로(온도센서) → 쿨러 → 분쇄기.
  LOT는 단계별로 시간 오프셋을 두고 이동하므로, 구간 매칭은 설비별로 수행한다.
- **알람/이벤트 이력**: 센서 수치 외에 비정상 동작 정지로 인한 알람/이벤트 이력도
  MES에 남는다. 센서 이상과 정지 이벤트를 함께 대조하면 탐지 신뢰도가 오른다.
- **알람 워크플로**: 이상 감지 → 담당자 알림 → 담당자가 이슈 해결 → 담당자가
  직접 해제. 자동 인터록이 아니라 알림 + 조치/해제 이력 관리가 목적이다.

### 품질 결과 항목 (양극활물질)

| 항목 | 내용 | 비고 |
|---|---|---|
| XRD | grain size, a축 | 결정 구조 |
| SEM | 형상 — single crystal이 아닌 poly 형상 이슈 | 범주형 결과 |
| EDS | NCM 비율 이상 | 조성 |
| Ex-Li | 잔류리튬 비정상 증가 | |
| PSD | D50 크기 비정상 (예: 목표 3.8µm, 3.4µm 이하 또는 4.2µm 이상 불량) | 수치 + 규격 |
| BET | 과대 시 미분 과다 발생 추정 | |
| 충/방전 | 전기화학 성능 데이터 | 곡선 데이터 |

### 불량 유형 → 우선 점검 설비 매핑 (기존 지식 — 기준선)

| 불량 | 1차 의심 설비 | 근거 |
|---|---|---|
| PSD D50 과대 | 소성로 · 분쇄기 | 입자 성장 또는 분쇄 부족 |
| PSD 과소 · BET 과대 | 분쇄기 | 과분쇄로 미분 증가 |
| XRD grain size · a축 이상 | 소성로 | 소성 온도 프로파일 |
| SEM poly 형상 | 소성로 | 단결정 성장 조건(온도/시간) 미달 |
| EDS NCM 비율 이상 | 혼합기 · 투입기 | 원료 배합/투입 비율 |
| Ex-Li 증가 | 소성로 · 혼합기 | Li 미반응(소성 부족) 또는 혼합 불균일 |
| 충/방전 성능 저하 | 전 구간 | 종합 지표 — 위 항목들과 교차 확인 |

### 다크 데이터 수집 — 시스템의 본체 (2026-10-21 사용자 정정)

위 매핑은 연구원이면 다 아는 상식 수준의 지식이다. 시스템의 가치는 그 너머 —
**우리가 모르고 버리는 데이터를 종합 취합해, 모르는 영향 요인을 찾아내는 것**에 있다.

- 수집 원칙: "버리지 않는다." 측정되는 모든 신호에 타임스탬프를 찍어 적재하고
  LOT 구간과 정렬한다. 알려진 매핑은 엔진이 아니라, 탐색 결과를 대조하는
  기준선(체크리스트)으로만 쓴다.
- 다크 데이터 채널 예시: 설비 부하(모터 부하율·전류), 설비가 설치된 환경의
  온/습도, 유틸리티(냉각수 온도 등), 알람/이벤트 이력.
- 분석 원칙: 특정 변수만 보지 않고 **전 채널 탐색**을 기본으로 한다.
  단, 채널이 늘수록 가짜 상관(교란변수)도 늘어나므로 상관/인과 검증이 필수다.
- 가상 데이터 v2(`generate_mes_data_v2.py`)가 이 원칙의 검증장이다:
  다크 채널 5개를 추가하고 진짜 원인 하나를 다크 채널 조합
  (설비실 습도 × 분쇄기 전류)에 숨겨 두었다. 정답은 `GROUND_TRUTH_V2.md`.

## 14. 가상 데이터 v3 — 문헌 기반 원인 (2026-10-21)

- 2026-10-21 문헌 조사(동료심사 논문·특허·산업자료)로 NCM 양극활물질 열화
  원인 15개를 확인하고, 그중 이 라인(혼합→투입→소성→쿨러→분쇄)에 적용
  가능한 12개를 `generate_mes_data_v3.py`에 반영했다 (500 LOT, 채널 16개).
- 각 원인은 문헌이 말하는 데이터 형태 그대로 구현: 온도 절대값 이탈(양방향),
  유지시간 부족, 산소 농도, Li비 2층 변수(투입×휘발), 수분 누적 도즈,
  분쇄 지속 부하, 피더 분산 증가, 원료 속성(Na·S, 자성 이물).
- 품질 결과는 증상(defect_type)으로만 기록하고, 원인은 별도 정답키
  (answer_key_v3.csv)에 분리 — 같은 증상에 복수 원인이 겹치는 현실을 반영.
- 제외: 물 세정 과다(★★★이나 이 라인에 세정 공정 없음), 냉각 속도 단독
  효과와 승온 속도 단독 효과(근거 ★로 원인에서 제외). 상세는 `GROUND_TRUTH_V3.md`.

## 15. 킬른 존 프로파일과 시간축 이상 모델 (2026-10-23 사용자 확인)

- **소성로(롤러하스킬른)는 32개 존**으로 구성되고, 존별 설정온도 프로파일은
  전 LOT 공통이다: 1존 400 → 2존 500 → 3존 600 → 4존 650 → 5존 700 →
  6~14존 선형 증가(최고 885) → 15~22존 885 유지 → 23~28존 775 유지 →
  29~32존 자연냉각.
- **LOT마다 온도가 다르지 않다.** 실제 온도가 흔들리는 건 시간 축이다 —
  날씨·외부 온습도 같은 외부 요인이 그 시간대의 로 온도를 설정값에서
  이탈시킨다. v1~v3의 "LOT별 온도 설정" 전제는 이 사실과 달라 폐기했다.
- 따라서 불량은 LOT 랜덤이 아니라 **이상 시간대에 핵심 존을 지나던
  LOT들이 생산 순서상 뭉쳐서** 발생한다. 추적의 핵심 질문은
  "그 LOT가 15~22존(유지 구간)에 있던 시각에 로 상태와 외부 환경이 어땠나".
- 가상 데이터 v4(`generate_mes_data_v4.py`)가 이 모델의 구현이다:
  외부 온도/습도 시계열(일주기 + 폭염·한파·고습 spell)이 존별 민감도를
  통해 로 온도를 흔들고, 시간 이벤트 5종(과소성·저소성·산소 저하·
  이송 속도 상승·수분 도즈)은 실측 규칙으로 창발한다. LOT 속성 원인
  (Li비·분쇄·편석·불순물·자성 이물)은 v3를 계승. 정답은 `GROUND_TRUTH_V4.md`.

## 16. LOT별 DOE 설정 층 (2026-10-23 사용자 교정)

- 이 라인은 전용 개발라인이라, 변수 컬럼들은 LOT마다 DOE 수준으로 다르게
  걸릴 수 있다. v5(`generate_mes_data_v5.py`)는 모델을 3층으로 완성했다:
  ① 기준 레시피(32존 프로파일, 전 LOT 공통) ② LOT별 DOE 설정
  (온도 오프셋·O₂·Li비·이송속도·투입량·분쇄·혼합 — 인자별 3수준,
  중심점 가중 배정) ③ 시간축 외란(날씨·외부 온습도).
- DOE 수준 자체는 정상 실험 범위이며, 불량은 DOE 극단 × 환경 외란의
  조합이나 DOE 범위 밖 fault에서 발생한다. 설정값은 set_* 컬럼으로
  데이터에 함께 기록해 DOE 분석(설정=인자, 품질=반응)을 가능하게 했다.
- 실측 검증: Li 수준별 불량률이 1.03→25.2% / 1.05→15.9% / 1.07→23.0%로
  중심이 낮은 U자형 — 문헌의 최적 창이 재현됐다. 정답은 `GROUND_TRUTH_V5.md`.

## 17. Jet-mill 분쇄 DOE (2026-10-23 사용자 추가)

- 분쇄 단계는 Jet-mill이며, 단입자 양극활물질은 소성 후 입성장 상태에 맞춰
  LOT별로 분쇄 조건을 다르게 걸어 미분과 D50을 조절한다 — 분쇄 조건도 DOE 대상.
- v6(`generate_mes_data_v6.py`)에 Jet-mill 인자 6개를 추가했다:
  air 이송/분쇄 압력, 분체공급속도, 초기 bed level, 분급휠 rpm (사용자 제시),
  분쇄 에어 유량, 분쇄 시간 (문헌 추가). 노즐 구성은 설비 고정값이라 제외.
- 응답은 "분쇄 전 입자(유지존 실측 온도로 결정되는 입성장) × 분쇄 조건"의
  로그선형 모델로 계산하고, 품질 결과에 d50·fines·BET 수치를 함께 기록한다.
  입도 불량은 소성 이력과 분쇄 설정의 조합으로만 설명되는 구조. 정답은 `GROUND_TRUTH_V6.md`.

## 18. 품질 분석 결과 패널 수치화 (2026-10-23)

- v7(`generate_mes_data_v7.py`)부터 lot_results에 분석 결과 패널 전체를
  수치로 기록한다: Ex-Li, XRD(a축·c축·I(003)/I(104)·Li/Ni 혼합%·결정자 크기),
  EDS(Ni/Co/Mn+산포), SEM 단입자율, 자성 이물 Fe, Cu, PSD span,
  방전용량·초기효율, 입도 계열 — LOT당 수치 20개.
- 값은 전부 그 LOT의 공정 이력에서 파생된다 (O₂→혼합도, 유효 Li·수분→Ex-Li,
  유지존 온도→결정자 크기 등). 원인 LOT에서는 해당 수치가 실제로 이상하게
  나오며, 패널은 정답 대조·우선 점검용이다 (추적 모델 입력으로 쓰면 누수).
  정답은 `GROUND_TRUTH_V7.md`.

## 19. Cu 단위 교정 (2026-10-23)

- v8에서 금속이물 Cu를 ppm에서 ppb로 교정했다. 양극재 금속이물은
  300 ppb 이하로 관리되는 항목이고, Cu는 비자성이라 자력 선별을 빠져나가며
  용해-석출 경로로 내부단락을 만들기 때문에, 이물로서의 Cu는 ppm 수준이
  성립하지 않는다 (사용자 지적, 문헌 검증 완료). cu_ppb: 정상 ~31 ppb,
  오염 LOT ~556 ppb. 정답은 `GROUND_TRUTH_V8.md`.

## 20. Phase 2 — DB 적재 (2026-10-23 완료)

- v8 데이터를 DB에 적재했다: `backend/schema.sql`(DDL), `backend/load_data.py`(적재),
  `mes_quality.db`(SQLite 파일 DB — 이 환경엔 PostgreSQL이 없고 시스템 설치는
  VM 교체 시 사라져 파일 DB를 선택. DDL은 표준 SQL이라 Phase 4에서 이전 가능).
- 테이블: lots 500 / process_params 16,000 (LOT×존, 전 채널 + set_*) /
  lot_doe_settings 500 / quality_results 10,000 (long format, 항목 20종 × 500) /
  equipment_events 21. 분석용 wide 형태는 `quality_panel_wide` 뷰로 제공.
- CSV에 없는 타임스탬프는 생성기의 시간 모델로 복원했다 (LOT 간격 12분,
  존 통과 3분). 검증: 전 LOT의 공정 행 32개가 started_at~ended_at 구간 안에
  정확히 들어감 (이탈 0건) — §5의 LOT-시간 매칭이 SQL로 성립.
- judged_at은 §13의 리드타임을 반영해 공정 종료 +24h (셀 평가 항목 +30h).
- 정답 분리 원칙 유지: answer_key와 doe_design의 fault 컬럼은 적재하지 않았다.
- 연습 쿼리는 `backend/sample_queries.sql` (결과 분포, 시간 매칭 무결성,
  추적 예시, 규격 이탈 조회, Li 수준별 불량률 — SQL만으로 U자형 재현).
- 관찰 사항: Ex-Li 가정 규격(4,000 ppm)으로는 Li 1.07 DOE 구간 전체가
  규격 이탈로 잡힌다 (122건). 개발라인 DOE 탐색 구간이라 최종 불량 판정과
  다를 수 있는 지점 — 규격 재보정은 Phase 3 전 정리 항목.

## 21. DB 결정 — MariaDB (2026-10-23)

- 최종 DB는 **MariaDB**로 결정했다. 근거: 사용자의 학습 스택(matgipv1,
  MariaDB 12.3)이 이미 MariaDB라 방언을 통일하면 학습 비용이 가장 낮고,
  완전 무료·경량이다. Oracle은 제조 대기업 MES/ERP 비중이 높다는 장점이
  있으나, 핵심 SQL은 90% 이상 호환이라 지원 공고가 명시할 때 방언 차이만
  따로 익히기로 했다.
- 산출물: `backend/schema_mariadb.sql`(MariaDB 방언 DDL — AUTO_INCREMENT,
  DATETIME, utf8mb4/InnoDB), `backend/load_data_mariadb.py`(SQLAlchemy
  기반 적재, 접속 정보는 환경변수, 기본 포트 3307).
- Muse 작업 VM에는 MariaDB 서버가 없어 MariaDB판 적재는 실행 검증 전이다.
  이 환경의 작업 사본은 SQLite DB(`mes_quality.db`)로 유지하고,
  MariaDB 적재는 서버가 있는 환경(사용자 PC)에서 실행한다.

## 22. wide 전환 (2026-11-05, 사용자 승인)

- 강사님 지적(분석 항목이 컬럼이어야 한다)에 따라 베이스 테이블을 long에서
  wide로 교체했다. 기존에는 wide 형태가 `quality_panel_wide` 뷰로만 있었고
  공정 쪽은 wide 형태가 없었는데, 사용자가 베이스 변경을 확인해 전환했다.
- `process_params`: LOT×32존 64,000행 → LOT당 1행 2,000행, 364컬럼
  (설정값 등 12 + 존별 채널 352). `quality_results`: LOT×20항목 40,000행 →
  LOT당 1행 2,000행, 21컬럼. 규격은 `quality_specs`(20행)로 분리,
  `quality_panel_wide` 뷰는 삭제했다.
- 전환 검증: 마이그레이션 스크립트(`backend/migrate_v9_to_wide.py`)가
  전건 값 동등성(불일치 0건)과 NOT NULL을 확인한 뒤에만 교체했고,
  전환 후 특징값 전건 대조(`ml/verify_wide_features.py`)도 불일치 0건,
  최대 차이 0.0이었다. 원인추정 재검증 202/202, API 스모크 값도 전환 전과
  동일했다. 새 적재 스크립트(`backend/load_data_v9.py`)로 DB를 처음부터
  다시 만들어도 같은 결과가 나온다.
- 구 long 스키마는 `backend/schema_long_legacy.sql`에 보존했고,
  v8·seed2 로더(`load_data.py`, `load_seed2.py`)는 그 파일을 쓴다.
  마이그레이션 전 long DB 백업은 `~/workspace/mes-quality-v9-long-backup.db`.
- v8·seed2 DB 파일 자체는 옛 검증 기록이라 wide로 바꾸지 않았다.

## 23. 데이터 예측 페이지 (2026-11-05, 사용자 승인)

- 상단 내비에 "데이터 예측"(`/predict`) 추가. 실측 집계값 21개를 직접
  입력하면 품질 20개 항목을 예측한다. 설정값만으로는 평균 R² 0.17이라
  실측 집계값 입력이 필수다 (v1 결과).
- 모델: 전체 2,000 LOT 학습 항목별 RandomForest 회귀
  (n_estimators=100, max_leaf_nodes=127, min_samples_leaf=5).
  무제한 트리(n=300)는 pkl 904MB라, 트리 제한 변형을 5-fold CV로 비교했더니
  R² 차이 0.002 이내로 36.9MB까지 줄었다. 산출물 `backend/predict_models.pkl`,
  `backend/predict_meta.json` (항목별 OOF R²/MAE + 특징별 학습 범위).
- API: GET `/api/predict/meta` (특징 라벨·단위·PASS 평균 기본값·학습 범위 +
  항목별 신뢰도), POST `/api/predict` (빠진 특징은 PASS 평균으로 채움,
  학습 범위 밖 입력은 경고). CORS에 POST 허용 추가.
  scikit-learn이 없어도 다른 API는 동작하고 예측 호출 때만 503을 낸다.
- 신뢰도 표기: 항목마다 OOF R²/MAE를 함께 보여주고, R² 0.2 미만 항목
  (EDS 평균 조성 3개·c축 등)은 참고용으로만 보라고 표시한다.
  Fe/Cu는 공정 채널과 같은 물질을 재는 값이라 R²가 높아도 실력으로 세지 않음.
- PC 실행: requirements.txt에 scikit-learn==1.9.1 추가 (pickle 호환을 위해
  학습 환경과 동일 버전으로 고정). RUN_ON_PC.md에 설치 안내 추가.

## 24. Phase 6 — 분석 DB MariaDB 이전 (2026-11-06, 사용자 결정)

- **둘 모두 MariaDB와 연결한다** — Spring(인증, `mes_auth`)은 이미 MariaDB고,
  FastAPI(분석 엔진)도 SQLite에서 MariaDB로 옮겼다. §21의 "MariaDB판 적재는
  실행 검증 전"은 이 이전으로 해소됐다.
- 새 DB `mes_quality` (같은 MariaDB 인스턴스, `mes_auth`와 별개 DB, 같은
  mes 계정). 테이블 6개: lots·lot_doe_settings·process_params·
  quality_results·quality_specs·equipment_events.
  이전 스크립트 `backend/migrate_sqlite_to_mariadb.py` (행 수 전건 대조 +
  LOT-1348 값 대조). 덤프 `mes_quality.sql`.
- FastAPI 전환: `backend/db.py`에 MariaDB 연결 래퍼를 하나 뒀다.
  `execute()`로 커서를 돌려줘서 기존 호출부는 그대로 두고, SQL의 `?`는
  래퍼가 `%s`로 바꿔준다. 행은 dict로 나온다 (순서 접근 `r[0]`은 안 돼서
  `COUNT(*)`는 별명, `SUM()`은 Decimal이라 `int()`로 감쌌다).
  SPC의 `PRAGMA`는 `INFORMATION_SCHEMA` 조회로 바꿨다.
  연결 정보는 환경변수 MES_DB_HOST(기본 localhost)·MES_DB_USER·
  MES_DB_PASSWORD·MES_DB_NAME(기본 mes_quality).
- cause.py의 `_get_conn()`은 기본 MariaDB, MES_DB_PATH 환경변수가 있을 때만
  SQLite 파일을 쓴다 (오프라인 검증·학습 스크립트가 옛 DB 파일을 가리킬 때).
- SQLite 파일(`mes_quality_v9.db`)은 백업·학습용 사본으로 남겨둔다.
  학습용 ml 스크립트는 SQLite를 계속 읽는다 (런타임이 아니라서 범위 밖).
- 검증: 스모크 기준값 전건이 SQLite 때와 동일하다 (stats 2000/1740/260,
  LOT-1348 원인추정 LI_EXCESS 3.42·margin 0.89·유력, ex_li 예측 4883.41,
  features doe_li 1.0666·hold_t 873.08, SPC D50 중심선 3.7969·이탈 30건,
  unestimated 58·similar 1위 LOT-1718). 브라우저 검증도 통과했다.

## 25. Phase 7 — 예측 경고 (2026-11-06, 사용자 결정)

- 예측값을 보여줄 때 target(PASS 평균)과 σ(PASS 표준편차)를 기준으로
  경고를 준다. 3σ·6σ·규격 3단계: |z| ≤ 3이면 정상, 3 < |z| ≤ 6이면 주의,
  |z| > 6 또는 규격 이탈이면 이탈 예상. 규격을 먼저 본다.
  R² 0.2 미만 항목은 "신뢰도 낮음"을 함께 표시한다.
- 구현: `backend/app.py`의 `_pass_quality_stats()`(PASS LOT 품질 항목별
  평균·표준편차 + 규격, 프로세스당 1회 캐시 — SPC와 같은 잣대)와
  `warning_for()` 판정 함수. POST /api/predict와 LOT 예측 카드의
  항목마다 status·z·target·sigma·spec·reason·low_confidence를 붙이고,
  summary {ok, warn, alert}도 붙인다. 프론트는 두 곳에 "판정" 열과
  요약 한 줄을 표시한다 (`components/WarningBadge.tsx`).
  사유는 SPC 말로 쓴다 ("관리한계 이탈"·"관리한계 2배 초과").
  "3σ/6σ 초과"로 쓰면 식스시그마 수준과 헷갈린다는 사용자 지적 때문이다.
- 검증: LOT-1348 ex_li는 z 2.21이지만 규격 상한 4000을 넘어 이탈 예상,
  LOT-0033 bet_m2g(z 3.26)·fines_pct(z 4.18)는 주의. 브라우저 검증 통과.
- 주의할 점: 규격이 있는 항목(d50·cu·ex_li)은 규격이 σ보다 먼저 본다.
  d50은 규격이 z ±2.3σ 안에 있어서 warn 단계는 규격 없는 항목에서만 뜬다.
  Ex-Li 규격 4000ppm은 가정이라, 규격이 바뀌면 alert도 바뀐다.

## 26. Phase 8 — 회귀 테스트 (2026-11-06, 사용자 결정)

- 스모크 기준값을 pytest로 고정한다. 고치고 나서 한 번 돌려보면
  예전에 되던 게 깨졌는지 바로 알 수 있다.
- 범위: FastAPI만 (`backend/tests/`). Spring은 이미 JUnit 테스트가 있다.
  읽기만 하고 DB에 쓰지 않는다. 서버를 따로 띄우지 않고 TestClient로
  인프로세스 호출한다. JWT는 테스트가 직접 만든다 (앱과 같은 SHA-256 → HS256).
- 테스트 20개: /api/stats 기준값(2000/1740/260/13.0%/87.0%/PSD_D50_HIGH 42건/
  추정 202/미추정 58/커버리지 77.7), LOT-1348 원인추정(LI_EXCESS 3.42·마진 0.89·
  "유력"), LOT-1348/1348 예측 경고, SPC D50 중심선·관리한계·이탈 30건,
  UNKNOWN 큐 58건·첫 건 LOT-0032, 유사 LOT 1위 LOT-1718, /predict 역할(403)·
  범위 밖 경고, `warning_for()` 단위 테스트 (SPC 말 사유 포함).
- 검증: 2026-11-06 **20개 전부 통과 (20.85초)**. 가장 느린 건 유사 LOT(약 12초).
  httpx는 Starlette deprecated 경고가 떠서 httpx2로 바꿨다.
- 실행: `cd backend && MES_DB_HOST=::1 ../.venv/bin/python -m pytest tests/ -v`
  (VM. PC에서는 MES_DB_HOST 기본값 localhost).
- 다음 단계 후보: 조치 등록(액션 루프) — 아래 Phase 9로 진행됨.
  유사 LOT 속도 개선은 안 하기로 결정.

## 27. Phase 9 — 조치 등록 (액션 루프) (2026-11-06, 사용자 결정)

- 피드백이 "추정이 맞았나"를 묻는다면, 조치 등록은 "그래서 뭘 했고,
  효과가 있었나"를 묻는다. 추정 → 조치 → 검증이 닫혀야 분석이
  보고서로 끝나지 않는다.
- 구조화 — 5M1E (사용자 승인): 범주·조치 종류는 선택지로 고정하고
  String은 상세 설명만 맡는다. 범주는 소재·설비·방법·사람·측정·환경
  6개. "분쇄 파라미터 조절·온도 프로파일 재설정"은 설비가 아니라
  방법이고, "분석오류"는 설비가 아니라 측정이다.
  조치 종류: 소재 6·설비 5·방법 5·사람 4·측정 5·환경 4개.
  단일 출처는 Spring `ActionCatalog`이며, 프론트는
  `GET /api/actions/meta`로 받아 쓴다.
- 저장: MariaDB `mes_auth`의 `lot_action` 테이블 (JPA).
  lotId·defectType(서버가 FastAPI /cause에서 채움)·estimatedCause(1위 코드,
  미추정 LOT이면 null)·category·actionType·detail(필수)·equipment(선택)·
  assignee(선택)·dueDate(선택)·status·verificationResult·createdBy·
  createdAt·updatedAt·closedAt.
- 상태: 열림 → 진행 중 → 검증 완료 → 닫음. 뒤로 가는 것은
  진행 중 → 열림만 허용. 검증 완료로 갈 때는 검증 결과 필수.
- API (Spring): `GET /api/actions/meta`, `POST /api/lots/{id}/actions`,
  `GET /api/lots/{id}/actions`, `GET /api/actions?status=&category=`
  (열린 것 먼저), `PATCH /api/actions/{id}`.
  등록·상태 변경은 OPERATOR·ADMIN만 (VIEWER는 403).
- 화면: LOT 상세 조치 섹션 (`components/LotActions.tsx`, 범주 →
  조치 종류 연동 드롭다운) + 조치 목록 페이지 (`/actions`,
  `components/ActionQueue.tsx`, 상태·범주 필터). nav에 "조치 목록" 추가.
- 검증: 2026-11-06 **기준 8개 전부 통과**. `./gradlew clean build` 통과
  (JUnit 5개 포함). curl로 meta·등록·400·403·상태 전이 전부 확인.
  브라우저로 LOT-1348 조치 등록·/actions 큐 확인. 기존 pytest 20개
  전부 통과 (회귀 없음).

## 28. v10 — 프로파일 형상·롤러 트립·열량(Θ)·교호작용 (2026-11-09)

- **무엇이 바뀌었나**: v9의 고정 존 프로파일(전 LOT 동일 곡선 + 온도
  오프셋만) 대신 LOT마다 최고온도(885 °C) 최초 도달 존(13/14/15,
  20/60/20 — 실측 425/1198/377)과 롤러 트립(약 5%, 실측 89/2000 =
  4.45%)이 달라지는 데이터를 만들고, 소성 열량을 Master Sintering
  Curve 열일량 Θ로 묶어 grain size·소성 전 D50·D50·fines·BET 결과식에
  교호작용 형태로 넣었다. DOE는 v9와 동일(LHS 12개 인자, 같은 범위,
  시드 20261110, N=2,000). 상세 설계는 `V10_DESIGN.md`와
  `data_v10/DESIGN_NOTES.md`, 파일럿은 `ml/pilot_v10/REPORT.md`.
- **데이터 교체 + v9 보존**: MariaDB `mes_quality`의 데이터를 v10으로
  교체했다(TRUNCATE 후 재적재, `data_v10/load_v10_mariadb.py`).
  v9는 파일로 보존돼 있다: `mes_quality_v9.db`,
  `~/workspace/mes-quality-v9-long-backup.db`, `data_v9/`, 예측 산출물
  `predict_models_v9.pkl` / `predict_meta_v9.json` /
  `predictions_oof_v9.csv` / `predict_metrics_v9.json`.
  v9 생성기는 손대지 않았다. SQLite v10 사본은 `mes_quality_v10.db`.
- **Θ 공식**: Θ = Σ (dwell/T)·exp(−Q/RT), Q = 485 kJ/mol
  (Chen et al. 2025, Trans. Nonferrous Met. Soc. China 35:3902–3918 —
  Ni83 1차 입자 성장에 맞춘 값으로, 750–800 °C / 3–9 h 협소 구간
  경험식이라 보편 상수가 아니다. Q가 다르면 Θ의 온도 가중이 달라진다).
  Θ_ref = 3.3504e-24(공칭 P=14 프로파일). ln(Θ/Θ_ref) 비율만 쓴다.
  롤러 트립은 로가 꺼지는 게 아니라 롤러만 멈춰 체류가 늘어 열량이
  증가하는 방향(과소성)이다 — 사용자 정정 2026-11-09.
  트립 직접 문헌은 없으며, 고온 유지 중 정지가 최악이라는 것은
  Θ 추론이지 증거가 아니다.
- **교호작용 계수(전부 ASSUMED)**: grain Θ 지수 0.12, pre-mill Θ 계수
  0.183, 소결 지수 S = ln(Θ/Θ_ref)(클립 [−0.5, 1.0]),
  K_DAMP = 0.30(분쇄 감축 감쇠), K_FINES = 0.60(파쇄 fines 증폭),
  BET = 1.35/d50 + 0.015·fines + 0.24 − 0.04·S + N(0, 0.012)
  (기하 SSA = 6/(ρ·d) 기반의 반비례식). 기전 근거: 결정립 성장이
  온도×시간 곱 형태(Arrhenius)라 교호작용이 원리적으로 확실하고 NCM
  방향은 Gao et al. 2023이 확인, 정식 교호작용 피팅은 알루미나뿐
  (Landek et al. 2021, 온도×시간 p=0.019). D50·BET(소성×분쇄) 직접
  연구는 없으나 분쇄 반응이 소성된 1차 입자 크기에 달려 있다는 기전은
  Carrier & Obrovac 2025가 확인(분쇄 한계 ≈ 1차 입자 크기).
  문헌에 맞는 계수값이 없어 가정으로 정하고 문서에 밝혔다.
- **특징 26개**: 기존 21개 순서·계수 변경 없음 + 신규 5개 —
  ramp_slope(승온 기울기), theta(열일량 Θ), log_theta(ln Θ),
  trip_flag(롤러 트립, 유지존 17–18존 line_speed 평균 < 0.1),
  residence_time(체류 시간). dwell은 6.0으로 클립(트립 존
  line_speed ≈ 0.02가 Θ를 부풀리는 것을 막음).
  임계값 변경 없음(STRONG_SCORE 2.0, CLOSE_MARGIN 0.5, 경고 3σ/6σ).
- **교정**: grain 175.30±17.09 nm, pre-mill D50 3.80±0.13 µm,
  d50 3.81±0.20 µm, bet 0.64±0.036, ex_li 2784.32±952.65 —
  v9와 평균 차이 0.1~0.6%. FAIL 12.85%(257/2000, v9 13.0%),
  최다 불량 PSD_D50_HIGH 41건(16.0%). UNDER_TEMP 판정의 mid_set을
  LOT별 자기 설정 곡선 기준으로 일반화했다(고정 기준이면 P=15 LOT
  오판 — 첫 실행 32건 → 일반화 후 5건).
- **검증**: 원인추정 재검증(오프라인·정답키 대조) 순위 top-1 100%
  (55/55), 기여도 부호 일치 100%(143/143), 추정 가능 전건 198/198.
  예측 RF OOF 5-fold 평균 R² **0.475**(Fe/Cu 제외 0.419, v9 0.456/0.397).
  새 특징 5개의 깨끗한 효과 +0.002(21개 기준선 0.473). BET R² 점프
  0.272→0.587은 새 특징이 아니라 v10 BET 공식 변경 때문이다.
  파일럿 모형 비교: RF 0.745 vs MLP 0.607 vs CNN 0.444/0.418 —
  PyTorch는 비교용으로만 두고 v10 메인 예측은 sklearn RF 유지.
  pytest **20/20 통과**(13 스모크 + 7 경고, 21.17초),
  `cd backend && MES_DB_HOST=::1 ../.venv/bin/python -m pytest tests/ -v`.
  SPC: D50 중심 3.8026, UCL 4.322, LCL 3.2832, 이탈 33건(규격 3.4–4.2).
  참고 LOT 변경: LOT-0489(EXLI_HIGH, LI_EXCESS 3.75, margin 2.73,
  예측 {18,0,2}), LOT-0046(UNKNOWN, 미추정 큐 59건 중 첫 건),
  LOT-0168(예측 {18,2,0}).
- **새/바뀐 파일**: 신규 `data_v10/`(생성기·CSV 6종·MariaDB 적재·
  SQLite 빌드), `ml/pilot_v10/`, `V10_DESIGN.md`. 교체
  `backend/predict_models.pkl`(36.9 MB, 26개 특징, 20개 항목),
  `backend/predict_meta.json`(26개 특징 범위),
  `backend/predictions_oof_v10.csv`, `backend/predict_metrics_v10.json`,
  `backend/app.py`(`load_oof()`가 v10 파일을 읽음),
  `backend/cause.py`(FEATURES 26개). 프론트 문구만 step 7에서 수정:
  `components/PredictForm.tsx`·`components/SimilarLots.tsx`·
  `lib/api.ts`의 "21개" → "26개". §23의 "실측 집계값 21개"는
  v9 당시 기록이라 그대로 둔다.
- **E2E (2026-11-09)**: Next prod 3000 [200], FastAPI 8000/8001
  [401 미인증], Spring 8080 /api/auth/me [401]. 시드 계정 3개
  로그인 전부 확인. /cause, /predict, /spc, /unestimated, /features,
  /similar, POST /api/predict(operator 200, viewer 403), Spring
  피드백·조치·감사 흐름 전부 검증. Playwright 6페이지, 콘솔 오류 0건.
  실행 중 서버(E2E 종료 시점): FastAPI 8000 PID 17280, FastAPI 8001
  PID 17319, Spring 8080 PID 17685, Next 3000 PID 17924.
  step 7의 Next 재기동으로 Next PID는 바뀐다(`V10_DESIGN.md` §7.5 참조).
  로그: `logs/`.
- **VM 교체 메모**: (a) `mes_auth`가 교체 후 비어 있어 Spring이 기동 시
  스키마 + 시드 재생성 — 교체 전 피드백·조치 행은 복원 불가(덤프 없음).
  E2E 중 LOT-0489에 피드백 1건(id 1)·조치 1건(id 1, IN_PROGRESS) 생성됨.
  이후 교체 때는 `mes_auth`도 덤프할 것. (b) Gradle 래퍼가 9.7.1 배포판
  다운로드를 services.gradle.org에서 HTTP 504로 실패 — 로컬 설치
  `~/workspace/tools/gradle-9.7.1/bin/gradle`로 빌드했다. 새 VM에서는
  배포판 zip을 미리 심어 두지 않으면 래퍼가 여전히 실패한다.
  (c) Ex-Li 규격 4000 ppm은 가정(Phase 7 경고가 의존, 재보정 대기 중).
  (d) 복합 원인("복합 의심") 표시 미결정. (e) step 1 중 exec 실패 1건
  (exit 1, 원인 불명, 산출물 영향 없음). (f) 서빙 모델 vs 메트릭 표기
  불일치: `predict_metrics_v10.json`은 "n_estimators=300"이라 적으나
  실제 `predict_models.pkl`은 n_estimators=100, max_leaf_nodes=127,
  min_samples_leaf=5 — 2026-11-09 해결: OOF를 서빙 설정으로 재생성해
  평균 R² 0.469로 통일하고 predict_oof.py도 서빙 설정으로 고정.
  300트리 원본은 /tmp/oof_serving/에 백업. `V10_DESIGN.md` §7.2·§9(f) 참조.

## 29. LOT 상세 공정 파라미터 표시 (2026-11-10, 사용자 요청)
- 배경: LOT-2000(PASS, ex_li 4383)을 보던 사용자가 "어떤 파라미터가
  이슈를 만들었는지" 상세 페이지에서 볼 수 없었다. 원인 추정 카드는
  지원 FAIL 유형에만 나오고, 공정 파라미터 표 자체가 없었다.
- 표시: 상세 페이지에 '공정 파라미터' 섹션 추가 (원인 추정 카드 바로 아래,
  PASS LOT에도 나옴). (a) 실측 집계 특징 26개 — LOT 값·PASS 평균·
  PASS 표준편차·z, |z| 내림차순. (b) DOE 설정값 12개
  (lot_doe_settings). '영향 큰 근거만 보기 (|z| 1 이상)' 토글은
  CauseEstimate와 같은 패턴 — 화면 표시만 접고 모형은 안 건드림
  (localStorage 키 mes_params_impact_only).
- API: FastAPI GET /api/lots/{id}/features 응답에 evidence(26행,
  |z| 내림차순)와 sets(12개) 추가. 기존 features 키는 그대로 유지
  (/predict 자동 입력·회귀 테스트 영향 없음). Spring은 Map 그대로
  통과시켜 Java 변경 없음 (BFF 원칙 유지). 규격·임계값·모델 변경 없음
  (Ex-Li 규격 결정은 별건).
- 바뀐 파일: `backend/app.py`(/features 확장 + "21개" 문구 정정),
  `backend/tests/test_smoke.py`(신규 LOT-2000 설정값 테스트),
  `frontend/lib/api.ts`(LotFeatures 확장 + DOE_SET_VALUES),
  `frontend/components/LotParameters.tsx`(신규),
  `frontend/components/LotDetail.tsx`(섹션 삽입).
- 검증 (2026-11-10): pytest 21/21 통과 (기존 20 + 신규 1건).
  FastAPI 8000·Spring 8080으로 LOT-2000 확인 — li_ratio_set 1.063,
  evidence 26행. Playwright LOT-2000·LOT-0489 상세 페이지 렌더링
  확인 (행 38개 = 특징 26 + 설정 12), 토글 38→26행, 콘솔 오류 0건.
- VM 교체 메모: 작업 중 VM이 교체돼 있었다 (bind-address 127.0.0.1로
  초기화, mes 계정·DB 소실). mes_quality_v10.sql·mes_auth_v10.sql을
  PC용 zip(mes-quality-dashboard-pc-v10.zip)에서 복원해 프로젝트
  루트에 두고, vm-recover.sh가 v10 덤프를 복원하도록 고침.
  mes_auth는 Spring 기동 시 스키마 + 시드 재생성 (검증용 피드백·조치
  행은 복원 안 됨).

## 30. 품질 패널 규격 판정 표시 (2026-11-10, 사용자 원칙)
- 배경: 사용자가 "규격 상한·하한이 있는데 3σ·6σ를 넘지 않으면 경고조차
  하지 않는가? 규격에서 벗어나면 무조건 불량" 지적. 확인 결과 예측
  경고는 이미 규격 우선(warning_for: 규격 밖 → alert)이었고, 빈틈은
  품질 패널(실측값)에 판정 표시가 전혀 없던 것. PASS LOT인 LOT-2000도
  ex_li 4383(상한 4000 초과)이 판정 없이 나와 "왜이래"로 보였음.
- 규칙: 규격이 있는 항목은 값 < 하한 또는 값 > 상한이면 불량(빨간 배지,
  값도 빨간 굵은 글씨), 규격 안이면 합격(초록 배지). 규격이 없는 항목은
  판정 없음("-"). 판정은 현재 DB quality_specs 기준 — Ex-Li 4000은
  아직 가정값이라 v11 이후 결정되면 그때 바뀜.
- 바뀐 파일: `frontend/components/LotDetail.tsx`만 (specVerdict 헬퍼 +
  판정 열). API·백엔드·규격·모델 변경 없음.
- 검증 (2026-11-10): next build 통과. Playwright LOT-2000·LOT-0489
  상세 페이지 확인 — LOT-2000 ex_li_ppm 4383 불량, d50_um 3.73 합격;
  LOT-0489 ex_li_ppm 5346 불량, d50_um 3.38 불량(하한 3.4 미달).
  규격 없는 12개 항목은 판정 "-". 콘솔 오류 0건.

## 31. v11 — 잔류리튬 분리·수분 노출·규격 경고 밴드 (2026-11-10)
- 배경: 사용자 결정 2026-11-10. ① 잔류리튬 Li2CO3·LiOH 분리, 둘 다
  경고 2000ppm·불량 3000ppm (합계 기준 경고 4000·불량 6000은 문헌
  총량 상한 5000~6000과 일치). ② DOE Li/Me 5수준 1.020/1.025/1.030/
  1.035/1.040 (0.005 간격). ③ 습도는 투입이 아니라 노출 — "수분 도즈"
  표현은 틀렸고 "수분 노출"로 바꿈. ④ Cation mixing·수분 항목 추가.
- 문헌 근거: 완성품 분말에서는 수분 노출 시 올라가는 건 탄산리튬만
  (65% RH 7일: 577→919ppm, +59%), 수산화리튬은 거의 그대로. 건조는
  수화만 되돌리고 탄산화된 부분은 안 돌아옴 (Li2CO3는 725°C 이상에서야
  분해). 소성 전 혼합품 단계(우리가 모델링하는 단계)는 직접 검증한
  연구가 없음 — 메커니즘은 맞지만 수치 검증이 안 된 상태라 가정으로
  둠. LiOH 기체 휘발은 0.1mol% 미만이라 증발로 설명하지 않음.
  Cation mixing 문헌 평균 ~3%, 경고 >4%, 불량 >5~6%. 수분 상한
  300ppm (Karl Fischer). Li2CO3 상한 2000~3000, LiOH 상한 2000~4000.
  Li/Me 다결정 NCM811 최적 1.00~1.05, 평균 1.03. 교호작용 추가 조사
  완료 — 10개 넘는 후보 중 정식 ANOVA 교호작용 검정은 하나도 없고
  정량 계수가 없어 v11 미반영 (v11 이후 검토 사항). 대량 생산에서는
  받는 열량이 전체적으로 낮아지기 때문에 소성온도를 더 높여 설정함.
  설정 온도와 실제 받는 열량 사이의 관계는 부하/스케일에 달려 있음.
  생성기는 단일 라인 기준이라 이 스케일 효과는 모델링하지 않음
  (사용자 도메인 지적 2026-11-10). 투입/소성용기 적재 효과는 교호작용
  문헌 조사에서도 문헌이 없는 빈틈으로 확인됨.
- 데이터 변경: DOE li_ratio 5수준 균등 배정 (나머지 11개 인자는 v10과
  동일, LHS 범위 유지). 품질 항목 20개 → 22개 (ex_li_ppm 제거,
  li2co3_ppm·lioh_ppm·moisture_ppm 추가). 총 잔류리튬은 v10 ex_li
  생성식 그대로 계산 후 탄산염 비율(0.50 + 0.10×노출계수, 0.45~0.60
  클립)로 나눔. moisture_ppm은 노출 기반, 전형 100~300ppm·평균 ~200.
  MOISTURE_DOSE → MOISTURE_EXPOSURE (표시 "수분 노출").
  dose_hum(29~32존) → hum_exposure(투입 단계 노출). li_ni_mixing_pct
  분포를 문헌 평균 ~3% 수준으로 이동 (v10 평균 1.72 → v11 평균 3.02).
  생성기 `data_v11/generate_mes_data_v11.py` 신규, 시드 20261111.
- 설계와 달라진 점 (보정, 전부 가정으로 V11_DESIGN.md와
  data_v11/DESIGN_NOTES.md에 문서화): ① Li 결함 임계값 재보정 — v10
  임계값을 그대로 쓰면 LI_DEF_VOLAT 9건 → ~65건으로 폭증하고
  LI_EXCESS 0건이 됨. LI_DEF_VOLAT: li_ratio ≤ 1.020(최하위 DOE 수준)
  & hold_mean ≥ 896 (11건). LI_EXCESS: eff_li > 1.006 (새 eff_li 분포
  상위 꼬리, 10건; eff_li 최대값이 1.0094라 1.010 임계값은 0건이 됨).
  ② 총 잔류리튬 기준값 재보정 — v10 기준값 1750은 v10 Li/Me 범위에
  맞춰진 값이라 v11 범위에서는 PASS 총량 평균이 ~1787로 문헌
  평균(~3000)보다 한참 낮아짐. 기준값을 2950으로 올려 PASS 총량 평균
  ~3000(분리 항목 각 ~1500)이 되게 함. 항·계수는 v10 그대로.
  ③ hum_exposure = 진입 구간(1~5존) 주위 습도 평균 (투입기 자체 습도
  채널이 없어 대용으로 씀 — 가정). exposure_hours = 120/feed_set
  (가정). moisture = clip(200 + 2.0·(hum_exposure−55)·exposure_hours
  + N(0,25), 30, 650). 탄산염 비율 = clip(0.50 + 0.10·노출계수,
  0.45~0.60), 노출계수 = clip((hum_exposure−55)/25, 0, 1).
  ④ mixing 기준점 1.7 → 3.0 (a축·c축·용량·초기효율식도 함께 이동).
  i003 절편은 그대로 (평균 1.77 → 1.57, 문헌 전형 1.5~1.6과 일치).
- 결과 분포: PASS 1737 / FAIL 263 (13.15%). 원인별 최다 NOISE 61,
  PSD_D50_HIGH 42, EXLI_HIGH 27 (LI_EXCESS 10, MOISTURE_EXPOSURE 17).
  li2co3 1547±140, lioh 1447±94, 총 잔류리튬 2995±198, moisture
  202±51 (300 초과 33건), li_ni_mixing 3.02±0.20 (경고>4: 8건,
  불량>5: 4건), i003/i104 1.57±0.044 (1.2 미만 3건).
- 스키마 변경: quality_results에서 ex_li_ppm 제거, 3개 항목 추가
  (22개). quality_specs에 warn_min·warn_max 열 추가. li2co3_ppm·
  lioh_ppm: warn_max 2000, spec_max 3000. li_ni_mixing_pct: warn_max 4,
  spec_max 5. moisture_ppm: spec_max 300 (경고 없음). 나머지는 기존
  규격 유지 (d50 3.4~4.2, cu/fe 300, fines 11, i003/i104 하한 1.2).
  v10 서빙 파일은 `predict_models_v10.pkl`, `predict_meta_v10.json`으로
  보존. v10 덤프·DB·zip은 백업으로 유지, 덮어쓰지 않음.
- 분석·모델 변경: cause.py FEATURES 26개 유지 (dose_hum →
  hum_exposure, 라벨 "습도 노출량" 계열), MOISTURE_DOSE →
  MOISTURE_EXPOSURE. 예측 RF 목표 20개 → 22개 재학습. OOF는 서빙
  설정(100/127/5)으로 통일 — v10 메트릭 불일치 교훈. 예측 경고에
  warn 밴드 추가: fail(규격) 밖 → alert 유지, warn 밴드 → warn(주의).
  판정 우선순위는 규격 fail > 경고 밴드 > |z|>6 alert > |z|>3 warn.
  SPC는 D50 기준 유지.
- 프론트 변경: 품질 패널 판정 3단계 (합격 초록 배지 / 경고 노란 배지 +
  값 노란 표시 / 불량 빨간 배지). QUALITY_ITEMS 20개 → 22개
  (ex_li_ppm "Ex-Li" 제거, li2co3_ppm "Li2CO3"·lioh_ppm "LiOH"·
  moisture_ppm "수분" 추가). PredictForm "외기·공급" 그룹 키 hum_mean
  → hum_exposure. 원인추정 카드·LotParameters 라벨은 백엔드에서 오므로
  수정 불필요 ("수분 노출", "습도 노출량"). Spring 변경 없음 (Java
  코드에 ex_li/spec 참조 없음 — grep 확인).
- 참조 LOT (v11에서 새로 선정, v10 LOT-0489·LOT-0046·LOT-2000은 v11에
  없음): LOT-0606 (EXLI_HIGH + LI_EXCESS 1위, 총 잔류리튬 3835ppm,
  원인추정용), LOT-1101 (LI_EXCESS 2위, 예측 전부 ok라 예측 테스트용),
  LOT-0118 (warn 2건 — xrd_i003_i104 관리한계 이탈 + li_ni_mixing_pct
  규격 경고 상한 이탈 예상), LOT-0008 (첫 UNKNOWN), LOT-0259 (PASS +
  li2co3 2164 경고), LOT-0068 (PASS 대표, li2co3/lioh 1471, mixing
  3.04%, d50 3.76).
- 검증 (2026-11-10): 원인추정 오프라인 대조 100% (추정 가능 202건
  전건 적중, 단일 원인 기준). 예측 OOF 평균 R² 0.449 (Fe/Cu 제외
  0.402) — v10 0.469/0.415보다 소폭 하락. 하락의 주원인은 v10 ex_li
  (R² 0.965) 하나가 li2co3 0.672·lioh 0.376·moisture 0.737 세 항목으로
  나뉜 것. 항목별: moisture 0.737, li2co3 0.672, 방전 용량 0.698
  (v10 0.360에서 상승), a축 0.573 (v10 0.779에서 하락), 초기효율
  -0.013 (v10 0.137에서 하락 — 신호가 약해 예측 불가 수준).
  SPC D50 center 3.7993 / UCL 4.299 / LCL 3.2995 / 이탈 32건
  (run_8 17 + beyond_3σ 15). pytest 25/25 통과 (v10 21개 업데이트 +
  경고 밴드 신규 4건). Playwright LOT-0606·LOT-0118·LOT-0259·LOT-0008
  상세 렌더링 확인 — 22행, 새 항목 표시, ex_li 없음, "수분 노출"
  표시, "수분 도즈" 잔존 0건, LOT-0259 li2co3 경고 배지, LOT-0118
  경고 사유 2건 표시, 콘솔 오류 0건. 서버 4개 종단 검증 — Next 3000
  [200], FastAPI 8000 [401 인증 필요], FastAPI 8001 [401 via ::1],
  Spring 8080 /api/auth/me [401].
- 알려진 한계: 총 잔류리튬 분포가 실제보다 좁다 (표준편차 ~198).
  li2co3 경고(>2000) 21건·불량(>3000) 0건 — 불량 3000 밴드는 이 가상
  데이터에서는 도달하지 않음. EXLI_HIGH LOT 중 일부는 분리 항목이
  모두 규격 안에 들어 품질 패널에 불량·경고가 안 뜬다 — 불량 유형은
  fault(과잉 투입) 기준이고 패널 판정은 항목별 규격 기준이라서.
  대표 사례 LOT-0606 (총 잔류리튬 3835ppm, li2co3 1926·lioh 1909로
  모두 합격 판정). 합계 기준 경고 4000·불량 6000을 패널에 표시할지는
  2026-11-10 사용자 결정으로 미표시로 확정 — 결함(fault) 기준 불량
  유형과 항목별 규격 판정은 다른 관점이라 그대로 둠. 재학습 기능은
  설계만 유지하고 만들지 않음 (v10과 동일).
  PC용 zip v11은 만들지 않음.
- 바뀐 파일: `data_v11/generate_mes_data_v11.py`(신규),
  `data_v11/DESIGN_NOTES.md`(신규), `V11_DESIGN.md`(신규),
  `backend/cause.py`(hum_exposure, MOISTURE_EXPOSURE),
  `backend/app.py`(PANEL_ORDER 22개, warn 열, warning_for 경고 밴드,
  OOF v11 파일명), `backend/gen_wide_schema.py`(스키마 재생성),
  `backend/schema.sql`·`schema_mariadb.sql`(재생성),
  `ml/predict_oof.py`·`ml/train_predict_full.py`(v11),
  `backend/predictions_oof_v11.csv`·`backend/predict_metrics_v11.json`·
  `backend/predict_models.pkl`·`backend/predict_meta.json`(재생성),
  `backend/tests/test_smoke.py`(v11 기준값),
  `backend/tests/test_warnings.py`(경고 밴드 4건 추가),
  `frontend/lib/api.ts`(warn 열, QUALITY_ITEMS 22개),
  `frontend/components/LotDetail.tsx`(3단계 판정),
  `frontend/components/PredictForm.tsx`(hum_exposure, 22개),
  `frontend/components/WarningBadge.tsx`(22개),
  `frontend/components/SpcChart.tsx`(Ex-Li 주석 정리).

## 32. v12 — UNKNOWN 재정의: 복합 원인 + Man/Method/Environment (2026-11-10)
- 배경: 사용자 정의 2026-11-10. UNKNOWN은 정확한 원인을 모를 때만 —
  (a) 아주 많은 종류의 교호작용이 겹친 경우, (b) FAIL 원인이 파라미터·
  공정 문제가 아닌 경우 (통제 불가 요인: Man·Environment·Method).
  v11 NOISE (3% 순수 랜덤, 61건)는 측정값을 하나도 안 건드려 측정값
  22개 전부 정상인데 FAIL인 LOT이 나옴 — 사용자: "이 제품에는 문제가
  없어". NOISE는 교호작용도 아니고 Man·Method·Environment도 아니라
  정의에 안 맞음. 설계서 `V12_DESIGN.md` (§1~§11), 사용자 승인
  "일단 해보자" — 설계대로 진행, 결과 보고 다듬기로 함.
- 복합 원인 (§4): 공정 조건 8개를 운전자 그룹으로 묶어 2개 그룹 이상
  발화하면 defect_type UNKNOWN, 정답키 COMPOUND. 그룹: TEMP
  {LI_DEF_VOLAT, OVER_TEMP, UNDER_TEMP}, O2 {O2_LOW}, SPEED
  {HOLD_SHORT}, MOISTURE {MOISTURE_EXPOSURE}, LI {LI_EXCESS}, EXPLICIT
  {SEGREGATION, IMPURITY_NA_S, METAL_CONTAM}. 품질 조건 (d50/fines)은
  원인이 아니라 결과라 판정에 안 씀. 단일 그룹이면 v11 체인 순서대로
  첫 매치 원인을 고름.
- MME 이벤트 (§5): 공정 그룹 0개 + 품질 조건 미발화 (원래 PASS였을
  LOT) 중 2.5%를 별도 RNG (`np.random.default_rng(20261112)`)로 뽑아
  3등분. MAN: mixing +2.5 (약 5.5, 규격 5 초과) — mixing 계산 직후,
  i003·a/c축·capacity·초기효율 계산 전. 이벤트 equipment_id OPERATOR,
  zone 1, code MAN-MIX-DEV, "혼합 조건 설정 오류(양이온 혼합 상승)".
  METHOD: fines 11.5~13.0 균일분포 (규격 11 초과) — fines 계산 직후,
  bet 계산 전. equipment_id JETMILL, zone 32, code METHOD-MILL-DEV,
  "분쇄 조건 실행 편차(미분 증가)". ENVIRONMENT: moisture 380~480
  균일분포 (규격 300 초과) — moisture 계산 직후. equipment_id PLANT,
  zone 32, code ENV-HUM-SPIKE, "소성 후 보관 중 외기 습도 급상승
  (수분 증가)". ENV 하한 380은 기저 수분 최대 325를 항상 넘기기 위한
  값 (처음 쓴 320~450은 0.1%에서 bump가 안 됨). MME 이벤트는
  equipment_events 테이블에 적재 (스키마 변경 없음). 정답키
  (COMPOUND/MAN/METHOD/ENVIRONMENT)는 DB에 넣지 않음 (정답 분리 원칙).
  조사자는 LOT 상세 이벤트 목록에서 단서를 봄: UNKNOWN + MME 이벤트
  있음 = 공정 외 요인 / UNKNOWN + 이벤트 없음 = 복합 원인.
- 체인 재구성 (§6): if/elif 첫 매치 → 전부 평가 후 판정. ① 공정 조건
  8개 평가 → ② 그룹 2개 이상 → COMPOUND ③ 그룹 1개 → 해당 원인
  ④ 그룹 0개 + MME 당첨 → MME + UNKNOWN (이 분기에서는 d50/fines
  품질 조건을 검사하지 않음) ⑤ 그룹 0개 + MME 미당첨 + d50/fines 조건
  → PSD_D50_HIGH/LOW, FINES_EXCESS ⑥ 그 외 PASS. MME 자격은 '원래
  PASS였을 LOT'에만 적용. 메인 RNG 스트림 보존: v11 NOISE 추첨 자리에
  더미 `np.random.random()` 1번을 그대로 소비. MME 추첨·bump는 전부
  별도 RNG.
- 재현성: mes_synthetic_v12.csv = v11과 바이트 단위 동일, doe_design·
  lot_features 동일. 패널값이 바뀐 LOT은 정확히 50건, 전부 MME.
  lot_results·answer_key·equipment_events만 다름. v11 생성기·파일
  그대로 둠.
- 결과 분포: PASS 1748 / FAIL 252 (12.6%). UNKNOWN 55 (MME 50 +
  COMPOUND 5), PSD_D50_HIGH 42, EXLI_HIGH 26, PSD_D50_LOW 23,
  EDS_RATIO_OFF 23, MAGNETIC_FOREIGN_MATTER 19, PSD_SPAN_WIDE 19,
  CAPACITY_LOW 16, XRD_CATION_MIXING 15, XRD_GRAIN_SIZE_UP 12,
  PSD_BET_FINES 2. MME 내역: MAN 25, METHOD 15, ENVIRONMENT 10
  (3등분은 확률 기준이라 편차 있음). NOISE 0건. 커버리지 197/252 =
  78.2%. 복합 5건: LOT-0252, LOT-0355, LOT-0359, LOT-0361, LOT-0545.
  LOT-0008은 v12에서 PASS (디자인 게이트 통과). LOT-0169는
  LI_DEF_VOLAT 유지 (LI_DEF_VOLAT+OVER_TEMP는 둘 다 TEMP 운전자라
  복합 아님).
- MME 규격 초과 전건 확인: MAN 25/25 mixing > 5 (최소 5.16, 최대
  5.78), METHOD 15/15 fines > 11 (최소 11.6, 최대 13.0), ENV 10/10
  moisture > 300 (최소 380.4, 최대 477.8). 이벤트: STOP 88, ALARM 31,
  MAN 25, METHOD 15, ENVIRONMENT 10, 합계 169건. 비MME 이벤트는 v11과
  내용까지 동일.
- 원인추정 검증 (validate_cause.py, SQLite v12 DB + v12 정답키):
  100%. 순위 모드 57/57 (CAPACITY_LOW 16/16, EXLI_HIGH 26/26,
  XRD_CATION_MIXING 15/15), 기여도 모드 140/140 (EDS_RATIO_OFF 23,
  MAGNETIC_FOREIGN_MATTER 19, PSD_BET_FINES 2, PSD_D50_HIGH 42,
  PSD_D50_LOW 23, PSD_SPAN_WIDE 19, XRD_GRAIN_SIZE_UP 12). cause.py는
  안 건드림 (UNKNOWN은 SUPPORTED_TYPES 밖이라 추정 미지원 그대로).
- 예측 OOF (서빙 설정 100/127/5, 5-fold): 평균 R² 0.409 (Fe/Cu 제외
  0.358) — v11 0.449/0.402에서 하락. 하락은 MME 효과 때문으로 설계상
  예상된 것: MME는 공정 특징에서 예측할 수 없는 품질 편차라 해당
  항목만 R²이 떨어짐. mixing 0.311→0.078, fines 0.422→0.236, moisture
  0.737→0.652, 하류 a축 0.573→0.471, i003 0.158→0.063, 방전 용량
  0.698→0.607, bet 0.586→0.505. 나머지 15개 항목은 v11과 동일
  (±0.002 이내). 모델 재학습 완료 (predict_models.pkl 40.6MB, 22개
  항목, 입력 26개).
- SPC D50 (PASS 기준): center 3.8005 / UCL 4.2994 / LCL 3.3016 / 이탈
  34건 (run_8 18 + beyond_3σ 16). v11 대비 center +0.0012, 이탈
  32→34 (PASS 집합이 바뀌어서; D50 자체는 MME 효과 대상이 아님).
- 회귀 테스트: pytest 25/25 통과. 기준값 갱신 (test_smoke.py): stats
  1748/252/12.6%/87.4%/PSD_D50_HIGH 42/16.7%/197/55/78.2%, LOT-0606
  margin 2.91→2.93 (PASS 기준선 이동), LOT-0008 참조를 LOT-0055
  (METHOD, 첫 UNKNOWN)로 교체 (cause 미지원·unestimated 큐 첫 항목·
  유사 LOT top LOT-0411 PASS 거리 3.228), SPC 3.8005/4.2994/3.3016/
  34건. test_warnings.py는 그대로. 예측 테스트 LOT-1101·LOT-0118은
  허용오차 내 그대로 통과 (moisture 예측 240.96→240.76, mixing 예측
  4.25→4.23).
- 프론트·백엔드: backend/app.py LOT 상세 이벤트 조회에 event_type
  추가, frontend/lib/api.ts 이벤트 타입에 event_type 추가,
  frontend/components/LotDetail.tsx 이벤트 목록에 event_type 표시.
  Playwright 스모크: 로그인 → 홈 2000/1748/252/12.6% 표시 →
  LOT-0055 (METHOD, METHOD-MILL-DEV, "분쇄 조건 실행 편차")·LOT-0093
  (MAN, MAN-MIX-DEV)·LOT-0471 (ENVIRONMENT, ENV-HUM-SPIKE) 상세에서
  event_type·코드·메시지 표시 확인, 콘솔 오류 0건. 서버 4개 종단 검증
  — Next 3000 [200], FastAPI 8000 [401 인증 필요], FastAPI 8001
  [401 via ::1], Spring 8080 /api/auth/me [401].
- 안 바뀐 것: cause.py, DOE 12개 인자·수준, 품질 항목 22개, 규격값,
  SPC 기준, Phase 7~9 기능, DB 스키마, UNKNOWN 큐·유사 LOT API.
- 알려진 한계·미결정: MME 효과 크기·발생률 2.5%·3등분, 복합 운전자
  그룹分け는 문헌값이 아니라 "규격 밖으로 밀어낸다"는 설계 선택 —
  결과 보고 뒤 사용자가 다듬기로 함. 복합 UNKNOWN의 근거는 "원인이
  둘이라 하나만 찍으면 답이 불완전해서" — 추정기는 5건 중 4건에서
  1위를 확신 있게 찍고 LOT-0252만 동점 (3.37 대 3.37)이라, 사용자가
  한 번 더 볼 항목으로 남김. MME 때문에 예측 R²이 떨어지는 것은
  설계상 의도된 trade-off — 공정 외 요인은 공정 데이터만으로 예측할
  수 없음. v12 덤프 mes_quality_v12.sql (14,169,062 bytes, USE 문
  없음 — PC에서 mes_quality 선택 후 실행). PC용 zip v12는 만들지 않음
  (2026-11-10 사용자 결정 — GitHub에서 git pull로 받음).
- 바뀐 파일: `V12_DESIGN.md`(신규), `data_v12/`(신규 — 생성기·
  build_sqlite·load_mariadb·CSV 6개, mes_synthetic 25MB는 .gitignore),
  `mes_quality_v12.sql`(신규), `mes_quality_v12.db`(SQLite 백업, 커밋
  제외), `backend/app.py`(OOF v12 파일명, 이벤트 조회 event_type),
  `backend/predictions_oof_v12.csv`·`backend/predict_metrics_v12.json`·
  `backend/predict_models.pkl`·`backend/predict_meta.json`(재생성),
  `backend/predict_models_v11.pkl`·`backend/predict_meta_v11.json`
  (v11 백업, 커밋 제외), `backend/tests/test_smoke.py`(v12 기준값),
  `frontend/lib/api.ts`(이벤트 event_type),
  `frontend/components/LotDetail.tsx`(이벤트 event_type 표시),
  `ml/predict_oof.py`·`ml/train_predict_full.py`(v12 경로),
  `scripts/vm-recover.sh`(v12 덤프 복원), `RUN_ON_PC.md`(v12 숫자),
  `.gitignore`(mes_synthetic_v12·v11 모델 백업·v11 덤프).

## 33. v13 — 테스트셋·학습 R²·경고 지표·검증 기반 하이퍼파라미터·MLOps·특성 중요도 (2026-11-10)
- 배경: 1장 교안(ML/DL 개요, 6:2:2 분리·K-겹 CV·과소/과적합 진단·
  MLOps) 기준 부족점 6가지 + 사소한 3가지 수정. 설계서
  `V13_DESIGN.md` (§1~§15). 데이터 재생성 없음 (v12 데이터 2,000 LOT
  그대로, mes_quality_v12.sql 유지). 사용자 결정 2026-11-10: MLOps는
  설계만이 아니라 재학습까지 전부 (11월 9일 결정 번복).
- 테스트셋 (§3): 400건(20%) 층화 추출, 시드 20261113 고정.
  `data_v13/test_split.csv` (lot_id, split) + `test_split_meta.json`
  으로 고정. 학습 1,600건 (PASS 1398 / FAIL 202), 테스트 400건
  (PASS 350 / FAIL 50). OOF는 학습용 1,600건으로만 계산
  (StratifiedKFold, result 기준 — 사소한 수정 (b)). 테스트는
  1,600건 학습 모델로 한 번만 평가하고 고정. 서빙 모델은 전체
  2,000건으로 재학습하되 보고 숫자는 테스트 1회 측정값. 원인추정
  기준선 pass_stats()도 학습용 1,600건 PASS로만 계산 (cause.py 추정
  로직은 안 건드림 — 스키마 게이트로 li2co3_ppm 컬럼이 있을 때만
  분할 적용).
- 과적합 진단 (§4): 학습 R²(1,600건 in-sample)을 항목별로 계산해
  OOF R²과 나란히 `predict_metrics_v13.json`에 저장 (gap =
  train−OOF). UI에도 학습 R² 컬럼 추가. 최종 설정 기준 평균 학습
  R² 0.704 (Fe/Cu 제외 0.676), 평균 간격 0.294.
- 경고 재현율·정밀도 (§5): OOF 예측값에 Phase 7 경고 규칙(규격
  이탈→alert, |z|>6→alert, 3<|z|≤6→warn, 규격 경고 밴드→warn;
  R²<0.2 "신뢰도 낮음" 항목은 경고에서 제외)을 적용해 LOT별 경고
  여부 정함. OOF-학습용 재현율 0.371·정밀도 0.824·정확도 0.911·거짓 경고율
  0.011 (TP 75 / FP 16 / FN 127 / TN 1382). 테스트 재현율 0.32·
  정밀도 0.571·정확도 0.885·거짓 경고율 0.034 (TP 16 / FP 12 / FN 34 / TN 338).
  정확도 = 맞힌 LOT / 전체 LOT. 대부분이 PASS라 정확도는 높게 나오니 경고 성능은 재현율·정밀도로 본다.
  결함별 재현율: EDS_RATIO_OFF·MAGNETIC·PSD_SPAN_WIDE·PSD_BET_
  FINES 1.0, EXLI_HIGH 0.789, PSD_D50_LOW 0.111, CAPACITY_LOW
  0.091, XRD_CATION_MIXING 0.077, UNKNOWN 0.043, PSD_D50_HIGH
  0.031, XRD_GRAIN_SIZE_UP 0.0. 해석: 경고는 "울리면 대개 맞다"
  (정밀도 0.82)가 "안 울리면 대개 놓친다"(재현율 0.37)는 뜻 — RF
  회귀 예측이 평균 쪽으로 수축돼 극단값을 잘 안 내서, d50 R²이
  0.583인데도 D50_HIGH 재현율은 0.031. `backend/warning_metrics_
  v13.json`, GET /api/model/warnings, /predict 페이지 "예측 경고
  성능" 카드.
- 하이퍼파라미터 (§6): 격자 12개 조합 (n_estimators {100,200} ×
  max_leaf_nodes {63,127,255} × min_samples_leaf {2,5}), 학습용
  1,600건 5-fold OOF, 프로브 4개 항목(li2co3/d50/grain/eds_ni)
  평균 R²으로 선택. 결과 범위 0.450~0.455 (차이 0.005). 200트리가
  100트리보다 근소하게 낫고, min_samples_leaf=2가 5보다 낫고, leaf
  수는 영향 작음. **선택: 200/63/2** (0.455; 200/127/2와 동점이나
  pkl 작은 쪽). 현행 100/127/5는 0.450으로 최하위권. 서빙 pkl
  40.7MB (≤ 약 50MB 상한 안 — leaf 63이라 트리당 노드가 절반이라
  200트리인데도 100/127 pkl과 비슷한 크기). `ml/hparam_search_
  v13.json`, `ml/selected_config_v13.json`.
- MLOps (§7): 예측 RF만 대상, 수동 ADMIN 버튼 트리거, 학습
  FastAPI·제어/이력/감사는 Spring, 교체 전 OOF 게이트, 버전 기록.
  모니터링 GET /api/model/monitoring (최근 LOT 100건 드리프트 —
  학습 범위 feature_ranges와 비교; 커버리지; 경고율). 정적 가상
  데이터라 드리프트 0.0. 재학습: ADMIN 트리거 → Spring POST
  /api/model/retrain (PENDING 행 + 감사) → FastAPI POST
  /api/model/retrain (백그라운드 스레드, 즉시 202 {job_id,
  RUNNING}) → OOF + 테스트 재계산 → 게이트 (새 OOF 평균 R²(Fe/Cu
  제외) ≥ 기존 − 0.02, 새 테스트 평균 R²(Fe/Cu 제외) ≥ 기존 −
  0.02) → 통과 시 pkl 교체(구버전 백업) + meta 갱신 + OOF/테스트
  파일 교체 + 캐시 초기화, Spring이 상태 폴링으로 ACTIVE 확정 +
  감사(RETRAIN_APPROVED). 거부 시 후보 pkl을 predict_models_
  candidate_<버전>.pkl로 남기고 현행 유지, REJECTED + 감사
  (RETRAIN_REJECTED). 롤백 POST /api/model/rollback (ADMIN, 백업
  pkl 복원). 버전 체계 v13.0 초기, 재학습마다 minor +1. 버전 백업은
  `backend/model_versions/<버전>/` 디렉토리에 pkl + meta + 메트릭
  + 예측 파일 전부 (로컬만, .gitignore). 새 테이블 mes_auth
  model_version (JPA ddl-auto=update). 재학습 잡 상태는 FastAPI
  메모리 한정 (재시작 시 소실, 버전 테이블이 durable 기록).
  라이브 검증 (2026-11-10): job a099f1af APPROVED, v13.0→v13.1
  (게이트: 새 OOF 제외 0.356 = 기존 0.356, 새 테스트 제외 0.333 =
  기존 0.333 — 정적 데이터라 동일), model_version 행 + 감사 로그
  RETRAIN_APPROVED 확인, 롤백으로 v13.0 복원 확인 (ROLLED_BACK 행,
  메트릭 원값 복원). 거부 경로는 게이트 단위 테스트로 확인.
- 특성 중요도 (§8): feature_importances_(MDI)를 서빙 모델에서 추출
  해 predict_meta.json에 저장 (항목별 상위 5개 + 전체 평균 상위
  5개). 전체 평균 상위: li_mean 0.106, hum_exposure 0.0967,
  feed_std 0.0885, theta 0.0548, log_theta 0.0531. 항목별: d50 —
  jm_rpm 0.1785, hold_t 0.1533, jm_feed 0.146; li2co3 —
  hum_exposure 0.6234 (수분→Li2CO3 기전과 일치), hum_max 0.137;
  moisture — hum_exposure 0.8256; grain — theta 0.3371, log_theta
  0.3006; xrd_a_axis — li_mean 0.716; eds_ni_std — feed_std 0.9627;
  fe_mag — fe_mean 0.5616, fe_max 0.4341. LOT 상세 예측 카드와
  /predict 결과표에 "주요 동인" 컬럼, 카드 상단에 전체 평균 상위
  3개. MDI 편향(연속형·분할 많은 특성 유리) 한 줄 명시.
- 사소한 3가지 (§9): (a) 스케일러 원칙 문서화 — OOF는 폴드별
  훈련분으로만 적합, 최종 서빙 모델은 "모델이 학습하는 데이터와
  같은 데이터"로 적합, 재학습 시 스케일러는 학습 풀(테스트 분할
  제외)로만 적합. (b) OOF KFold → StratifiedKFold(result 기준).
  (c) MAE 화면 표시 — LOT 상세 예측 카드 표에 MAE 컬럼 추가
  (/predict 결과표에는 이미 있음).
- 공유 파이프라인 모듈: `ml/model_pipeline.py` (신규) — 분할 로드,
  데이터 로드, OOF 실행, 학습 R², 테스트 평가, 경고 지표, 하이퍼파라
  미터 탐색, 서빙 모델 학습, 특성 중요도를 함수로 묶음.
  predict_oof.py·train_predict_full.py·FastAPI 재학습이 같은 모듈을
  씀.
- 실측 숫자 (최종 설정 200/63/2): OOF 평균 R² **0.410** (Fe/Cu
  제외 0.356), 학습 R² 0.704 (제외 0.676), 간격 0.294. 테스트 평균
  R² **0.390** (제외 0.333), 평균 MAE 7.461 (항목 단위가 달라 참고용).
  v12 0.409/0.358보다 OOF 평균은 소폭 올랐고 (0.410), Fe/Cu 제외는
  거의 동일 (0.356). 원인추정 100% 유지 (197/197). SPC 기준은 전체
  PASS 그대로 (v12와 동일). pytest **35/35** 통과 (25개 기존 +
  test_model_v13.py 10개 신규). Playwright 스모크 12/12 PASS
  (로그인 → 홈 1748/252 → LOT-1101 예측 카드 → /predict 경고 성능
  카드 → /model v13.0 → 콘솔 오류 0건 → 모바일 오버플로 0px).
  서버 4개 종단 — Next 3000 [200], FastAPI 8000 [401], FastAPI 8001
  [401 via ::1], Spring 8080 /api/auth/me [401].
- 기준값 변경 (설정 변경 때문): LOT-1101 li2co3 1753.74→1741.77,
  lioh 1532.85→1503.12, moisture 245.74→244.94. LOT-0118은 최종
  모델에서 경고 0건이 됨 (li_ni_mixing 예측 4.0975→3.3896, 경고
  밴드 4 미만) — 경고 예시 LOT을 LOT-0606으로 교체 (bet_m2g z
  3.31, lioh z 3.61, 둘 다 "관리한계 이탈", 요약 {ok 20, warn 2,
  alert 0}).
- 빌드 중 VM 교체 (2026-11-10): 탐색 11/12 완료 시점에 런타임
  재시작 + VM 교체. MariaDB·JDK·gradle.properties·cacerts 소실,
  ~/workspace는 그대로. vm-recover.sh의 apt-get update가 1차 시도
  12분 멈춤 (목록 다운로드 305MB에서 정체) → 중단, 2차 시도에서
  update 완료 (27.4MB, 6분 4초, backports 1건 실패 무시) → apt
  install 성공, 수동으로 cacerts·gradle.properties·bind-address
  ::·DB·v12 덤프 복원 (PASS 1748 / FAIL 252). 중단된 탐색은 처음부터
  재실행 (47분 40초) — 12개 조합 전부 중단 전 결과와 소수점 3자리까지
  동일하게 재현돼 결정성 확인. 재발 방지용으로 hparam_search.py에
  조합별 중간 저장 추가 (`hparam_search_v13.json`, partial 플래그).
  vm-recover.sh는 고치지 않음 (스크립트 자체는 맞고 apt 속도 문제).
- 안 바뀐 것: 데이터 파일(data_v12/, mes_quality_v12.sql,
  mes_quality_v12.db), v11/v12 생성기·파일, cause.py 추정 로직
  (기준선 데이터만 1,600건으로 바뀜), DOE 12개 인자·수준, 품질 항목
  22개, 규격값, SPC 기준(전체 PASS 그대로), Phase 7~9 기능, DB
  스키마(mes_quality), UNKNOWN 큐·유사 LOT API, V12_DESIGN.md §11
  부록 보호 대상.
- 바뀐 파일: `V13_DESIGN.md`(신규), `ml/model_pipeline.py`·
  `ml/make_test_split.py`·`ml/evaluate_test.py`·
  `ml/hparam_search.py`·`ml/warning_metrics.py`(신규),
  `ml/predict_oof.py`·`ml/train_predict_full.py`(공유 모듈 사용 +
  설정 파일·버전 v13.0), `ml/hparam_search_v13.json`·
  `ml/selected_config_v13.json`(신규), `data_v13/`(신규 — 분할
  파일), `backend/app.py`(OOF v13 + 테스트 병합 로드, train_r2·
  gap·importances·prediction_source, MLOps 엔드포인트 8개),
  `backend/cause.py`(기준선 테스트 분할 필터),
  `backend/predictions_oof_v13.csv`·`backend/predict_metrics_v13.
  json`·`backend/predictions_test_v13.csv`·
  `backend/test_metrics_v13.json`·`backend/warning_metrics_v13.
  json`·`backend/predict_models.pkl`·`backend/predict_meta.json`
  (재생성), `backend/tests/test_model_v13.py`(신규 10개),
  `backend/tests/test_smoke.py`(LOT-1101·LOT-0606 기준값),
  `auth-service/.../model/`(신규 — ModelVersion·ModelVersionRepo-
  sitory·ModelController), `auth-service/.../config/SecurityConfig.
  java`·`auth-service/.../predict/FastApiClient.java`(모델 API),
  `frontend/lib/api.ts`(v13 필드 + 모델 API),
  `frontend/components/PredictEstimate.tsx`·
  `frontend/components/PredictForm.tsx`(학습 R²·MAE·주요 동인·
  경고 성능 카드), `frontend/app/model/page.tsx`·
  `frontend/components/ModelMonitor.tsx`(신규 — /model 페이지),
  `frontend/app/layout.tsx`("모델 관리" 링크),
  `scripts/smoke_v13.py`(신규 — /tmp가 아니라 scripts/에 저장),
  `RUN_ON_PC.md`(v13 숫자), `.gitignore`(model_versions/·
  candidate pkl).

## 34. v13 표시 패치 — UNKNOWN LOT 품질 위반 유형 함께 표시 (2026-11-10)

- v12 미결정 "복합 원인 판정 규칙 다듬기"에서 사용자가 정한 방향
  ("품질 위반 유형도 함께 표시"). 복합 원인 규칙(생성기 2개 그룹 이상
  발화 → UNKNOWN/COMPOUND)은 바꾸지 않았다. 표시 패치라 모델 변경이
  아니다 (model_versions/ 미변경, 데이터 재생성 없음).
- `backend/app.py::quality_defect_types(qrow, specs)`: 품질 패널 실측값 +
  DB quality_specs로 유형 유도. 규격 이탈만 보고 경고 밴드는 제외.
  매핑: d50 하한/상한 → PSD_D50_LOW/HIGH, fines > 11 → PSD_BET_FINES,
  li2co3/lioh > 3000 → EXLI_HIGH, mixing > 5 또는 i003 < 1.2 →
  XRD_CATION_MIXING, fe/cu > 300 → MAGNETIC_FOREIGN_MATTER. 수분은
  대응 유형이 없어 제외, psd_span·EDS·용량·grain·bet은 규격이 없어 제외.
- LOT 상세 응답 + `/api/lots/unestimated` 응답에 `quality_defect_types`
  ({code, name} — 명사형) 포함. Spring `UnknownQueueService.QueueItem`에
  `qualityDefectTypes`를 추가해 `/api/unknown-queue`까지 전달.
  프론트엔드: LOT 상세(UNKNOWN LOT에 한해, 원인 추정 카드 아래)와
  UNKNOWN 큐(/unknown, "품질 위반 유형" 열)에 표시. 위반이 없으면
  "위반 없음".
- 실측: LOT-0355 → [PSD_D50_LOW], LOT-0545 → [MAGNETIC_FOREIGN_MATTER],
  LOT-0252·0359·0361 → [], LOT-0055 → [PSD_BET_FINES], LOT-0093 →
  [XRD_CATION_MIXING], LOT-0471 → []. pytest 52/52 (신규 17개),
  Playwright 스모크 11/11 (`scripts/smoke_quality_defects.py`, 신규),
  v13 회귀 스모크 12/12. 서버 4개 종단 확인 (Next 3000 [200], FastAPI
  8000/8001 [401], Spring 8080 [401]).
- 변경 파일: `backend/app.py`(헬퍼 + 상세·큐 응답),
  `backend/tests/test_quality_defects.py`(신규 17개),
  `auth-service/.../unknownqueue/UnknownQueueService.java`(QueueItem 필드),
  `frontend/lib/api.ts`(타입),
  `frontend/components/LotDetail.tsx`·`frontend/components/UnknownQueue.tsx`
  (표시), `scripts/smoke_quality_defects.py`(신규), `V13_DESIGN.md`(§16).
- 빌드 중 VM 교체 (v13 이후 두 번째): MariaDB 새로 뜸 → 수동 복원
  (bind-address ::, mes 계정·DB 생성, v12 덤프 복원 2000건,
  gradle.properties·cacerts 재생성).

## 35. 불량 유형 정립 — 목록·큐·상세 통일 + 수분 코드 추가 (2026-11-10)

- 사용자 지적: 목록에서는 미분과다·수분과다·양이온혼합 LOT이 UNKNOWN으로
  표기되고, 상세보기에 들어가야 품질 위반 유형이 나온다. 원인은 용어 혼용:
  목록의 "불량 유형" 열은 원인 쪽 라벨(defect_type)인데, 상세의 품질 위반
  유형은 측정 쪽 라벨인데 같은 단어를 썼다. 수분은 코드가 없어 상세에도 안 떴다.
- 정립: 불량 유형 = 품질 쪽 (실측 규격 위반에서 유도 — "제품에 무엇이
  잘못됐는지"). 원인추정 = 공정 쪽 (단일 공정 원인을 특정한 판정).
  UNKNOWN은 원인 쪽에만 남긴다 (MME·COMPOUND는 단일 공정 원인을 특정할 수
  없어서 UNKNOWN — 추정기의 오추정을 막는 의도된 장치). 사용자 정정:
  원인 쪽 라벨은 '원인'이 아니라 '원인추정'.
- defect_type은 생성기의 원인 라벨(합성 데이터 기준 정답), 후보 점수는
  추정기의 추론 결과(MES 데이터만으로 매긴 z-score 순위). 상세 페이지의
  "원인 추정" 카드는 추정기 추론, 통일 블록의 "원인추정" 줄은 defect_type.
  겹치지 않게 블록의 추정기 1위 표기는 "추정기 1위:"로 했다.
- 백엔드: 수분 매핑 추가 (moisture_ppm > 300 → MOISTURE_HIGH "수분 과다",
  PANEL_ORDER 순서 유지). GET /api/lots에 LOT별 quality_defect_types 포함
  (quality_results + specs 한 번에 조회, PASS 행도 계산하고 표시는 프론트엔드).
- 프론트엔드: 목록에 "불량 유형" 열(FAIL에서 비면 "규격 위반 없음", PASS는
  "-") + "원인추정" 열(UNKNOWN은 "미특정"). 상세는 모든 FAIL LOT에 보이는
  통일 "불량 유형" 블록(위반 목록 + 원인추정 + 추정기 1위 + 두 축 설명 —
  FAIL인데 측정값이 규격 안에 있는 경우도 명시). 큐 열 라벨 "원인추정"/"불량 유형"으로 통일.
- 원인 추정 데이터는 LotDetail에서 한 번만 불러 CauseEstimate 카드와 통일
  블록이 함께 쓴다 (중복 호출 없음). CauseEstimate는 부모가 주면 그걸 쓰고,
  안 주면 직접 불러온다.
- 실측: 목록 LOT-0355 → D50 하한 이탈, LOT-0545 → 금속 이물, LOT-0093 →
  양이온 혼합 과다, LOT-0055 → 미분 과다, LOT-0471 → 수분 과다 (전부
  원인추정 "미특정"), PASS 행 "-". LOT-0252·0359·0361 → "규격 위반 없음"
  (FAIL이나 측정값은 규격 안). pytest 56/56 (신규 4개), Playwright 통일
  스모크 32/32 (신규), 기존 스모크 13/13 (라벨 기대값 수정), v13 회귀 12/12.
  서버 4개 종단 확인 (Next 3000 [200], FastAPI 8000/8001 [401], Spring 8080 [401]).
- 변경 파일: `backend/app.py`(수분 매핑 + 목록 응답),
  `backend/tests/test_quality_defects.py`(신규 4개),
  `frontend/lib/api.ts`(타입), `frontend/components/LotList.tsx`·
  `frontend/components/LotDetail.tsx`·`frontend/components/CauseEstimate.tsx`·
  `frontend/components/UnknownQueue.tsx`(표시·라벨),
  `scripts/smoke_defect_types_unified.py`(신규),
  `scripts/smoke_quality_defects.py`(라벨 기대값 수정),
  `V13_DESIGN.md`(§17).

## 36. 불량 유형/원인추정 정립 정정 — 목록·상세·큐 전부 바로잡기 (2026-11-10)

- 이전 패치(e0a838e, §35)에서 defect_type 칸에 "원인추정"이라고 붙인 것이
  잘못이었음이 사용자 지적로 확인됐다. defect_type은 불량 유형(품질 쪽)이지
  원인이 아니다. 원인추정은 추정기의 1위 후보다. e0a838e를 되돌리지 않고
  그 위에 정정한다 (quality_defect_types·수분 MOISTURE_HIGH·목록 API 포함은
  그대로 유효).
- 정정된 정의: 불량 유형 = defect_type 표시명(특정됐을 때). UNKNOWN이면
  quality_defect_types(측정 유도), 비어 있으면 "규격 위반 없음". 원인추정 =
  추정기 1위 후보 표시명. 특정 LOT은 estimate() 1위, UNKNOWN은 MME 요인
  (MAN "인적 요인" / METHOD "작업 방법" / ENVIRONMENT "환경 요인") 또는
  "복합원인", PASS는 표시 없음("-"). 원인 표시명은 cause.py에 이미 있는
  것을 그대로 쓴다.
- 표시명 겹침 2건 (기록 — 코드 변경 없음): ① METAL_CONTAM "금속 이물"이
  불량 유형 MAGNETIC_FOREIGN_MATTER의 표시명과 같다. 원인추정 칸에는 원인
  코드의 표시명을 그대로 쓴다 (사용자가 "금속이물"을 원인 표시로 직접
  지목). 특정 MAGNETIC LOT(LOT-0107)은 두 칸에 모두 "금속 이물"이 뜬다.
  ② D50 겹침: 원인 후보 코드가 불량 유형 코드와 같다 (PSD_D50_HIGH →
  "D50 과대 (분쇄·유입 기여)", PSD_D50_LOW → "D50 과소 (분쇄·유입 기여)").
  그래서 코드 집합이 겹치지 않는다고 단언하지 않고 표시명 수준으로
  구분한다 (LOT-0032: 원인추정 "D50 과대 (분쇄·유입 기여)" vs 불량 유형
  "D50 상한 이탈"). cause.py는 건드리지 않는다.
- LOT-0545 정정: defect_type이 UNKNOWN이다 (품질 위반만
  MAGNETIC_FOREIGN_MATTER). 원인추정은 "복합원인", "금속 이물"은 불량 유형
  칸. METAL_CONTAM 1위는 직접 estimate()(score 25.72) + 특정 LOT-0107
  (score 28.65)로 확인한다.
- 백엔드: `DEFECT_TYPE_NAMES`(defect_type 코드 전체 — 겹치는 코드는 같은
  표시명, 없는 4개는 명사형 추가: PSD_SPAN_WIDE "입도 분포 확산",
  EDS_RATIO_OFF "조성 비율 이탈", XRD_GRAIN_SIZE_UP "결정립 크기 증가",
  CAPACITY_LOW "방전 용량 저하"), `MME_FACTOR_NAMES`, `cause_estimate_for`
  (PASS → None, 특정 → estimate() 1위, UNKNOWN → MME 요인/복합원인),
  `_cause_estimates_for_page`(events를 lot_id IN 한 번으로 조회,
  estimate()는 FAIL LOT마다 호출 — 로직 재사용). GET /api/lots,
  /api/lots/{lot_id}, /api/lots/unestimated에 `cause_estimate` +
  `defect_type_name` 포함. 목록 응답 시간: 50건 0.08초, UNKNOWN 500건
  0.04초, FAIL 500건 전체 6.25초 (추정기 LOT별 계산 — 정상 페이지는 50건).
- 프론트엔드: 목록 "불량 유형" 열 = defect_type 표시명 / 품질 위반 유형 /
  "규격 위반 없음", "원인추정" 열 = cause_estimate 표시명, PASS 행은 둘 다
  "-". 상세 머리말·통일 블록의 "원인추정" 줄을 1위 원인 표시명으로 합치고
  "추정기 1위:" 표기는 삭제. CauseEstimate 카드(전체 순위)는 그대로. 큐
  "원인추정" 열 = cause_estimate("복합원인"/MME 요인), "불량 유형" 열은
  quality_defect_types 그대로. 큐는 Spring 경유라 `UnknownQueueService`에
  cause_estimate 패스스루만 추가 (분석 로직 변경 없음).
- 실측: pytest 68/68 (신규 12개), Playwright 통일 스모크 50/50 (목록 7건 +
  /unknown 행별 5건 + 상세 3건 + 콘솔 0건 + 모바일 넘침 0px), 기존 스모크
  14/14, v13 회귀 12/12. 서버 4개 종단 확인 (Next 3000 [200], FastAPI
  8000/8001 [401], Spring 8080 [401]).
- 변경 파일: `backend/app.py`, `backend/tests/test_quality_defects.py`,
  `auth-service/.../unknownqueue/UnknownQueueService.java`,
  `frontend/lib/api.ts`, `frontend/components/LotList.tsx`·
  `frontend/components/LotDetail.tsx`·`frontend/components/UnknownQueue.tsx`,
  `scripts/smoke_defect_types_unified.py`, `V13_DESIGN.md`(§18).

## 37. /model 무한 로딩 버그 — 초기 로딩 실패 시 에러 알림 (2026-11-10)

- Kill-test에서 발견된 유일한 실패: FastAPI가 죽으면 /model 페이지가 에러
  알림을 안 보여주고 "모델 정보 불러오는 중…"만 계속 뜬다. 죽거나 빈 화면이
  되진 않지만, FastAPI가 죽었다는 걸 알려주지 않는다.
- 원인: ModelMonitor의 loadAll()이 세 호출(getModelMetrics/
  getModelMonitoring/getModelVersions)의 실패를 전부 `.catch(() => undefined)`로
  삼켜서 에러 상태를 안 세운다. 렌더 게이트는 세 값이 전부 없을 때 로딩
  문구만 돌려준다. `error` 상태는 재학습/롤백 실패 때만 세워진다.
- 수정: `loadFailed` 상태 추가. loadAll()에서 세 호출을 Promise.allSettled로
  묶고 전부 실패하면 true로 세운다 (재호출 때 false로 초기화). 렌더 게이트에서
  세 값이 전부 없고 `loadFailed`면 로딩 문구 대신
  "모델 정보를 불러올 수 없습니다." alert-danger를 보여준다. 일부만 실패하면
  로딩된 섹션은 그대로 보여준다. 재학습/롤백 에러 동작과 getMe() 처리는 그대로.
- 실측: kill-test 24/24 전부 통과 (/model 알림 "모델 정보를 불러올 수
  없습니다." 확인, pageerror 0건), pytest 68/68, Playwright 통일 스모크 50/50,
  v13 회귀 12/12, 콘솔 오류 0건. 통일·v13 스모크 첫 실행의 networkidle
  타임아웃은 /actions RSC 프리페치 때문 (재실행 시 통과, 내 변경과 무관).
- 변경 파일: `frontend/components/ModelMonitor.tsx`,
  `scripts/smoke_fastapi_down.py`(신규), `V13_DESIGN.md`(§19).

## 38. RAG — 양극재 Q&A (가벼운 방식, 벡터 DB 없음) (2026-11-11)

- 사용자가 Chroma 같은 벡터 DB 없이 가는 방식을 선택함. 지식 베이스는
  5개 HTML 문서 (`data/rag_docs/`, 원본은 `~/workspace/user/files/` 그대로):
  NCM 품질 규격·NCM 결정 구조·수분 노출과 잔류리튬·이차전지 양극재
  지식 공간 (1탄, 2026-11-11 추가, upload-3.html → cathode-knowledge-space.html)·
  이차전지 지식 공간 2탄 (2026-11-11 추가, 2.html → battery-knowledge-space-2.html,
  음극재·전해질·분리막·제조 공정·셀 평가/안전·차세대/재활용/시장).
  텍스트 118,838자, 전체 토큰 약 8만 (exaone 컨텍스트 3만 2천을
  넘어 통째로 못 넣어 RAG가 맞음).
- 청킹: h2/h3 소제목 단위. 너무 짧은 청크(< 80자)는 앞 청크에 합치고,
  너무 긴 청크(> 1500자)는 문단 단위로 나눈다. 실측 **청크 164개**
  (NCM-2 18·NCM-4 23·upload-2 23·지식 공간 41·지식 공간 2탄 59),
  청크당 평균 729자, 최소 105자, 최대 1542자.
  (2026-11-13 결정 구조 요약 청크 추가로 163→164개로 재구축.)
- 임베딩·생성: Ollama `bge-m3`(1.2GB, 566.7M, 1024차원, ctx 8192,
  embedding 전용) + `exaone3.5:2.4b`(1.6GB, 2.7B, Q4_K_M, ctx 32768,
  completion). 검색은 numpy 코사인 유사도, top-k=3. 인덱스는
  `data/rag_index.json`(2,019,614 bytes, 벡터 정규화됨 — 내적=코사인
  유사도, git 커밋이라 PC는 git pull로 받음). 재구축은 CLI
  `scripts/build_rag_index.py`로만 한다 (API 재인덱스 없음).
- 백엔드 (`backend/rag.py`): 인덱스 지연 로딩 캐시 (mtime 바뀌면 다시
  읽음 — 재구축 뒤 FastAPI 재시작 불필요), `search()`(상위 3개+점수),
  `ask()`(시스템: NCM 양극재 전문가 / 문서만 근거, 없으면 "확인할 수
  없습니다", [문서 > 항목] 출처 표시 / temperature 0.2, stream false,
  타임아웃 600초 (채팅; 임베딩 기본값 180초)). Ollama 호출은 HTTP REST (`/api/embeddings`,
  `/api/chat`), `ollama` 파이썬 패키지 없음. `OLLAMA_BASE_URL` 환경변수
  (기본 http://127.0.0.1:11434). 인덱스 없음·Ollama 연결 실패 시 503.
- 엔드포인트 (`backend/app.py`): `GET /api/rag/documents`(Ollama 호출
  없음), `POST /api/rag/ask {question}` → `{answer, sources, model}`.
  둘 다 JWT 로그인 필요 (역할 제한 없음 — 읽기 전용). 질문 1~500자.
- 프론트엔드: `frontend/components/RagQa.tsx`("use client", 문서 목록
  카드 + 질문 입력 + 답변 + 출처 [문서 > 항목] + 유사도 + 모델명,
  에러 시 alert-danger), `frontend/app/rag/page.tsx`(서버 페이지,
  `export const instant = false`), 네비 링크 "양극재 Q&A".
  FastAPI가 죽으면 빈 화면이 아니라 "문서 목록을 불러올 수 없습니다."
  알림 (/model 수정 때와 같은 패턴).
- 평가 (`scripts/eval_rag.py`, 10문항 — 문서 안 8개 + 문서 밖 2개):
  **검색 적중 6/8 (75%), 답 키워드 4/8 (50%), 문서 밖 거절 2/2 (100%)**.
  이 평가는 **문서 6개 버전 기준**이다. 2026-11-11 문서 2개(받는 열량·
  교호작용) 제거로 Θ·교호작용 관련 문항의 출처가 사라졌고, 공간 2탄
  문서가 들어왔으나 기존 10문항은 양극재 중심이라 새 주제를 못 잰다.
  전체 평가는 새 주제(음극재·전해질·분리막·제조 공정)를 다루는
  문항을 추가해서 다시 돌려야 한다.
  거절은 100%로 안전하고 검색은 쓸 만하나, 작은 모델(2.4B)이 검색된
  청크를 그대로 옮기지 않고 빗나가는 경우가 있다. 가장 큰 실패는 [7]
  NCM811 결정 구조 (검색이 결정 구조 문서를 못 잡아 답이 단결정 성장
  얘기로 빗나감). 자세한 문항별 결과는 `RAG_DESIGN.md` §8.
  (2026-11-13 재평가 v3: 문항 개정 + 결정 구조 요약 청크 추가 후
  **검색 8/8·답 키워드 8/8·문서 밖 거절 2/2 전부 만점** — 위 6/8·4/8
  평가는 2026-11-11 6개 문서 버전 기준이라 이제 낡은 수치다.
  자세한 내용은 `RAG_DESIGN.md` §8 재평가 v3 절 참조.)
- Ollama 설치 함정 (VM, `RAG_DESIGN.md` §9에 상세): (1) 설치 스크립트가
  `zstd`를 요구한다 — 먼저 깔 것. (2) 설치 스크립트를 중간에 죽이면
  `llama-server` 바이너리가 빠져서 /api/embeddings·/api/chat이 500이
  된다 — 끝까지 기다릴 것. 설치 파일이 1.5GB라 프록시 경유 다운로드에
  ~10분 걸린다. (3) 설치 스크립트가 띄우는 시스템 ollama 서비스는
  프록시 환경변수 없이 돌아서 pull이 TLS 에러로 실패한다 — 시스템
  서비스를 끄고 프록시가 있는 셸에서 `ollama serve`를 직접 띄울 것.
  (4) 모델은 `~/.ollama/models`에 있어 VM 교체 때 살아남는다 (홈은
  유지됨) — 바이너리·라이브러리(`/usr/local`)만 날아가고, pull은
  매니페스트만 다시 받아 블롭은 재사용한다. 인덱스 JSON은 workspace라
  살아남는다. `scripts/vm-recover.sh` 6번 단계에 Ollama 재설치·재풀
  단계가 있다 (결함 3가지 — zstd 누락·pull 때 프록시 unset·느린 apt
  미러 — 는 2026-11-11 복구 전에 고침).
- 실측: pytest **68/68**, Playwright 통일 스모크 **50/50**, v13 회귀
  **12/12**, kill-test **27/27** (/rag 알림 "문서 목록을 불러올 수
  없습니다." 확인, pageerror 0건). RAG 엔드포인트 직접 확인: GET
  /api/rag/documents 5개 문서, POST /api/rag/ask 양이온 혼합 질문에
  NCM 특화 답 + 출처 3개(유사도 0.50/0.48/0.46) + 모델 exaone3.5:2.4b.
- 스모크 테스트 타이밍 수정 (테스트 하네스만, 제품 변경 아님): 세
  스크립트의 `goto`를 `wait_until="networkidle"`에서
  `"domcontentloaded"`로 바꿨다 — /actions RSC 프리페치가 네트워크를
  물고 있어 networkidle이 30초 안에 안 오기 때문 (킬 테스트에서 이미
  확립된 패턴). 대신 클라이언트 fetch 뒤에 렌더링되는 내용은
  `wait_for_selector`(상세·UNKNOWN)나 `wait_for_timeout(4000)`
  (v13의 LOT-1101·/predict·/model)으로 기다리게 했다. 킬 테스트의
  로그인 검사도 #username이 뜰 때까지 기다리게 고쳤다.
  `scripts/smoke_defect_types_unified.py`, `scripts/smoke_v13.py`,
  `scripts/smoke_fastapi_down.py` 변경.
- 변경 파일: `backend/rag.py`(신규), `backend/app.py`(엔드포인트 2개),
  `scripts/build_rag_index.py`(신규), `scripts/eval_rag.py`(신규),
  `frontend/lib/api.ts`(Rag 타입+호출), `frontend/components/RagQa.tsx`
  (신규), `frontend/app/rag/page.tsx`(신규),
  `frontend/app/layout.tsx`(네비 링크), `data/rag_docs/`(HTML 5개),
  `data/rag_index.json`(신규), `RAG_DESIGN.md`(신규),
  `scripts/smoke_fastapi_down.py`(/rag 검사),
  `scripts/vm-recover.sh`(Ollama 단계 + 결함 3가지 수정),
  `RUN_ON_PC.md`(Ollama §4), `scripts/smoke_defect_types_unified.py`·
  `scripts/smoke_v13.py`(타이밍 수정).
- 6번째 문서 추가 (2026-11-11, upload-3.html →
  `cathode-knowledge-space.html`): "이차전지 양극재 지식 공간"
  (화학계 지도·NCM 심화·열화·산업 동향·차세대·용어 사전, 텍스트
  35,177자, 소제목 39개). 인덱스 재구축으로 문서 6개·청크 143개
  (지식 공간 41개). 검색 테스트: 새 문서에만 답이 있는 질문 3개
  (LFP vs NCM·EU 규제 재활용·화학계 선택) 모두 top-3 전원이 새 문서
  (유사도 0.57~0.77). Ollama 복구 (VM 교체로 바이너리 소실 — 모델은
  ~/.ollama에 살아있어 pull은 매니페스트만 받아 13초 만에 끝남).
  `scripts/vm-recover.sh` 6번 단계도 고침 — 시스템 ollama 서비스가
  떠 있으면 끄고 셸 서버를 띄우게 (안 그러면 빈 모델 디렉토리를 보고
  pull이 TLS 에러가 남). /rag 페이지 end-to-end 확인은 서버 복구
  (FastAPI·Spring·Next·MariaDB) 뒤에 별개로 해야 한다 (이 fresh
  VM에서는 서버가 죽어 있음).
- 문서 2개 제거 (2026-11-11, 사용자 결정 — 질문이 많이 들어올 것
  같지 않음): NCM 소성 받는 열량 (`NCM.html`, 청크 18개), NCM 소성
  교호작용 (`NCM-3.html`, 청크 21개). 파일은 삭제하지 않고
  `data/rag_docs_archived/`로 이동 (git rename 추적, 복구 가능).
  인덱스 재구축으로 문서 4개·청크 104개 (1,265,714 bytes). 검색 확인:
  양이온 혼합·Li/Me·수분 노출 질문은 남은 문서에서 출처를 찾고,
  받는 열량/Θ 질문에는 열량 문서가 더 이상 출처로 안 나옴.
- 지식 공간 2탄 추가 (2026-11-11, 사용자가 크롤링한 내용 제공):
  "이차전지 지식 공간 2탄" (`~/workspace/user/files/2.html` →
  `data/rag_docs/battery-knowledge-space-2.html`, 청크 59개).
  음극재·전해질·분리막·제조 공정·셀 평가/안전·차세대/재활용/시장.
  인덱스 재구축으로 문서 5개·청크 164개 (2,019,614 bytes).
  최종 파일명으로 인덱스를 다시 만들어 새 문서 id를
  'battery-knowledge-space-2'로 바로잡았다 (메인 채팅이 먼저
  `battery-general-knowledge-space.html`로 복사해 인덱스를 만든
  뒤 이름을 바꿨으나, 옛 id가 인덱스에 남아 있었다).
  검색 확인: 음극재 흑연 vs 실리콘·전해액 LiPF6·분리막 세라믹 코팅
  질문 모두 top-3 전원이 새 문서에서 나옴 (유사도 0.60~0.70).
  기존 질문(양이온 혼합)은 기존 문서에서 그대로 나옴.
  전체 평가는 새 주제를 다루는 문항을 추가해서 다시 돌려야 한다.
- 문서: `RAG_DESIGN.md`(설계·평가·Ollama 운영), `ARCHITECTURE.md` §38.

## 39. v13 이후 (2026-11-13)

이 절 이후의 내용은 v13 완료 뒤 변경 사항이다. §1~§38은 연대기 기록이라
당시 숫자를 그대로 두며, 최신값은 이 절과 문서 맨 위 "현재 상태" 박스를 본다.

### 39.1 RAG 재평가 v3 — 전부 만점 (2026-11-13)

- 문항 개정 (`scripts/eval_rag.py`): Q4·Q5 교체, Q6 키워드 1.03→1.02,
  Q8 기대 문서 변경, Q2 기대 문서 복수 허용.
- Q7 수정: 결정 구조 문서(NCM-4.html) 맨 앞에 "NCM811의 결정 구조 한 줄
  요약" 섹션 추가 후 인덱스 재구축 (청크 163→164개, NCM-4 22→23개).
- 결과 (`eval_rag_20261113_v3.log`, 전체 약 14분):
  **검색 8/8 · 답 키워드 8/8 · 문서 밖 거절 2/2 전부 만점.**
  단, Q8 키워드 '850'은 답 방향 편차로 실행마다 흔들릴 수 있다.
  Q7 원인 분석은 `q7_analysis.md`, 설계·평가 상세는 `RAG_DESIGN.md` §8 참조.

### 39.2 경고 스윕 분석 — 조합 (1) 적용 여부 미결정 (2026-11-13)

- `warning_threshold_sweep.md`: R²<0.2 제외 규칙이 양이온 혼합 경고를
  막고 있었음. 추천 조합 (1) = z=3.0 유지 + R² 제외 임계값 0.05 + d50 마진
  규칙 → OOF 재현율 0.594 / 정밀도 0.511 (기준선 0.371 / 0.824).
- **적용 여부 미결정** — 아직 서빙 로직에 반영하지 않았다.

### 39.3 공개 저장소 생성 (2026-11-13)

- MES 공개 저장소: https://github.com/bsoh1424-hub/mes-quality-analysis
  (정리본 단일 커밋. 제외: 정답키 2개·예측 모델 pkl 2개·
  mes_auth_v11.sql·portfolio/.)
- 맛집 공개 저장소: https://github.com/bsoh1424-hub/matgipv1
- 두 저장소 링크를 GitHub Pages 포트폴리오(MES 카드·맛집 카드) +
  IT 포트폴리오 v2 18장 링크 장에 추가, GitHub Pages 배포·검증 완료.

### 39.4 문서 업데이트 (2026-11-13)

- 이 저장소 문서들을 v13 기준으로 업데이트: README.md 전면 재작성
  (공개 저장소 v13 README 기반 + private 전용 절),
  RAG_DESIGN.md (청크 164개·v3 재평가),
  V13_DESIGN.md §20 "v13 이후" 추가,
  RUN_ON_PC.md (없는 정답키 경로 수정),
  q7_analysis.md (v3 최종 수치),
  ml/ML_CROSSCHECK_RESULTS.md (없는 정답키 경로 수정),
  ERD.html (품질 항목 22개·quality_specs 22행 + warn 열),
  SLICE1_DESIGN.md·VALIDATION_SEED2.md (헤더 참조 한 줄),
  frontend/README.md (프로젝트용으로 교체),
  auth-service/HELP.md 삭제 (Maven 참조, 실제 빌드는 Gradle).
- 현행 유지: warning_threshold_sweep.md (조합 (1) 결정 대기 중),
  ml/pilot_v10/REPORT.md, frontend/AGENTS.md (자동 생성 파일).

## 40. v14 — 데이터 모델 재설계·원인추정·예측 재학습 (2026-11-15)

- 배경: 사용자 지적(실제 NCM 소성 공정 기준) — 가상 데이터의 존별 채널 중
  Li 투입비·공급속도·Na·Fe·Cu는 실제로 LOT 단위 값. 생성기가 LOT당 기준값에
  작은 노이즈를 뿌려 존별 차이를 흉내 낸 것뿐이었다. 설계는
  `V14_DATA_MODEL_REDESIGN.md` 참조.
- 데이터 모델: 존별 채널 5개(온도·습도·산소·이송속도·압력 신규)로 축소.
  Li·공급속도·Na·Fe·Cu·mixer_load는 LOT 단위 값으로 이동.
  LOT 랩값은 새 `lot_lab` 테이블(LOT당 1행: li_ratio·na_ppm·fe_ppb·cu_ppb·
  mix_li_std). 이물분석 Na/Fe/Cu는 단일값, na_max/fe_max/cu_max 폐기.
- 새 특징: `mix_li_std`(혼합 종료·공급 직전 혼합품 5회 샘플링 ICP Li/메탈비
  산포, feed_std 대체 — EDS_RATIO_OFF 계수 `{"mix_li_std": 1}`),
  `atm_min`(유지존 15~22존 최저 압력, 단위 mmH2O, 10 밑이면 외기 유입).
  특징 26개 → 24개.
- `atm_min` 점수 방식 (사용자 결정, 2026-11-15): 임계 보너스 +10
  (atm_min < 10 mmH2O일 때만 EXLI_HIGH의 MOISTURE_EXPOSURE에 +10).
  연속 z-score(계수 -1)는 EXLI_HIGH 61/68(89.7%)로 떨어져 폐기.
  대안 측정: +6 → 68/68, +4 → 66/68, 제외 → 64/68. +10은 +6보다 여유를 둔 값.
  정상 LOT의 atm_min 최소값은 10.00이라 보너스는 진짜 압력 고장에만 터진다.
- 생성기·스키마·적재: `data_v14/generate_mes_data_v14.py` 신규 (2,000 LOT,
  seed 20261115, FAIL 411건 20.5%), `backend/gen_wide_schema.py` 채널 5개,
  `backend/load_v14.py` 신규, `mes_quality_v14.db` 적재 완료.
  MariaDB 검증: 별도 DB `mes_quality_v14`에 이관
  (`backend/migrate_v14_sqlite_to_mariadb.py`, 7개 테이블 행 수·대조 값 일치,
  원인추정 점수 SQLite와 동일). 이 VM의 MariaDB는 127.0.0.1에만 바인딩돼
  있어 `MES_DB_HOST=127.0.0.1`로 접속했다.
- 원인추정 검증 (`/tmp/v14_cause_validation_plus10.txt`): **전체 376/377
  (99.7%)** — 순위 153/153 (CAPACITY_LOW 64/64, EXLI_HIGH 68/68,
  XRD_CATION_MIXING 21/21), 기여도 223/224. 유일한 미스는 경계 LOT LOT-1269
  (PSD_D50_HIGH, d50 4.22로 규격 4.2에 겨우 걸침).
- 예측 재학습 (특징 24개, 설정은 v13 탐색 결과 200/63/2 재사용,
  `ml/selected_config_v14.json`): OOF 평균 R² **0.553** (Fe/Cu 제외 0.513,
  v13 0.410/0.356), 테스트 평균 R² **0.529** (제외 0.484, v13 0.390/0.333).
  경고는 재현율 OOF 0.529 / 테스트 0.622로 올랐으나 정밀도 OOF 0.333 /
  테스트 0.381로 떨어졌다 (거짓 경고율 OOF 0.274). R²이 올라 경고 참여 항목이
  늘어난 것이 원인으로 보인다. 조합 (1) 적용 여부는 여전히 미결정.
- 서빙 모델 v14.0: `backend/predict_models_v14.pkl` (40.7MB) +
  `backend/predict_meta_v14.json` + `backend/model_versions/v14.0/` 보관.
  특성 중요도 평균 상위: li_mean, hold_t, mix_li_std(3위), o2_mean, fe_mean.
  **서빙은 아직 v13.0이다. v14.0 교체는 별도 결정이 필요하다.**
- 예측 스크립트 버전 선택: `ml/model_pipeline.py`·예측 스크립트 4개가
  환경변수(`MES_DB_PATH`·`MES_SPLIT_PATH`·`PREDICT_TAG`·`PREDICT_CONFIG`·
  `MODEL_VERSION`·`PREDICT_SPLIT_SEED`)로 DB·분할·산출물 버전을 고른다.
  기본값은 v13 그대로라 API 재학습 경로는 그대로다.
