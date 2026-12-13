"""기획서 5장의 시연 시나리오를 처음부터 끝까지 실행해 통과 여부를 확인한다.

1차 통합 점검(12/17)의 통과 기준인 「P0 시나리오 1-6 연속 실행」을 명령 하나로 돌리기 위한 것이다.
판정 결과만 비교하므로 임시 판정기든 Deep Agents 든 같은 기준으로 점검할 수 있다.
"""

from __future__ import annotations

import tempfile
from dataclasses import dataclass
from pathlib import Path

from .judge import Judge
from .ledger import Ledger
from .replay import SAMPLE_PROFILE, Replayer, load_profile


@dataclass
class Check:
    scenario: str
    priority: str
    what: str
    ok: bool
    detail: str


def run_scenarios(judge: Judge) -> list[Check]:
    with tempfile.TemporaryDirectory() as tmp:
        with Ledger(Path(tmp) / "main.db") as db:
            checks = _main_story(db, judge)
        with Ledger(Path(tmp) / "profile.db") as db:
            checks += _profile_story(db, judge)
    return sorted(checks, key=lambda c: c.scenario)


def _main_story(db: Ledger, judge: Judge) -> list[Check]:
    out: list[Check] = []
    r = Replayer(db, judge)
    r.reset()

    def judged(event_id: str) -> dict:
        return db.one("SELECT * FROM judgments WHERE event_id=? ORDER BY judgment_id DESC LIMIT 1", event_id) or {}

    def play(until: str) -> None:
        for _ in r.play(until):
            pass

    def check(no: str, pri: str, what: str, ok: object, detail: object) -> None:
        out.append(Check(no, pri, what, bool(ok), str(detail)))

    def llm_calls(event_id: str) -> int:
        return db.one("SELECT COUNT(*) AS n FROM attempts WHERE event_id=?", event_id)["n"]

    play("E002")
    j = judged("E001")
    items = j.get("next_action", {}).get("checklist", [])
    check("1", "P0", "조건이 맞는 새 공고 → 알림 + 준비 목록", j.get("decision") == "NOTIFY" and items, f"준비 목록 {len(items)}건")
    j = judged("E002")
    check(
        "2", "P0", "다른 경로 재게시 → 침묵, 판정기 호출 없음",
        j.get("reason_code") == "duplicate" and llm_calls("E002") == 0, j.get("reason"),
    )

    play("E004")
    j = judged("E003")
    startup = j.get("opp_id", "")
    draft = db.latest_draft(startup)
    check("3", "P0", "재학생 대상 + 졸업 이후 활동 → 보류 + 문의 초안", j.get("decision") == "HOLD" and draft, j.get("reason"))

    challenge = judged("E004").get("opp_id", "")
    other = db.latest_draft(challenge)
    if other:
        r.pipeline.reject_draft(other["draft_id"])
    state, d = db.current_judgment(challenge) or {}, db.latest_draft(challenge) or {}
    check(
        "4", "P0", "「보내지 않기」 → 발송 취소, 미확정 유지",
        state.get("decision") == "HOLD" and d.get("status") == "rejected", f"판정 {state.get('decision')}, 초안 {d.get('status')}",
    )

    play("E010")
    expected = {"E005": "ineligible", "E006": "major_mismatch", "E007": "schedule_conflict"}
    got = {e: judged(e) for e in expected}
    check(
        "6", "P0", "학적 미충족·전공 불일치·일정 충돌 → 침묵, 사유 기록",
        all(got[e].get("decision") == "SILENT" and got[e].get("reason_code") == c for e, c in expected.items()),
        ", ".join(f"{e} {got[e].get('reason_code')}" for e in expected),
    )

    blocked = [e.event_id for e in r.waiting_replies()] == ["E011"] and not db.documents(startup, "organizer_reply")
    if draft:
        r.pipeline.approve_draft(draft["draft_id"])
    play("E011")
    j = judged("E011")
    cites_reply = any(e["source_type"] == "organizer_reply" for e in j.get("evidence", []))
    check(
        "7", "P1", "발송 승인 → 회신 → 재판단 → 준비 목록",
        blocked and j.get("decision") == "NOTIFY" and cites_reply, f"{j.get('previous_decision')} → {j.get('decision')}, 회신 인용 {cites_reply}",
    )

    play("E013")
    j = judged("E012")
    check(
        "8", "P1", "이미 알린 공고의 마감이 앞당겨짐 → 변경 표시와 함께 다시 알림",
        j.get("decision") == "NOTIFY" and j.get("alert") == "changed" and "deadline" in j.get("changes", {}),
        j.get("changes", {}).get("deadline"),
    )
    return out


def _profile_story(db: Ledger, judge: Judge) -> list[Check]:
    """시나리오 5: 회신이 반영되기 전 같은 공고에서 졸업 예정 시기만 바꾼다."""
    r = Replayer(db, judge)
    base = load_profile(SAMPLE_PROFILE)
    r.reset(profile=base.model_copy(update={"expected_graduation": "2027-08"}))
    for _ in r.play("E003"):
        pass
    j = db.one("SELECT * FROM judgments WHERE event_id='E003'") or {}
    r.pipeline.update_profile(base.model_copy(update={"expected_graduation": "2027-02"}))
    after = db.current_judgment(j.get("opp_id", "")) or {}
    what = "졸업 예정 시기만 2027.08 → 2027.02 → 알림이 보류로"
    ok = (j.get("decision"), after.get("decision")) == ("NOTIFY", "HOLD")
    return [Check("5", "P0", what, ok, f"{j.get('decision')} → {after.get('decision')}")]
