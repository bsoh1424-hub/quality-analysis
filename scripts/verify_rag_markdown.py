"""RAG 마크다운 렌더링 + 엔진 정보 검증 — /rag 페이지 전용.
서버 4개(MariaDB·FastAPI 8000/8001·Spring 8080·Next 3000)가 떠 있는 상태에서
실행할 것. 서버를 끄고 켜는 것은 이 스크립트가 하지 않는다.

Ollama 생성은 VM에서 수 분이 걸려서(실측: 짧은 질문 1분 58초, 긴 비교 질문은
그 이상) /api/rag/ask 응답만 실제 답과 같은 형식의 canned 응답으로 가로채고,
렌더링·엔진 정보 표시만 결정적으로 확인한다. 실제 생성 경로는 curl로 별도
확인했다 (POST /api/rag/ask 200, 답에 ** 마크다운 포함).

확인 항목:
- 로그인(admin)이 성공한다.
- 엔진 정보 카드가 보이고 생성·임베딩 모델, 파라미터 수, 문서·청크 수가 맞다.
- 질문 후 답 카드가 뜨고, 답이 <strong>으로 렌더링되며 보이는 텍스트에 '**'가 없다.
- pageerror 0건.
"""
import json
import sys

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:3000"
QUESTION = "NCM과 LFP의 에너지 밀도와 안전성을 비교해줘"
# 실제 Ollama 답과 같은 형식 (마크다운 굵게·번호 목록·글머리 목록 포함).
CANNED_ANSWER = (
    "1. **에너지 밀도**:\n"
    "- **NCM**: 대략 160~180 Wh/kg 수준으로 에너지 밀도가 상대적으로 높습니다.\n"
    "- **LFP**: 대략 140~165 Wh/kg 수준으로, NCM보다 낮은 에너지 밀도를 가집니다.\n"
    "2. **안전성**:\n"
    "- **NCM**: 니켈 함량이 높아 과충전 시 불안정성이 있을 수 있습니다.\n"
    "- **LFP**: 상대적으로 안정적이며, 고온에서의 성능이 우수합니다.\n"
    "\n"
    "**근거:**\n"
    "- 양이온 혼합 / Ni2+와 Li+의 크기 비교 [문서 > 용어 사전 > 양이온 혼합]"
)
errors = []


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + (f" — {detail}" if detail else ""))
    if not cond:
        errors.append(name)


with sync_playwright() as p:
    b = p.chromium.launch()
    page = b.new_page(viewport={"width": 1280, "height": 900})
    pageerrors = []
    page.on("pageerror", lambda e: pageerrors.append(str(e)))

    # 1. 로그인
    page.goto(BASE + "/login", wait_until="domcontentloaded")
    page.wait_for_selector("#username", timeout=15000)
    page.fill("#username", "admin")
    page.fill("#password", "admin1234")
    page.click('button[type="submit"]')
    try:
        page.wait_for_url(BASE + "/", timeout=15000)
        check("login succeeds", "/login" not in page.url)
    except Exception as e:
        check("login succeeds", False, str(e))
        b.close()
        sys.exit(1)

    # 2. /rag 진입 — 문서 목록은 실제 API로 받는다.
    page.goto(BASE + "/rag", wait_until="domcontentloaded")
    page.wait_for_selector("#rag-question", timeout=15000)

    # 3. 엔진 정보 카드 확인 (모델·파라미터·문서·청크 수)
    try:
        engine = page.locator(".card", has_text="엔진 정보").first
        engine.wait_for(state="visible", timeout=15000)
        engine_text = engine.inner_text()
        check("engine card shows LLM", "exaone3.5:2.4b" in engine_text, engine_text)
        check("engine card shows LLM params", "24억" in engine_text)
        check("engine card shows embed model", "bge-m3" in engine_text)
        check("engine card shows doc count", "문서 6개" in engine_text, engine_text)
        check("engine card shows chunk total", "청크 총 143개" in engine_text,
              engine_text)
    except Exception as e:
        check("engine card visible", False, str(e))

    # 4. /api/rag/ask만 가로채서 canned 답을 돌려준다.
    def _fulfill(route):
        # CORS preflight(OPTIONS)도 가로채므로 허용 헤더를 함께 돌려줘야
        # 실제 POST가 나간다. 헤더가 없으면 브라우저가 preflight에서 막는다.
        cors = {
            "Access-Control-Allow-Origin": "http://127.0.0.1:3000",
            "Access-Control-Allow-Headers": "Content-Type, Authorization",
            "Access-Control-Allow-Methods": "POST, OPTIONS",
        }
        if route.request.method == "OPTIONS":
            route.fulfill(status=204, headers=cors, body="")
            return
        route.fulfill(
            status=200,
            content_type="application/json",
            headers=cors,
            body=json.dumps({
                "answer": CANNED_ANSWER,
                "sources": [{"doc_title": "NCM 결정 구조 — 층상 구조부터 상전이까지",
                             "section": "용어 사전", "score": 0.59}],
                "model": "exaone3.5:2.4b",
            }),
        )

    page.route("**/api/rag/ask", _fulfill)
    page.fill("#rag-question", QUESTION)
    page.click('button[type="submit"]')
    try:
        page.wait_for_selector("text=출처", timeout=15000)
        check("answer card appears", True)
    except Exception as e:
        check("answer card appears", False, str(e))
        b.close()
        sys.exit(1)

    # 5. 답 본문: <strong> 렌더링 + '**' 없음
    answer_card = page.locator(".card", has_text="출처").last
    answer_body = answer_card.locator(".card-body > div").first
    body_strong = answer_body.locator("strong").count()
    body_text = answer_body.inner_text()
    check("answer has bold (<strong>)", body_strong > 0, f"strong {body_strong}개")
    check("no literal ** in answer", "**" not in body_text,
          f"본문 앞 120자: {body_text[:120]!r}")
    check("no pageerror", len(pageerrors) == 0, str(pageerrors[:2]))
    page.screenshot(path="/tmp/rag-markdown-check.png", full_page=True)
    print("screenshot: /tmp/rag-markdown-check.png")
    b.close()

if errors:
    print("FAILED:", errors)
    sys.exit(1)
print("ALL PASS")
