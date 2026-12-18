"""공고를 캘린더 파일(iCalendar, RFC 5545)로 만든다. 모델을 부르지 않는다.

마감일은 하루 종일 일정 하나로, 활동 기간은 기간 일정 하나로 넣는다. 원문에 마감 시각이 있으면 제목에 적는다.
시각을 일정 시각으로 쓰지 않는 것은, 원문의 시각이 어느 시간대인지 늘 분명하지는 않아서다.
"""

from __future__ import annotations

import hashlib
import re
from datetime import date, datetime, timedelta, timezone
from typing import Iterable, Optional
from urllib.parse import quote

from .schema import Notice

PRODID = "-//GLINT//Glimy//KO"
LABEL = {"NOTIFY": "알림 · 지원할 수 있어요", "HOLD": "자격 확인 필요 · 지원 자격을 확인해 보세요"}

_DUE_LINE = re.compile(r"마감|까지|접수|제출|기한|deadline", re.I)
_TIME = re.compile(r"(\d{1,2})\s*:\s*(\d{2})|(\d{1,2})\s*시(?![간작대])")


def deadline_time(raw_text: str) -> Optional[str]:
    """마감을 적은 줄의 시각. 「접수 마감: 2027-01-29 18:00」 → '18:00'. 없으면 None."""
    for line in raw_text.splitlines():
        if not (_DUE_LINE.search(line) and re.search(r"\d", line)):
            continue
        m = _TIME.search(line)
        if m:
            h, mi = int(m[1] or m[3]), int(m[2] or 0)
            if 0 <= h <= 24 and 0 <= mi < 60:
                return f"{h:02d}:{mi:02d}"
    return None


def _esc(text: str) -> str:
    return (text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
            .replace("\r\n", "\n").replace("\r", "\n").replace("\n", "\\n"))


def _fold(line: str) -> str:
    """한 줄은 75바이트까지. 넘으면 다음 줄을 공백으로 시작해 잇는다. 한글이 바이트 중간에서 잘리지 않게 글자 단위로 자른다."""
    out, cur = [], ""
    for ch in line:
        if len((cur + ch).encode("utf-8")) > 75:
            out.append(cur)
            cur = " " + ch
        else:
            cur += ch
    out.append(cur)
    return "\r\n".join(out)


def _day(d: date) -> str:
    return d.strftime("%Y%m%d")


def _md(d: date) -> str:
    return f"{d.month}월 {d.day}일"


def _uid(n: Notice, what: str) -> str:
    # 같은 공고를 다시 넣으면 새 일정이 아니라 같은 일정으로 바뀌도록 제목과 주최로 고정한다
    key = hashlib.sha1(f"{n.title}|{n.host or ''}".encode("utf-8")).hexdigest()[:16]
    return f"{key}-{what}@glimy"


def _alarm(trigger: str, text: str) -> list[str]:
    return ["BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{_esc(text)}", f"TRIGGER:{trigger}", "END:VALARM"]


def events(
    n: Notice,
    decision: str,
    reason: str,
    checklist: Iterable[str] = (),
    url: Optional[str] = None,
    other_dates: Iterable[dict] = (),
    stamp: Optional[datetime] = None,
) -> list[str]:
    """공고 하나의 VEVENT 줄들. 날짜가 없으면 빈 목록."""
    stamp = (stamp or datetime.now(timezone.utc)).astimezone(timezone.utc)
    note = [f"Glimy 판단: {LABEL.get(decision, decision)}", reason]
    t = deadline_time(n.raw_text)
    if t and n.deadline:
        note.append(f"마감 시각: {t} (공고 원문 기준)")
    for d in other_dates:
        note.append(f"{d['source']}에는 마감일이 {_md(date.fromisoformat(d['date']))}로 적혀 있어요. 더 이른 날짜로 넣었어요.")
    items = [x for x in checklist if x]
    if items:
        note += ["", "준비 목록", *[f"- {x}" for x in items]]
    if n.host:
        note.append(f"주최: {n.host}")
    if url:
        note.append(f"신청: {url}")
    note += ["", "Glimy가 공고 원문에서 옮긴 일정이에요. 지원 전에 공식 공고를 한 번 더 확인해 주세요."]
    desc = "\n".join(x for x in note if x is not None)

    common = [f"DTSTAMP:{stamp.strftime('%Y%m%dT%H%M%SZ')}", f"DESCRIPTION:{_esc(desc)}"]
    if url:
        common.append(f"URL:{url}")
    out: list[str] = []
    if n.deadline:
        head = f"[마감 {t}]" if t else "[마감]"
        out += [
            "BEGIN:VEVENT", f"UID:{_uid(n, 'deadline')}", *common,
            f"SUMMARY:{_esc(head + ' ' + n.title)}",
            f"DTSTART;VALUE=DATE:{_day(n.deadline)}", f"DTEND;VALUE=DATE:{_day(n.deadline + timedelta(days=1))}",
            "TRANSP:TRANSPARENT",
            # 하루 종일 일정은 그날 0시가 기준이다. 3일 전 오전 9시와 전날 오전 9시에 알린다
            *_alarm("-P2DT15H", f"3일 뒤 마감: {n.title}"), *_alarm("-PT15H", f"내일 마감: {n.title}"),
            "END:VEVENT",
        ]
    p = n.activity_period
    if p:
        out += [
            "BEGIN:VEVENT", f"UID:{_uid(n, 'activity')}", *common,
            f"SUMMARY:{_esc(n.title + ' (활동 기간)')}",
            f"DTSTART;VALUE=DATE:{_day(p.start)}", f"DTEND;VALUE=DATE:{_day(p.end + timedelta(days=1))}",
            *([f"LOCATION:{_esc(n.location)}"] if n.location else []),
            "END:VEVENT",
        ]
    return out


def calendar(vevents: list[str]) -> str:
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", f"PRODID:{PRODID}", "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
             "X-WR-CALNAME:Glimy", *vevents, "END:VCALENDAR"]
    return "\r\n".join(_fold(x) for x in lines) + "\r\n"


def filename_header(name: str) -> str:
    """Content-Disposition. 옛 브라우저용 영문 이름과, 한글 제목을 담은 filename* 를 함께 준다."""
    safe = re.sub(r'[\\/:*?"<>|\r\n]+', " ", name).strip()[:60] or "glimy"
    return f"attachment; filename=\"glimy.ics\"; filename*=UTF-8''{quote(safe + '.ics')}"
