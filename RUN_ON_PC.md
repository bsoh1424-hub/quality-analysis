# 내 PC에서 실행하기 (불량 원인 추정 및 품질 예측 분석 대시보드)

**이 문서는 v14 서빙 기준이다 (2026-11-15 교체).** 데이터 LOT 2,000건, 예측 특징 24개,
OOF 평균 R² 0.553 (학습용 1,600건, 서빙 모델 200트리), 테스트 평균 R² 0.529
(400건 1회 측정), 원인추정 99.7% (추정 가능 377건 중 376건 적중).
품질 항목 22개 (잔류리튬을 Li2CO3·LiOH로 분리, 수분 항목 추가).

준비물: Python 3.10 이상, Node.js 20 이상, JDK 21, MariaDB 10.x 이상
(확인: 터미널에서 `python --version`, `node --version`,
`java -version`, `mysql --version`)

## 0. MariaDB 준비 (처음 한 번만)

MariaDB를 설치하고, 루트로 접속해서 아래를 실행한다.
`mes` 계정은 분석 DB(`mes_quality_v14`)와 인증 DB(`mes_auth`) 둘 다 쓴다.

```sql
CREATE DATABASE IF NOT EXISTS mes_quality_v14 CHARACTER SET utf8mb4;
CREATE DATABASE IF NOT EXISTS mes_auth CHARACTER SET utf8mb4;
CREATE USER IF NOT EXISTS 'mes'@'localhost' IDENTIFIED BY '1234';
GRANT ALL PRIVILEGES ON mes_quality_v14.* TO 'mes'@'localhost';
GRANT ALL PRIVILEGES ON mes_auth.* TO 'mes'@'localhost';
FLUSH PRIVILEGES;
```

그다음 분석 데이터를 넣는다 (이 묶음에 들어 있는 덤프).

```bash
mysql -u mes -p1234 mes_quality_v14 < mes_quality_v14.sql
```

v13 DB(`mes_quality`, 덤프 `mes_quality_v12.sql`)는 롤백용으로만 남겨둔다.
서빙을 v13으로 되돌리려면 README '서빙 버전 교체·롤백' 참조.

`mes_auth`는 Spring이 처음 뜰 때 테이블을 만들고 계정 3개를 자동으로 만든다.
(덤프를 쓸 필요 없다.)

## 1. API 서버 — FastAPI (터미널 1)

프로젝트 폴더에서:

```bash
# 가상환경 만들고 활성화 (Python 3.12로 고정 — py가 아니면 다른 버전이 잡힐 수 있다)
py -3.12 -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate

pip install -r requirements.txt
# requirements에 pandas·numpy가 포함돼 첫 설치는 몇 분 걸릴 수 있다
python -m uvicorn backend.app:app --port 8000
```

→ http://127.0.0.1:8000/docs 가 열리면 정상.
분석 데이터는 MariaDB `mes_quality_v14`에서 읽는다.
(SQLite 파일 `mes_quality_v14.db`는 백업·학습용으로만 남겨둔다.)

## 2. 인증 서버 — Spring (터미널 2)

```bash
cd auth-service
./gradlew clean build
# Windows PowerShell: .\gradlew.bat clean build (PowerShell은 현재 폴더 명령어에 .\ 필요)
java -jar build/libs/auth-service-0.0.1-SNAPSHOT.jar
```

→ 8080번 포트로 뜬다. 로그인 계정은 Spring이 처음 뜰 때 자동 생성한다.
- admin / admin1234 (ADMIN)
- operator / op1234 (OPERATOR)
- viewer / view1234 (VIEWER)

(개발용 계정이다. 실배포 시 반드시 바꾼다.)

## 3. 화면 — Next.js (터미널 3)

```bash
cd frontend
npm install
npm run dev -- --port 3000 --hostname 127.0.0.1
```

→ http://127.0.0.1:3000 접속. 로그인 화면이 먼저 뜬다.
위 계정으로 로그인하면 품질 현황(`/`), LOT 목록(`/lots`),
LOT 상세(`/lots/LOT-0606`)가 보인다.
LOT 상세에는 원인 추정 카드와 랩 결과 사전 예측 카드가 함께 보인다.
LOT 상세 아래쪽에는 '공정 파라미터' 섹션도 있다 (실측 특징 26개와
DOE 설정값 12개, PASS LOT에서도 보인다).
품질 패널에는 항목마다 규격 판정이 붙는다 (합격 / 경고 / 불량).
데이터 예측(`/predict`)에서는 실측 집계값 26개를 직접 입력하거나
LOT 번호로 불러와서 품질 22개 항목을 예측할 수 있다
(기본값은 PASS LOT 평균).
예측값마다 PASS 평균 기준 경고가 함께 보인다 (정상 / 주의(규격 경고
밴드 또는 3σ 초과) / 이탈 예상(6σ 초과 또는 규격 이탈)). LOT 상세의
예측 카드에도 같은 경고가 표시된다. R² 0.2 미만 항목은 "신뢰도 낮음"이 함께 뜬다.

주의: `/predict` 예측이 동작하려면 API 환경에 scikit-learn이 필요하다.
`pip install -r requirements.txt`로 한 번에 설치된다.
requirements를 예전에 설치한 환경이라면 scikit-learn만 따로 설치한다:
`pip install scikit-learn==1.9.1` (모델 파일 호환을 위해 버전 고정).

## 4. 양극재 Q&A — Ollama (터미널 4, RAG용)

`/rag`(양극재 Q&A)가 동작하려면 Ollama가 떠 있어야 한다.
Ollama는 로컬 LLM 서버로, 질문 임베딩(bge-m3)과 답변 생성
(exaone3.5:2.4b)을 맡는다. 데이터가 PC 밖으로 나가지 않는다.

처음 한 번만 (Ollama 설치 후 PowerShell에서):

```powershell
ollama pull exaone3.5:2.4b
ollama pull bge-m3
```

Ollama는 설치하면 자동으로 뜬다 (포트 11434).
모델 2개를 합쳐서 약 3GB를 받으니 처음에는 시간이 걸린다.
인덱스(`data/rag_index.json`)는 git pull로 따라가니 PC에서
인덱스를 다시 만들 필요가 없다. 문서가 바뀌었을 때만 아래를 돌린다:

```powershell
python scripts/build_rag_index.py
```

→ http://127.0.0.1:11434/api/tags 가 열리고 모델 2개가 보이면 정상.
`/rag`에서 질문을 하면 답과 출처([문서 > 항목])가 보인다.

## 서버가 살아있는지 확인하는 법 (중요)

- 서버를 실행한 터미널은 **그대로 둬야 한다**.
  명령이 끝나고 프롬프트(`PS ...>`)가 다시 보이면 서버가 꺼진 것이다.
  서버가 살아있을 때는 프롬프트가 안 보이고 로그만 계속 쌓인다.
- 브라우저에서 ERR_CONNECTION_REFUSED가 뜨면, 십중팔구 서버가 꺼진 상태다.
  터미널을 닫았거나 Ctrl+C를 눌렀는지 확인하고, 서버를 다시 켠다.
- 다른 명령을 칠 때는 서버 터미널을 재사용하지 말고 **새 터미널 창**을 연다.
- 확인 명령 (PowerShell): `netstat -ano | findstr "3000"` — 아무것도 안
  나오면 3000번 포트에서 듣고 있는 서버가 없다는 뜻이다.
- 서버는 총 4개다: FastAPI 8000, Spring 8080, Next.js 3000, Ollama 11434.
  하나라도 꺼지면 화면이 멈춘다. 다시 켤 때는 위 1→2→3→4 순서대로.
  Ollama가 꺼지면 `/rag`(양극재 Q&A)만 안 되고 나머지는 된다.

## v14 검증 (원인추정·예측 지표 확인)

원인추정·예측 지표는 저장소에 들어 있는 지표 파일로 확인한다
(정답키는 저자 오프라인 검증용이라 공개 저장소에 들어 있지 않다).

```bash
# 원인추정: 376/377 (99.7%), 예측 OOF R² 0.553·테스트 0.529
cat backend/test_metrics_v14.json backend/predict_metrics_v14.json
# 경고 조합 (2): 재현율 OOF 0.605·테스트 0.683, 정확도 OOF 0.816·테스트 0.838
cat backend/warning_metrics_v14.json
```

검증 스크립트는 오프라인용이라 화면에는 영향을 주지 않는다.
(2026-11-13: RAG 재평가 v3 — 검색 8/8·답 키워드 8/8·문서 밖 거절 2/2.
공개 저장소: https://github.com/bsoh1424-hub/mes-quality-analysis)

## 조치 등록 (Phase 9)

LOT 상세에서 불량 원인을 확인한 뒤 "조치 등록"으로 할 일을 남긴다.
범주(소재·설비·방법·사람·측정·환경)와 조치 종류는 선택지로 고르고,
상세·담당자·기한을 적는다. 상태는 열림 → 진행 중 → 검증 완료 → 닫음
순서로 바꾸고, 검증 완료로 바꿀 때는 검증 결과(예: "센서 교체 후 다음
20 LOT 정상")를 적어야 한다. `/actions`(조치 목록) 페이지에서
지금 열려 있는 조치를 모아볼 수 있다. 조치 등록·상태 변경은
OPERATOR·ADMIN만 할 수 있다.

## 회귀 테스트 (Phase 8)

코드를 고친 뒤에는 회귀 테스트를 한 번 돌려본다. 기준값(전체 2,000건·
FAIL 411건·LOT-0606 원인추정 등)이 깨졌는지 바로 알 수 있다.

```bash
cd backend
python -m pytest tests/ -v
```

약 21초 걸린다 (유사 LOT 테스트가 12초쯤 차지한다). DB는 읽기만 한다.
(MES_DB_PATH 환경변수로 SQLite 파일을 가리키면 옛 DB 파일로도 검증된다.)

## 참고

- 분석 데이터는 MariaDB `mes_quality_v14`에 들어 있다.
  `mes_quality_v14.db`(SQLite)는 백업·학습용 사본으로 남겨둔다.
  v13 데이터는 `mes_quality`(MariaDB)·`mes_quality_v12.sql`로, v12 데이터는
  `mes_quality_v12.db`로 보존돼 있다.
- 랩 결과 예측용 OOF 파일(`backend/predictions_oof_v14.csv`,
  `backend/predict_metrics_v14.json`)도 들어 있다. 예측 카드는 이 파일을 읽는다.
  OOF 평균 R² 0.553은 서빙 모델(200트리, leaf 63) 기준이다. 테스트셋(400건)
  평균 R²은 0.529로 한 번만 측정하고 고정한다. v13 0.410에서 오른 것은
  데이터 모델 재설계(존별 채널 5개·lot_lab·mix_li_std·atm_min)와
  검증 기반 하이퍼파라미터 선택(200/63/2) 때문이며, Fe/Cu 제외 평균은
  0.513으로 v13 0.356보다 높다.
- `data_v12/mes_synthetic_v12.csv`(25MB, 공정 파라미터 원본)는 이 묶음에서
  빠졌다. `data_v12/` 디렉토리 자체가 저장소에 없어 생성기·정답키도 없다.
  v12 데이터는 `mes_quality_v12.db`·`mes_quality_v12.sql`로 보존돼 있다.
  정답키(`data_v13/answer_key_v13.csv`, `data_v14/answer_key_v14.csv`)는
  저자 오프라인 검증용이라 공개 저장소에 들어 있지 않다.
- `frontend-vite-backup/`은 이전 Vite 버전 보관본이다. 실행은 `frontend/`(Next.js)로 한다.
- 인증 DB `mes_auth`의 덤프(`mes_auth.sql`)도 들어 있다 (검증 때 만든
  피드백·조치 포함). Spring이 처음 뜰 때 테이블과 계정을 자동 생성하니
  덤프를 쓰지 않아도 된다.
