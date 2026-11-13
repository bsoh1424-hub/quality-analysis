"""FastAPI 다운 내성 테스트 — FastAPI(8000/8001)가 죽어도 화면 출력이 죽지
않는지 확인한다. Next(3000)와 Spring(8080)은 떠 있고, FastAPI만 내려간
상태에서 실행할 것. 서버를 끄고 켜는 것은 이 스크립트가 하지 않는다.

확인 항목:
- 로그인 페이지가 뜨고 Spring 로그인(admin)이 성공한다 (FastAPI 불필요).
- 각 페이지의 셸이 렌더링되고(빈 화면 아님), 데이터 영역은 에러 알림을
  보여준다 (크래시/빈 화면이 아님).
- uncaught exception(pageerror) 0건. 콘솔 네트워크 오류는 FastAPI 다운의
  예상 결과라 실패로 세지 않고 건수만 기록한다.
"""
import sys

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:3000"
errors = []


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + (f" — {detail}" if detail else ""))
    if not cond:
        errors.append(name)


def page_ok(page, name, expected_alert):
    """셸 렌더 + 에러 알림 + 크래시 페이지 아님을 확인한다."""
    body = page.locator("body").inner_text()
    check(f"{name}: 빈 화면 아님", len(body.strip()) > 50, f"body {len(body.strip())}자")
    check(f"{name}: Next 크래시 페이지 아님", "Application error" not in body)
    try:
        page.wait_for_selector(".alert-danger", timeout=15000)
        alert = page.locator(".alert-danger").first.inner_text().strip()
        check(f"{name}: 에러 알림 표시", expected_alert in alert, f"알림: {alert}")
    except Exception:
        check(f"{name}: 에러 알림 표시", False, "alert-danger 없음")


with sync_playwright() as p:
    b = p.chromium.launch()
    page = b.new_page(viewport={"width": 1280, "height": 800})
    console_errors = []
    pageerrors = []
    page.on("console", lambda m: console_errors.append(m.text)
            if m.type == "error" else None)
    page.on("pageerror", lambda e: pageerrors.append(str(e)))
    pending = {}
    page.on("request", lambda r: pending.__setitem__(r.url, "pending"))
    page.on("response", lambda r: pending.pop(r.url, None))
    page.on("requestfailed",
            lambda r: pending.__setitem__(r.url, "FAILED: " + (r.failure or "")))

    # 1. 로그인 (Spring만 사용 — FastAPI 다운에도 성공해야 한다)
    page.goto(BASE + "/login", wait_until="domcontentloaded")
    # domcontentloaded 직후에는 React 하이드레이션 전이라 폼이 안 보일 수 있어
    # #username이 뜰 때까지 기다린 뒤 확인한다.
    try:
        page.wait_for_selector("#username", timeout=15000)
        check("login page loads", page.locator("#username").is_visible())
    except Exception:
        check("login page loads", False, "#username 없음")
    page.fill("#username", "admin")
    page.fill("#password", "admin1234")
    page.click('button[type="submit"]')
    try:
        page.wait_for_url(BASE + "/", timeout=15000)
        check("login succeeds with FastAPI down", "/login" not in page.url)
    except Exception as e:
        check("login succeeds with FastAPI down", False, str(e))

    # 2. 홈 — 품질 현황
    page.goto(BASE + "/", wait_until="domcontentloaded")
    page_ok(page, "home", "API 서버에 연결할 수 없습니다.")

    # 3. LOT 목록
    page.goto(BASE + "/lots?result=FAIL", wait_until="domcontentloaded")
    page_ok(page, "lots", "API 서버에 연결할 수 없습니다.")

    # 4. LOT 상세
    page.goto(BASE + "/lots/LOT-0606", wait_until="domcontentloaded")
    page_ok(page, "lot detail", "LOT 정보를 불러올 수 없습니다.")

    # 5. UNKNOWN 큐 (Spring 경유 — FastAPI 다운이면 같이 실패)
    page.goto(BASE + "/unknown", wait_until="domcontentloaded")
    page_ok(page, "unknown queue", "UNKNOWN 큐를 불러올 수 없습니다.")

    # 6. SPC (Spring 경유)
    page.goto(BASE + "/spc", wait_until="domcontentloaded")
    page_ok(page, "spc", "SPC 데이터를 불러올 수 없습니다.")

    # 7. 모델 페이지 — 에러 알림 존재만 확인하고 문구는 기록한다
    page.goto(BASE + "/model", wait_until="domcontentloaded")
    body = page.locator("body").inner_text()
    check("model: 빈 화면 아님", len(body.strip()) > 50)
    check("model: Next 크래시 페이지 아님", "Application error" not in body)
    try:
        page.wait_for_selector(".alert-danger", timeout=15000)
        alert = page.locator(".alert-danger").first.inner_text().strip()
        check("model: 에러 알림 표시", True, f"알림: {alert}")
    except Exception:
        check("model: 에러 알림 표시", False, "alert-danger 없음")

    # 8. 예측 페이지
    page.goto(BASE + "/predict", wait_until="domcontentloaded")
    page_ok(page, "predict", "예측 폼 정보를 불러올 수 없습니다.")

    # 9. 양극재 Q&A — 문서 목록 로딩이 FastAPI를 쓰니 에러 알림이 떠야 한다
    page.goto(BASE + "/rag", wait_until="domcontentloaded")
    page_ok(page, "rag", "문서 목록을 불러올 수 없습니다.")

    check("pageerror 0건 (uncaught exception 없음)", len(pageerrors) == 0,
          f"{len(pageerrors)}건: {pageerrors[:2]}")
    if pending:
        print(f"미완료 요청 {len(pending)}건:")
        for u, s in list(pending.items())[:10]:
            print("  ", s, u[:160])
    print(f"console 오류 {len(console_errors)}건 (fetch 실패 예상 — 참고용)")
    for m in console_errors[:5]:
        print("  console:", m[:160])
    b.close()

print(f"\n{len(errors)}건 실패" if errors else "\n전부 통과")
sys.exit(1 if errors else 0)
