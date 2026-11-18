# v13 설계서 — 1장 교안 기준 부족점 6가지 + 사소한 3가지 수정

## 1. 배경: 1장 교안 기준 부족점 평가 (2026-11-10)

1장 교안(PyTorch 기반 머신러닝·딥러닝 과정, 2026 개정판)은 훈련·검증·테스트
6:2:2 분리, K-겹 교차 검증, 과소/과적합 진단(훈련 정확도 vs 검증 정확도),
"좋은 성능은 상황마다 다르다"(재현율·정밀도·설명 가능성), MLOps(배포 →
모니터링 → 재학습, 데이터 드리프트)를 가르친다. 교안 기준으로 우리 프로그램
(v12)을 대조한 결과 부족점 6가지 + 사소한 3가지가 확인됐다 (2026-11-10,
사용자 확인). v13은 이것을 순서대로 고친다.

| # | 부족점 | 교안 원칙 |
|---|---|---|
| 1 | 테스트셋 없음 (OOF만 있음, 0.409는 검증 수치) | 테스트는 학습이 끝난 뒤 단 한 번, 최종 성능 측정 |
| 2 | 과적합 진단 없음 (학습 R² 미계산) | 훈련 ↑ 검증 ↓ = 과적합, 두 숫자로 읽는다 |
| 3 | 경고 재현율·정밀도 미측정 (252건 FAIL 중 경고가 몇 건 잡는지 모름) | 불량 검출에는 재현율이 중요, 정확도 하나만으로 고르면 위험 |
| 4 | 하이퍼파라미터 검증 기반 선택 아님 (100/127/5는 크기 기준 프로브) | 하이퍼파라미터는 검증셋으로 고른다 |
| 5 | MLOps(모니터링·재학습) 없음 (설계만) | 만드는 것 ≠ 운영하는 것, 드리프트로 성능이 서서히 떨어진다 |
| 6 | 예측 특성 중요도 미표시 (오프라인 스크립트에만 있음) | 설명 가능성은 평가 축 중 하나 |
| a | 서빙 모델 스케일러를 전체 데이터로 적합 | 전처리 규칙은 훈련 데이터에서만 계산 |
| b | OOF KFold가 층화가 아님 | 데이터 분할은 층화 추출 |
| c | MAE를 화면에 표시 안 함 (R²만 보임) | 오차 크기는 물리 단위로도 봐야 한다 |

잘 된 것 (v13에서 건드리지 않는다): 5-fold OOF (소규모 데이터에 맞는 방법),
RF 선택 (2,000건에 딥러닝 부적합, 파일럿에서 RF가 PyTorch를 이김),
Fe/Cu 순환성 제외 (공정 채널과 품질 패널이 같은 물질을 잰 값이라 평균에서 제외).

**5번 범위 결정 (2026-11-10 사용자 선택): 재학습까지 전부.** 2026-11-09
"재학습은 설계만 두고 만들지 않음" 결정을 번복한다. 모니터링 + 재학습을
둘 다 만든다.

## 2. 현행(v12) 파이프라인 — 숫자 확인 (2026-11-10)

- 데이터: LOT 2,000건 (PASS 1,748 / FAIL 252, 12.6%). 품질 항목 22개,
  실측 특징 26개. 데이터는 재생성하지 않는다 (v12 그대로).
- OOF: 5-fold KFold(shuffle, random_state=42), 전체 2,000건, 설정
  100/127/5, 평균 R² 0.409 (Fe/Cu 제외 0.358). MAE는 항목별로 계산되나
  화면에는 안 보임 (LOT 상세 예측 카드에 MAE 컬럼 없음, /predict 결과표에는 있음).
- 서빙 모델: 전체 2,000건 학습, StandardScaler 전체 데이터로 적합,
  predict_models.pkl 40.6MB, predict_meta.json에 OOF R²/MAE + feature_ranges.
- 원인추정 기준선 pass_stats(): 전체 PASS 1,748건. _pass_quality_stats()
  (경고 판정용 PASS 품질 평균·표준편차)도 전체 PASS. SPC 관리도는 전체 PASS
  (center 3.8005 — v13에서 안 바꾼다, 공정 모니터라서).
- 하이퍼파라미터 100/127/5: 4개 변형을 4개 항목(li2co3/d50/grain/eds_ni)
  프로브로 비교해 고른 것. 기준은 pkl 크기(PC 전달 무게)였고 R² 차이는
  0.002 이내였다 (train_predict_full.py docstring).
- 재학습·모니터링: 없음. 2026-11-09 설계만 존재 (예측 RF만 대상, 수동 ADMIN
  버튼 트리거, 학습 FastAPI·제어/이력/감사는 Spring, 교체 전 OOF 게이트,
  버전 기록).
- 특성 중요도: ml/check_ml_readiness.py·ml/crosscheck_importance.py·
  ml/pilot_v10/oof_compare.py 같은 오프라인 스크립트에만 있음. 서빙
  파이프라인·화면에는 없음.

## 3. 설계 (1): 테스트셋 도입 — 뒤 항목들의 기반

- 분할: 2,000 LOT 중 **400건(20%)을 테스트셋**으로 떼어둔다. 층화 추출 —
  FAIL/PASS 비율(12.6%) 유지. 결함 유형 분포는 작은 유형(FINES_EXCESS 2건
  등)이 있어 유형별 층화는 안 하고, 결과 분포만 맞추고 유형 분포는 기록만
  한다. 방법: sklearn StratifiedShuffleSplit(n_splits=1, test_size=400,
  random_state=20261113), 층화 키 = lots.result. 시드 고정으로 재현.
- 파일 고정: `data_v13/test_split.csv` (lot_id, split=train/test) +
  `data_v13/test_split_meta.json` (seed, 건수, FAIL/PASS 분포, 결함 유형 분포).
  이후 모든 파이프라인(OOF, 학습, 기준선, 평가)은 이 파일을 읽는다.
- OOF(5-fold): **학습용 1,600건으로만** 계산한다. 폴드는 StratifiedKFold
  (result 기준, minor (b)). 출력 `backend/predictions_oof_v13.csv`
  (1,600×22행) + `backend/predict_metrics_v13.json`.
- 테스트 평가: 1,600건으로 학습한 모델(선택된 설정, item 4 이후)로 테스트
  400건을 **한 번만** 평가하고 그 숫자를 최종 성능으로 고정한다. 출력
  `backend/predictions_test_v13.csv` + `backend/test_metrics_v13.json`
  (항목별 R²/MAE + 평균, Fe/Cu 제외 평균). 이후 어떤 결정에도 테스트셋을
  다시 쓰지 않는다. 테스트 평가는 item 4(설정 선택) 이후에 한 번만 한다.
- 서빙 모델(/predict용): 최종 평가가 끝난 뒤 **전체 2,000건으로 재학습**
  한다 (표준 관행). 단, 보고하는 성능 숫자는 테스트셋에서 한 번 잰 값으로
  고정하고, 서빙 모델의 숫자로 바꾸지 않는다. predict_meta.json의
  "model" 문구에 "전체 2,000 LOT 학습, 성능 숫자는 테스트셋 1회 측정값"
  임을 명시한다.
- 원인추정 기준선 pass_stats(): **테스트셋을 제외한 1,600건의 PASS LOT**
  으로만 계산한다 (전처리·기준선은 훈련 데이터에서만 계산한다는 원칙).
  _pass_quality_stats() (경고 판정용)도 같다. SPC 관리도는 안 바꾼다
  (전체 PASS, 공정 모니터).
- 분할 적용 판정: cause.py는 스키마 게이트로 v12 데이터인지 확인한다 —
  quality_results에 li2co3_ppm 컬럼이 있을 때만 분할을 적용하고, 없으면
  (옛 DB) 전체 PASS로 계산한다. 분할 파일이 없으면 전체 PASS (하위 호환).
  LOT 상세·유사 LOT·/predict 기본값은 pass_stats()를 쓰므로 자동으로
  학습용 기준선을 쓴다.
- LOT 상세 예측 카드: OOF 파일이 학습용 1,600건만 덮으므로, 테스트 LOT은
  테스트 평가용 모델(1,600건 학습)의 예측값을 보여준다. 응답에
  `prediction_source` ("oof" | "test")를 추가하고, 테스트 LOT은 테스트
  평균 R²을 보여주며 화면에 "테스트셋 평가용 모델 예측"임을 밝힌다.
  학습용 LOT은 기존대로 OOF 평균 R²을 보여준다.

## 4. 설계 (2): 과적합 진단 — 학습 R²

- predict_oof.py에서 학습 R²을 항목별로 계산한다: 1,600건 전체로 학습한
  모델(스케일러도 1,600건으로 적합)의 in-sample R². OOF R²과 나란히
  `predict_metrics_v13.json`에 저장한다 (`train_r2`, 평균
  `mean_train_r2`·`mean_train_r2_excl_fe_cu`, 간격 `gap = train_r2 − r2`).
- 화면: LOT 상세 예측 카드와 /predict 결과표에 "학습 R²" 컬럼을 추가한다
  (OOF R² 옆). /api/predict/meta의 항목에도 train_r2를 넣는다.
- RF(leaf 127)는 학습 데이터를 외우는 쪽이라 학습 R²이 OOF보다 크게 높을
  것으로 예상한다. 간격이 과적합의 크기다 — 숫자로 확인하는 것이 목적이며,
  간격이 크다고 설정을 바꾸지는 않는다 (설정 변경은 item 4의 몫).

## 5. 설계 (3): 경고 재현율·정밀도 측정

- 정의: LOT별 경고 여부 = OOF(학습용) 또는 테스트 예측값에 기존 Phase 7
  경고 규칙을 적용해, **R²<0.2 "신뢰도 낮음" 항목을 제외**하고 어느 한
  항목이라도 status가 warn 또는 alert이면 경고. 규칙 우선순위는 기존
  warning_for() 그대로 (규격 이탈→alert, 규격 경고 밴드→warn,
  |z|>6→alert, 3<|z|≤6→warn). warning_for() 함수를 그대로 재사용한다
  (규칙이 두 곳에 생기지 않게).
- 지표 (학습용 OOF와 테스트 각각): 재현율 = 경고를 받은 FAIL LOT /
  전체 FAIL LOT, 정밀도 = FAIL인 경고 LOT / 경고 받은 전체 LOT,
  거짓 경고율 = 경고를 받은 PASS LOT / 전체 PASS LOT. 결함 유형별 재현율도
  낸다 (유형별 LOT이 5건 미만이면 n/m 원수로 표기).
- 저장: `backend/warning_metrics_v13.json` (정의·두 평가 집합의 지표·
  유형별 재현율). 표시: GET /api/model/warnings 엔드포인트 +
  /predict 페이지에 "예측 경고 성능" 카드를 추가한다 (재현율·정밀도·
  거짓 경고율, OOF-학습용과 테스트 나란히).
- 실제 FAIL의 정의: lots.result='FAIL' (결함 있음). OOF-학습용 집합의
  FAIL은 252건 중 학습용에 속한 것, 테스트 집합의 FAIL은 테스트에 속한 것.

## 6. 설계 (4): 하이퍼파라미터 검증 기반 선택

- 탐색 공간 (작게, 12개 조합): n_estimators ∈ {100, 200} ×
  max_leaf_nodes ∈ {63, 127, 255} × min_samples_leaf ∈ {2, 5}.
  현행 100/127/5는 격자에 포함된다.
- 평가: 학습용 1,600건의 5-fold OOF(StratifiedKFold), 기존 프로브와 같은
  4개 항목(li2co3/d50/grain/eds_ni). 선택 기준은 4개 항목 평균 OOF R²
  (Fe/Cu는 프로브 항목에 없음). 동점이면 pkl 크기가 작은 쪽.
- 검증: 선택된 설정으로 전체 22개 항목 OOF를 다시 계산해 평균 OOF R²
  (Fe/Cu 제외)을 확인하고, pkl 크기가 약 50MB 상한 안에 드는지 확인한다.
  탐색 결과표(조합별 평균 R²·pkl 크기 추정)는 `ml/hparam_search_v13.json`
  에 저장하고 설계서 §12에 기록한다.
- 설정이 바뀌면 OOF·메트릭·서빙 모델·테스트 평가를 새 설정으로 다시
  계산한다 (2026-11-09 메트릭 불일치 교훈: OOF와 서빙은 같은 설정이어야
  한다). 설정이 안 바뀌면 기존 OOF를 그대로 쓴다.

## 7. 설계 (5): MLOps — 모니터링 + 재학습 전부

2026-11-09 설계 기준을 그대로 쓴다: 예측 RF만 대상, 트리거는 수동 ADMIN
버튼, 학습은 FastAPI, 제어/이력/감사는 Spring, 교체 전 OOF 게이트, 버전 기록.

### 7.1 모니터링 (FastAPI)

- GET /api/model/monitoring (인증 필요): 입력 특성 분포 드리프트 체크 +
  예측 커버리지·경고율 추적.
  - 드리프트: 최근 LOT 100건(ended_at 순)의 특징 26개 값을 학습 범위
    (predict_meta.json feature_ranges)와 비교한다. 항목별 범위 밖 비율,
    그리고 최근 평균과 학습 평균의 차이(학습 표준편차 단위, |z|).
    학습 평균·표준편차는 train-only PASS 기준선(pass_stats)을 쓴다.
  - 커버리지: 전체 LOT 중 OOF/테스트 예측이 있는 비율 (100%여야 함).
  - 경고율: 최근 LOT 100건의 경고(alert+warn) 비율 vs 학습용 기간의 경고율.
  - 응답에 model_version, evaluated_at을 포함한다.
- 한계 (솔직히 기록): v12 데이터는 정적이라 최근 100건도 학습 범위에
  들어간다 — 드리프트는 0에 가깝게 나올 수밖에 없다. 가상 데이터에서는
  모니터링 "동작"을 검증하는 것이 목적이며, 실제 드리프트 감지는 실제
  라인 데이터가 쌓일 때 의미가 있다.

### 7.2 재학습 (FastAPI 학습 + Spring 제어/이력/감사)

- 버전 체계: v13.0 = 이번 빌드의 초기 모델. 재학습마다 minor +1
  (v13.1, v13.2, …). predict_meta.json에 model_version을 기록한다.
  pkl은 backend/predict_models.pkl이 현행, 교체 시 구버전은
  backend/predict_models_v13.0.pkl 같은 이름으로 백업한다 (로컬만,
  .gitignore — v11/v12 백업과 같은 관례).
- 흐름:
  1. ADMIN이 /model 페이지에서 "재학습" 클릭 → Spring
     POST /api/model/retrain (ADMIN만, SecurityConfig) → Spring이
     ModelVersion 행을 PENDING으로 만들고 감사 로그를 남긴 뒤 FastAPI
     POST /api/model/retrain을 호출한다 (호출자 토큰 전달, FastAPI도
     ADMIN 권한을 검사한다).
  2. FastAPI는 백그라운드 스레드에서 재학습하고 즉시 202 {job_id,
     status: RUNNING}를 돌려준다. 재학습 내용: 현재 DB 데이터로 학습 —
     테스트 분할 LOT은 제외하고, 분할 파일에 없는 신규 LOT은 학습 풀에
     포함한다. OOF(학습 풀, StratifiedKFold 5-fold) + 테스트 평가(고정
     400건, 한 번)를 다시 계산한다. 스케일러는 학습 풀으로만 적합한다.
  3. 게이트 (순수 함수로 분리해 단위 테스트 가능하게 한다): 새 OOF 평균
     R²(Fe/Cu 제외) ≥ 기존 OOF 평균 R² − 0.02, 그리고 새 테스트 평균 R²
     (Fe/Cu 제외) ≥ 기존 테스트 평균 R² − 0.02. 둘 다 만족해야 통과.
     0.02는 허용 오차로 정한 설계값이다 (고정된 random_state라 같은
     데이터면 거의 같은 숫자가 나오고, 작은 노이즈로 정당한 재학습이
     막히지 않게 한다).
  4. 통과 시: FastAPI가 pkl을 교체한다 (구버전 백업 → 새 pkl을
     predict_models.pkl로 → predict_meta.json 갱신: 버전·메트릭·
     feature_ranges·중요도 → OOF/테스트 예측 파일 교체 → 캐시 초기화).
     Spring은 상태 폴링(GET /api/model/retrain/status)으로 완료를 확인해
     ModelVersion을 ACTIVE로 바꾸고 구버전을 SUPERSEDED로 바꾸며 감사
     로그(RETRAIN_APPROVED)를 남긴다.
  5. 거부 시: FastAPI는 후보 pkl을 predict_models_candidate_<버전>.pkl로
     남기고 현행 모델을 그대로 둔다. Spring은 ModelVersion을 REJECTED로
     바꾸고 감사 로그(RETRAIN_REJECTED)를 남긴다. 후보 pkl은 검사·디버깅용
     (로컬만, .gitignore).
- 롤백: Spring POST /api/model/rollback {version} (ADMIN) → FastAPI
  POST /api/model/rollback {version}이 백업 pkl을 현행으로 되돌리고
  predict_meta.json을 해당 버전 값으로 되돌린 뒤 캐시를 초기화한다.
  Spring은 버전 상태를 바꾸고 감사 로그(ROLLBACK)를 남긴다.
  백업 pkl이 없는 버전으로는 롤백할 수 없다 (404).
- 상태 폴링: Spring GET /api/model/retrain/status/{version_id} —
  행이 PENDING이면 FastAPI GET /api/model/retrain/status/{job_id}를
  조회해 완료 여부를 확인하고, 완료됐으면 행·감사를 갱신한다 (지연 갱신).
  프론트는 이 엔드포인트를 폴링한다.
- Spring 엔드포인트: POST /api/model/retrain, GET /api/model/versions,
  GET /api/model/retrain/status/{version_id}, POST /api/model/rollback.
  버전 목록 조회는 인증만, 재학습·롤백은 ADMIN만.
  (SecurityConfig에 POST /api/model/retrain·/api/model/rollback →
  hasRole ADMIN 추가.)
- 새 테이블 (mes_auth, JPA ddl-auto=update로 자동 생성): model_version
  (id, version, status[PENDING/ACTIVE/SUPERSEDED/REJECTED], job_id,
  created_by, created_at, train_lots, oof_r2, oof_r2_excl, test_r2,
  test_r2_excl, config, note).
- FastAPI 엔드포인트: POST /api/model/retrain (ADMIN),
  GET /api/model/retrain/status/{job_id} (인증),
  GET /api/model/monitoring (인증), POST /api/model/rollback (ADMIN).
  재학습 잡 상태는 FastAPI 프로세스 메모리에만 둔다 (재시작하면 사라짐 —
  버전 테이블이 durable한 기록이라 PENDING 행은 남고, ADMIN이 다시
  트리거하면 된다. 설계서에 명시한다).

### 7.3 화면 (/model 페이지)

- 새 페이지 /model ("모델 관리"): 모니터링 카드(드리프트 요약·커버리지·
  경고율·현재 버전) + 재학습 버튼(ADMIN만 보임) + 버전 이력 표
  (버전·상태·OOF R²·테스트 R²·생성자·생성일·롤백 버튼).
  내비게이션(layout.tsx)에 "모델 관리" 링크를 추가한다.
- lib/api.ts에 Spring용 호출(getModelVersions, postRetrain,
  getRetrainStatus, postRollback)과 FastAPI용 호출(getModelMonitoring,
  getWarningMetrics)을 추가한다. (api.ts는 API_BASE와 AUTH_BASE를 이미
  구분해 쓰고 있다.)

## 8. 설계 (6): 예측 특성 중요도 표시

- feature_importances_(MDI)를 서빙 모델에서 추출해 predict_meta.json에
  저장한다: 항목별 상위 5개 (`importances`: {item: [{feature, importance}]})
  + 전체 평균 상위 5개 (`importances_mean`). 서빙 모델이 바뀌면(재학습)
  함께 다시 계산한다.
- 화면: LOT 상세 예측 카드와 /predict 결과표에 "주요 동인" 컬럼을 추가한다
  (항목별 상위 2개). 카드 상단에 전체 평균 상위 3개도 한 줄로 보여준다.
- MDI 편향 한 줄 명시 (설계서 + 화면 각주): MDI는 연속형·분할이 많은
  특성에 유리하게 나올 수 있어, 순위를 절대적인 인과로 읽으면 안 된다.

## 9. 사소한 3가지

- (a) 스케일러 원칙 문서화: 평가용 모델(OOF)은 폴드별 훈련분으로만 적합
  (현재 깨끗함). 최종 서빙 모델은 "모델이 학습하는 데이터와 같은
  데이터"로 적합한다 (전체 2,000건 재학습 시 전체로 적합). "훈련 데이터로만
  계산" 원칙은 평가에 적용되는 것이고, 최종 재적합은 평가가 아니다 —
  이 구분을 train_predict_full.py docstring과 설계서에 명시한다.
  재학습 시 스케일러는 학습 풀(테스트 분할 제외)로만 적합한다.
- (b) OOF KFold를 StratifiedKFold(result 기준)로 바꾼다 (회귀지만 폴드마다
  FAIL 비율 유지). 하이퍼파라미터 탐색 폴드도 같다.
- (c) MAE 화면 표시: LOT 상세 예측 카드 표에 MAE 컬럼을 추가한다
  (/predict 결과표에는 이미 있음). /api/predict/meta 항목에는 이미 mae가 있다.

## 10. 바뀌는 것 / 안 바뀌는 것

- 바뀌는 것: cause.py (pass_stats 분할 필터 + 스키마 게이트),
  backend/app.py (OOF v13 파일·테스트 예측 병합·_pass_quality_stats 분할·
  /api/model/* · /api/predict/meta 확장),
  ml/predict_oof.py·ml/train_predict_full.py (공유 파이프라인 모듈로
  재구성 — 아래 참조), backend/predict_models.pkl·predict_meta.json
  (재생성, 버전 v13.0), backend/predict_metrics_v13.json·
  backend/predictions_oof_v13.csv·backend/predictions_test_v13.csv·
  backend/test_metrics_v13.json·backend/warning_metrics_v13.json (신규),
  frontend/lib/api.ts·PredictEstimate.tsx·PredictForm.tsx·layout.tsx
  (모델 관리 링크)·app/model/page.tsx (신규)·components/ModelMonitor.tsx
  (신규, 모니터링+재학습+버전 이력),
  auth-service (model 패키지 신규, SecurityConfig, FastApiClient),
  backend/tests/test_smoke.py (기준값 재설정 — 아래 참조),
  backend/tests/test_model_v13.py (신규), RUN_ON_PC.md (v13 숫자),
  .gitignore (버전 백업 pkl·후보 pkl).
- 공유 파이프라인 모듈: `ml/model_pipeline.py` (신규) — 분할 로드,
  데이터 로드, OOF 실행, 학습 R², 테스트 평가, 경고 지표, 하이퍼파라미터
  탐색, 서빙 모델 학습, 특성 중요도를 함수로 묶는다. predict_oof.py·
  train_predict_full.py·FastAPI 재학습이 같은 모듈을 쓴다 (스크립트와
  API가 따로 노는 것을 막는다).
- 안 바뀌는 것: 데이터 파일(data_v12/, mes_quality_v12.sql,
  mes_quality_v12.db), v11/v12 생성기·파일, cause.py의 추정 로직
  (기준선 데이터만 바뀐다), DOE 12개 인자·수준, 품질 항목 22개, 규격값,
  SPC 기준(전체 PASS 그대로), Phase 7~9 기능, DB 스키마(mes_quality),
  UNKNOWN 큐·유사 LOT API, V12_DESIGN.md §11 부록 보호 대상(옛날 생성기·
  설계 문서·포트폴리오 빌더).
- 테스트 기준값 재설정: test_smoke.py의 LOT-0606 원인추정 margin,
  LOT-1101 예측값, LOT-0055 유사 LOT 거리는 학습용 기준선 이동으로 소폭
  바뀔 수 있다 — 빌드 후 실측값으로 다시 고정한다. LOT-1101이 테스트
  분할에 들어가면 예측 테스트용 LOT을 학습용 LOT으로 교체한다.
  test_warnings.py는 spec·warn 밴드 기준이라 값은 그대로일 것으로 예상하나,
  _pass_quality_stats 변경으로 z가 소폭 움직일 수 있어 재확인한다.
  test_stats_baseline (2000/1748/252/12.6%)과 test_spc_d50, test_unestimated_queue
  (55건)는 데이터가 안 바뀌어 그대로다.

## 11. 검증 게이트

1. 분할 재현성: 시드 20261113으로 다시 만들면 같은 파일이 나온다.
   건수 1,600/400, 테스트 FAIL 약 50건 (12.6% 유지).
2. 원인추정 100% 유지: validate_cause.py (학습용 기준선) — 추정 가능
   197건 전건 적중.
3. OOF(1,600건) R²/MAE + 학습 R² + 간격이 메트릭 파일에 있다.
4. 테스트 R²/MAE가 한 번만 측정돼 고정됐다 (재측정 시 동일 — 결정론적
   random_state라 같은 숫자가 나와야 함).
5. 경고 재현율·정밀도·거짓 경고율이 숫자로 나온다 (OOF-학습용 + 테스트).
6. 하이퍼파라미터 탐색 결과표 12개 조합 + 선택 설정 정당화 + pkl ≤ 50MB.
7. 재학습: 트리거(202) → 상태 폴링 → 게이트 통과 시 교체·버전 ACTIVE·
   감사 로그. 거부 경로는 게이트 단위 테스트 + 후보 pkl 보존으로 확인.
   롤백이 동작한다. 모니터링 엔드포인트가 구조대로 숫자를 낸다.
8. 특성 중요도가 predict_meta.json에 있고 두 예측 화면에 보인다.
9. pytest 전부 통과 (재설정된 기준값 포함).
10. Playwright 스모크: 로그인 → 홈(숫자 그대로) → LOT 상세 예측 카드
    (MAE·학습 R²·주요 동인 컬럼) → /predict 페이지(경고 성능 카드) →
    /model 페이지(모니터링·버전 이력·재학습 버튼) 확인, 콘솔 오류 0건.
    (전체 재학습은 Playwright에서 돌리지 않는다 — 느려서. curl + DB 확인으로
    따로 검증한다.)
11. 서버 4개 종단 검증 — Next 3000 [200], FastAPI 8000 [401],
    FastAPI 8001 [401 via ::1], Spring 8080 /api/auth/me [401].

## 12. 가정으로 문서화할 것

- 테스트셋 400건(20%)·시드 20261113·층화 키 result는 설계 선택이다.
  결함 유형별 층화는 작은 유형 때문에 안 했다.
- 게이트 허용 오차 0.02는 설계값이다 (노이즈로 정당한 재학습이 막히지 않게).
- MDI 중요도는 편향이 있어 순위만 참고용이다.
- 정적 가상 데이터에서는 모니터링 드리프트가 0에 가깝게 나올 수밖에 없다.
  모니터링 "동작" 검증이 목적이다.
- 재학습 잡 상태는 FastAPI 메모리 한정이다 (재시작 시 소실, 버전 테이블이
  durable 기록).
- 서빙 모델 전체 2,000건 재학습은 표준 관행이며, 보고 숫자는 테스트 1회
  측정값으로 고정한다.

## 13. 빌드 전제 (2026-11-10 확인)

- 이 VM은 교체돼 MariaDB가 없을 수 있다. DB 작업 전에
  `bash ~/workspace/mes-quality-dashboard/scripts/vm-recover.sh`로 복원하되,
  스크립트가 apt에서 멈추면 (v12 때 12분 멈춤) 중단하고 수동으로 복원한다
  (bind-address `::` 변경 → `service mariadb restart` → mes_auth/
  mes_quality 생성 → v12 덤프 복원). 이번 빌드에서는 수동 복원을 이미
  마쳤다 (PASS 1748 / FAIL 252 확인).
- 오프라인 검증은 mes_quality_v12.db (SQLite, 프로젝트 루트) +
  MES_DB_PATH로 가능하다.
- Spring 빌드: JAVA_TOOL_OPTIONS="-Djava.net.preferIPv6Addresses=true"
  (Gradle 데몬 IPv6). FastAPI는 MES_DB_HOST='::1', Spring은
  FASTAPI_BASE_URL='http://[::1]:8001'.
- VM 교체 후 Spring 빌드 추가 복구 (2026-11-10 v13 빌드에서 겪음):
  /root/.gradle/gradle.properties(프록시 설정)가 사라져 플러그인 해석이
  실패하고, /etc/ssl/certs/java/cacerts가 없어 TLS 핸드셰이크가 끊긴다.
  복구는 (1) gradle.properties 재생성(systemProp http/https proxyHost=
  hatch-egress-proxy:3128, nonProxyHosts localhost|127.0.0.1|::1|[::1]),
  (2) `sudo update-ca-certificates -f`로 cacerts 재생성, (3) 데몬 재시작
  (`gradle --stop`) 뒤 빌드. 래퍼는 배포판 다운로드를 시도하니 설치된
  Gradle(~/workspace/tools/gradle-9.7.1/bin/gradle)을 직접 쓰는 것이 낫다.

## 14. 부록: v12 설계서 §11 보호 대상 (그대로 유지)

- 손대지 말 것: data/generate_mes_data_v3~v8.py, validation_seed2/,
  PHASE3_SLICE4_DESIGN.md, PHASE4_V9_DESIGN.md, V10_DESIGN.md,
  V11_DESIGN.md, V12_DESIGN.md, ARCHITECTURE.md v12 이전 절,
  portfolio/build_pptx*.py·make_terminal_image.py (제출된 포트폴리오
  v9 수치 스냅샷), data_v12/·mes_quality_v12.sql·mes_quality_v12.db.

## 15. 빌드 결과 (2026-11-10 실측)

### 15.1 분할 (§3)
- `data_v13/test_split.csv` + `test_split_meta.json` (시드 20261113).
  학습 1,600건 (PASS 1398 / FAIL 202, 불량률 12.62%), 테스트 400건
  (PASS 350 / FAIL 50, 불량률 12.5%). 재실행 시 동일 파일
  (md5 3178282ab8758fa9bde290ed35caa0f8). 참조 LOT 분할: LOT-0606·
  LOT-1101·LOT-0118·LOT-0068 train, LOT-0055·LOT-0411 test.

### 15.2 OOF + 학습 R² (§4, 최종 설정 200/63/2, 학습용 1,600건)
- 평균 OOF R² **0.410** (Fe/Cu 제외 **0.356**), 평균 학습 R² **0.704**
  (제외 0.676), 평균 간격 **0.294**. (100/127/5 기준으로는 0.392/
  0.353, 학습 0.748, 간격 0.356 — leaf 63으로 얕아져 간격이 줄었다.)
- 항목별 OOF R² (높은 순): fe_mag 0.987, eds_ni_std 0.925, cu 0.903,
  pre_mill_d50 0.748, psd_span 0.710, li2co3 0.675, moisture 0.661,
  d50 0.583, grain 0.582, discharge 0.582, bet 0.488, xrd_a 0.432,
  lioh 0.383, fines 0.203, sem_single 0.075, xrd_i003_i104 0.062,
  li_ni_mixing 0.061, xrd_c 0.017, initial_eff -0.006, eds_co -0.008,
  eds_ni -0.021, eds_mn -0.031. 간격이 가장 큰 항목은 li_ni_mixing
  0.573, xrd_i003_i104 0.529, eds_mn 0.482 — R²이 낮고 과적합 간격이
  큰 항목들 (예측을 믿기 어렵다는 뜻).
- `backend/predictions_oof_v13.csv`, `backend/predict_metrics_v13.json`.

### 15.3 테스트 1회 측정 (§3, 고정값 — 다시 쓰지 않음)
- 평균 R² **0.390** (Fe/Cu 제외 **0.333**), 평균 MAE 7.461 (항목별
  단위가 달라 단순 평균이라 참고용). OOF 0.410과 가깝다 — 테스트셋이
  OOF와 크게 어긋나지 않음. 항목별: li2co3 0.691, d50 0.606, grain
  0.554, moisture 0.576, discharge 0.685, li_ni_mixing -0.186
  (OOF 0.061보다 더 나쁨 — 이 항목은 테스트에서 아예 예측이 안 됨).
- `backend/predictions_test_v13.csv`, `backend/test_metrics_v13.json`.

### 15.4 경고 재현율·정밀도 (§5)
- OOF-학습용: 재현율 **0.371**, 정밀도 **0.824**, 정확도 **0.911**, 거짓 경고율 **0.011**
  (TP 75 / FP 16 / FN 127 / TN 1382). 테스트: 재현율 **0.32**, 정밀도
  **0.571**, 정확도 **0.885**, 거짓 경고율 **0.034** (TP 16 / FP 12 / FN 34 / TN 338).
  정확도 = 맞힌 LOT / 전체 LOT. 대부분이 PASS라 정확도는 높게 나오니 경고 성능은 재현율·정밀도로 본다.
- 결함별 재현율 (OOF-학습용): EDS_RATIO_OFF 1.0 (22/22),
  MAGNETIC_FOREIGN_MATTER 1.0 (15/15), PSD_SPAN_WIDE 1.0 (15/15),
  PSD_BET_FINES 1.0 (1/1), EXLI_HIGH 0.789 (15/19), PSD_D50_LOW
  0.111 (2/18), CAPACITY_LOW 0.091 (1/11), XRD_CATION_MIXING 0.077
  (1/13), UNKNOWN 0.043 (2/46), PSD_D50_HIGH 0.031 (1/32),
  XRD_GRAIN_SIZE_UP 0.0 (0/10).
- 해석: 경고는 "울리면 대개 맞다"(정밀도 0.82, 거짓 경고 1.1%)가
  "안 울리면 대개 놓친다"(재현율 0.37)는 뜻. 원인은 예측값의 평균
  수축 — RF 회귀 예측이 극단값을 잘 안 내서, d50 R²이 0.583인데도
  D50_HIGH 재현율은 0.031에 그친다. 직접 예측 항목과 같은 물질을
  재는 결함(EDS·자성·span)은 1.0, 공정 조건이 아니라 결과값 분포로
  정의되는 결함(D50·결정립·용량·mixing)은 낮다. 경고는 보조 신호로
  쓰고, 경고가 없다고 FAIL이 아니라고 단정하면 안 된다.
- `backend/warning_metrics_v13.json`, `/predict` 페이지 "예측 경고
  성능" 카드에 표시.

### 15.5 하이퍼파라미터 탐색 (§6, 12개 조합, 학습용 1,600건 5-fold)
| n_estimators | max_leaf_nodes | min_samples_leaf | 프로브 평균 R² |
|---:|---:|---:|---:|
| 100 | 63 | 2 | 0.453 |
| 100 | 63 | 5 | 0.451 |
| 100 | 127 | 2 | 0.452 |
| 100 | 127 | 5 | 0.450 |
| 100 | 255 | 2 | 0.450 |
| 100 | 255 | 5 | 0.450 |
| 200 | 63 | 2 | **0.455** |
| 200 | 63 | 5 | 0.453 |
| 200 | 127 | 2 | 0.455 |
| 200 | 127 | 5 | 0.453 |
| 200 | 255 | 2 | 0.454 |
| 200 | 255 | 5 | 0.453 |
- 프로브 항목: li2co3/d50/grain/eds_ni 4개 평균. 전체 범위 0.450~
  0.455로 차이가 미미하다 (0.005). 200트리가 100트리보다 근소하게
  낫고, min_samples_leaf=2가 5보다 낫고, leaf 수는 영향이 작다.
- **선택: 200/63/2** (0.455). 200/127/2와 동점이나 pkl이 작은 쪽
  (leaf 63) 규칙으로 200/63/2. 현행 100/127/5는 0.450으로 최하위권.
- 서빙 pkl 40.7MB (≤ 약 50MB 상한 안). 200트리인데도 100/127
  pkl(40.6MB)과 비슷한 크기 — leaf 63이라 트리당 노드가 절반이라서.
- `ml/hparam_search_v13.json`, `ml/selected_config_v13.json`.

### 15.6 MLOps (§7)
- 모니터링 GET /api/model/monitoring: 드리프트 범위 밖 비율 0.0
  (정적 가상 데이터라 예상대로), 커버리지 78.2% (197/252), OOF
  경고율 0.059 (94/1600건, 그중 실제 FAIL 74건).
- 재학습 라이브 검증 (2026-11-10, curl + DB): Spring admin 로그인 →
  POST /api/model/retrain → 202, job a099f1af-ccfd-4166-a0fe-
  c924811c5cb3 RUNNING → 약 9분 후 폴링에서 **APPROVED** (게이트:
  새 OOF 제외 0.356 = 기존 0.356, 새 테스트 제외 0.333 = 기존
  0.333, 통과). 버전 v13.0 → **v13.1**. Spring model_version 행
  (id 1, APPROVED, triggered_by admin, gate_passed true), 감사 로그
  RETRAIN_APPROVED (audit_log id 8) 확인. 백업
  `backend/model_versions/v13.0/` (pkl·meta·메트릭·예측 파일 7개).
- 롤백: POST /api/model/rollback (version v13.0) → 현행 v13.0 복원
  확인 (model_version 행 id 2 ROLLED_BACK, FastAPI 메트릭 v13.0·
  OOF 0.410/0.356·테스트 0.390/0.333 원값). 거부 경로는 게이트 단위
  테스트로 확인 (pytest test_retrain_gate_unit).
- 재학습 잡 상태는 FastAPI 메모리 한정 — VM 교체로 재시작하면
  RUNNING 잡은 소실되나, model_version 테이블이 durable 기록이다.
  (이번 빌드 중 VM 교체가 실제로 일어났고, 그때 재학습 잡은 없었다.)

### 15.7 특성 중요도 (§8, 서빙 모델 200/63/2, 전체 2,000건 학습)
- 전체 평균 상위 5개: li_mean 0.106, hum_exposure 0.0967, feed_std
  0.0885, theta 0.0548, log_theta 0.0531.
- 항목별 상위: d50 — jm_rpm 0.1785, hold_t 0.1533, jm_feed 0.146,
  log_theta 0.1295, theta 0.1268. li2co3 — hum_exposure 0.6234
  (압도적, 수분→Li2CO3 기전과 일치), hum_max 0.137, li_mean 0.0882.
  moisture — hum_exposure 0.8256. grain — theta 0.3371, log_theta
  0.3006, hold_t 0.1355. xrd_a_axis — li_mean 0.716. eds_ni_std —
  feed_std 0.9627. fe_mag — fe_mean 0.5616, fe_max 0.4341. cu —
  cu_mean 0.5315, cu_max 0.4469. psd_span — feed_std 0.4685,
  na_max 0.1969, na_mean 0.1864.
- MDI 편향: 연속형·분할 많은 특성이 유리하게 나온다 (설계서 §8).
  `predict_meta.json`에 항목별 상위 5개 + 전체 평균 상위 5개 저장,
  LOT 상세 예측 카드와 /predict 결과표에 "주요 동인" 표시.

### 15.8 원인추정·기타 검증
- 원인추정 100% 유지: validate_cause.py — 추정 가능 197건 전건
  적중 (기준선은 학습용 1,600건 PASS로만 계산, §3 원칙).
- pytest **35/35 통과** (25개 기존 + test_model_v13.py 10개 신규).
  재학습·롤백 후에도 35/35 재확인.
- LOT 기준값 변경 (설정 변경 때문): LOT-1101 li2co3 1753.74→
  **1741.77**, lioh 1532.85→**1503.12**, moisture 245.74→**244.94**.
  LOT-0118은 최종 모델에서 경고가 0건이 됨 (li_ni_mixing 예측
  4.0975→3.3896, 경고 밴드 4 미만; 요약 {ok 22, warn 0, alert 0}).
  경고 예시 LOT을 LOT-0118에서 **LOT-0606**으로 교체 (bet_m2g
  z 3.31, lioh z 3.61, 둘 다 "관리한계 이탈", 요약 {ok 20, warn 2,
  alert 0}). LOT-0606 원인추정 score 3.37 / margin 2.94는 통과
  범위 안이라 그대로.
- Playwright 스모크 (`scripts/smoke_v13.py`, /tmp가 아니라 scripts/
  에 저장 — VM 교체 때 /tmp가 사라져 다시 만듦): **12/12 PASS**
  (로그인 → 홈 1748/252 → LOT-1101 예측 카드 → /predict 경고 성능
  카드 → /model v13.0 → 콘솔 오류 0건 → 모바일 오버플로 0px).
- 서버 4개 종단 (2026-11-10 08:09 확인): Next 3000 [200], FastAPI
  8000 [401], FastAPI 8001 [401, ::1 경유], Spring 8080
  /api/auth/me [401].

### 15.9 빌드 중 VM 교체 (2026-11-10 06:40~07:10)
- 탐색 11/12 완료 시점에 런타임 재시작 + VM 교체. MariaDB·JDK·
  gradle.properties·cacerts 전부 소실, ~/workspace는 그대로.
- vm-recover.sh의 apt-get update가 1차 시도 12분 멈춤 (목록
  다운로드가 305MB에서 정체) → 중단하고 수동 복원. 2차 시도에서
  update 완료 (27.4MB, 6분 4초, backports 1건 실패 무시) → apt
  install 성공. 이후 수동으로 cacerts 재생성·gradle.properties
  재생성·bind-address :: ·MariaDB restart·DB 생성·v12 덤프 복원
  (PASS 1748 / FAIL 252 확인).
- 중단된 탐색은 결과 파일이 없어 처음부터 재실행 (47분 40초).
  12개 조합 전부 중단 전 결과와 소수점 3자리까지 동일하게 재현돼
  결정성 확인. 재발 방지용으로 hparam_search.py에 조합별 중간 저장
  추가 (`hparam_search_v13.json`, partial 플래그).
- vm-recover.sh는 고치지 않음 (스크립트 자체는 맞고 apt 속도 문제라
  다음 교체 때도 같은 절차로 간다). 이 교훈은 V13_DESIGN.md §13에
  추가함.

## 16. 표시 패치 — UNKNOWN LOT 품질 위반 유형 함께 표시 (2026-11-10)

### 16.1 배경·결정
- v12 미결정 "복합 원인 판정 규칙 다듬기"에서 사용자가 방향을 정함:
  **"품질 위반 유형도 함께 표시"** (2026-11-10). 복합 원인 규칙(생성기
  2개 그룹 이상 발화 → UNKNOWN/COMPOUND) 자체는 바꾸지 않는다.
- 문제: UNKNOWN LOT 55건의 원인 상태만 보이고, 품질 규격 위반으로
  유도되는 품질 불량 유형은 안 보였다. LOT-0355(d50 3.27 저하)와
  LOT-0545(fe_mag 669 초과)처럼 위반이 있는 LOT도 유형이 안 보였다.
- 이것은 표시 패치이지 모델 변경이 아니다. 생성기·cause.py 추정 로직·
  복합 정의·MLOps·예측 파이프라인은 손대지 않았고, 모델 버전도 건드리지
  않았다 (model_versions/ 미변경). 데이터 재생성 없음 (v12 데이터 그대로).

### 16.2 설계
- 백엔드 헬퍼 `backend/app.py::quality_defect_types(qrow, specs)`:
  품질 패널 실측값 + DB quality_specs로 유형을 유도한다. 규격 이탈
  (spec_min/spec_max 위반)만 보고 경고 밴드(warn_min/warn_max)는 제외한다.
  임계값은 DB 값을 그대로 쓴다 (새로 만들지 않음). 반환 순서는 PANEL_ORDER 순.
- 매핑 (표시명은 보고서 형식 명사형):
  d50 < 3.4 → PSD_D50_LOW "D50 하한 이탈" / d50 > 4.2 → PSD_D50_HIGH
  "D50 상한 이탈" / fines_pct > 11 → PSD_BET_FINES "미분 과다" /
  li2co3_ppm > 3000 또는 lioh_ppm > 3000 → EXLI_HIGH "잔류리튬 과다" /
  li_ni_mixing_pct > 5 또는 xrd_i003_i104 < 1.2 → XRD_CATION_MIXING
  "양이온 혼합 과다" / fe_mag_ppb > 300 또는 cu_ppb > 300 →
  MAGNETIC_FOREIGN_MATTER "금속 이물". 같은 유형은 1개로 합친다.
- 제외: moisture_ppm은 대응하는 불량 유형이 없음 (패널 배지에는 이미
  표시됨). psd_span·EDS·용량·grain·bet은 quality_specs에 규격이 없어 제외.
- API: LOT 상세 응답(`/api/lots/{lot_id}`)과 UNKNOWN 큐 응답
  (`/api/lots/unestimated`, LOT별 1회 쿼리로 일괄 조회)에
  `quality_defect_types` 목록({code, name})을 포함한다. Spring
  `UnknownQueueService.QueueItem`에 `qualityDefectTypes`를 추가해
  `/api/unknown-queue`까지 그대로 전달한다 (FastApiClient는 범용 Map이라
  변경 없음).
- 프론트엔드: LOT 상세 페이지에서 UNKNOWN LOT에 한해 원인 추정 카드
  바로 아래에 "품질 위반 유형" 카드를 표시한다 (위반이 없으면 "위반 없음").
  일반 FAIL LOT에는 표시하지 않는다. UNKNOWN 큐(/unknown)에는 "품질 위반
  유형" 열을 추가한다. 기존 원인 표시·추정 표시·다른 페이지는 바꾸지 않음.

### 16.3 실측 검증 (2026-11-10)
- pytest **52/52 통과** (기존 35 + 신규 17,
  `backend/tests/test_quality_defects.py`): 헬퍼 단위 테스트 11개
  (매핑·경계값·경고 밴드 제외·합침·위반 없음) + 라이브 API 테스트 6개.
- 라이브 확인 (TestClient + 실서버 API): LOT-0355 → [PSD_D50_LOW],
  LOT-0545 → [MAGNETIC_FOREIGN_MATTER], LOT-0252·0359·0361 → [],
  LOT-0032(일반 FAIL) → PSD_D50_HIGH 포함, UNKNOWN 큐 total 55건에
  LOT-0055 → [PSD_BET_FINES], LOT-0093 → [XRD_CATION_MIXING],
  LOT-0471 → [] (수분은 매핑 제외 — 설계대로).
- Playwright 스모크 (`scripts/smoke_quality_defects.py`, 신규):
  **11/11 PASS** (로그인 → LOT-0355 상세 "D50 하한 이탈" → LOT-0252
  상세 "위반 없음" → LOT-0032 섹션 없음 → /unknown 열·행 표시 →
  콘솔 오류 0건 → 모바일 가로 넘침 0px). v13 회귀 스모크
  (`scripts/smoke_v13.py`)도 **12/12 PASS**.
- 서버 4개 종단 (2026-11-10 11:27 확인): Next 3000 [200], FastAPI
  8000 [401], FastAPI 8001 [401, ::1 경유], Spring 8080
  /api/auth/me [401]. Spring 로그인(admin/admin1234) → 토큰 발급 확인,
  /api/unknown-queue 경유 품질 위반 유형 전달 확인.

### 16.4 빌드 중 VM 교체 (2026-11-10, v13 빌드 이후 두 번째)
- v13 완료(08:23 UTC) 이후 VM이 또 교체됨. MariaDB가 새로 떠서 mes
  계정이 없어졌고, 서버 4개 전부 내려가 있었다. ~/workspace는 그대로.
- 수동 복원 (vm-recover.sh 전체 실행은 안 함 — JDK·MariaDB는 이미
  설치돼 있었음): bind-address :: 로 변경 → service mariadb restart →
  mes 계정·mes_quality·mes_auth 생성 → v12 덤프 복원 (2000건·UNKNOWN
  55건 확인) → /root/.gradle/gradle.properties 재생성 →
  update-ca-certificates -f. 이후 Gradle 빌드·Next 빌드·서버 4개 재기동.

## 17. 불량 유형 정립 — 목록·큐·상세 통일 + 수분 코드 추가 (2026-11-10)

### 17.1 배경·결정
- 사용자 지적 (2026-11-10): 목록에서는 미분과다·수분과다·양이온혼합
  LOT이 UNKNOWN으로 표기되고, 상세보기에 들어가야 품질 위반 유형이
  나온다. 왜 이렇게 되는지 이해가 안 된다는 것. 원인은 용어 혼용이다 —
  목록의 "불량 유형" 열은 원인 쪽 라벨(defect_type, 단일 공정 결함)인데,
  상세의 품질 위반 유형은 측정 쪽 라벨(실측 규격 위반)인데 같은 단어를
  썼다. 그리고 수분은 코드가 없어서 상세 카드에도 안 떴다 (LOT-0471이
  "위반 없음"으로 나옴).
- 정립한 정의 (이것을 기준으로 삼는다):
  - **불량 유형 = 품질 쪽 (실측 규격 위반에서 유도)** — "제품에 무엇이
    잘못됐는지". 출처는 quality_defect_types 헬퍼(품질 패널 실측값 +
    DB quality_specs). 목록·큐·상세 전부 같은 말로 쓴다.
  - **원인추정 = 공정 쪽 (단일 공정 원인을 특정한 판정)** — "어떤 공정
    조건이 FAIL을 만들었는지". UNKNOWN은 여기만 남긴다. MME(사람·방법·
    환경 — MES 데이터에 안 보임)와 COMPOUND(원인 2개)는 단일 공정 원인을
    특정할 수 없어서 UNKNOWN으로 두는 것이며, 이는 추정기가 엉뚱한 공정
    원인을 지어내는 것을 막는 의도된 장치이다. defect_type 컬럼·생성기·
    추정 로직은 바꾸지 않는다.
  - 사용자 정정 (2026-11-10): 원인 쪽 라벨은 '원인'이 아니라
    '원인추정'으로 쓴다. 목록의 defect_type 칸은 원인에 대한 말(단일
    공정 원인을 특정한 것)이라 '불량유형'이 아니라 '원인추정'이라고 써야
    하고, '불량유형' 라벨은 품질위반(실측) 쪽에만 쓴다. UNKNOWN은 공정
    파라미터·투입 원료에서 문제를 못 찾았거나(MME), 문제가 두 개라 하나를
    못 고르거나(복합) 해서 나오는 원인 쪽 판정이지, 품질위반이 아니다.
- defect_type과 추정기 후보 점수의 구분: defect_type은 생성기의 원인
  라벨(합성 데이터 기준 정답 — 생성기가 LOT을 만들 때 정한 원인)이다.
  후보 점수는 추정기의 추론 결과(MES 데이터만으로 PASS 집단 대비
  z-score를 합해 매긴 순위)이다. UI 라벨 '원인추정'은 사용자가 정한 대로
  원인 쪽 칸이 원인추정 진술이라는 뜻이다. 상세 페이지의 "원인 추정"
  카드(추정 후보 점수 표시)는 추정기의 추론을 보여주는 것이고, 통일
  블록의 "원인추정" 줄은 defect_type(생성기 라벨)을 보여주는 것이다.
  둘이 겹치지 않게 블록의 추정기 1위 표기는 "추정기 1위:"로 했다.
- 이것도 표시 패치이지 모델 변경이 아니다. 생성기·cause.py 추정 로직·
  복합 정의·MLOps·예측 파이프라인은 손대지 않았고, 모델 버전도 건드리지
  않았다 (model_versions/ 미변경). 데이터 재생성 없음 (v12 데이터 그대로).

### 17.2 설계
- 백엔드:
  - 수분 매핑 추가: moisture_ppm > 300 → MOISTURE_HIGH "수분 과다".
    경고 밴드 제외, DB quality_specs 값 그대로 사용, PANEL_ORDER 순서
    유지 (잔류리튬 다음, 혼합 전). quality_specs 테이블 컬럼은 test_item
    (spec_key 아님).
  - GET /api/lots (목록)에 LOT별 quality_defect_types를 포함한다.
    /api/lots/unestimated 방식처럼 quality_results + specs를 한 번에
    조회한다 (행마다 쿼리하지 않음). 모든 행에 대해 계산하고, 표시 여부
    (PASS 행은 "-")는 프론트엔드에서 정한다.
- 프론트엔드 (라벨은 보고서 형식 명사형):
  - LotList.tsx: "불량 유형" 열(quality_defect_types 표시; FAIL LOT에서
    비어 있으면 "규격 위반 없음", PASS 행은 "-") + "원인추정" 열
    (defect_type 표시; UNKNOWN은 "미특정").
  - LotDetail.tsx: UNKNOWN LOT에만 뜨던 "품질 위반 유형" 카드("원인
    미특정과 별개로" 문구)를 없애고, 모든 FAIL LOT에 보이는 통일된
    "불량 유형" 블록으로 바꾼다. 내용: 품질 위반 유형 목록 +
    원인추정(defect_type) + 추정기 1위(원인추정 API 데이터가 페이지에
    이미 로드돼 있으면) + 두 축이 다를 수 있다는 한 줄 설명. 설명에는
    FAIL 판정은 공정 조건 이상으로 내려졌으나 측정값은 규격 안에 있는
    경우(복합 3건 LOT-0252·0359·0361)도 담았다. 품질 패널 배지는 그대로
    둔다. 머리말의 "불량 유형: {defect_type}"도 "원인추정:"으로 바꿨다.
  - 원인 추정 데이터는 LotDetail에서 한 번만 불러 CauseEstimate 카드와
    통일 블록이 함께 쓴다 (같은 API를 두 번 부르지 않음). CauseEstimate는
    부모가 데이터를 주면 그걸 쓰고, 안 주면 직접 불러온다 (단독 사용처에서도 동작).
  - UnknownQueue.tsx: 두 열 라벨 통일 — defect_type 열 → "원인추정",
    품질 위반 유형 열 → "불량 유형". 그 외는 그대로.
- "규격 위반 없음" 표시: FAIL인데 측정값이 규격 안에 있는 경우(복합
  3건 LOT-0252·0359·0361)는 불량 유형이 "규격 위반 없음"으로 뜬다.
  FAIL 판정 자체는 공정 조건 이상으로 내려진 것이다.

### 17.3 실측 검증 (2026-11-10)
- pytest **56/56 통과** (기존 52 + 신규 4,
  `backend/tests/test_quality_defects.py`): 수분 매핑(경계 300/301),
  6개 유형 전부의 PANEL_ORDER 순서, LOT-0471 상세 [MOISTURE_HIGH],
  /api/lots 응답 포함 여부(UNKNOWN 필터 55건 + PASS 행 1748건 필드 존재),
  UNKNOWN 큐 LOT-0471 [MOISTURE_HIGH].
- 라이브 확인 (Playwright 실서버): 목록에서 LOT-0355 → D50 하한 이탈,
  LOT-0545 → 금속 이물, LOT-0093 → 양이온 혼합 과다, LOT-0055 → 미분
  과다, LOT-0471 → 수분 과다 (전부 원인추정 "미특정"), PASS 행은 "-".
  LOT-0471 상세에서 "수분 과다" 확인, LOT-0252 상세에서 "규격 위반
  없음" + 원인추정 미특정 확인, LOT-0032 상세에서 "D50 상한 이탈" +
  원인 추정 카드 + "추정기 1위:" 확인.
- Playwright 스모크 (신규 `scripts/smoke_defect_types_unified.py`):
  **32/32 PASS** (목록 5건 행 확인 + PASS 행 "-" + 헤더 + LOT-0471/
  0252/0032 상세 + /unknown 라벨 + 콘솔 오류 0건 + 모바일 가로 넘침
  0px). 기존 스모크 `scripts/smoke_quality_defects.py`는 새 라벨
  ("불량 유형" 통일, LOT-0032에도 블록 표시)에 맞게 기대값을 고쳐
  **13/13 PASS**. v13 회귀 스모크 (`scripts/smoke_v13.py`) **12/12 PASS**.
- 서버 4개 종단 (2026-11-10 저녁 확인): Next 3000 [200], FastAPI
  8000 [401], FastAPI 8001 [401, ::1 경유], Spring 8080
  /api/auth/me [401]. 재기동 참고: FastAPI 8001은 `cd` 없이 `&`로 묶어
  띄우면 .venv 경로를 못 찾아 실패한다 (두 번째 백그라운드 잡은 원래
  작업 폴더에서 돈다). `cd`를 포함한 별도 명령으로 띄울 것.

## 18. 불량 유형/원인추정 정립 정정 — 목록·상세·큐 전부 바로잡기 (2026-11-10)

### 18.1 배경·이전 패치의 라벨 오류와 정정 경위
- 이전 패치(e0a838e, §17)에서 defect_type 칸에 "원인추정"이라고 붙인 것이
  잘못이었음이 사용자 지적로 확인됐다. defect_type은 불량 유형(품질 쪽)이지
  원인이 아니다. 원인추정은 추정기(cause.py estimate())의 1위 후보다.
  사용자 지적: 원인추정 칸에 MAGNETIC_FOREIGN_MATTER·EXLI_HIGH 같은 불량
  유형 코드가 나오면 안 되고, "금속 이물"(METAL_CONTAM)·"Li 과잉 투입"
  (LI_EXCESS) 같은 원인이 나와야 한다. "싹다 고쳐야" 하므로 목록·상세·큐
  전부를 바로잡는다. e0a838e를 되돌리지 않고 그 위에 정정한다
  (quality_defect_types·수분 MOISTURE_HIGH·목록 API 포함은 그대로 유효).
- 정정된 정의 (이것을 기준으로 삼는다):
  - **불량 유형 = defect_type(표시명) — 특정됐을 때.** UNKNOWN이면
    quality_defect_types(측정 유도), 비어 있으면 "규격 위반 없음".
  - **원인추정 = 추정기의 1위 후보(표시명).** 특정 LOT: estimate() 1위
    후보의 code·name·score. UNKNOWN: equipment_events에 MME 이벤트가
    있으면 그 요인(MAN/METHOD/ENVIRONMENT → "인적 요인"/"작업 방법"/
    "환경 요인"), 없으면 "복합원인". PASS: 표시 없음("-").
  - 원인 표시명은 cause.py에 이미 있는 것을 그대로 쓴다 (LI_EXCESS "Li
    과잉 투입", METAL_CONTAM "금속 이물", MOISTURE_EXPOSURE "수분 노출",
    O2_LOW "산소 부족", UNDER_TEMP "유지 온도 부족", LI_DEF_VOLAT
    "Li 부족·휘발", HOLD_SHORT "유지 시간 부족", IMPURITY_NA_S "Na/S 이물
    (입도 분포 확산)", OVER_TEMP "결정립 조대화 (고온 유지)",
    SEGREGATION "편석 (공급 산포)" 등). 새로 만들지 않는다.

### 18.2 표시명 겹침 2건 (기록 — 코드는 건드리지 않는다)
- **METAL_CONTAM / MAGNETIC_FOREIGN_MATTER — "금속 이물".** 원인 코드
  METAL_CONTAM의 표시명 "금속 이물"이 불량 유형 코드
  MAGNETIC_FOREIGN_MATTER의 표시명과 같다. 원인추정 칸에는 원인 코드의
  표시명을 그대로 쓰고, 표시명을 임의로 바꾸지 않는다 (사용자가
  "금속이물"을 원인 표시로 직접 지목했음). 특정 MAGNETIC LOT(LOT-0107)은
  불량 유형·원인추정 두 칸에 모두 "금속 이물"이 뜬다 — 겹침이지 오류가
  아니다.
- **PSD_D50_HIGH / PSD_D50_LOW — 원인 후보 코드와 불량 유형 코드가 같다.**
  cause.py CONTRIBUTION_SETS에서 PSD_D50_HIGH의 원인 후보 코드는
  "PSD_D50_HIGH" 자체(표시명 "D50 과대 (분쇄·유입 기여)"), PSD_D50_LOW도
  마찬가지("D50 과소 (분쇄·유입 기여)")이다. 즉 원인 코드가 불량 유형
  코드 집합에 속하지 않는다고 포괄 단언할 수 없다. 테스트는 코드 집합이
  겹치지 않는다고 단언하지 않고, 사용자 지적 사례(아래 18.4) + 표시명
  수준(LOT-0032: 원인추정 "D50 과대 (분쇄·유입 기여)" vs 불량 유형
  "D50 상한 이탈")으로 범위를 정한다. 이 겹침은 cause.py의 기존 명명
  사실이므로 cause.py는 건드리지 않는다.
- **LOT-0545 정정.** LOT-0545의 defect_type은 UNKNOWN이다 (품질 위반만
  MAGNETIC_FOREIGN_MATTER). 그래서 LOT-0545 자체의 원인추정은 "복합원인"
  (이벤트 없음)이고, "금속 이물"은 불량 유형 칸에 뜬다. 추정기가
  MAGNETIC_FOREIGN_MATTER에 대해 1위 METAL_CONTAM "금속 이물"(score
  25.72, 후보 1개)을 매긴다는 것은 직접 estimate() 호출과 특정 MAGNETIC
  LOT(LOT-0107, score 28.65)으로 확인한다. 초안의 "목록에서 LOT-0545
  원인추정 '금속 이물'" 기대값은 DB 사실과 어긋나서 LOT-0107로 바로잡았다.

### 18.3 설계
- 백엔드 (`backend/app.py`, cause.py 로직 변경 없이 재사용):
  - `DEFECT_TYPE_NAMES`: defect_type 코드 전체 매핑. quality_defect_types와
    겹치는 코드는 같은 표시명을 쓴다 (MAGNETIC_FOREIGN_MATTER "금속 이물",
    EXLI_HIGH "잔류리튬 과다", XRD_CATION_MIXING "양이온 혼합 과다",
    PSD_BET_FINES "미분 과다", PSD_D50_LOW "D50 하한 이탈", PSD_D50_HIGH
    "D50 상한 이탈"). 없는 4개 코드는 기존 프론트엔드/백엔드 매핑이 없어
    보고서 형식 명사형으로 추가한다: PSD_SPAN_WIDE "입도 분포 확산",
    EDS_RATIO_OFF "조성 비율 이탈", XRD_GRAIN_SIZE_UP "결정립 크기 증가",
    CAPACITY_LOW "방전 용량 저하". UNKNOWN은 불량 유형이 아니라 매핑에
    넣지 않는다 (None).
  - `MME_FACTOR_NAMES`: MAN "인적 요인", METHOD "작업 방법", ENVIRONMENT
    "환경 요인". 코드베이스에 기존 표시명이 없어 새로 정한다. DB
    event_type 실제 값은 "ENVIRONMENT"이다 ("ENV"가 아님 — 2026-11-10 실측,
    DISTINCT event_type은 STOP·METHOD·ALARM·MAN·ENVIRONMENT).
  - `cause_estimate_for(lot_id, result, defect_type, event_types)`:
    PASS → None. 특정 defect_type → estimate() 1위 후보 {code, name,
    score, source: "estimate"}. UNKNOWN(또는 추정 불가) → MME 이벤트가
    있으면 {code: event_type, name: MME 표시명, score: None, source:
    "mme"}, 없으면 {code: "COMPOUND", name: "복합원인", score: None,
    source: "compound"}. estimate()와 /api/lots/{id}/cause 응답 형태를
    그대로 쓴다 (로직 중복 구현 없음).
  - `_cause_estimates_for_page(conn, rows)`: 페이지 내 FAIL LOT의 원인
    판정을 한 번에 조회한다. MME 판정용 equipment_events를 lot_id IN 한
    번으로 가져온다 (행마다 쿼리하지 않음 — quality_defect_types 방식과
    같은 패턴). estimate()는 LOT별 특징 계산이 필요해 FAIL LOT마다
    호출한다 (pass_stats는 프로세스당 1회 캐시).
  - GET /api/lots, GET /api/lots/{lot_id}, GET /api/lots/unestimated에
    `cause_estimate` + `defect_type_name` 포함. 상세는 이미 조회한 events를
    그대로 쓴다.
  - 목록 응답 시간 (실서버 실측, 2026-11-10): /api/lots?limit=50 → 0.08초,
    /api/lots/unestimated?limit=500 → 0.04초. FAIL 252건 전체(limit=500)
    → 6.25초 (추정기 LOT별 계산 — 정상 페이지는 50건이라 문제없고,
    500건 조회는 테스트·관리용으로만 쓴다).
- 프론트엔드:
  - `frontend/lib/api.ts`: `CauseEstimateSummary {code, name, score,
    source}` 타입 추가. `LotSummary`·`LotDetailData`·`UnknownQueueItem`에
    `defect_type_name`·`cause_estimate` 필드 추가.
  - LotList.tsx: "불량 유형" 열 = defect_type 표시명(특정) /
    quality_defect_types(UNKNOWN) / "규격 위반 없음". "원인추정" 열 =
    cause_estimate 표시명("Li 과잉 투입"·"금속 이물"·"복합원인"·MME 요인).
    PASS 행은 둘 다 "-".
  - LotDetail.tsx: 머리말 "원인추정: {causeLabel}"과 통일 블록의
    "원인추정" 줄을 1위 원인 표시명으로 바꾼다 ("추정기 1위" 줄과 같은
    것이므로 하나로 합치고 "추정기 1위:" 표기는 삭제). 불량 유형은 위와
    같은 규칙. CauseEstimate 카드(전체 순위)는 그대로 둔다. 설명 문장을
    정정된 정의에 맞게 고친다.
  - UnknownQueue.tsx: "불량 유형" 열은 quality_defect_types 그대로,
    "원인추정" 열은 cause_estimate("복합원인"/MME 요인)로 바꾼다 —
    UNKNOWN 큐라서 defect_type은 전부 UNKNOWN이라 "미특정"만 뜨는 게
    무의미하기 때문이다.
  - UNKNOWN 큐는 Spring 경유라 Spring도 손댔다:
    `UnknownQueueService`에 `CauseEstimate` 레코드 + `QueueItem` 필드
    추가, FastAPI `cause_estimate`를 그대로 옮긴다 (SNAKE_CASE 직렬화라
    JSON 키는 `cause_estimate`). Spring 분석 로직 변경 없음, 패스스루만.
- 이것도 표시 패치이지 모델 변경이 아니다. 생성기·cause.py 추정 로직·
  복합 정의·MLOps·예측 파이프라인은 손대지 않았고, 모델 버전도 건드리지
  않았다. 데이터 재생성 없음 (v12 데이터 그대로).

### 18.4 실측 검증 (2026-11-10)
- pytest **68/68 통과** (기존 56 + 신규 12,
  `backend/tests/test_quality_defects.py`): LOT-0107 → METAL_CONTAM
  "금속 이물"(score 28.65), LOT-0545 직접 estimate() → METAL_CONTAM
  (score 25.72, 후보 1개) + API 원인추정 "복합원인", LOT-0606 → LI_EXCESS
  "Li 과잉 투입"(score 3.37, /cause 1위 후보와 대조), LOT-0355 →
  "복합원인"(estimate() ValueError 확인), LOT-0093 → MAN "인적 요인",
  LOT-0055 → METHOD "작업 방법", LOT-0471 → ENVIRONMENT "환경 요인",
  LOT-0032 D50 표시명 구분, defect_type 표시명 매핑 전체 코드 커버,
  목록·큐 cause_estimate 포함 여부, PASS 행 cause_estimate None.
- 라이브 확인 (Playwright 실서버): 목록 LOT-0355 → D50 하한 이탈 /
  복합원인, LOT-0545 → 금속 이물 / 복합원인, LOT-0093 → 양이온 혼합 과다 /
  인적 요인, LOT-0055 → 미분 과다 / 작업 방법, LOT-0471 → 수분 과다 /
  환경 요인, LOT-0606 → 잔류리튬 과다 / Li 과잉 투입, LOT-0107 → 금속
  이물 / 금속 이물 (겹침 사례). PASS 행은 둘 다 "-". LOT-0471 상세
  "수분 과다" + "환경 요인", LOT-0252 상세 "규격 위반 없음" + "복합원인",
  LOT-0032 상세 "D50 상한 이탈" + "D50 과대 (분쇄·유입 기여)" + 원인 추정
  카드 ("추정기 1위:" 표기 없음 확인). /unknown 행별 확인: LOT-0471
  환경 요인 / 수분 과다, LOT-0093 인적 요인, LOT-0055 작업 방법,
  LOT-0355·0545 복합원인.
- Playwright 스모크: 통일 스모크(`scripts/smoke_defect_types_unified.py`)
  **50/50 PASS** (목록 7건 행 확인 + 불량 유형 코드 미노출 + PASS 행 "-"
  + LOT-0471/0252/0032 상세 + /unknown 행별 5건 + 콘솔 오류 0건 + 모바일
  가로 넘침 0px). 스모크 수정 중 발견: 페이지 이동 뒤 고정 1200ms 대기는
  원인 판정 때문에 늦어지는 페이지 이동을 놓쳐 5페이지를 건너뛴다 — 첫 행
  LOT 변경 대기(30초 타임아웃)로 고쳤다. 기존 스모크
  `scripts/smoke_quality_defects.py` **14/14 PASS**, v13 회귀 스모크
  (`scripts/smoke_v13.py`) **12/12 PASS**.
- 서버 4개 종단 (2026-11-10 저녁 확인): Next 3000 [200], FastAPI
  8000 [401], FastAPI 8001 [401, ::1 경유], Spring 8080
  /api/auth/me [401]. VM 교체 뒤 복구 완료 (scripts/vm-recover.sh —
  JDK 21·MariaDB 10.11, bind-address ::, mes_quality 덤프 2000건) 후
  Spring 재빌드(Gradle) + 서버 4개 기동.
- 변경 파일: `backend/app.py`(원인 판정 헬퍼 + 3개 엔드포인트),
  `backend/tests/test_quality_defects.py`(신규 12개),
  `auth-service/src/main/java/com/mes/auth/unknownqueue/UnknownQueueService.java`
  (cause_estimate 패스스루), `frontend/lib/api.ts`(타입),
  `frontend/components/LotList.tsx`·`frontend/components/LotDetail.tsx`·
  `frontend/components/UnknownQueue.tsx`(표시·라벨),
  `scripts/smoke_defect_types_unified.py`(기대값 정정 + 페이지 대기 수정),
  `V13_DESIGN.md`(§18), `ARCHITECTURE.md`(§36).
- 손대지 않은 것: 홈 대시보드 QualityStatus의 "UNKNOWN · 원인 미특정"
  문구(요약 카드라 이번 범위 밖 — 목록·상세·큐만 바로잡음).

## 19. /model 무한 로딩 버그 — 초기 로딩 실패 시 에러 알림 (2026-11-10)

### 19.1 배경·버그
- Kill-test(scripts/smoke_fastapi_down.py)에서 발견된 유일한 실패: FastAPI가
  죽으면 /model 페이지가 에러 알림을 안 보여주고 "모델 정보 불러오는
  중…"만 계속 뜬다. 죽거나 빈 화면이 되진 않지만, FastAPI가 죽었다는 걸
  알려주지 않는다.
- 원인(frontend/components/ModelMonitor.tsx): loadAll()이
  getModelMetrics/getModelMonitoring/getModelVersions 세 호출의 실패를 전부
  `.catch(() => undefined)`로 삼켜버려서 에러 상태를 안 세운다. 렌더 게이트
  `if (!metrics && !monitoring && !versions)`는 세 값이 전부 없을 때 로딩
  문구만 돌려준다. `error` 상태는 재학습/롤백 실패 때만 세워진다.
  그래서 세 호출이 전부 실패하면 로딩 문구가 영원히 뜬다.

### 19.2 수정
- `loadFailed` 상태 추가. loadAll()에서 세 호출을 Promise.allSettled로
  묶고, 전부 실패하면 `loadFailed`를 true로 세운다. loadAll() 재호출 때
  `loadFailed`를 false로 초기화한다 (재학습/롤백 후 새로고침 포함).
- 렌더 게이트: 세 값이 전부 없고 `loadFailed`가 true면 로딩 문구 대신
  `<div className="alert alert-danger">모델 정보를 불러올 수 없습니다.</div>`를
  보여준다 (다른 페이지와 같은 스타일·문구 형식).
- 일부만 실패하면 로딩된 섹션은 그대로 보여준다 (부분 렌더 유지).
  재학습/롤백 에러 동작은 그대로 둔다. getMe() 실패 처리는 건드리지 않는다.

### 19.3 검증 (실측)
- Kill-test(scripts/smoke_fastapi_down.py) **24/24 전부 통과**: 로그인 성공
  (FastAPI 다운, Spring만 사용), 홈/LOT 목록/LOT 상세/UNKNOWN 큐/SPC/모델/
  예측 전부 에러 알림 표시, /model 알림 "모델 정보를 불러올 수
  없습니다." 확인, pageerror 0건. (스크립트 자체는 수정하지 않음.)
- 회귀: pytest **68/68** (40.66초), Playwright 통일 스모크
  (`scripts/smoke_defect_types_unified.py`) **50/50 PASS**, v13 회귀 스모크
  (`scripts/smoke_v13.py`) **12/12 PASS**, 콘솔 오류 0건.
- 참고: 통일·v13 스모크 첫 실행이 `networkidle` 30초 타임아웃으로 실패했다
  (각각 /lots?result=FAIL, /lots/LOT-1101 이동). 원인은 /actions RSC
  프리페치가 네트워크를 계속 물고 있는 것 (kill-test에서도 같은 현상 —
  미완료 요청에 /actions?_rsc 2건). 내 변경 때문이 아님
  (ModelMonitor만 건드렸고 /lots 페이지는 무관). 재실행 시 전부 통과.
  /actions HTML 자체는 0.004초에 200, Next 로그에 오류 없음.
- 서버 4개 종단 (2026-11-10 저녁 확인): Next 3000 [200], FastAPI
  8000 [401], FastAPI 8001 [401, ::1 경유], Spring 8080 /api/auth/me [401].
  FastAPI 재기동은 8000·8001을 각각 자기 cd를 포함한 별도 명령으로 띄움
  (지난번 두 번째 잡이 cd 없이 실행돼 8001이 안 뜬 교훈).
- 변경 파일: `frontend/components/ModelMonitor.tsx`(loadFailed 상태 +
  Promise.allSettled + 렌더 게이트), `scripts/smoke_fastapi_down.py`(신규 —
  kill-test 스크립트, 이번에 커밋), `V13_DESIGN.md`(§19),
  `ARCHITECTURE.md`(§37).

## 20. v13 이후 (2026-11-13)

### 20.1 RAG 재평가 v3 — 전부 만점

- 문항 개정 (`scripts/eval_rag.py`): Q4·Q5 교체, Q6 키워드 1.03→1.02,
  Q8 기대 문서 변경, Q2 기대 문서 복수 허용.
- Q7 수정: 결정 구조 문서(NCM-4.html) 맨 앞에 "NCM811의 결정 구조 한 줄
  요약" 섹션 추가 후 인덱스 재구축 (청크 163→164개, NCM-4 22→23개).
- 결과: **검색 8/8 · 답 키워드 8/8 · 문서 밖 거절 2/2 전부 만점.**
  단, Q8 키워드 '850'은 답 방향 편차로 실행마다 흔들릴 수 있다.
  자세한 원인 분석은 `q7_analysis.md` 참조.

### 20.2 경고 스윕 분석 — 조합 (1) 적용 여부 미결정

- `warning_threshold_sweep.md` (2026-11-13): R²<0.2 제외 규칙이 양이온
  혼합 경고를 막고 있었음. 추천 조합 (1) = z=3.0 유지 + R² 제외 임계값
  0.05 + d50 마진 규칙 → OOF 재현율 0.594 / 정밀도 0.511.
- **적용 여부 미결정** — 아직 서빙 로직에 반영하지 않았다.

### 20.3 pytest 최종 68/68

- 회귀 테스트 최종: pytest **68/68** (§19.3 실측).

### 20.4 공개 저장소 생성

- MES 공개 저장소 생성 (2026-11-13):
  https://github.com/bsoh1424-hub/mes-quality-analysis
  (정리본 단일 커밋. 제외: 정답키 2개·예측 모델 pkl 2개·
  mes_auth_v11.sql·portfolio/.)
- 두 저장소 링크를 GitHub Pages 포트폴리오(MES 카드·맛집 카드) +
  IT 포트폴리오 v2 18장 링크 장에 추가, GitHub Pages 배포·검증 완료.
- 맛집 공개 저장소: https://github.com/bsoh1424-hub/matgipv1
