"""shot-tab용 MES 핵심 화면 신규 촬영 (Playwright).
- 로그인(viewer) 후 홈 품질 현황, LOT 상세 원인 카드, 예측 폼/결과를 찍는다.
- 구버전 screenshots/*.png는 건드리지 않고 screenshots/v13-shots/에 새로 저장.
- 실행 전 FastAPI 8000/8001, Spring 8080, Next 3000이 켜져 있어야 한다.
"""
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:3000"
OUT = Path("/home/hatch/workspace/mes-quality-dashboard/screenshots/v13-shots")
OUT.mkdir(parents=True, exist_ok=True)

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1280, "height": 900})
    # 로그인 (예측은 OPERATOR 이상만 가능해서 operator 계정 사용)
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

    # 2. LOT-1348 상세 원인 추정 카드 (LOT-0253은 원인추정 미지원 LOT)
    page.goto(f"{BASE}/lots/LOT-1348", wait_until="networkidle")
    page.locator("div.card", has_text="원인 추정").first.wait_for(timeout=30000)
    page.wait_for_timeout(1000)
    page.locator("div.card", has_text="원인 추정").first.screenshot(
        path=str(OUT / "mes-lot-cause.png"))
    print("mes-lot-cause.png 저장 (LOT-1348)")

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

    # 4. RAG Q&A 페이지 — 실제 질문 1개 해서 답변까지 찍는다
    page.goto(f"{BASE}/rag", wait_until="networkidle")
    time.sleep(1)
    page.get_by_label("질문").fill("양이온 혼합이란 무엇인가요?")
    page.get_by_role("button", name="질문하기").click()
    page.get_by_text("출처").first.wait_for(timeout=120000)
    time.sleep(1)
    page.screenshot(path=str(OUT / "mes-rag.png"), full_page=True)
    print("mes-rag.png 저장")
    browser.close()
print("완료:", sorted(f.name for f in OUT.iterdir()))
