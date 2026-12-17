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

# 게시처마다 제목을 다르게 붙인 같은 활동을 알아볼 때 쓰는 낱말들.
# _STOP 은 어느 공고에나 붙는 말이라 버리고, _KIND 는 활동 형태라 겹쳐도 같은 활동이라는 증거가 되지 않는다.
_STOP = {
    "모집", "참가자", "참여자", "참가", "참여", "안내", "공고", "신청", "접수", "대외활동", "상금", "총상금", "만원",
    "개최", "전국", "대국민", "대학생", "청년", "ai", "sw", "with", "the", "and", "of", "for", "in", "on",
}
_KIND = {
    "공모전", "공모", "경진대회", "대회", "경연", "해커톤", "아이디어톤", "챌린지", "프로그램", "캠프", "부트캠프",
    "오디션", "서포터즈", "기자단", "크리에이터", "인턴", "인턴십", "페스티벌", "페스타", "contest", "challenge",
    "hackathon", "competition", "award", "awards",
}
# 대상이 다르게 적힌 두 글은 부문이 나뉜 별개 공고일 수 있다
_AUDIENCE = re.compile(r"초등|중학|고등|청소년|대학원|대학생|일반인|직장인|시니어")
# 마감일을 일부러 바꿨다고 밝히는 말. '변경될 수 있습니다' 같은 상투 문구는 뺀다
_ANNOUNCED = re.compile(r"연장|변경|정정|수정|연기|재공지|앞당")
_BOILERPLATE = re.compile(r"(?:변경|수정|연장|연기)\s*(?:될|할)\s*수")

# 영어 표기와 한글 표기(HAIRSTRO · 헤어스트로)를 견주기 위한 자음 뼈대. 같은 소리 무리는 같은 글자로 묶는다
_LATIN2 = {"ch": "C", "sh": "S", "ph": "P", "th": "T", "ng": "N", "ck": "K"}
_LATIN1 = {**dict.fromkeys("bpfv", "P"), **dict.fromkeys("cgkq", "K"), **dict.fromkeys("dt", "T"),
           **dict.fromkeys("szx", "S"), "j": "J", "n": "N", "m": "M", **dict.fromkeys("lr", "R"), "h": "H"}
_CHO = "KKNTTRMPPSSXJJCKTPH"  # 초성 19자: ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ (ㅇ 은 X = 소리 없음)
_JONG = ["", "K", "K", "K", "N", "N", "N", "T", "R", "R", "R", "R", "R", "R", "R", "R", "M", "P", "P", "T", "T", "N",
         "T", "T", "K", "T", "P", "T"]  # 종성 28자(없음 포함). ㅇ 받침은 N(ng)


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
        return _by_words(new, old, a, b)
    strong = (
        a.host is not None
        and a.host == b.host
        and new.deadline is not None
        and new.deadline == old.deadline
        and new.activity_period is not None
        and new.activity_period == old.activity_period
    )
    return "same" if strong else "candidate"


def _skeleton(word: str) -> str:
    """낱말의 자음 뼈대. 영어는 모음을 빼고, 한글은 초성·종성만 남긴다. 같은 글자가 이어지면 하나로 줄인다."""
    out = []
    if re.fullmatch(r"[a-z]+", word):
        w = re.sub(r"r(?![aeiouy])", "", word)  # 모음 뒤 r 은 한글 표기에서 소리 나지 않는다(hair → 헤어)
        i = 0
        while i < len(w):
            if w[i:i + 2] in _LATIN2:
                out.append(_LATIN2[w[i:i + 2]])
                i += 2
            else:
                out.append(_LATIN1.get(w[i], ""))
                i += 1
    else:
        for ch in word:
            code = ord(ch) - 0xAC00
            if not 0 <= code < 11172:
                return ""
            out.append(_CHO[code // 588].replace("X", "") + _JONG[code % 28])
    return re.sub(r"(.)\1+", r"\1", "".join(out))


def title_words(title: str, host: Optional[str]) -> set[str]:
    """제목에서 활동을 가리키는 낱말. 괄호 안의 말도 쓴다(링커리어는 활동명을 괄호에 넣기도 한다).

    연도·회차·숫자, 어느 공고에나 붙는 말, 주최 기관 이름은 뺀다. 주최가 같다는 것은 따로 본다.
    """
    t = unicodedata.normalize("NFKC", title).lower()
    t = re.sub(r"20\d{2}\s*(?:학년도|년도|년)?|제?\s*\d+\s*(?:회|기|차)(?![가-힣])|\d+", " ", t)
    h = re.sub(r"[^\w]", "", _HOST_NOISE.sub("", squash(host or ""))).lower()
    words = set()
    for w in re.findall(r"[a-z]+|[가-힣]+", t):
        # 붙여 쓴 활동 형태(캐릭터공모전, 참가자모집)는 떼어 낸다
        for k in sorted(_KIND | _STOP, key=len, reverse=True):
            if len(w) > len(k) + 1 and w.endswith(k):
                words.add(k) if k in _KIND else None
                w = w[: -len(k)]
                break
        if len(w) < 2 or w in _STOP or (len(h) >= 2 and (w in h or h in w)):
            continue
        words.add(w)
    return words


def _alike(x: str, y: str) -> bool:
    if x == y:
        return True
    short, long_ = sorted((x, y), key=len)
    if len(short) >= 2 and short not in _KIND and short in long_:
        return True
    # 한쪽은 영어, 한쪽은 한글일 때만 소리로 견준다. 뼈대가 짧으면 우연히 같을 수 있어 4자 이상만 본다
    if bool(re.fullmatch(r"[a-z]+", x)) != bool(re.fullmatch(r"[a-z]+", y)):
        sx, sy = _skeleton(x), _skeleton(y)
        return len(sx) >= 4 and sx == sy
    return False


def _same_host(a: Optional[str], b: Optional[str]) -> bool:
    return a is not None and b is not None and (a == b or (min(len(a), len(b)) >= 2 and (a in b or b in a)))


def _by_words(new: Notice, old: Notice, a: ActivityKey, b: ActivityKey) -> Literal["same", "candidate", "different"]:
    """제목이 게시처마다 다른 같은 활동(홍보 문구를 붙이거나, 줄이거나, 영어로 쓴 것)을 알아본다.

    주최와 마감일이 같고, 활동 형태가 아닌 고유한 낱말이 충분히 겹칠 때만 same 이다.
    고유한 낱말이 하나만 겹치면, 짧은 쪽 제목의 고유한 낱말이 모두 겹칠 때만 충분하다고 본다
    (「데이터 분석 공모전」과 「데이터 시각화 공모전」은 부문이 다른 별개 공고일 수 있다).
    """
    wa, wb = title_words(new.title, a.host), title_words(old.title, b.host)
    small, big = (wa, wb) if len(wa) <= len(wb) else (wb, wa)
    shared = {x for x in small if any(_alike(x, y) for y in big)}
    core = shared - _KIND
    if not core:
        return "different"
    ta, tb = set(_AUDIENCE.findall(new.title)), set(_AUDIENCE.findall(old.title))
    if ta and tb and ta != tb:
        return "different"
    content = small - _KIND
    strong = len(core) >= 2 or (len(core) == len(content) and len(content) >= 1)
    host_ok = _same_host(a.host, b.host)
    date_ok = new.deadline is not None and new.deadline == old.deadline
    if host_ok and date_ok and strong and not _conflict(new.activity_period, old.activity_period):
        return "same"
    # 확신이 없으면 합치지 않고 '비슷한 공고'로만 알린다(다른 게시처에 바뀐 마감일로 올라온 글일 수 있다).
    # 주최가 다르면 고유한 낱말이 둘 이상 겹쳐야 한다
    if (host_ok and (date_ok or strong)) or (date_ok and len(core) >= 2):
        return "candidate"
    return "different"


def announces_change(title: str, spans: list[Span]) -> bool:
    """글이 마감일을 바꿨다고 스스로 밝히는지. 제목이나 마감·기간을 적은 줄에 '연장·변경·정정'이 있으면 그렇다."""
    if _ANNOUNCED.search(title):
        return True
    for s in spans:
        if re.search(r"마감|접수|기한|기간|까지", s.text) and _ANNOUNCED.search(s.text) and not _BOILERPLATE.search(s.text):
            return True
    return False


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
