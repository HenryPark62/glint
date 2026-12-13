"""활동 단위 중복 판별과 주요 변경 감지. LLM을 부르지 않는다."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Any, Literal, Optional

from .normalize import eligibility_signature, eligibility_spans, squash
from .schema import Notice, Span

_NOISE = re.compile(
    r"\d+차모집|참가자|참여자|참가팀|지원자|참가|모집|공고|안내|추가|연장|정정|수정|재공지|필독|접수|신청|개최|마감임박|d-\d+"
)
_HOST_NOISE = re.compile(r"주식회사|재단법인|사단법인|\(주\)|\(재\)|\(사\)|㈜")


@dataclass(frozen=True)
class ActivityKey:
    """주최 기관 · 정규화된 활동명 · 개최 연도 · 회차. 마감일은 넣지 않는다."""

    host: Optional[str]
    name: str
    year: Optional[int]
    round: Optional[int]

    def __str__(self) -> str:
        return "|".join(str(v) if v is not None else "-" for v in (self.host, self.name, self.year, self.round))


def activity_key(title: str, host: Optional[str]) -> ActivityKey:
    t = unicodedata.normalize("NFKC", title).lower()
    t = re.sub(r"\[[^\]]*\]|【[^】]*】|\(?~\s*\d{1,2}\s*[./월]\s*\d{1,2}일?(?:까지)?\)?", " ", t)
    year = re.search(r"(20\d{2})\s*(?:학년도|년도|년)?", t)
    if year:
        t = t.replace(year[0], " ")
    rnd = re.search(r"제?\s*(\d+)\s*(?:회|기)(?![가-힣])", t)
    if rnd:
        t = t.replace(rnd[0], " ")
    name = _NOISE.sub("", re.sub(r"\s+", "", t))
    name = re.sub(r"[^\w]|_", "", name)
    h = None
    if host:
        h = re.sub(r"[^\w]", "", _HOST_NOISE.sub("", squash(host))).lower() or None
    return ActivityKey(h, name, int(year[1]) if year else None, int(rnd[1]) if rnd else None)


def _conflict(a: Any, b: Any) -> bool:
    return a is not None and b is not None and a != b


def _same_date(a: Notice, b: Notice) -> bool:
    return (a.deadline is not None and a.deadline == b.deadline) or (
        a.activity_period is not None and a.activity_period == b.activity_period
    )


def match_activity(new: Notice, old: Notice) -> Literal["same", "candidate", "different"]:
    """같은 활동이면 same, 비슷하지만 확신할 수 없으면 candidate.

    candidate 는 합치지 않는다. 잘못 합치면 공고 하나가 조용히 사라지지만,
    따로 두면 한 번 더 보일 뿐이기 때문이다.
    """
    a, b = activity_key(new.title, new.host), activity_key(old.title, old.host)
    if not a.name or not b.name or _conflict(a.year, b.year) or _conflict(a.round, b.round):
        return "different"
    if a.name == b.name:
        # 주최·연도·회차까지 모두 같으면 확정, 한쪽에 빠졌거나 주최 표기가 다르면 날짜로 보조 확인
        return "same" if a == b or _same_date(new, old) else "candidate"
    similar = a.name in b.name or b.name in a.name or SequenceMatcher(None, a.name, b.name).ratio() >= 0.8
    if not similar:
        return "different"
    strong = (
        a.host is not None
        and a.host == b.host
        and new.deadline is not None
        and new.deadline == old.deadline
        and new.activity_period is not None
        and new.activity_period == old.activity_period
    )
    return "same" if strong else "candidate"


def _loc(text: str) -> str:
    return re.sub(r"[^\w]", "", squash(text))


def _eligibility_changed(old_spans: list[Span], new_spans: list[Span], same_source: bool) -> bool:
    old, new = eligibility_signature(old_spans), eligibility_signature(new_spans)
    if not new:
        return False
    if same_source or not old:
        return old != new
    # 다른 경로의 글은 원문을 줄여 옮긴 경우가 많다. 빠진 내용은 무시하고, 새로 생긴 조건만 변경으로 본다.
    # '대학생'은 이미 더 구체적인 조건이 있으면 새 정보가 아니다.
    return bool(new - old - {("대학생", False)})


def detect_changes(
    old: Notice, old_spans: list[Span], new: Notice, new_spans: list[Span], same_source: bool
) -> dict[str, dict]:
    """마감일·활동 일정·장소·지원 자격 중 달라진 것만 돌려준다.

    새 글에 해당 항목이 아예 없으면 '변경'이 아니라 '언급 없음'이므로 무시한다.
    """
    changes: dict[str, dict] = {}
    if _conflict(old.deadline, new.deadline):
        changes["deadline"] = {"old": old.deadline.isoformat(), "new": new.deadline.isoformat()}
    if _conflict(old.activity_period, new.activity_period):
        changes["activity_period"] = {
            "old": f"{old.activity_period.start} ~ {old.activity_period.end}",
            "new": f"{new.activity_period.start} ~ {new.activity_period.end}",
        }
    if old.location and new.location:
        a, b = _loc(old.location), _loc(new.location)
        if a not in b and b not in a:
            changes["location"] = {"old": old.location, "new": new.location}
    if _eligibility_changed(old_spans, new_spans, same_source):
        changes["eligibility"] = {
            "old": " / ".join(s.text for s in eligibility_spans(old_spans)),
            "new": " / ".join(s.text for s in eligibility_spans(new_spans)),
        }
    return changes
