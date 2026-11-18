"""v14 LOT 원인 카드 재촬영 (Playwright).
- LOT-0141 상세 원인 카드 → lot-detail-crop.png (일반 덱 7장, v9 LOT-1348 대체)
- LOT-0253 상세 원인 카드 → lot-0253-cause-crop.png (일반 덱 11장, v13 값 대체)
- operator 로그인 후 촬영 (Spring 8080 + FastAPI 8000/8001 + Next 3000 기동 필요).
실행: .venv/bin/python screenshots/capture_lot_cause_v14.py
주의: mat 촬영과 달리 파일 실행으로 정상 동작 (heredoc 불필요).
"""
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
SHOT = ROOT / "screenshots"
BASE = "http://127.0.0.1:3000"


def main():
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
        # LOT-0141 상세: 원인 카드 요소 캡처
        page.goto(f"{BASE}/lots/LOT-0141", wait_until="networkidle")
        page.locator("div.card", has_text="원인 추정").first.wait_for(timeout=30000)
        page.wait_for_timeout(1000)
        page.locator("div.card", has_text="원인 추정").first.screenshot(
            path=str(SHOT / "lot-detail-crop.png"))
        print("lot-detail-crop.png (LOT-0141 원인 카드) 완료")
        # LOT-0253 상세: 원인 카드 요소 캡처
        page.goto(f"{BASE}/lots/LOT-0253", wait_until="networkidle")
        page.locator("div.card", has_text="원인 추정").first.wait_for(timeout=30000)
        page.wait_for_timeout(1000)
        page.locator("div.card", has_text="원인 추정").first.screenshot(
            path=str(SHOT / "lot-0253-cause-crop.png"))
        print("lot-0253-cause-crop.png (LOT-0253 원인 카드) 완료")
        browser.close()
    print("캡처 완료")


if __name__ == "__main__":
    sys.exit(main())
