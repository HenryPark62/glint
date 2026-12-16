"""명령줄 도구. `python -m glint --help`"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from .evaluate import check_data, evaluate
from .judge import load_judge
from .ledger import Ledger
from .replay import DATASETS, DEFAULT_DB, PREBUILT, SAMPLE_EVENTS, SAMPLE_PROFILE, Replayer, build_seed, dump_json
from .scenarios import Check, run_followups, run_scenarios


def main() -> int:
    for stream in (sys.stdout, sys.stderr):  # 한글 윈도우(cp949)에 없는 글자 때문에 멈추지 않게
        stream.reconfigure(errors="replace")

    ap = argparse.ArgumentParser(prog="python -m glint", description="GLINT 화면 실행과 점검")
    ap.add_argument("--judge", help="판정기. 예: stub, glint.judge.deep_agent:build (기본값: 환경 변수 GLINT_JUDGE)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("web", help="화면을 켠다 (브라우저에서 접속)")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8000)

    s = sub.add_parser("play", help="장부를 초기화하고 예제 이벤트를 모두 재생")
    s.add_argument("--events", default=SAMPLE_EVENTS)
    s.add_argument("--profile", default=SAMPLE_PROFILE)
    s.add_argument("--db", default=DEFAULT_DB)

    sub.add_parser("scenarios", help="시연 시나리오 1-8 통과 여부 점검")

    sub.add_parser("followups", help="문의 초안 내용과 회신·정정 재판단의 다른 갈래 점검")

    s = sub.add_parser("eval", help="기대 결과와 판정 비교")
    s.add_argument("--events", default=SAMPLE_EVENTS)
    s.add_argument("--expected", default=SAMPLE_EVENTS.with_name("events.sample.expected.jsonl"))
    s.add_argument("--profile", default=SAMPLE_PROFILE)
    s.add_argument("--out", type=Path, help="결과를 JSON 으로 저장할 경로")

    s = sub.add_parser("check-data", help="공고 데이터 파일 점검")
    s.add_argument("events")

    s = sub.add_parser("seed", help="화면 첫 장부를 미리 판정해 data/seed 에 저장 (서버가 판정 대신 복사)")
    s.add_argument("--only", choices=sorted(DATASETS), help="이 공고 묶음만 만든다")
    s.add_argument("--out", type=Path, default=PREBUILT)

    args = ap.parse_args()

    if args.cmd == "check-data":
        problems = check_data(args.events)
        print("\n".join(problems) or "문제 없음")
        return 1 if problems else 0

    if args.cmd == "web":
        import uvicorn

        if args.judge:
            os.environ["GLINT_JUDGE"] = args.judge
        print(f"브라우저에서 http://localhost:{args.port} 을 여세요. 끄려면 Ctrl+C 를 누릅니다.")
        uvicorn.run("glint.web:app", host=args.host, port=args.port, log_level="warning")
        return 0

    judge = load_judge(args.judge)
    print(f"판정기: {judge.name}" + (" (임시 규칙 판정기 - 성능 수치로 쓰지 마세요)" if judge.name == "stub" else ""))

    if args.cmd == "play":
        with Ledger(args.db) as db:
            r = Replayer(db, judge)
            r.reset(args.events, args.profile)
            failed = 0
            for step in r.play():
                failed += not step.ok
                print(f"{step.event_id}  {step.type:<16} {step.note}")
            for e in r.waiting_replies():
                print(f"{e.event_id}  {e.type.value:<16} 대기 중 - 문의를 승인하면 도착합니다")
        return 1 if failed else 0

    if args.cmd == "seed":
        # 실제 모델로 만들 때 쓴다. 서버는 같은 데이터를 같은 판정기로 판정한 장부만 복사하고, 아니면 직접 판정한다
        failed = 0
        for key, (label, events, profile) in DATASETS.items():
            if args.only and key != args.only:
                continue
            path = args.out / f"{key}.db"
            path.unlink(missing_ok=True)
            steps = build_seed(path, events, profile, judge, key)
            with Ledger(path, readonly=True) as db:
                unsure = db.one("SELECT COUNT(*) AS n FROM judgments WHERE decision IS NULL")["n"]
                model = db.one("SELECT COUNT(*) AS n FROM attempts WHERE model IS NOT NULL")["n"]
            bad = sum(not s.ok for s in steps) + unsure
            failed += bad
            print(f"{label}: 이벤트 {len(steps)}건, 모델 판정 시도 {model}회, 실패·확인 불가 {bad}건 → {path}")
        if failed:
            print("실패나 확인 불가가 있으면 다시 만드세요. 그대로 올리면 화면 첫 장부에 남습니다.")
        return 1 if failed else 0

    if args.cmd == "scenarios":
        checks = run_scenarios(judge)
        for c in checks:
            print(f"{'통과' if c.ok else '실패'}  {c.scenario} [{c.priority}] {c.what}\n        {c.detail}")
        print(f"\n{sum(c.ok for c in checks)}/{len(checks)} 통과")
        return 0 if all(c.ok for c in checks) else 1

    if args.cmd == "followups":
        def show_check(c: Check) -> None:
            detail = c.detail.replace("\n", "\n        ")
            print(f"{'통과' if c.ok else '실패'}  {c.scenario} {c.what}\n        {detail}", flush=True)

        checks = run_followups(judge, show_check)
        print(f"\n{sum(c.ok for c in checks)}/{len(checks)} 통과")
        return 0 if all(c.ok for c in checks) else 1

    def show(x: dict, n: int, total: int) -> None:  # 한 건이 끝날 때마다 바로 보여 준다
        mark = "일치" if x["match"] else "다름"
        print(f"[{n:>2}/{total}] {mark}  {x['event_id']}  기대 {x['expected']:<7} 실제 {x['actual']:<7} {x['reason']}", flush=True)

    res = evaluate(judge, args.events, args.expected, args.profile, on_row=show)
    print(
        f"\n전체 일치 {res['matched']}/{res['total']} · "
        f"침묵 대상 중 오알림 {res['false_alert']}/{res['silent_total']} · "
        f"알림·보류 대상 중 누락 {res['missed']}/{res['shown_total']}"
    )
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(dump_json(res), encoding="utf-8")
        print(f"저장: {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
