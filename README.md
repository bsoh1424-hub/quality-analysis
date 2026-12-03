# 불량 원인 추정 및 품질 예측 분석 프로그램

설비 MES 데이터만으로 불량 원인을 추정하고, 랩 결과를 미리 예측하는 도구.
불량이 나면 원인을 감으로 짚는 대신 데이터로 특정하고,
랩 결과(20~30시간 대기)를 기다리지 않고 미리 확인하는 것이 목표.

> **전제: 가상 데이터 검증 단계.** 데이터는 실제 공정 지식을 바탕으로 만든
> 시뮬레이션 데이터이며, 실제 라인 데이터가 아니다.
> 수치는 가상 데이터 기준이며, 실라인 적용 전에는 실제 데이터로 다시 검증해야 한다.

## 검증 결과 (v15, 2026-12-03 — 개발 완료, 서빙은 v14.0 유지)

> **상태: v15 개발 완료. 서빙은 아직 v14.0이다.** 아래 v15 수치는 오프라인 검증
> 결과이며, 서빙 모델 교체·DB 전환은 사용자 결정 후 진행한다.
> caxisfix 22개 타깃 전체 예측 R²은 아직 산출하지 않았으므로, 예측 평균 R²은
> 3000 LOT 40개 특징 기준이다. 수치는 가상 데이터 기준이다.

| 항목 | 수치 |
| --- | --- |
| 원인추정 (추정 가능 LOT 기준) | 558/559 (99.8%) — caxisfix, 원료 규칙 적용 |
| 예측 OOF R² (평균, 22개 항목) | 0.602 (3000 LOT, 40개 특징) |
| 예측 테스트셋 R² (600건) | 0.582 (3000 LOT, 40개 특징) |
| EDS 예측 OOF R² | Ni 0.446 · Co 0.578 · Mn 0.204 (v14: −0.033 · −0.009 · −0.027) |
| RAG 재평가 (2026-11-13) | 검색 8/8 · 답 키워드 8/8 · 문서 밖 거절 2/2 (v14와 동일) |

- 원인추정 비교: v14 376/377 (99.7%, 2,000 LOT) → 3000 LOT 605/608 (99.5%, 원료 규칙 전) → caxisfix 558/559 (99.8%, 원료 규칙 적용). 원료 기여 LOT 97/98건 적중. 유일 미스 LOT-1106은 전구체 D50 경계 케이스 (push 0.04µm로 작아 계수를 키우면 과적합이라 그대로 둠).
- 예측 비교: v14 OOF 0.553·테스트 0.529 (24개 특징, 2,000 LOT) → v15 2000 LOT 40개 특징 OOF 0.613·테스트 0.593 → 3000 LOT OOF 0.602·테스트 0.582. 데이터만 1.5배로 늘린다고 평균 R²은 오르지 않았다 (약한 신호 타깃의 표본 변동이 원인).
- 정제 데이터 3개 타깃 개선 (현장 지식 반영, 41개 특징): li_ni_mixing OOF 0.330→0.619·테스트 0.054→0.616, xrd_i003_i104 OOF 0.150→0.380·테스트 0.000→0.373, c_axis OOF 0.159→0.728·테스트 0.158→0.734 (노이즈 0.004→0.001). 3개 타깃만 평가했으므로 22개 항목 평균은 산출하지 않았다.
- 특징 41개: v14 24개 + 원료 15개 (핵심 12개·at% 3개) + prec_bet 1개 + li_ni_ratio 1개.
- LOT 3,000건 (PASS 2,330 / FAIL 670), 학습 2,400건 / 테스트 600건. 전구체 750개·LiOH 300개, 순차 블록 배정 유지 (전구체 1 LOT→생산 4개, LiOH 1 LOT→10개). 시드를 새로 잡아 독립 표본으로 처음부터 재생성했다 (2000 LOT판에 덧붙인 게 아님).
- 원료 규칙: 원료 특징 25개를 z-score 원인 후보로 추가하고 불량 유형별 매핑을 적용한다 (EXLI→lioh_co3, PSD_D50→prec_d50·span, 자성이물→prec_fe·mag·lioh_mag, 용량→prec_na·so4·lioh_co3·prec_tap). 단측 기여 원칙 (기여 방향으로만 반영). LIOH_CO3 시너지 보너스 +10. prec_na 시너지는 2000·3000·caxisfix LOT판 모두 0건이라 규칙을 만들지 않았다.
- EDS 해결: at% 특징이 직접 드라이버 (몰비 기준 상관 +0.698, wt% +0.288). 3000 LOT판에서도 유지된다 (OOF Ni 0.431·Co 0.547·Mn 0.214, 테스트 Ni 0.496·Co 0.594·Mn 0.289).
- 상세는 `V15_DESIGN_DRAFT.md` 참조.

### 이전 버전 (v14, 2026-11-15)

| 항목 | 수치 |
| --- | --- |
| 원인추정 (추정 가능 LOT 기준) | 376/377 (99.7%) — 순위 153/153, 기여도 223/224 |
| 예측 OOF R² (평균, 22개 항목) | 0.553 (Fe/Cu 제외 0.513) |
| 예측 테스트셋 R² (400건) | 0.529 (Fe/Cu 제외 0.484) |
| 경고 정확도 (OOF / 테스트) | 0.816 / 0.838 (조합 (2)) |
| 경고 재현율 (OOF / 테스트) | 0.605 / 0.683 (조합 (2)) |
| 경고 정밀도 (OOF / 테스트) | 0.547 / 0.589 (조합 (2)) |
| RAG 재평가 (2026-11-13) | 검색 8/8 · 답 키워드 8/8 · 문서 밖 거절 2/2 |

- 원인추정은 불량 확정 뒤(사후), 예측은 랩 결과 전(사전).
- 불량 유형은 품질 쪽 판정(실측 규격 위반), 원인추정은 공정 쪽 판정.
- 원인을 못 찾으면 UNKNOWN(화면 '미특정')으로 분리한다.
- LOT 2,000건 (PASS 1,589 / FAIL 411), 학습 1,600건 / 테스트 400건.
- v14 데이터 모델: 존별 채널 5개(온도·습도·산소·이송속도·압력), LOT 단위 랩값은 새 `lot_lab` 테이블(LOT당 1행), 편석 근거 `mix_li_std`(혼합품 5회 샘플링 Li/메탈비 산포), 압력 특징 `atm_min`(유지존 최저 압력, 10 mmH2O 밑이면 수분 노출 후보에 +10 임계 보너스). 상세는 `V14_DATA_MODEL_REDESIGN.md` 참조.
- **서빙은 v14.0이다 (2026-11-15 교체).** FastAPI 기본 DB는 `mes_quality_v14`, 서빙 모델은 `backend/predict_models.pkl`(내용 v14.0)이다. v13은 `backend/model_versions/v13.0/`(파일 7종)과 `mes_quality` DB에 보존돼 있다. 교체·롤백 방법은 아래 '서빙 버전 교체·롤백' 참조.
- 경고 규칙은 조합 (2) 적용 (2026-11-15): LOT 경고 집계에서 warn 제외, alert만 셈. d50 마진 규칙(예측 d50이 3.5~4.0 밖이면 경고) 유지. 조합 (1)(warn+alert)은 정확도 OOF 0.663으로 "경고 없음" 기준 0.794보다 낮아 기각. 조합 (2)로 헛경고 OOF 462건→165건, 거짓 경고율 0.130. 상세는 `warning_accuracy_sweep_v14.md` 참조.

### 이전 버전 (v13, 2026-11-10)

| 항목 | 수치 |
| --- | --- |
| 원인추정 (추정 가능 LOT 기준) | 197/197 (100%) |
| 예측 OOF R² (평균, 22개 항목) | 0.410 |
| 예측 테스트셋 R² (400건) | 0.390 |
| 경고 정확도 (OOF / 테스트) | 0.911 / 0.885 |
| 경고 재현율 / 정밀도 (OOF) | 0.371 / 0.824 |
| RAG 재평가 (2026-11-13) | 검색 8/8 · 답 키워드 8/8 · 문서 밖 거절 2/2 |

- LOT 2,000건 (PASS 1,748 / FAIL 252), 학습 1,600건 / 테스트 400건.

## 아키텍처

- **화면**: Next.js 16 (App Router, TypeScript) — 품질 현황, LOT 목록·상세, 예측 입력, RAG Q&A
- **분석 API**: FastAPI (Python) — 원인추정, 예측, SPC, RAG, 통계
- **인증·권한**: Spring Boot 4 (Java) — JWT 로그인, 역할(VIEWER / OPERATOR / ADMIN), 감사 로그
- **DB**: MariaDB — `mes_quality`(분석), `mes_auth`(인증)
- **예측 모델**: scikit-learn RandomForest (항목별 22개 모델)
- **RAG**: Ollama — 임베딩 bge-m3, 답변 exaone3.5:2.4b, 문서 5개·청크 164개, 하이브리드 검색(TF-IDF + 임베딩, RRF 결합)

원인추정은 z-score 규칙 기반, 예측만 회귀 모델이다.
품질 패널은 공정 이력의 결과물이라 입력에 쓰지 않는다 (누수 방지) — 입력은 MES 데이터만 쓴다.

## 실행 방법

준비물: Python 3.12, Node.js 20 이상, JDK 21, MariaDB 10.x 이상, Ollama (RAG용)

```bash
# 0. MariaDB 준비 (처음 한 번만)
mysql -u root -e "CREATE DATABASE IF NOT EXISTS mes_quality CHARACTER SET utf8mb4; CREATE DATABASE IF NOT EXISTS mes_auth CHARACTER SET utf8mb4; CREATE USER IF NOT EXISTS 'mes'@'localhost' IDENTIFIED BY '<DB_PASSWORD>'; GRANT ALL PRIVILEGES ON mes_quality.* TO 'mes'@'localhost'; GRANT ALL PRIVILEGES ON mes_auth.* TO 'mes'@'localhost'; FLUSH PRIVILEGES;"
mysql -u mes -p mes_quality < mes_quality_v12.sql

# 1. 분석 API — FastAPI (터미널 1)
py -3.12 -m venv .venv && .venv\Scripts\activate   # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python -m uvicorn backend.app:app --port 8000
# → http://127.0.0.1:8000/docs

# 2. 인증 서버 — Spring (터미널 2)
cd auth-service && ./gradlew clean build
java -jar build/libs/auth-service-0.0.1-SNAPSHOT.jar
# → 8080번 포트. 계정은 Spring이 처음 뜰 때 자동 생성한다.

# 3. 화면 — Next.js (터미널 3)
cd frontend && npm install && npm run dev -- --port 3000 --hostname 127.0.0.1
# → http://127.0.0.1:3000

# 4. RAG — Ollama (터미널 4)
ollama pull exaone3.5:2.4b && ollama pull bge-m3
```

로그인 계정(개발용)은 Spring이 처음 뜰 때 로컬에서 자동 생성되며, 비밀번호는 환경변수로 설정한다.

자세한 실행·검증 방법은 `RUN_ON_PC.md` 참조.

## 예측 모델 다시 학습하기

모델 파일(`backend/predict_models.pkl`, v14.0, 약 40MB)은 이 공개 저장소에 들어 있지 않다
(무겁고 다시 만들 수 있어 제외). 아래 스크립트로 직접 만든다.

```bash
python ml/train_predict_full.py
```

v14 서빙 모델(v14.0, 특징 24개)은 환경변수로 버전을 골라 만든다.
OOF·테스트·경고 지표를 먼저 만든 뒤 서빙 모델을 학습한다
(`predict_metrics_v14.json`이 있어야 한다).

```bash
export MES_DB_PATH=mes_quality_v14.db MES_SPLIT_PATH=data_v14/test_split.csv
export PREDICT_CONFIG=ml/selected_config_v14.json PREDICT_TAG=v14
python ml/predict_oof.py
python ml/evaluate_test.py
python ml/warning_metrics.py
MODEL_VERSION=v14.0 PREDICT_SPLIT_SEED=20261115 python ml/train_predict_full.py
# → backend/predict_models_v14.pkl, backend/predict_meta_v14.json
```

## 서빙 버전 교체·롤백 (v14.0, 2026-11-15)

서빙은 DB와 모델을 **함께** 바꾼다. 한쪽만 바꾸는 반쪽 교체는 안 된다
(v14 코드는 `lot_lab` 테이블을 필수로 읽어서 v13 DB에서는 원인추정이 실패하고,
v14 DB에 v13 모델을 물리면 특징 26개/24개가 안 맞는다).

- **DB**: FastAPI 기본값은 `MES_DB_NAME=mes_quality_v14` (`backend/db.py`).
  `MES_DB_NAME` 환경변수로 바꿀 수 있다.
- **모델**: 서빙 파일명은 고정 7종(`predict_models.pkl`, `predict_meta.json`,
  `predict_metrics_v13.json`, `test_metrics_v13.json`,
  `predictions_oof_v13.csv`, `predictions_test_v13.csv`,
  `warning_metrics_v13.json`)이고, 내용은 현재 버전(v14.0)이다.
  `_v13`이라는 이름은 옛 관례가 남은 것으로, **버전은 파일명이 아니라
  `predict_meta.json`의 `model_version`으로 본다.**
  버전별 원본은 `backend/predict_models_v14.pkl`·`backend/predict_meta_v14.json` 등
  `_v14` 접미사 파일, 백업은 `backend/model_versions/v14.0/`에 있다.
- **VM 복구**: `scripts/vm-recover.sh`가 `mes_quality`(v13, 롤백용)와
  `mes_quality_v14`(현행)를 덤프(`mes_quality_v12.sql`·`mes_quality_v14.sql`)에서
  함께 복원한다.

롤백 (v13.0으로 되돌리기):

```bash
# 1. 모델 파일 7종을 백업에서 복원 (또는 API: POST /api/model/rollback {"version": "v13.0"})
cp backend/model_versions/v13.0/* backend/
# 2. DB를 v13으로 (환경변수로 기동 — 코드는 그대로 둔다)
MES_DB_NAME=mes_quality python -m uvicorn backend.app:app --port 8000
```

## 보안 주의 (개발용 기본값)

이 저장소의 기본값은 **로컬 개발용**이다. 운영·공개 배포 시 반드시 환경변수로 바꿀 것.

- JWT 시크릿: `JWT_SECRET` 환경변수 (기본값은 개발용, `backend/app.py` 참조)
- DB 비밀번호: `MES_DB_PASSWORD` 환경변수 (기본값은 개발용, `backend/db.py` 참조)
- 시드 계정(admin/operator/viewer)은 개발용 계정이다. 실배포 시 반드시 바꾼다.

## 폴더 구조

- `backend/` — FastAPI 분석 API, 원인추정·예측·SPC·RAG 로직, 회귀 테스트
- `frontend/` — Next.js 대시보드
- `auth-service/` — Spring Boot 인증 서버 (JWT, 역할, 감사 로그)
- `ml/` — 예측 모델 학습·평가·하이퍼파라미터 탐색
- `data/` — 가상 MES 데이터 생성기, RAG 문서·인덱스
- `data_v13/`, `data_v14/`, `validation_seed2/` — 검증용 데이터 (정답키 포함 — 어떤 API로도 노출하지 않음)
- `scripts/` — RAG 인덱스 구축·평가, 스모크 테스트, VM 복구
- `screenshots/` — 화면 캡처 스크립트

상세 설계·연대기는 `ARCHITECTURE.md`, v13 설계·빌드 결과는 `V13_DESIGN.md`,
v14 데이터 모델 재설계는 `V14_DATA_MODEL_REDESIGN.md`,
RAG 설계는 `RAG_DESIGN.md` 참조.
