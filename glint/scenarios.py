"""기획서 5장의 시연 시나리오를 처음부터 끝까지 실행해 통과 여부를 확인한다.

1차 통합 점검(12/17)의 통과 기준인 「P0 시나리오 1-6 연속 실행」을 명령 하나로 돌리기 위한 것이다.
판정 결과만 비교하므로 임시 판정기든 Deep Agents 든 같은 기준으로 점검할 수 있다.
"""

from __future__ import annotations

import json
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

from .judge import Judge
from .ledger import Ledger
from .replay import SAMPLE_EVENTS, SAMPLE_PROFILE, Replayer, load_events, load_profile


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


# --- 초안과 재판단의 다른 갈래 ------------------------------------------------------------
# 시나리오 7·8 은 회신이 「참여 가능」이고 마감만 바뀐 경우를 본다. 여기서는 그 밖의 회신과 정정을 본다.

VAGUE = "안녕하세요, 가상창업진흥센터입니다.\n문의 주신 내용은 내부 검토 중이며 결정되는 대로 다시 안내드리겠습니다."
REFUSED = "안녕하세요, 가상창업진흥센터입니다.\n활동 기간 중 재학 상태를 유지해야 하므로 졸업 예정자는 참여가 불가합니다."
CONDITIONAL = "안녕하세요, 가상창업진흥센터입니다.\n졸업 예정자도 참여 가능합니다. 다만 접수할 때 졸업 예정 증명서를 함께 제출해 주세요."


def run_followups(judge: Judge, on_check: Optional[Callable[[Check], None]] = None) -> list[Check]:
    """문의 초안 내용과, 회신·정정이 왔을 때의 재판단을 갈래별로 확인한다. 판정은 모두 9번이다."""
    out: list[Check] = []
    sample = {e.event_id: e.model_dump(mode="json") for e in load_events(SAMPLE_EVENTS)}

    def reply(event_id: str, text: str, at: str) -> dict:
        return {"event_id": event_id, "type": "organizer_reply", "at": at, "payload": {"in_reply_to": "E003", "raw_text": text}}

    def corrected(event_id: str, before: str, after: str) -> dict:
        e = json.loads(json.dumps(sample[event_id]))
        assert before in e["payload"]["raw_text"]
        e.update(event_id="FIX", type="correction", at="2026-12-18T09:00")
        e["payload"]["raw_text"] = e["payload"]["raw_text"].replace(before, after)
        return e

    def check(no: str, what: str, ok: object, detail: object) -> None:
        out.append(Check(no, "추가", what, bool(ok), str(detail)))
        if on_check:
            on_check(out[-1])

    with tempfile.TemporaryDirectory() as tmp:

        def start(name: str, events: list[dict]) -> Replayer:
            path = Path(tmp) / f"{name}.jsonl"
            path.write_text("\n".join(json.dumps(e, ensure_ascii=False) for e in events), encoding="utf-8")
            db = Ledger(Path(tmp) / f"{name}.db")
            opened.append(db)
            r = Replayer(db, judge)
            r.reset(path)
            return r

        def judged(r: Replayer, event_id: str) -> dict:
            return r.db.one("SELECT * FROM judgments WHERE event_id=? ORDER BY judgment_id DESC LIMIT 1", event_id) or {}

        def cites_reply(j: dict) -> bool:
            return any(e["source_type"] == "organizer_reply" for e in j.get("evidence") or [])

        def approve(r: Replayer) -> None:
            draft = r.db.latest_draft(judged(r, "E003").get("opp_id", ""))
            if draft and draft["status"] == "pending":
                r.pipeline.approve_draft(draft["draft_id"])

        opened: list[Ledger] = []
        try:
            r = start("reply", [sample["E003"], reply("R1", VAGUE, "2026-12-16T10:00"), reply("R2", REFUSED, "2026-12-17T10:00")])
            r.step()
            d = r.db.latest_draft(judged(r, "E003").get("opp_id", "")) or {"subject": "", "body": ""}
            body = d["body"]
            missing = [w for w in ("재학생", "졸업", "2027년 2월") if w not in body]
            check("9", "문의 초안에 공고 문구와 내 졸업 시기가 있고 질문이 하나, 정한 형식대로",
                  not missing and body.count("?") <= 1 and d["subject"].startswith("[문의]")
                  and body.startswith("안녕하세요") and body.rstrip().endswith("감사합니다.") and "○" not in body,
                  (f"빠진 말 {missing}\n" if missing else "") + f"제목: {d['subject']}\n{body}")
            approve(r)
            r.step()
            j = judged(r, "R1")
            check("10", "답을 주지 않는 회신 → 보류 유지, 같은 문의를 다시 권하지 않음",
                  j.get("decision") == "HOLD" and r.db.latest_draft(j["opp_id"])["status"] == "sent_simulated", j.get("reason"))
            r.step()
            j = judged(r, "R2")
            check("11", "「참여 불가」 회신 → 침묵, 회신 인용, 지원할 수 없게 됐다고 알림",
                  j.get("decision") == "SILENT" and cites_reply(j) and j.get("alert") == "no_longer_available", j.get("reason"))

            r = start("conditional", [sample["E003"], reply("R3", CONDITIONAL, "2026-12-17T10:00")])
            r.step()
            approve(r)
            r.step()
            j = judged(r, "R3")
            items = (j.get("next_action") or {}).get("checklist", [])
            in_list = any("증명서" in i["label"] + (i["evidence"].get("quote") or "") for i in items)
            check("12", "조건이 붙은 「참여 가능」 회신 → 알림, 추가 서류가 준비 목록에 들어감",
                  j.get("decision") == "NOTIFY" and cites_reply(j) and in_list,
                  f"{j.get('reason')}\n준비 목록: " + " / ".join(i["label"] for i in items))

            r = start("narrowed", [sample["E001"], corrected("E001", "국내 대학(원)생 (휴학생, 졸업 예정자 포함)", "대학원생만 지원 가능")])
            r.step()
            r.step()
            j = judged(r, "FIX")
            check("13", "알린 공고의 자격이 좁아진 정정 → 침묵, 지원할 수 없게 됐다고 알림",
                  (j.get("previous_decision"), j.get("decision"), j.get("alert")) == ("NOTIFY", "SILENT", "no_longer_available"),
                  j.get("reason"))

            r = start("widened", [sample["E003"], corrected("E003", "국내 대학교 재학생을 대상으로 합니다.", "국내 대학교 재학생을 대상으로 합니다. (졸업 예정자 참여 가능)")])
            r.step()
            r.step()
            j = judged(r, "FIX")
            left = r.db.latest_draft(j.get("opp_id", ""))  # 거둔 초안은 나오지 않는다
            check("14", "보류 공고에 졸업 예정자 문구가 더해진 정정 → 알림, 남은 초안은 거둠",
                  (j.get("previous_decision"), j.get("decision"), left) == ("HOLD", "NOTIFY", None), j.get("reason"))
        finally:
            for db in opened:
                db.close()
    return out
