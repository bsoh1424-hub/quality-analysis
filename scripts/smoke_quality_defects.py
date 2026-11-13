"""품질 위반 유형 표시 스모크 (v13 표시 패치, 불량 유형 정립으로 라벨 변경) —
LOT-0355 상세 → LOT-0252 상세(규격 위반 없음) → LOT-0032 상세(통일 블록) →
/unknown 큐 표시 → 모바일 오버플로.
콘솔 오류 0건, 모바일 가로 오버플로 0px을 확인한다.
불량 유형 정립 이후: 섹션 제목은 "불량 유형"으로 통일되고, FAIL LOT 전부
(UNKNOWN 한정 아님)에 보인다. 큐 열 라벨도 "원인"/"불량 유형"으로 통일됐다.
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

    page.goto(BASE + "/login", wait_until="networkidle")
    page.fill("#username", "admin")
    page.fill("#password", "admin1234")
    page.click('button[type="submit"]')
    page.wait_for_url(BASE + "/", timeout=15000)
    check("login -> home", "/login" not in page.url)

    # LOT-0355: UNKNOWN + d50 3.27 하한 위반 → D50 하한 이탈 표시
    page.goto(BASE + "/lots/LOT-0355", wait_until="networkidle")
    body = page.inner_text("body")
    check("LOT-0355 defect section", "불량 유형" in body)
    check("LOT-0355 shows D50 하한 이탈", "D50 하한 이탈" in body)

    # LOT-0252: UNKNOWN + 위반 없음 → 규격 위반 없음 표시
    page.goto(BASE + "/lots/LOT-0252", wait_until="networkidle")
    body = page.inner_text("body")
    check("LOT-0252 defect section", "불량 유형" in body)
    check("LOT-0252 shows 규격 위반 없음", "규격 위반 없음" in body)

    # LOT-0032: 일반 FAIL LOT에도 통일된 불량 유형 블록이 보인다
    page.goto(BASE + "/lots/LOT-0032", wait_until="networkidle")
    body = page.inner_text("body")
    check("LOT-0032 defect section", "불량 유형" in body)
    check("LOT-0032 shows D50 상한 이탈", "D50 상한 이탈" in body)

    # /unknown 큐: 열 라벨이 원인/불량 유형으로 통일, LOT-0355 행에 D50 하한 이탈
    page.goto(BASE + "/unknown", wait_until="networkidle")
    page.wait_for_selector("text=불량 유형", timeout=15000)
    body = page.inner_text("body")
    check("/unknown defect column", "불량 유형" in body)
    check("/unknown cause column", "원인추정" in body)
    check("/unknown old label gone", "품질 위반 유형" not in body)
    check("/unknown LOT-0355 D50 하한 이탈", "D50 하한 이탈" in body)

    check("console errors 0", len(console_errors) == 0,
          "; ".join(console_errors[:3]))

    # 모바일 오버플로
    mob = b.new_page(viewport={"width": 390, "height": 844})
    mob.goto(BASE + "/lots/LOT-0355", wait_until="networkidle")
    overflow = mob.evaluate(
        "document.documentElement.scrollWidth - "
        "document.documentElement.clientWidth")
    check("mobile LOT-0355 overflow 0px", overflow == 0, f"{overflow}px")
    mob.goto(BASE + "/unknown", wait_until="networkidle")
    overflow = mob.evaluate(
        "document.documentElement.scrollWidth - "
        "document.documentElement.clientWidth")
    check("mobile /unknown overflow 0px", overflow == 0, f"{overflow}px")

    b.close()

print("SMOKE " + ("PASS" if not errors else f"FAIL: {errors}"))
sys.exit(1 if errors else 0)
