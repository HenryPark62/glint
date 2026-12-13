"""기대 결과와 실제 판정 비교, 공고 데이터 점검."""

from __future__ import annotations

import json
import tempfile
from datetime import date
from pathlib import Path

from .judge import Judge
from .ledger import Ledger
from .normalize import clean_text, eligibility_spans, extract_deadline, extract_period, make_spans
from .replay import Replayer, load_events
from .schema import ARRIVAL_TYPES, EventType, NoticePayload, Profile, ReplyPayload

SHOWN = ("NOTIFY", "HOLD")


def load_expected(path: str | Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for i, line in enumerate(Path(path).read_text(encoding="utf-8-sig").splitlines(), 1):
        if line.strip():
            row = json.loads(line)
            if row["expected"] not in (*SHOWN, "SILENT"):
                raise ValueError(f"{i}번째 줄: expected 는 NOTIFY / HOLD / SILENT 중 하나여야 합니다")
            out[row["event_id"]] = row["expected"]
    return out


def evaluate(judge: Judge, events: str | Path, expected: str | Path, profile: str | Path) -> dict:
    """새 장부에서 이벤트를 모두 재생하고, 각 글이 도착한 시점의 판정을 기대 결과와 비교한다."""
    want = load_expected(expected)
    with tempfile.TemporaryDirectory() as tmp, Ledger(Path(tmp) / "eval.db") as db:
        r = Replayer(db, judge)
        r.reset(events, profile)
        steps = {s.event_id: s for s in r.play()}
        rows = []
        for event_id, exp in want.items():
            j = db.one("SELECT * FROM judgments WHERE event_id=? ORDER BY judgment_id DESC LIMIT 1", event_id)
            got = (j["decision"] or "확인 불가") if j else "판정 없음"
            reason = j["reason"] if j else (steps[event_id].note if event_id in steps else "재생되지 않은 이벤트")
            run = db.one("SELECT run_id FROM attempts WHERE event_id=? ORDER BY attempt_id DESC LIMIT 1", event_id)
            rows.append(
                {
                    "event_id": event_id,
                    "expected": exp,
                    "actual": got,
                    "match": got == exp,
                    "reason_code": j["reason_code"] if j else None,
                    "reason": reason,
                    "run_id": run["run_id"] if run else None,
                }
            )
    silent = [x for x in rows if x["expected"] == "SILENT"]
    shown = [x for x in rows if x["expected"] in SHOWN]
    return {
        "judge": judge.name,
        "total": len(rows),
        "matched": sum(x["match"] for x in rows),
        # 오알림: 침묵해야 하는데 알림이나 보류 카드로 보여 준 건
        "silent_total": len(silent),
        "false_alert": sum(x["actual"] in SHOWN for x in silent),
        # 누락: 알림·보류로 보여 줘야 하는데 침묵했거나 판정하지 못한 건
        "shown_total": len(shown),
        "missed": sum(x["actual"] not in SHOWN for x in shown),
        "rows": rows,
    }


def check_data(events: str | Path) -> list[str]:
    """공고 데이터를 재생하기 전에 흔한 실수를 찾는다. 빈 목록이면 문제 없음."""
    problems: list[str] = []
    seen: set[str] = set()
    last_at = ""
    for e in load_events(events):
        def warn(msg: str, eid: str = e.event_id) -> None:
            problems.append(f"{eid}: {msg}")

        if e.event_id in seen:
            warn("event_id 가 중복됩니다")
        if e.at < last_at:
            warn(f"시각이 앞 이벤트보다 이릅니다 ({e.at} < {last_at})")
        last_at = max(last_at, e.at)
        try:
            if e.type in ARRIVAL_TYPES:
                _check_notice(e.type, NoticePayload(**e.payload), date.fromisoformat(e.at[:10]), warn)
            elif e.type is EventType.ORGANIZER_REPLY:
                target = ReplyPayload(**e.payload).in_reply_to
                if target not in seen:
                    warn(f"in_reply_to 가 가리키는 {target} 이(가) 앞에 없습니다")
            elif e.type is EventType.PROFILE_CHANGE:
                Profile(**e.payload)
            elif e.type is EventType.USER_ACTION:
                warn("user_action 은 화면 조작 기록용이라 데이터에 쓸 수 없습니다")
        except ValueError as err:
            warn(str(err).replace("\n", " "))
        seen.add(e.event_id)
    return problems


def _check_notice(type_: EventType, p: NoticePayload, ref: date, warn) -> None:
    spans = make_spans(clean_text(p.raw_text))
    if not spans:
        warn("raw_text 가 비어 있습니다")
        return
    found_deadline, found_period = extract_deadline(spans, ref), extract_period(spans, ref)
    if p.deadline and found_deadline and p.deadline != found_deadline:
        warn(f"deadline {p.deadline} 이 원문에서 읽은 마감일 {found_deadline} 과 다릅니다")
    if p.activity_period and found_period and p.activity_period != found_period:
        warn(
            f"activity_period {p.activity_period.start}~{p.activity_period.end} 이 "
            f"원문에서 읽은 {found_period.start}~{found_period.end} 와 다릅니다"
        )
    if not (p.deadline or found_deadline):
        warn("마감일을 찾지 못했습니다. deadline 을 적어 주세요")
    if type_ is not EventType.REPOST and not eligibility_spans(spans):
        warn("지원 자격 문장이 없습니다. 정정 공고라면 바뀐 부분만이 아니라 전문을 넣어야 합니다")
