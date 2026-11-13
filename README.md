# MES 품질 분석 프로그램 — 불량 원인추정·예측 도구

설비 MES 데이터만으로 불량 원인을 추정하고, 랩 결과를 미리 예측하는 도구.
불량이 나면 원인을 감으로 짚는 대신 데이터로 특정하고,
랩 결과(20~30시간 대기)를 기다리지 않고 미리 확인하는 것이 목표.

> **전제: 가상 데이터 검증 단계.** 데이터는 실제 공정 지식을 바탕으로 만든
> 시뮬레이션 데이터이며, 실제 라인 데이터가 아니다.
> 수치는 가상 데이터 기준이며, 실라인 적용 전에는 실제 데이터로 다시 검증해야 한다.

## 검증 결과 (v13, 2026-11-10)

| 항목 | 수치 |
| --- | --- |
| 원인추정 (추정 가능 LOT 기준) | 197/197 (100%) |
| 예측 OOF R² (평균, 22개 항목) | 0.410 |
| 예측 테스트셋 R² (400건) | 0.390 |
| 경고 정확도 (OOF / 테스트) | 0.911 / 0.885 |
| 경고 재현율 / 정밀도 (OOF) | 0.371 / 0.824 |
| RAG 재평가 (2026-11-13) | 검색 8/8 · 답 키워드 8/8 · 문서 밖 거절 2/2 |

- 원인추정은 불량 확정 뒤(사후), 예측은 랩 결과 전(사전).
- 불량 유형은 품질 쪽 판정(실측 규격 위반), 원인추정은 공정 쪽 판정.
- 원인을 못 찾으면 UNKNOWN(화면 '미특정')으로 분리한다.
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
mysql -u root -e "CREATE DATABASE IF NOT EXISTS mes_quality CHARACTER SET utf8mb4; CREATE DATABASE IF NOT EXISTS mes_auth CHARACTER SET utf8mb4; CREATE USER IF NOT EXISTS 'mes'@'localhost' IDENTIFIED BY '1234'; GRANT ALL PRIVILEGES ON mes_quality.* TO 'mes'@'localhost'; GRANT ALL PRIVILEGES ON mes_auth.* TO 'mes'@'localhost'; FLUSH PRIVILEGES;"
mysql -u mes -p1234 mes_quality < mes_quality_v12.sql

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

로그인 계정(개발용, Spring이 자동 생성):

| 계정 | 비밀번호 | 역할 |
| --- | --- | --- |
| admin | admin1234 | ADMIN |
| operator | op1234 | OPERATOR |
| viewer | view1234 | VIEWER |

## 예측 모델 다시 학습하기

모델 파일(`backend/predict_models.pkl`)은 저장소에 포함하지 않는다.
아래 스크립트로 다시 만들 수 있다.

```bash
python ml/train_predict_full.py
```

## 보안 주의 (개발용 기본값)

이 저장소의 기본값은 **로컬 개발용**이다. 운영·공개 배포 시 반드시 환경변수로 바꿀 것.

- JWT 시크릿: `JWT_SECRET` 환경변수 (기본값은 개발용, `backend/app.py` 참조)
- DB 비밀번호: `MES_DB_PASSWORD` 환경변수 (기본값 `1234`, `backend/db.py` 참조)
- 시드 계정(admin/operator/viewer)은 개발용 계정이다. 실배포 시 반드시 바꾼다.

## 폴더 구조

- `backend/` — FastAPI 분석 API, 원인추정·예측·SPC·RAG 로직, 회귀 테스트
- `frontend/` — Next.js 대시보드
- `auth-service/` — Spring Boot 인증 서버 (JWT, 역할, 감사 로그)
- `ml/` — 예측 모델 학습·평가·하이퍼파라미터 탐색
- `data/` — 가상 MES 데이터 생성기, RAG 문서·인덱스
- `data_v13/`, `validation_seed2/` — 검증용 데이터 (정답키는 제외됨)
- `scripts/` — RAG 인덱스 구축·평가, 스모크 테스트, VM 복구
- `screenshots/` — 화면 캡처 스크립트
