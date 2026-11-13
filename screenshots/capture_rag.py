"""RAG 화면 캡처 (Playwright, headless shell).
- /login에서 admin 로그인 → /rag 이동 → 질문 입력 → 답변 카드 대기.
- 질문 폼 + 답변 카드(답 + 출처)를 요소 캡처 후 세로로 합쳐 한 장으로 만든다.
- PPT 10장(화면 6 — RAG 문서 기반 질의응답)용.
실행: .venv/bin/python screenshots/capture_rag.py [질문]
기본 질문: 양이온 혼합이란 무엇인가요?
"""
import sys
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
SHOT = ROOT / "screenshots"
BASE = "http://127.0.0.1:3000"
QUESTION = sys.argv[1] if len(sys.argv) > 1 else "양이온 혼합이란 무엇인가요?"


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        # 로그인 (시드 계정 admin/admin1234)
        page.goto(f"{BASE}/login", wait_until="networkidle")
        page.fill("#username", "admin")
        page.fill("#password", "admin1234")
        page.locator("button[type=submit]").click()
        page.wait_for_url(lambda url: "/login" not in url, timeout=30000)
        print("로그인 완료:", page.url)
        # /rag 이동, 엔진 정보 카드 대기
        page.goto(f"{BASE}/rag", wait_until="networkidle")
        page.get_by_text("엔진 정보").first.wait_for(timeout=30000)
        page.wait_for_timeout(1000)
        print("RAG 페이지 로드 완료")
        # 질문 입력 후 제출
        page.fill("#rag-question", QUESTION)
        page.get_by_role("button", name="질문하기").click()
        print("질문 제출:", QUESTION)
        # 답변 카드(출처 포함) 대기 — LLM 생성이라 최대 5분
        answer_card = page.locator("div.card", has_text="출처").first
        answer_card.wait_for(timeout=300000)
        page.wait_for_timeout(1500)
        print("답변 카드 표시됨")
        # 요소 캡처: 질문 폼 + 답변 카드
        form = page.locator("form").first
        form_path = str(SHOT / "rag-form-tmp.png")
        answer_path = str(SHOT / "rag-answer-tmp.png")
        form.screenshot(path=form_path)
        answer_card.screenshot(path=answer_path)
        print("요소 캡처 완료")
        # 세로 합치기 (흰 배경, 8px 간격)
        fim = Image.open(form_path)
        aim = Image.open(answer_path)
        w = max(fim.width, aim.width)
        h = fim.height + 8 + aim.height
        combined = Image.new("RGB", (w, h), "white")
        combined.paste(fim, (0, 0))
        combined.paste(aim, (0, fim.height + 8))
        out = SHOT / "rag-qa.png"
        combined.save(str(out))
        print(f"합본 저장: {out} ({w}x{h})")
        Path(form_path).unlink(missing_ok=True)
        Path(answer_path).unlink(missing_ok=True)
        browser.close()


if __name__ == "__main__":
    main()
