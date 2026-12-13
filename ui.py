"""화면 조각. 데이터를 받아 HTML 문자열만 만들며, 장부나 Streamlit 을 건드리지 않는다.

공고·회신은 외부에서 온 글이므로 화면에 넣는 모든 값은 escape 를 거친다. 모양은 static/glint.css 에 있다.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from html import escape as _escape
from typing import Optional

from glint.schema import Notice, Profile, Span

DECISION = {"NOTIFY": "알림", "HOLD": "보류", "SILENT": "침묵", "FAILED": "확인 불가"}
REASON = {
    "duplicate": "중복 공고",
    "stale_repost": "정정 전 내용",
    "excluded_by_user": "내가 제외함",
    "type_blocked": "추천 끈 유형",
    "ineligible": "자격 미충족",
    "major_mismatch": "전공 불일치",
    "interest_mismatch": "관심 없는 유형",
    "schedule_conflict": "일정 충돌",
    "region_mismatch": "지역 밖",
    "closed": "마감됨",
}
FIELD = {"deadline": "마감일", "activity_period": "활동 일정", "location": "장소", "eligibility": "지원 자격"}
SOURCE = {
    "notice": "공고 원문",
    "faq": "FAQ",
    "organizer_reply": "주최 측 회신<small>시뮬레이션</small>",
}
ACTION = {
    "approve": "문의 발송을 승인함 (시뮬레이션)",
    "reject": "문의를 보내지 않기로 함",
    "exclude_once": "이번 활동을 제외함",
    "restore": "제외를 취소함",
    "rejudge": "다시 판정을 요청함",
    "block_type": "이 유형 추천을 끔",
}

def e(value: object) -> str:
    return _escape(str(value))


def mark(decision: Optional[str], size: int = 14) -> str:
    """판단을 나타내는 기호. 꽉 찬 별 = 알림, 빈 별 = 보류, 점 = 침묵.

    st.html 이 svg 태그를 걸러 내므로 모양은 glint.css 의 마스크로 그린다.
    """
    return f'<i class="g-mark m-{decision or "FAILED"}" style="width:{size}px;height:{size}px"></i>'


def chip(decision: Optional[str], label: Optional[str] = None) -> str:
    d = decision or "FAILED"
    return f'<span class="g-state {d}">{mark(d)}{e(label or DECISION[d])}</span>'


def korean_date(d: date) -> str:
    return f"{d.month}월 {d.day}일({'월화수목금토일'[d.weekday()]})"


def korean_dates(text: str) -> str:
    """설명 문장 속 2026-12-22 를 읽기 쉬운 날짜로. 원문 인용에는 쓰지 않는다."""
    return re.sub(r"\d{4}-\d{2}-\d{2}", lambda m: f"{int(m[0][5:7])}월 {int(m[0][8:])}일", text)


def describe(p: Profile) -> str:
    when = "졸업 예정 시기 미정"
    if p.expected_graduation:
        y, m = p.expected_graduation.split("-")
        when = f"{y}년 {int(m)}월 졸업 예정"
    return " · ".join(x for x in (p.degree, p.status, when, p.major) if x)


def week(arrivals: list[dict]) -> str:
    """이번 주 요약. 도착한 글 하나가 기호 하나이며 왼쪽이 먼저 온 글이다."""
    if not arrivals:
        return (
            '<section class="g-week"><h1>이번 주에 도착한 공고가 아직 없습니다.</h1>'
            '<p class="g-legend">공고가 도착하면 여기에 하나씩 표시됩니다.</p></section>'
        )
    kinds = [a["decision"] or "FAILED" for a in arrivals]
    count = {k: kinds.count(k) for k in DECISION}
    shown = len(kinds) - count["SILENT"]
    if shown:
        head = f"이번 주 공고 {len(kinds)}건 중 <b>{shown}건</b>만 보여 드렸습니다."
    else:
        head = f"이번 주 공고 {len(kinds)}건은 모두 조용히 넘겼습니다."
    sky = "".join(
        f'<span class="{k}{" last" if i == len(kinds) - 1 else ""}" '
        f'title="{e(a["title"])} ({DECISION[k]}{", " + REASON[a["reason_code"]] if a["reason_code"] in REASON else ""})">'
        f'{mark(k, {"NOTIFY": 26, "HOLD": 22}.get(k, 14))}</span>'
        for i, (a, k) in enumerate(zip(arrivals, kinds))
    )
    legend = "".join(
        f"<span>{mark(k, 12)}{DECISION[k]} <b>{count[k]}건</b></span>" for k in DECISION if k != "FAILED" or count[k]
    )
    return f'<section class="g-week"><h1>{head}</h1><div class="g-sky">{sky}</div><p class="g-legend">{legend}</p></section>'


def card_head(n: Notice, j: dict, changes: dict, today: date, sources: list[str], reminded: bool) -> str:
    confirmed = any(ev["source_type"] != "notice" for ev in j["evidence"])
    label = {
        "NOTIFY": "지원 자격 확인됨" if confirmed else "추천",
        "HOLD": "지원 자격 확인 필요",
        "SILENT": "지원할 수 없게 됨",
        None: "확인 불가",
    }[j["decision"]]
    moved = ""
    if j["previous_decision"] and j["previous_decision"] != j["decision"]:
        moved = f'<span class="g-moved">{DECISION[j["previous_decision"]]}에서 바뀜</span>'

    if n.deadline is None:
        due = '<span class="g-due">마감일 확인 필요</span>'
    else:
        left = (n.deadline - today).days
        d_day = "오늘 마감" if left == 0 else f"D-{left}"
        due = f'<span class="g-due{" soon" if reminded or left <= 3 else ""}"><b>{d_day}</b>{korean_date(n.deadline)}</span>'

    meta = " · ".join(e(x) for x in (n.host, n.category, n.location) if x)
    if len(sources) > 1:
        where = ", ".join(dict.fromkeys(sources))
        meta += f"<br>{e(where)}에서 받은 글 {len(sources)}건을 하나로 묶었습니다."
    changed = "".join(
        f'<p class="g-change">{FIELD[k]} 변경<s>{e(korean_dates(c["old"]))}</s>→ <b>{e(korean_dates(c["new"]))}</b></p>'
        for k, c in changes.items()
        if c["old"] and k != "eligibility"
    )
    return (
        f'<div class="g-head">{chip(j["decision"], label)}{moved}{due}</div>'
        f'<h2 class="g-title">{e(n.title)}</h2><p class="g-meta">{meta}</p>{changed}'
        f'<p class="g-reason">{e(korean_dates(j["reason"]))}</p>'
    )


def proof(evidence: list[dict], me: Optional[str] = None) -> str:
    """판단 근거 대조표: 출처별 원문 인용과 내 학적을 나란히 둔다."""
    rows = ""
    for source, label in SOURCE.items():
        quotes = [ev["quote"] for ev in evidence if ev["source_type"] == source]
        if quotes:
            rows += f'<dt>{label}</dt><dd class="q">' + "".join(f"<p>{e(q)}</p>" for q in quotes) + "</dd>"
    if me:
        rows += f"<dt>내 학적</dt><dd>{e(me)}</dd>"
    return f'<dl class="g-proof">{rows}</dl>' if rows else ""


def note(text: str) -> str:
    return f'<p class="g-note">{e(text)}</p>'


def checklist(items: list[dict]) -> str:
    rows = "".join(f'<li>{e(korean_dates(i["label"]))}<p>“{e(i["evidence"]["quote"])}”</p></li>' for i in items)
    return f'<h3 class="g-sub">준비 목록</h3><ul class="g-todo">{rows}</ul>'


def original(n: Notice, spans: list[Span], used: set[str]) -> str:
    """공고 원문. 판단에 쓰인 문장만 색칠한다."""
    body, pos = "", 0
    for s in spans:
        piece = e(s.text)
        body += e(n.raw_text[pos : s.start]) + (f"<mark>{piece}</mark>" if s.span_id in used else piece)
        pos = s.end
    body += e(n.raw_text[pos:])
    hint = "색칠한 문장을 근거로 판단했습니다." if used else ""
    version = f"{n.version - 1}번 정정된 " if n.version > 1 else ""
    return (
        f'<h3 class="g-sub">{version}공고 원문</h3><p class="g-meta">{e(n.source)}에서 받음. {hint}</p>'
        f'<div class="g-raw">{body}</div>'
    )


def timeline(rows: list[dict]) -> str:
    out = ""
    for r in rows:
        if r["kind"] == "notice":
            if r["code"] == 1:
                text = f'{e(r["text"])}에서 공고 도착'
            else:
                what = ", ".join(FIELD[k] for k in r["detail"])
                text = f'{e(r["text"])}에서 바뀐 내용 도착 ({what})'
        elif r["kind"] == "repost":
            text = f'{e(r["text"])}에서 같은 공고가 다시 도착, 알리지 않음'
        elif r["kind"] == "judgment":
            text = f'{chip(r["code"])} {e(korean_dates(r["text"]))}'
        else:
            text = ACTION[r["code"]]
        at = datetime.fromisoformat(r["at"])
        out += f"<li><time>{at.month}월 {at.day}일 {at:%H:%M}</time><span>{text}</span></li>"
    return f'<h3 class="g-sub">처리 이력</h3><ul class="g-log">{out}</ul>'


def silent_row(r: dict) -> str:
    extra = ""
    if not r["affects_state"]:
        extra = f'<p>원래 공고: {e(r["original"])}</p>'
    elif r["evidence"]:
        extra = f'<p>“{e(r["evidence"][0]["quote"])}”</p>'
    return f'<div class="g-row"><b>{e(r["title"])}</b><p>{e(korean_dates(r["reason"]))}</p>{extra}</div>'


def silent_why(r: dict) -> str:
    return f'<span class="g-why">{mark("SILENT", 12)}{e(REASON.get(r["reason_code"], "기타"))}</span>'


def profile_diff(moved: list[tuple[str, str, str]]) -> str:
    if not moved:
        return '<div class="g-diff"><h3>프로필을 저장했습니다. 판단이 바뀐 공고는 없습니다.</h3></div>'
    rows = "".join(
        f'<p><span class="name">{e(title)}</span>{chip(before)} → {chip(after)}</p>' for title, before, after in moved
    )
    return f'<div class="g-diff"><h3>프로필을 저장했고, 공고 {len(moved)}건의 판단이 바뀌었습니다.</h3>{rows}</div>'
