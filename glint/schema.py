"""공통 데이터 형식. 장부·판정 에이전트·화면이 모두 이 형식으로 주고받는다.

「GLINT 기술 구조 조정안」 4장의 인터페이스 초안을 따르고, 구현하면서 추가한 필드는
docs/장부_연동_규격.md 에 이유와 함께 적어 두었다.
"""

from __future__ import annotations

import re
from datetime import date
from enum import Enum
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Decision(str, Enum):
    NOTIFY = "NOTIFY"
    HOLD = "HOLD"
    SILENT = "SILENT"


class EventType(str, Enum):
    NEW_NOTICE = "new_notice"
    REPOST = "repost"
    CORRECTION = "correction"
    ORGANIZER_REPLY = "organizer_reply"
    PROFILE_CHANGE = "profile_change"
    DEADLINE_TICK = "deadline_tick"
    USER_ACTION = "user_action"  # 화면의 제외·복구·재시도. 예제 데이터에는 쓰지 않는다


ARRIVAL_TYPES = {EventType.NEW_NOTICE, EventType.REPOST, EventType.CORRECTION}

SourceType = Literal["notice", "faq", "organizer_reply"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Period(Strict):
    start: date
    end: date

    def overlaps(self, other: "Period") -> bool:
        return self.start <= other.end and other.start <= self.end


class Span(Strict):
    """raw_text[start:end] 로 원문을 그대로 꺼낼 수 있는 근거 구간."""

    span_id: str
    start: int
    end: int
    text: str


class Notice(Strict):
    opp_id: str
    version: int
    title: str
    host: Optional[str] = None
    category: Optional[str] = None
    source: str
    url: Optional[str] = None
    raw_text: str
    deadline: Optional[date] = None
    activity_period: Optional[Period] = None
    location: Optional[str] = None


class Profile(Strict):
    degree: Literal["학부", "석사", "박사", "석박통합"]
    status: Literal["재학", "휴학", "졸업", "수료"]
    expected_graduation: Optional[str] = Field(None, description="YYYY-MM. 미정이면 None")
    major: str = ""
    interests: list[str] = Field([], description="관심 활동 유형(공고의 category 와 같은 말)")
    topics: list[str] = Field([], description="관심 주제(예: AI, 의료). 유형이나 주제 중 하나만 맞아도 관심 공고로 본다")
    unavailable_periods: list[Period] = []
    regions: list[str] = Field([], description="비어 있으면 지역 제한 없음. '온라인' 포함 가능")
    blocked_types: list[str] = []
    # 아래 셋은 선택 입력이다. 비어 있으면 판정기는 그 조건을 충족했다고 보지 않고 사용자에게 묻는다.
    age: Optional[int] = Field(None, ge=1, le=120, description="만 나이. 모르면 None")
    residence: Optional[str] = Field(None, max_length=20, description="거주 지역(예: 서울). 국내에 살지 않으면 '해외'. 모르면 None")
    school: Optional[str] = Field(None, max_length=60, description="소속 대학 이름. 모르면 None")

    @field_validator("topics")
    @classmethod
    def _clean_topics(cls, v: list[str]) -> list[str]:
        topics = list(dict.fromkeys(t.strip() for t in v if t.strip()))
        if len(topics) > 10 or any(len(t) > 20 for t in topics):
            raise ValueError("관심 주제는 10개까지, 하나에 20자까지 적을 수 있습니다")
        return topics

    @field_validator("residence", "school")
    @classmethod
    def _blank_is_unknown(cls, v: Optional[str]) -> Optional[str]:
        return (v or "").strip() or None

    @field_validator("expected_graduation")
    @classmethod
    def _year_month(cls, v: Optional[str]) -> Optional[str]:
        if v in (None, "", "미정"):
            return None
        m = re.fullmatch(r"(\d{4})[-.](\d{1,2})", v.strip())
        if not m or not 1 <= int(m[2]) <= 12:
            raise ValueError("졸업 예정 시기는 YYYY-MM 형식이어야 합니다")
        return f"{m[1]}-{int(m[2]):02d}"


class Evidence(Strict):
    source_type: SourceType
    source_id: str = Field(description="공고는 opp_id, FAQ·회신은 doc_id")
    version: int = 1
    span_id: str
    role: Literal["eligibility", "period", "deadline", "location", "submission", "other"] = "other"
    quote: Optional[str] = Field(
        None, description="에이전트가 인용했다고 주장하는 문장. 검증을 통과하면 서버가 원문으로 덮어쓴다"
    )


class ChecklistItem(Strict):
    label: str
    evidence: Evidence


class InquiryDraft(Strict):
    subject: str
    body: str


class NextAction(Strict):
    type: Literal["checklist", "inquiry", "ask_user", "none"] = "none"
    checklist: list[ChecklistItem] = []
    draft: Optional[InquiryDraft] = None
    question: Optional[str] = Field(None, description="ask_user 일 때 사용자에게 물을 한 가지")


# 판정기가 고를 수 있는 사유. 사전 차단 사유(duplicate, stale_repost, excluded_by_user, type_blocked)는
# 서버만 기록하므로 모델의 선택지에 넣지 않는다.
ReasonCode = Literal[
    "all_match",
    "eligibility_unclear",
    "eligibility_not_stated",
    "profile_incomplete",
    "ineligible",
    "major_mismatch",
    "interest_mismatch",
    "schedule_conflict",
    "region_mismatch",
    "closed",
    "other",
]


class JudgeResult(Strict):
    """공고 하나에 대한 최종 판정. 근거는 읽기 도구가 돌려준 span_id 로만 가리킨다."""

    decision: Decision
    reason_code: ReasonCode
    reason: str
    evidence: list[Evidence] = []
    next_action: NextAction = NextAction()


class JudgeContext(Strict):
    """판정기에 넘기는 값. 원문은 넣지 않는다 - 읽기 도구로 직접 확인하게 한다."""

    opp_id: str
    version: int
    profile_version: int
    trigger: EventType
    now: str = Field(description="시연 시계의 현재 시각(ISO). 실제 시각을 쓰지 말 것")
    changes: dict[str, Any] = Field({}, description="직전 버전과 달라진 주요 항목")


class Event(Strict):
    event_id: str
    type: EventType
    at: str = Field(description="시연 시계 기준 시각. ISO 8601, 예: 2026-12-14T09:00")
    payload: dict[str, Any] = {}


class NoticePayload(Strict):
    """new_notice / repost / correction 공통. 세 유형의 payload 형식은 같다."""

    title: str
    raw_text: str
    source: str
    host: Optional[str] = None
    category: Optional[str] = None
    url: Optional[str] = None
    deadline: Optional[date] = None
    activity_period: Optional[Period] = None
    location: Optional[str] = None
    faq_text: Optional[str] = None


class ReplyPayload(Strict):
    in_reply_to: str = Field(description="문의한 공고가 처음 도착한 event_id")
    raw_text: str
    requires_approval: bool = True
