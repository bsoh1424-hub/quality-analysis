# 불량 원인 추정 및 품질 예측 분석 프로그램 — 프론트엔드 (Next.js 대시보드)

MES 불량 원인추정·예측 도구의 화면. Next.js 16 (App Router, TypeScript).
백엔드는 FastAPI(분석 API, 8000번)와 Spring Boot(인증·권한, 8080번) —
먼저 떠 있어야 화면이 동작한다. 전체 실행 순서는 루트의 `RUN_ON_PC.md` 참조.

## 페이지

- `/` — 품질 현황 대시보드 (SPC 관리도 포함)
- `/lots` — LOT 목록 (결과 필터, 행 클릭 → 상세)
- `/lots/[id]` — LOT 상세 (원인추정 카드·랩 결과 사전 예측 카드·공정 파라미터·품질 패널)
- `/predict` — 데이터 예측 (실측 집계값 26개 직접 입력 → 품질 22개 항목 예측)
- `/rag` — 양극재 Q&A (문서 기반 질의응답, 출처 표시)
- `/actions` — 조치 목록 (열림 → 진행 중 → 검증 완료 → 닫음)
- `/model` — 모델 지표·모니터링 (OOF R², 경고 지표, 버전·재학습)

로그인 화면이 먼저 뜬다 (Spring JWT, 역할 VIEWER / OPERATOR / ADMIN).

## 실행

```bash
npm install
npm run dev -- --port 3000 --hostname 127.0.0.1
```

→ http://127.0.0.1:3000

주의: 상세 페이지(`/lots/[id]`)는 빌드 시 프리렌더가 안 돼
`export const instant = false`로 요청마다 렌더링한다.
