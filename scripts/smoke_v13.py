"""v13 Playwright 스모크 — 로그인 → 홈 숫자 → LOT-1101 예측 카드 →
/predict 경고 성능 카드 → /model 페이지 → 모바일 오버플로.
콘솔 오류 0건, 모바일 가로 오버플로 0px을 확인한다.
"""
import sys

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:3000"
errors = []


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + (f" — {detail}" if detail else ""))
    if not cond:
        errors.append(name)


with sync_playwright() as p:
    b = p.chromium.launch()
    page = b.new_page(viewport={"width": 1280, "height": 800})
    console_errors = []
    page.on("console", lambda m: console_errors.append(m.text)
            if m.type == "error" else None)
    page.on("pageerror", lambda e: console_errors.append(str(e)))

    page.goto(BASE + "/login", wait_until="domcontentloaded")
    page.fill("#username", "admin")
    page.fill("#password", "admin1234")
    page.click('button[type="submit"]')
    page.wait_for_url(BASE + "/", timeout=15000)
    check("login -> home", "/login" not in page.url)
    page.wait_for_selector("text=불량률", timeout=15000)

    body = page.inner_text("body")
    check("home shows PASS 1748", "1748" in body)
    check("home shows FAIL 252", "252" in body)

    page.goto(BASE + "/lots/LOT-1101", wait_until="domcontentloaded")
    # 예측 카드는 클라이언트 fetch 뒤에 렌더링되므로 잠시 기다린다
    # (domcontentloaded 직후에는 아직 "학습"이 안 뜸).
    page.wait_for_timeout(4000)
    body = page.inner_text("body")
    check("LOT-1101 predict card", "예측" in body)
    check("LOT-1101 train R2 shown", "학습" in body)

    page.goto(BASE + "/predict", wait_until="domcontentloaded")
    page.wait_for_timeout(4000)
    body = page.inner_text("body")
    check("/predict warning card", "예측 경고 성능" in body)
    check("/predict driver column", "동인" in body or "주요" in body)

    page.goto(BASE + "/model", wait_until="domcontentloaded")
    page.wait_for_timeout(4000)
    body = page.inner_text("body")
    check("/model page loads", "모델" in body)
    check("/model shows v13.0", "v13.0" in body)

    check("console errors 0", len(console_errors) == 0,
          "; ".join(console_errors[:3]))

    # 모바일 오버플로
    mob = b.new_page(viewport={"width": 390, "height": 844})
    mob.goto(BASE + "/model", wait_until="domcontentloaded")
    overflow = mob.evaluate(
        "document.documentElement.scrollWidth - "
        "document.documentElement.clientWidth")
    check("mobile /model overflow 0px", overflow == 0, f"{overflow}px")
    mob.goto(BASE + "/", wait_until="domcontentloaded")
    overflow = mob.evaluate(
        "document.documentElement.scrollWidth - "
        "document.documentElement.clientWidth")
    check("mobile home overflow 0px", overflow == 0, f"{overflow}px")

    b.close()

print("SMOKE " + ("PASS" if not errors else f"FAIL: {errors}"))
sys.exit(1 if errors else 0)
