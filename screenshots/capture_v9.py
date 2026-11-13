"""v9 화면 캡처 (Playwright, headless shell).
- 품질 현황: 전체 페이지 캡처 (Recharts 막대가 렌더되도록 networkidle + 대기).
- LOT 목록: 뷰포트 1280x1050 캡처.
- 원인 카드: LOT 상세 페이지에서 원인 추정 카드 요소만 캡처.
- 예측 카드: LOT 상세 페이지에서 랩 결과 사전 예측 카드 요소만 캡처
  (OOF 파일이 있어야 하므로, OOF 완료 후에만 --predict로 찍는다).
실행: .venv/bin/python screenshots/capture_v9.py [--predict]
"""
import argparse
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
SHOT = ROOT / "screenshots"
BASE = "http://127.0.0.1:3000"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--predict", action="store_true",
                    help="예측 카드까지 캡처 (OOF 완료 후)")
    args = ap.parse_args()

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        # 품질 현황: 차트 렌더 대기 후 전체 페이지 캡처
        page.goto(f"{BASE}/", wait_until="networkidle")
        page.wait_for_timeout(3000)
        page.screenshot(path=str(SHOT / "quality-status.png"), full_page=True)
        print("quality-status.png 완료")
        # LOT 목록: 뷰포트 캡처 (기존 1280x1050 프레이밍 유지)
        page.set_viewport_size({"width": 1280, "height": 1050})
        page.goto(f"{BASE}/lots", wait_until="networkidle")
        page.wait_for_timeout(2000)
        page.screenshot(path=str(SHOT / "lot-list-crop.png"))
        print("lot-list-crop.png 완료")
        # LOT-1348 상세: 원인 카드 요소 캡처
        page.set_viewport_size({"width": 1280, "height": 900})
        page.goto(f"{BASE}/lots/LOT-1348", wait_until="networkidle")
        page.locator("div.card", has_text="원인 추정").first.wait_for(timeout=30000)
        page.wait_for_timeout(1000)
        page.locator("div.card", has_text="원인 추정").first.screenshot(
            path=str(SHOT / "lot-detail-crop.png"))
        print("lot-detail-crop.png (LOT-1348 원인 카드) 완료")
        # LOT-0253 상세: 원인 카드 요소 캡처 (방법 슬라이드용)
        page.goto(f"{BASE}/lots/LOT-0253", wait_until="networkidle")
        page.locator("div.card", has_text="원인 추정").first.wait_for(timeout=30000)
        page.wait_for_timeout(1000)
        page.locator("div.card", has_text="원인 추정").first.screenshot(
            path=str(SHOT / "lot-0253-cause-crop.png"))
        print("lot-0253-cause-crop.png 완료")
        if args.predict:
            # LOT-1348 상세: 예측 카드 요소 캡처
            page.goto(f"{BASE}/lots/LOT-1348", wait_until="networkidle")
            page.locator("div.card", has_text="랩 결과 사전 예측").first.wait_for(
                timeout=30000)
            page.wait_for_timeout(1000)
            page.locator("div.card", has_text="랩 결과 사전 예측").first.screenshot(
                path=str(SHOT / "predict-crop.png"))
            print("predict-crop.png (LOT-1348 예측 카드) 완료")
        browser.close()
    print("캡처 완료")


if __name__ == "__main__":
    sys.exit(main())
