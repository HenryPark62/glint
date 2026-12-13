"""서버 근거 검증. 판정기가 무엇을 주장하든 장부의 원문과 대조해 통과한 것만 화면에 낸다."""

from __future__ import annotations

from typing import Optional

from .ledger import Ledger
from .normalize import squash
from .schema import Decision, Evidence, EventType, JudgeContext, JudgeResult

# 이 사유로 침묵하려면 공고 원문에서 근거 문장을 가져와야 한다.
_SILENT_NEEDS_EVIDENCE = {"ineligible", "major_mismatch", "schedule_conflict", "region_mismatch", "closed"}


def _check_evidence(ledger: Ledger, ctx: JudgeContext, ev: Evidence) -> Optional[str]:
    where = f"{ev.source_type}/{ev.source_id} v{ev.version} {ev.span_id}"
    if ev.source_type == "notice":
        if ev.source_id != ctx.opp_id:
            return f"{where}: 다른 공고({ev.source_id})의 문장입니다"
        if ev.version != ctx.version:
            return f"{where}: 현재 버전은 v{ctx.version} 입니다"
    elif ev.source_id not in {d["doc_id"] for d in ledger.documents(ctx.opp_id, ev.source_type)}:
        return f"{where}: 이 공고의 {ev.source_type} 자료가 아닙니다"
    span = next((s for s in ledger.spans(ev.source_type, ev.source_id, ev.version) if s.span_id == ev.span_id), None)
    if span is None:
        return f"{where}: 원문에 없는 구간입니다"
    if ev.quote is not None and (not squash(ev.quote) or squash(ev.quote) not in squash(span.text)):
        return f"{where}: 인용문 「{ev.quote}」이 원문 「{span.text}」과 다릅니다"
    ev.quote = span.text
    return None


def verify(ledger: Ledger, ctx: JudgeContext, result: JudgeResult) -> list[str]:
    """문제 목록을 돌려준다. 비어 있으면 통과이며, 이때 모든 quote 는 장부 원문으로 채워져 있다."""
    action = result.next_action
    errors = [
        e for ev in result.evidence + [c.evidence for c in action.checklist] if (e := _check_evidence(ledger, ctx, ev))
    ]

    if result.decision is Decision.NOTIFY:
        if not any(ev.role == "eligibility" for ev in result.evidence):
            errors.append("NOTIFY 에는 지원 자격 문장 근거(role=eligibility)가 필요합니다")
        if action.type != "checklist" or not action.checklist:
            errors.append("NOTIFY 에는 출처가 붙은 준비 목록이 필요합니다")
    elif result.decision is Decision.HOLD:
        if not result.evidence and result.reason_code != "eligibility_not_stated":
            errors.append("HOLD 에는 불분명한 원문 문장 근거가 필요합니다")
        if not (action.type == "inquiry" and action.draft) and not (action.type == "ask_user" and action.question):
            errors.append("HOLD 에는 문의 초안 또는 사용자에게 할 질문이 필요합니다")
    elif result.reason_code in _SILENT_NEEDS_EVIDENCE and not result.evidence:
        errors.append(f"SILENT({result.reason_code}) 에는 원문 근거가 필요합니다")

    if ctx.trigger is EventType.ORGANIZER_REPLY:
        prev = ledger.current_judgment(ctx.opp_id)
        if (
            prev
            and prev["decision"]
            and prev["decision"] != result.decision.value
            and not any(ev.source_type == "organizer_reply" for ev in result.evidence)
        ):
            errors.append("회신으로 판단을 바꾸려면 회신 원문을 근거로 인용해야 합니다")
    return errors
