"""
Phase 3 오프라인 검증 — API가 아니다. 실행만으로 정답 파일을 읽는다.

    .venv/bin/python backend/validate_cause.py   (프로젝트 루트에서)
    .venv/bin/python backend/validate_cause.py --db mes_quality_seed2.db \
        --key validation_seed2/answer_key_v8.csv   (seed2 검증)

- 순위 모드: 정답 코드와 추정 1위 대조 → top-1 적중률·오추정 내역.
- 기여도 모드: 점수 부호 일치율(유형 쪽으로 향하는가) + LOT별 상위 2개 기여 요인.
- --db/--key를 주면 해당 DB·정답 파일로 검증한다. 기본값은 원본 DB·정답 파일이다.
- 이 파일은 어떤 API 엔드포인트로도 연결하지 않는다.
"""
import argparse
import csv
import os
import sqlite3
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

_ARGS = argparse.ArgumentParser()
_ARGS.add_argument("--db", default=None, help="검증 대상 DB (기본: mes_quality.db)")
_ARGS.add_argument("--key", default=None, help="정답 파일 (기본: data/answer_key_v8.csv)")
_OPTS = _ARGS.parse_args()
# cause 모듈이 import 시점에 DB 경로를 확정하므로, import 전에 환경변수를 세팅한다
if _OPTS.db:
    os.environ["MES_DB_PATH"] = _OPTS.db

from backend import cause  # noqa: E402


def _resolve(p, default):
    if not p:
        return default
    return Path(p) if Path(p).is_absolute() else (ROOT / p).resolve()


DB_PATH = _resolve(_OPTS.db, ROOT / "mes_quality.db")
KEY_PATH = _resolve(_OPTS.key, ROOT / "data" / "answer_key_v8.csv")


def validate_ranking(conn, truth):
    for dt in sorted(cause.RANKING_SETS):
        targets = sorted(r[0] for r in conn.execute(
            "SELECT lot_id FROM lots WHERE defect_type = ?", (dt,)))
        correct, wrong = 0, {}
        print(f"[순위 모드] {dt} {len(targets)}건")
        for lot in targets:
            est = cause.estimate(lot, dt)
            top = est["candidates"][0]
            ok = top["code"] == truth[lot]
            correct += ok
            if not ok:
                wrong[lot] = (truth[lot], top["code"])
        print(f"  top-1 적중률: {correct}/{len(targets)} = "
              f"{100.0 * correct / len(targets):.1f}%")
        print(f"  오추정: {wrong if wrong else '없음'}")


def validate_contribution(conn):
    for dt in sorted(cause.CONTRIBUTION_SETS):
        targets = sorted(r[0] for r in conn.execute(
            "SELECT lot_id FROM lots WHERE defect_type = ?", (dt,)))
        ok, top2 = 0, Counter()
        print(f"[기여도 모드] {dt} {len(targets)}건")
        for lot in targets:
            est = cause.estimate(lot, dt)
            cand = est["candidates"][0]
            ok += cand["score"] > 0
            for e in cand["evidence"][:2]:
                if e.get("contribution"):
                    top2[e["feature"]] += 1
            print(f"  {lot} score={cand['score']:+.2f} "
                  f"top={[e['feature'] for e in cand['evidence'][:2]]}")
        print(f"  부호 일치율: {ok}/{len(targets)}")
        print(f"  상위 기여 요인 빈도: {dict(top2)}")


def main():
    print(f"검증 대상 DB: {DB_PATH}")
    print(f"정답 파일: {KEY_PATH}")
    truth = {}
    with open(KEY_PATH) as f:
        for row in csv.DictReader(f):
            truth[row["lot_id"]] = row["cause_code"]
    conn = sqlite3.connect(DB_PATH)
    validate_ranking(conn, truth)
    print()
    validate_contribution(conn)
    conn.close()


if __name__ == "__main__":
    main()
