"""프로그램 소개 PPT용 실제 화면 캡처 (Phase 10).
서버 4개가 떠 있어야 한다 (FastAPI 8000·8001, Spring 8080, Next 3000).
출력: screenshots/intro/*.png (1440x900 뷰포트).
"""
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parent / "intro"
OUT.mkdir(parents=True, exist_ok=True)
BASE = "http://127.0.0.1:3000"


def login(pg):
    pg.goto(f"{BASE}/login", wait_until="networkidle")
    pg.wait_for_selector("input#username", timeout=60000)
    pg.fill("input#username", "operator")
    pg.fill("input#password", "op1234")
    pg.click("button[type=submit]")
    pg.wait_for_url(BASE + "/", timeout=60000)


with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={"width": 1440, "height": 900})

    # 1. 로그인 화면 (로그인 전)
    pg.goto(f"{BASE}/login", wait_until="networkidle")
    pg.wait_for_selector("input#username", timeout=60000)
    pg.screenshot(path=str(OUT / "login.png"))
    print("login.png OK")

    login(pg)

    # 2. 대시보드 (품질 현황)
    pg.wait_for_selector("text=품질 현황", timeout=60000)
    pg.wait_for_timeout(1000)
    pg.screenshot(path=str(OUT / "dashboard.png"))
    print("dashboard.png OK")

    # 3. LOT-1348 원인추정 카드
    pg.goto(f"{BASE}/lots/LOT-1348", wait_until="networkidle")
    pg.wait_for_selector(".cause-card", timeout=60000)
    # .cause-card는 원인추정 카드와 예측 카드 2개에 쓰인다. 첫 번째가 원인추정이다.
    pg.locator(".cause-card").first.screenshot(path=str(OUT / "cause.png"))
    print("cause.png OK")

    # 4. /predict — LOT-1348 자동 입력 후 예측 결과 (경고 포함)
    pg.goto(f"{BASE}/predict", wait_until="networkidle")
    pg.wait_for_selector("input[placeholder='예: LOT-1348']", timeout=60000)
    pg.fill("input[placeholder='예: LOT-1348']", "LOT-1348")
    pg.get_by_role("button", name="불러오기").click()
    # 자동 입력은 폼만 채운다. 예측은 "예측하기"를 눌러야 뜬다.
    pg.wait_for_selector("text=LOT-1348의 실측값을 불러왔습니다.", timeout=60000)
    pg.get_by_role("button", name="예측하기").click()
    pg.wait_for_selector("text=예측 결과", timeout=60000)
    pg.wait_for_timeout(1500)
    pg.locator(".card", has_text="예측 결과").first.screenshot(
        path=str(OUT / "predict.png"))
    print("predict.png OK")

    # 5. UNKNOWN 큐
    pg.goto(f"{BASE}/unknown", wait_until="networkidle")
    pg.wait_for_selector("text=UNKNOWN", timeout=60000)
    pg.wait_for_timeout(1000)
    pg.screenshot(path=str(OUT / "unknown.png"))
    print("unknown.png OK")

    # 6. SPC 관리도
    pg.goto(f"{BASE}/spc", wait_until="networkidle")
    pg.wait_for_selector("svg", timeout=60000)
    pg.wait_for_timeout(1000)
    pg.screenshot(path=str(OUT / "spc.png"))
    print("spc.png OK")

    # 7. LOT-1348 피드백 카드 + 조치 카드
    pg.goto(f"{BASE}/lots/LOT-1348", wait_until="networkidle")
    pg.wait_for_selector("text=추정 피드백", timeout=60000)
    pg.locator(".card", has_text="추정 피드백").first.screenshot(
        path=str(OUT / "feedback.png"))
    print("feedback.png OK")
    pg.locator(".card", has_text="조치 등록").first.screenshot(
        path=str(OUT / "actions.png"))
    print("actions.png OK")

    # 8. 조치 목록 페이지
    pg.goto(f"{BASE}/actions", wait_until="networkidle")
    pg.wait_for_selector("text=조치 목록", timeout=60000)
    pg.wait_for_timeout(1000)
    pg.screenshot(path=str(OUT / "actions-queue.png"))
    print("actions-queue.png OK")

    b.close()
print("캡처 완료 →", OUT)
