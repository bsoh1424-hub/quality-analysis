"""GitHub Pages v14 + 조합 (2)용 MES 화면 재촬영 (Playwright).
- 홈 품질 현황 (full page) -> mes-home.png
- LOT-0141 원인 카드 -> mes-cause-0141.png
- 예측 입력 폼 (full page) -> mes-predict-form.png
- 예측 결과 (Li 1.03 입력 후, full page) -> mes-predict-result.png
- operator 로그인 후 촬영 (FastAPI 8000/8001 + Spring 8080 + Next 3000 기동 필요).
실행: .venv/bin/python screenshots/capture_ghpages_v14.py
"""
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:3000"
OUT = Path("/home/hatch/workspace/mes-quality-dashboard/screenshots/v14-shots")
OUT.mkdir(parents=True, exist_ok=True)

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1280, "height": 900})
    # 로그인 (operator)
    page.goto(f"{BASE}/login", wait_until="networkidle")
    page.get_by_label("아이디").fill("operator")
    page.get_by_label("비밀번호").fill("op1234")
    page.get_by_role("button", name="로그인").click()
    page.wait_for_url(f"{BASE}/", timeout=30000)
    print("로그인 완료")

    # 1. 홈 품질 현황
    page.wait_for_timeout(3000)
    page.screenshot(path=str(OUT / "mes-home.png"), full_page=True)
    print("mes-home.png 저장")

    # 2. LOT-0141 원인 카드
    page.goto(f"{BASE}/lots/LOT-0141", wait_until="networkidle")
    page.locator("div.card", has_text="원인 추정").first.wait_for(timeout=30000)
    page.wait_for_timeout(1000)
    page.locator("div.card", has_text="원인 추정").first.screenshot(
        path=str(OUT / "mes-cause-0141.png"))
    print("mes-cause-0141.png 저장 (LOT-0141)")

    # 3. 예측 폼 + 결과
    page.goto(f"{BASE}/predict", wait_until="networkidle")
    time.sleep(1)
    page.screenshot(path=str(OUT / "mes-predict-form.png"), full_page=True)
    print("mes-predict-form.png 저장")
    page.get_by_label("Li 투입비 설정값").fill("1.03")
    page.get_by_role("button", name="예측하기").click()
    page.get_by_text("예측 결과").wait_for(timeout=30000)
    time.sleep(1)
    page.screenshot(path=str(OUT / "mes-predict-result.png"), full_page=True)
    print("mes-predict-result.png 저장")

    browser.close()
print("완료:", sorted(f.name for f in OUT.iterdir()))
