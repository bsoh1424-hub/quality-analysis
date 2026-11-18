"""v14 나머지 -crop 재촬영 (Playwright).
- lot-list-crop.png: /lots 목록 (viewport 1280x1050)
- predict-form-crop.png: /predict 입력 폼 (viewport 1280x780)
- predict-crop.png: LOT-0141 상세의 '랩 결과 사전 예측' 카드 요소
- operator 로그인 (FastAPI 8000/8001 + Spring 8080 + Next 3000 기동 필요).
- 주의: 같은 page(세션 공유)로 이동해야 함. browser.new_page()는
  컨텍스트가 달라져 로그인이 안 이어짐.
실행: .venv/bin/python screenshots/capture_crops_v14.py
"""
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:3000"
SHOT = Path("/home/hatch/workspace/mes-quality-dashboard/screenshots")

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1280, "height": 1050})
    page.goto(f"{BASE}/login", wait_until="networkidle")
    page.get_by_label("아이디").fill("operator")
    page.get_by_label("비밀번호").fill("op1234")
    page.get_by_role("button", name="로그인").click()
    page.wait_for_url(f"{BASE}/", timeout=30000)
    print("로그인 완료")

    # 1. LOT 목록 (1280x1050)
    page.goto(f"{BASE}/lots", wait_until="networkidle")
    page.wait_for_timeout(2500)
    page.screenshot(path=str(SHOT / "lot-list-crop.png"))
    print("lot-list-crop.png 저장")

    # 2. 예측 입력 폼 (1280x780으로 뷰포트 변경)
    page.set_viewport_size({"width": 1280, "height": 780})
    page.goto(f"{BASE}/predict", wait_until="networkidle")
    time.sleep(1)
    page.screenshot(path=str(SHOT / "predict-form-crop.png"))
    print("predict-form-crop.png 저장")

    # 3. LOT-0141 '랩 결과 사전 예측' 카드 요소
    page.set_viewport_size({"width": 1280, "height": 900})
    page.goto(f"{BASE}/lots/LOT-0141", wait_until="networkidle")
    page.locator("div.card", has_text="랩 결과 사전 예측").first.wait_for(timeout=60000)
    page.wait_for_timeout(1000)
    page.locator("div.card", has_text="랩 결과 사전 예측").first.screenshot(
        path=str(SHOT / "predict-crop.png"))
    print("predict-crop.png 저장 (LOT-0141 랩 결과 사전 예측 카드)")
    browser.close()
print("캡처 완료")
