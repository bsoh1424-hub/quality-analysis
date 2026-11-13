"""불량 유형 정립 정정 스모크 (V13_DESIGN.md §18) — 목록 불량 유형/원인추정 열 →
LOT-0471 상세(수분 과다 + 환경 요인) → LOT-0252 상세(규격 위반 없음 +
복합원인) → LOT-0032 상세(원인 추정 카드 + 통일 블록 1위 원인) →
/unknown MME 요인/복합원인 구분 → 모바일 오버플로.
콘솔 오류 0건, 모바일 가로 오버플로 0px을 확인한다.

정정된 정의: 불량 유형 = defect_type 표시명(특정됐을 때). UNKNOWN이면
측정 유도 품질 위반 유형, 비어 있으면 "규격 위반 없음". 원인추정 =
추정기 1위 후보 표시명. UNKNOWN이면 MME 요인(인적 요인·작업 방법·
환경 요인) 또는 "복합원인". 원인추정 칸에 불량 유형 코드
(MAGNETIC_FOREIGN_MATTER·EXLI_HIGH)가 나오면 안 된다.

주의: LOT-0545는 defect_type이 UNKNOWN이다 (품질 위반만
MAGNETIC_FOREIGN_MATTER). 그래서 원인추정은 "복합원인"이고, "금속 이물"은
불량 유형 칸에 뜬다. 추정기 1위 "금속 이물"(METAL_CONTAM)은 특정
MAGNETIC LOT(LOT-0107)으로 확인한다.
"""
import sys

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:3000"
errors = []


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + (f" — {detail}" if detail else ""))
    if not cond:
        errors.append(name)


# 목록 FAIL 페이지에서 찾을 LOT과 기대 (불량 유형, 원인추정)
TARGETS = {
    "LOT-0355": ("D50 하한 이탈", "복합원인"),
    "LOT-0545": ("금속 이물", "복합원인"),
    "LOT-0093": ("양이온 혼합 과다", "인적 요인"),
    "LOT-0055": ("미분 과다", "작업 방법"),
    "LOT-0471": ("수분 과다", "환경 요인"),
    "LOT-0606": ("잔류리튬 과다", "Li 과잉 투입"),
    "LOT-0107": ("금속 이물", "금속 이물"),
}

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

    # 목록: FAIL 페이지들을 넘기며 대상 LOT 7건의 행을 찾는다.
    # 다음 클릭 뒤에는 첫 행의 LOT이 바뀔 때까지 기다린다 (고정 대기는
    # /api/lots 원인 판정 때문에 늦어지는 페이지 이동을 놓친다).
    page.goto(BASE + "/lots?result=FAIL", wait_until="domcontentloaded")
    page.wait_for_selector("table tbody tr", timeout=15000)
    found = {}
    for _ in range(6):  # FAIL 252건 = 6페이지
        rows = page.locator("table tbody tr")
        for i in range(rows.count()):
            cells = rows.nth(i).locator("td")
            lot_id = cells.nth(0).inner_text().strip()
            if lot_id in TARGETS and lot_id not in found:
                found[lot_id] = (
                    cells.nth(4).inner_text().strip(),
                    cells.nth(5).inner_text().strip(),
                )
        if len(found) == len(TARGETS):
            break
        nxt = page.locator('button:has-text("다음")')
        if not nxt.is_enabled():
            break
        first_before = rows.nth(0).locator("td").nth(0).inner_text().strip()
        nxt.click()
        page.wait_for_function(
            """(prev) => {
                const cell = document.querySelector('table tbody tr td');
                return cell && cell.innerText.trim() !== prev;
            }""",
            arg=first_before, timeout=30000)
        page.wait_for_timeout(300)
    check("list finds all 7 target LOTs", len(found) == len(TARGETS),
          f"found {sorted(found)}")
    for lot_id, (defect, cause) in TARGETS.items():
        got_defect, got_cause = found.get(lot_id, ("", ""))
        check(f"list {lot_id} defect {defect}", defect in got_defect,
              f"defect={got_defect!r}")
        check(f"list {lot_id} cause {cause}", got_cause == cause,
              f"cause={got_cause!r}")
    # 원인추정 칸에 불량 유형 코드가 나오면 안 된다
    for lot_id in ("LOT-0606", "LOT-0107"):
        got_cause = found.get(lot_id, ("", ""))[1]
        check(f"list {lot_id} cause has no defect code",
              "EXLI_HIGH" not in got_cause
              and "MAGNETIC_FOREIGN_MATTER" not in got_cause,
              f"cause={got_cause!r}")

    # 목록: PASS 행의 불량 유형·원인은 "-"
    page.goto(BASE + "/lots?result=PASS", wait_until="domcontentloaded")
    page.wait_for_selector("table tbody tr", timeout=15000)
    rows = page.locator("table tbody tr")
    first = rows.nth(0).locator("td")
    check("list PASS row defect '-'", first.nth(4).inner_text().strip() == "-")
    check("list PASS row cause '-'", first.nth(5).inner_text().strip() == "-")
    header = page.locator("table thead tr").inner_text()
    check("list headers", "불량 유형" in header and "원인추정" in header, header)

    # LOT-0471 상세: 수분 과다 + 환경 요인 (MME)
    page.goto(BASE + "/lots/LOT-0471", wait_until="domcontentloaded")
    page.wait_for_selector("text=불량 유형", timeout=30000)
    body = page.inner_text("body")
    check("LOT-0471 defect section", "불량 유형" in body)
    check("LOT-0471 shows 수분 과다", "수분 과다" in body)
    check("LOT-0471 cause 환경 요인", "환경 요인" in body)
    check("LOT-0471 old label gone", "품질 위반 유형" not in body)
    check("LOT-0471 no 미특정", "미특정" not in body)

    # LOT-0252 상세: 규격 위반 없음 + 복합원인
    page.goto(BASE + "/lots/LOT-0252", wait_until="domcontentloaded")
    page.wait_for_selector("text=불량 유형", timeout=30000)
    body = page.inner_text("body")
    check("LOT-0252 shows 규격 위반 없음", "규격 위반 없음" in body)
    check("LOT-0252 cause 복합원인", "복합원인" in body)

    # LOT-0032 상세: 통일 블록 + 원인 추정 카드 + 1위 원인 표시명
    # (D50 겹침: 원인추정 "D50 과대 (분쇄·유입 기여)" vs 불량 유형 "D50 상한 이탈")
    page.goto(BASE + "/lots/LOT-0032", wait_until="domcontentloaded")
    page.wait_for_selector("text=원인 추정", timeout=30000)
    body = page.inner_text("body")
    check("LOT-0032 defect section", "불량 유형" in body)
    check("LOT-0032 shows D50 상한 이탈", "D50 상한 이탈" in body)
    check("LOT-0032 cause card", "원인 추정" in body)
    check("LOT-0032 cause D50 과대", "D50 과대 (분쇄·유입 기여)" in body)
    check("LOT-0032 no 추정기 1위 line", "추정기 1위:" not in body)

    # /unknown: 라벨 통일 + 행별 원인추정 (MME 요인/복합원인 구분)
    page.goto(BASE + "/unknown", wait_until="domcontentloaded")
    page.wait_for_selector("text=불량 유형", timeout=30000)
    body = page.inner_text("body")
    check("/unknown defect column", "불량 유형" in body)
    check("/unknown cause column", "원인추정" in body)
    check("/unknown old label gone", "품질 위반 유형" not in body)
    check("/unknown LOT-0471 수분 과다", "수분 과다" in body)
    queue_rows = {}
    rows = page.locator("table tbody tr")
    for i in range(rows.count()):
        cells = rows.nth(i).locator("td")
        queue_rows[cells.nth(0).inner_text().strip()] = (
            cells.nth(1).inner_text().strip(),
            cells.nth(2).inner_text().strip(),
        )
    for lot_id, (cause, defect) in {
            "LOT-0471": ("환경 요인", "수분 과다"),
            "LOT-0093": ("인적 요인", "양이온 혼합 과다"),
            "LOT-0055": ("작업 방법", "미분 과다"),
            "LOT-0355": ("복합원인", "D50 하한 이탈"),
            "LOT-0545": ("복합원인", "금속 이물"),
    }.items():
        got = queue_rows.get(lot_id, ("", ""))
        check(f"/unknown {lot_id} cause {cause}", got[0] == cause,
              f"cause={got[0]!r}")
        check(f"/unknown {lot_id} defect {defect}", defect in got[1],
              f"defect={got[1]!r}")

    check("console errors 0", len(console_errors) == 0,
          "; ".join(console_errors[:3]))

    # 모바일 오버플로
    mob = b.new_page(viewport={"width": 390, "height": 844})
    mob.goto(BASE + "/lots?result=FAIL", wait_until="domcontentloaded")
    overflow = mob.evaluate(
        "document.documentElement.scrollWidth - "
        "document.documentElement.clientWidth")
    check("mobile /lots overflow 0px", overflow == 0, f"{overflow}px")
    mob.goto(BASE + "/lots/LOT-0471", wait_until="domcontentloaded")
    overflow = mob.evaluate(
        "document.documentElement.scrollWidth - "
        "document.documentElement.clientWidth")
    check("mobile LOT-0471 overflow 0px", overflow == 0, f"{overflow}px")

    b.close()

print("SMOKE " + ("PASS" if not errors else f"FAIL: {errors}"))
sys.exit(1 if errors else 0)
