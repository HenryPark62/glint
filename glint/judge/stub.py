"""임시 규칙 판정기. Deep Agents 판정 에이전트가 들어올 자리를 채워 통합을 먼저 검증하기 위한 것이다.

키워드 규칙이라 예제 공고 정도만 판정한다. 성능 수치나 제출용 실행 기록에 쓰지 않는다.
판정 에이전트와 같은 조건을 지키려고 원문·프로필·회신을 모두 읽기 도구로만 확인한다.
"""

from __future__ import annotations

import re
from calendar import monthrange
from datetime import date
from typing import Optional

from ..ledger import LedgerReader
from ..normalize import ELIGIBILITY, NEGATIVE
from ..schema import (
    ChecklistItem,
    Decision,
    Evidence,
    InquiryDraft,
    JudgeContext,
    JudgeResult,
    NextAction,
    Period,
    Profile,
)
from . import JudgeRun

_SUBMISSION = re.compile(r"제출|서류|신청서|지원서|신청\s*방법|접수\s*방법")
_HOW_TO_APPLY = re.compile(r"(신청|접수|지원)\s*방법")


def mentions(text: str, topic: str) -> bool:
    """주제어가 글에 그대로 나오는가. 영문 주제어(AI)가 다른 낱말(email) 안에서 걸리지 않게 앞뒤 영문자를 막는다."""
    return re.search(rf"(?<![A-Za-z]){re.escape(topic)}(?![A-Za-z])", text, re.IGNORECASE) is not None


class RuleStubJudge:
    name = "stub"

    def judge(self, ctx: JudgeContext, reader: LedgerReader, feedback: list[str]) -> JudgeRun:
        notice = reader.read_notice(ctx.opp_id, ctx.version)
        profile = reader.get_profile()
        profile.pop("profile_version")
        return JudgeRun(result=self._decide(ctx, notice, Profile(**profile), reader.read_reply(ctx.opp_id)))

    def _decide(self, ctx: JudgeContext, notice: dict, p: Profile, replies: list[dict]) -> JudgeResult:
        spans = notice["spans"]

        def ev(span: dict, role: str) -> Evidence:
            return Evidence(
                source_type="notice", source_id=ctx.opp_id, version=ctx.version, span_id=span["span_id"], role=role
            )

        def find(pattern: str | re.Pattern, role: str) -> list[Evidence]:
            return [ev(s, role) for s in spans if re.search(pattern, s["text"])]

        def silent(code: str, reason: str, evidence: list[Evidence]) -> JudgeResult:
            return JudgeResult(decision=Decision.SILENT, reason_code=code, reason=reason, evidence=evidence)

        period = Period(**notice["activity_period"]) if notice["activity_period"] else None
        deadline = date.fromisoformat(notice["deadline"]) if notice["deadline"] else None
        deadline_ev = find(r"마감|접수|모집\s*기간|신청\s*기간|까지", "deadline")[:1]
        # 「일정: …」처럼 활동 이름 없이 적힌 줄에서 기간을 읽은 공고도 그 줄을 근거로 든다(마란신 님 공고 M23)
        period_ev = (
            find(r"(활동|대회|행사|프로그램|진행)\s*(기간|일정|일시)", "period") or find(r"일정|일시", "period") or find(r"기간", "period")
        )[:1]

        if deadline and deadline < date.fromisoformat(ctx.now[:10]):
            return silent("closed", f"접수가 {deadline}에 마감됐어요.", deadline_ev)
        # 활동 유형이나 관심 주제 중 하나만 맞아도 관심 공고로 본다. 주제는 여기서 낱말로만 찾는다.
        text = " ".join([notice["title"], *(s["text"] for s in spans)])
        if (p.interests or p.topics) and notice["category"] and notice["category"] not in p.interests:
            if not any(mentions(text, t) for t in p.topics):
                why = "관심 유형과 관심 주제에 모두 맞지 않는" if p.topics else "관심 유형이 아닌"
                return silent("interest_mismatch", f"{why} 활동({notice['category']})이에요.", [])
        if period:
            for busy in p.unavailable_periods:
                if period.overlaps(busy):
                    why = f"활동 기간이 참여할 수 없는 기간({busy.start} ~ {busy.end})과 겹쳐요."
                    return silent("schedule_conflict", why, period_ev)
        loc = notice["location"]
        if p.regions and loc and not any(r in loc for r in p.regions):
            where = find(r"장소|지역", "location")[:1]
            return silent("region_mismatch", f"활동 장소({loc})가 갈 수 있는 지역 밖이에요.", where)

        elig = [s for s in spans if ELIGIBILITY.search(s["text"]) and s["text"] != notice["title"]]
        elig_ev = [ev(s, "eligibility") for s in elig]
        verdict, code, why = self._eligibility(" / ".join(s["text"] for s in elig), p, period)

        # 자격이 불분명할 때만 회신이 판단을 바꾼다.
        if verdict is None and replies:
            reply = replies[-1]
            for s in reply["spans"]:
                negative = NEGATIVE.search(s["text"])
                if re.search(r"참여|지원|참가", s["text"]) and ("가능" in s["text"] or negative):
                    verdict = not negative
                    code = "all_match" if verdict else "ineligible"
                    why = f"주최 측 회신에서 참여할 수 {'있다' if verdict else '없다'}고 확인했어요."
                    elig_ev.append(
                        Evidence(
                            source_type="organizer_reply",
                            source_id=reply["source_id"],
                            span_id=s["span_id"],
                            role="eligibility",
                        )
                    )
                    break

        if verdict is False:
            return silent(code, why, elig_ev)
        if verdict is None:
            if code == "profile_incomplete":
                action = NextAction(
                    type="ask_user", question="졸업 예정 시기가 언제인가요? 내 프로필에 적어 주시면 다시 판단할게요."
                )
            else:
                action = NextAction(type="inquiry", draft=self._draft(notice, elig, p, period))
            return JudgeResult(
                decision=Decision.HOLD, reason_code=code, reason=why, evidence=elig_ev + period_ev, next_action=action
            )

        items = []
        if deadline and deadline_ev:
            items.append(ChecklistItem(label=f"{deadline} 마감 전에 신청하기", evidence=deadline_ev[0]))
        # 원문의 「제출 서류」 줄과 「신청 방법」 줄은 할 일이 다르다. 같은 이름의 할 일은 한 번만 넣는다
        labels = set()
        for s in spans:
            if not _SUBMISSION.search(s["text"]):
                continue
            label = "신청 방법 확인하기" if _HOW_TO_APPLY.search(s["text"]) else "제출 서류 준비하기"
            if label not in labels:
                labels.add(label)
                items.append(ChecklistItem(label=label, evidence=ev(s, "submission")))
        items += [ChecklistItem(label="활동 일정 비워 두기", evidence=e) for e in period_ev]
        return JudgeResult(
            decision=Decision.NOTIFY,
            reason_code="all_match",
            reason=why,
            evidence=elig_ev + period_ev,
            next_action=NextAction(type="checklist", checklist=items),
        )

    @staticmethod
    def _eligibility(text: str, p: Profile, period: Optional[Period]) -> tuple[Optional[bool], str, str]:
        """(지원 가능 여부, 사유 코드, 설명). 판단할 수 없으면 None."""
        if not text:
            return None, "eligibility_not_stated", "공고에 지원 자격이 적혀 있지 않아요."
        grad = p.degree != "학부"
        major = re.search(r"([가-힣]+?)(?:학과|학)?\s*전공자만", text)
        if major and major[1] not in p.major:
            return False, "major_mismatch", f"{major[1]} 전공자만 지원할 수 있어요."
        if p.status == "휴학" and re.search(r"휴학생[^,/]*(불가|제외)", text):
            return False, "ineligible", "휴학생은 지원할 수 없어요."
        if grad and re.search(r"학부\s*재학생만|학부생만", text):
            return False, "ineligible", "학부 재학생만 지원할 수 있어요."
        if not grad and re.search(r"대학원생만", text):
            return False, "ineligible", "대학원생만 지원할 수 있어요."
        if "누구나" in text or re.search(r"졸업\s*예정자[^,/]*(포함|가능)", text):
            return True, "all_match", "공고의 지원 자격에 내 학적이 포함돼요."
        if "재학생" in text and period:
            if p.expected_graduation is None:
                return None, "profile_incomplete", "활동 기간에도 재학 중인지 확인하려면 졸업 예정 시기가 필요해요."
            y, m = map(int, p.expected_graduation.split("-"))
            if period.end > date(y, m, monthrange(y, m)[1]):
                why = (
                    "지원할 때는 재학생이지만 활동 기간은 졸업 이후예요. "
                    "졸업 예정자도 참여할 수 있는지는 공고에 나와 있지 않아요."
                )
                return None, "eligibility_unclear", why
        if grad and "대학원" not in text:
            return None, "eligibility_unclear", "대학원생도 지원할 수 있는지 공고에 나와 있지 않아요."
        if p.status == "휴학" and "휴학" not in text:
            return None, "eligibility_unclear", "휴학생도 지원할 수 있는지 공고에 나와 있지 않아요."
        return True, "all_match", "공고의 지원 자격에 내 학적이 포함돼요."

    @staticmethod
    def _draft(notice: dict, elig: list[dict], p: Profile, period: Optional[Period]) -> InquiryDraft:
        me = f"{p.degree} {p.status} 중" if p.status in ("재학", "휴학") else f"{p.degree} {p.status}"
        if p.expected_graduation:
            y, m = p.expected_graduation.split("-")
            me += f"이며 {y}년 {int(m)}월 졸업 예정"
        quote = f"공고에는 「{elig[0]['text']}」로 안내되어 있습니다. " if elig else "공고에서 지원 자격을 찾지 못했습니다. "
        when = ""
        if period:
            a, b = period.start, period.end
            when = f"활동 기간({a.year}년 {a.month}월 {a.day}일 ~ {b.year}년 {b.month}월 {b.day}일)을 고려할 때 "
        return InquiryDraft(
            subject=f"[문의] {notice['title']} 지원 자격 확인",
            body=(
                f"안녕하세요. {notice['title']} 공고를 보고 문의드립니다.\n\n"
                f"저는 현재 {me}입니다. {quote}{when}저도 지원할 수 있는지 확인 부탁드립니다.\n\n"
                "감사합니다."
            ),
        )
