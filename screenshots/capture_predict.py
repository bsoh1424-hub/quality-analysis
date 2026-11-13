"""데이터 예측 페이지 캡처 (Playwright).
- /predict 폼 화면 + doe_li 변경 후 예측 결과 화면을 찍는다.
- 실행 전 API(8000)와 프론트엔드(3000)가 켜져 있어야 한다.
"""
import time

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:3000"
OUT = "/home/hatch/workspace/mes-quality-dashboard/screenshots"

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1280, "height": 900})
    page.goto(f"{BASE}/predict", wait_until="networkidle")
    time.sleep(1)
    page.screenshot(path=f"{OUT}/predict-form.png", full_page=True)
    print("predict-form.png 저장")

    page.get_by_label("Li 투입비 설정값").fill("1.03")
    page.get_by_role("button", name="예측하기").click()
    page.get_by_text("예측 결과").wait_for(timeout=30000)
    time.sleep(1)
    page.screenshot(path=f"{OUT}/predict-result.png", full_page=True)
    print("predict-result.png 저장")
    browser.close()
