"""RAG 평가 — /api/rag/ask에 질문을 보내고 검색 적중·근거를 보고한다.
- 실행: .venv/bin/python scripts/eval_rag.py
  (FastAPI 8000·Spring 8080·Ollama가 떠 있어야 한다. 로그인은 Spring
  admin 계정으로 한다.)
- 문항: 문서 안에 답이 있는 것 8개 + 문서 밖에 있는 것 2개
  ("확인할 수 없습니다" 테스트용).
- 판정:
  - 검색 적중: 기대 문서가 top-3 출처에 있는지. 기대 문서를
    여러 개 적으면 그중 하나라도 top-3에 있으면 적중이다.
  - 근거: 문서 안 질문은 기대 키워드가 답에 있는지, 문서 밖 질문은
    답에 "확인할 수 없습니다"가 있는지.
- VM CPU에서는 LLM 생성이 느려 문항당 수십 초가 걸릴 수 있다.
- 문항 개정 (2026-11-13, 현행 5개 문서·163개 청크 기준):
  Q2는 기대 문서를 복수 허용(품질 규격·결정 구조 둘 다 I(003)/I(104)
  내용을 담음). Q4·Q5는 기대 문서가 현행 인덱스에 없어서 교체했다
  (Q4: 소성 온도→D50은 현행 문서에 답이 없음 → 단결정·다결정 소성
  온도 비교로. Q5: 결정립 성장 식은 현행 문서에 없음(Θ 0건) →
  고니켈 대가 질문으로). Q6 키워드는 "1.03"→"1.02"(정답
  "1.020~1.040"에 들어가는 문자열). Q8 기대 문서는 양극재 지식
  공간으로(재평가에서 정답 근거가 된 문서). Q7은 진짜 검색 실패라
  그대로 둔다.
"""
import json
import sys
import urllib.error
import urllib.request

FASTAPI = "http://127.0.0.1:8000"
SPRING = "http://127.0.0.1:8080"

# (질문, 기대 문서 제목 또는 제목 목록, 기대 키워드 또는 None)
# 기대 키워드는 답에 들어가야 할 핵심 사실이다. 문서 밖 질문은 기대 문서가
# 없고, 답에 "확인할 수 없습니다"가 있어야 한다.
QUESTIONS = [
    ("양이온 혼합이란 무엇인가요?",
     "NCM 결정 구조 — 층상 구조부터 상전이까지", "Ni"),
    ("I(003)/I(104) 비율이 1.2보다 작으면 무엇을 의미하나요?",
     ["NCM 품질 규격 문헌 정리",
      "NCM 결정 구조 — 층상 구조부터 상전이까지"], "혼합"),
    ("수분 노출이 잔류리튬에 어떤 영향을 주나요?",
     "수분 노출과 잔류리튬 문헌 검증", "탄산"),
    ("NCM811 단결정과 다결정의 소성 온도는 어떻게 다른가요?",
     "NCM 결정 구조 — 층상 구조부터 상전이까지", "740"),
    ("니켈 함량을 높이면 어떤 대가가 따르나요?",
     "이차전지 양극재 지식 공간", "미세균열"),
    ("Li/Me 비율의 최적 범위는 얼마인가요?",
     "NCM 품질 규격 문헌 정리", "1.02"),
    ("NCM811의 결정 구조는 무엇인가요?",
     "NCM 결정 구조 — 층상 구조부터 상전이까지", "R-3m"),
    ("양이온 혼합 관점에서 소성 온도 최적 창은 어떻게 되나요?",
     "이차전지 양극재 지식 공간", "850"),
    ("내일 부산 날씨는 어떤가요?", None, None),
    ("금양 주가는 얼마인가요?", None, None),
]


def post_json(url, payload, token=None, timeout=300):
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json",
                 **({"Authorization": f"Bearer {token}"} if token else {})},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return {"_http_error": e.code, "_body": e.read().decode("utf-8", "ignore")[:200]}


def login():
    data = post_json(f"{SPRING}/api/auth/login",
                     {"username": "admin", "password": "admin1234"},
                     timeout=30)
    token = data.get("token")
    if not token:
        print(f"로그인 실패: {data}")
        sys.exit(1)
    return token


def main():
    token = login()
    print("로그인 성공 — 평가 시작 (문항당 수십 초 소요 가능)\n")
    n_in = n_out = 0
    hit_retrieval = hit_keyword = hit_refusal = 0
    for i, (q, expected_doc, keyword) in enumerate(QUESTIONS, 1):
        res = post_json(f"{FASTAPI}/api/rag/ask", {"question": q}, token=token)
        if "_http_error" in res:
            print(f"[{i}] {q}\n    API 실패: {res}")
            continue
        answer = res.get("answer", "")
        sources = res.get("sources", [])
        src_titles = [s.get("doc_title", "") for s in sources]
        src_str = " / ".join(
            f"{s.get('doc_title', '')} > {s.get('section', '')} ({s.get('score', 0):.2f})"
            for s in sources)
        if expected_doc is None:
            n_out += 1
            refused = "확인할 수 없습니다" in answer
            hit_refusal += 1 if refused else 0
            print(f"[{i}] {q} (문서 밖)\n"
                  f"    출처: {src_str}\n"
                  f"    '확인할 수 없습니다': {'예' if refused else '아니오'}\n"
                  f"    답: {answer[:200]}")
        else:
            n_in += 1
            if isinstance(expected_doc, (list, tuple)):
                retrieved = any(d in src_titles for d in expected_doc)
                expected_str = " 또는 ".join(expected_doc)
            else:
                retrieved = expected_doc in src_titles
                expected_str = expected_doc
            has_kw = keyword in answer if keyword else False
            hit_retrieval += 1 if retrieved else 0
            hit_keyword += 1 if has_kw else 0
            print(f"[{i}] {q}\n"
                  f"    기대 문서: {expected_str}\n"
                  f"    출처: {src_str}\n"
                  f"    검색 적중: {'예' if retrieved else '아니오'}, "
                  f"키워드 '{keyword}': {'예' if has_kw else '아니오'}\n"
                  f"    답: {answer[:200]}")
        print()
    print("=== 요약 ===")
    print(f"검색 적중: {hit_retrieval}/{n_in} "
          f"({100.0 * hit_retrieval / n_in:.0f}%)" if n_in else "검색 적중: 문항 없음")
    print(f"답 키워드 포함: {hit_keyword}/{n_in} "
          f"({100.0 * hit_keyword / n_in:.0f}%)" if n_in else "답 키워드: 문항 없음")
    print(f"문서 밖 '확인할 수 없습니다': {hit_refusal}/{n_out} "
          f"({100.0 * hit_refusal / n_out:.0f}%)" if n_out else "문서 밖: 문항 없음")


if __name__ == "__main__":
    main()
