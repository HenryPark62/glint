"""캘린더 파일(.ics) 만들기. 모델을 부르지 않는다."""
import re
from datetime import date, datetime, timezone

from glint.ics import calendar, deadline_time, events, filename_header
from glint.schema import Notice, Period

STAMP = datetime(2026, 12, 17, 14, 0, tzinfo=timezone.utc)


def _notice(**kw):
    base = dict(opp_id="OPP-001", version=1, title="2027 캠퍼스 AI 해커톤, 겨울; 본선", host="가상대학교", source="학교 공지",
                raw_text="접수 마감: 2026-12-28 18:00\n대회 기간: 2027년 1월 9일 ~ 10일", deadline=date(2026, 12, 28),
                activity_period=Period(start=date(2027, 1, 9), end=date(2027, 1, 10)), location="서울")
    return Notice(**{**base, **kw})


def unfold(text):
    """RFC 5545 줄 접기를 푼다. 접힌 줄은 CRLF 뒤에 공백 하나로 이어진다."""
    assert "\n" not in text.replace("\r\n", ""), "줄 끝은 CRLF 여야 한다"
    return text.replace("\r\n ", "").split("\r\n")[:-1]


def test_deadline_time_from_the_deadline_line():
    assert deadline_time("접수 마감: 2027-01-29 18:00") == "18:00"
    assert deadline_time("~ 2026년 12월 17일(목) 23:59까지") == "23:59"
    assert deadline_time("마감: 12월 28일 18시까지") == "18:00"
    assert deadline_time("접수 마감: 2026-12-31\n활동 시간: 하루 2시간") is None


def test_calendar_file_is_well_formed():
    text = calendar(events(_notice(), "NOTIFY", "지원할 수 있어요.", ["12월 28일 마감 전에 신청하기"], "https://example.org/apply",
                           stamp=STAMP))
    assert all(len(line.encode("utf-8")) <= 75 for line in text.split("\r\n"))
    lines = unfold(text)
    assert lines[0] == "BEGIN:VCALENDAR" and lines[-1] == "END:VCALENDAR"
    assert all(re.match(r"^[A-Z-]+(;[^:]+)?:", x) for x in lines), [x for x in lines if not re.match(r"^[A-Z-]+(;[^:]+)?:", x)]
    stack = []
    for x in lines:
        if x.startswith("BEGIN:"):
            stack.append(x[6:])
        elif x.startswith("END:"):
            assert stack.pop() == x[4:]
    assert not stack
    assert lines.count("BEGIN:VEVENT") == 2 and lines.count("BEGIN:VALARM") == 2
    assert "SUMMARY:[마감 18:00] 2027 캠퍼스 AI 해커톤\\, 겨울\\; 본선" in lines
    assert "DTSTART;VALUE=DATE:20261228" in lines and "DTEND;VALUE=DATE:20261229" in lines
    assert "DTSTART;VALUE=DATE:20270109" in lines and "DTEND;VALUE=DATE:20270111" in lines  # 끝날은 다음 날 0시까지
    desc = next(x for x in lines if x.startswith("DESCRIPTION:Glimy 판단"))
    assert "알림 · 지원할 수 있어요" in desc and "- 12월 28일 마감 전에 신청하기" in desc and "신청: https://example.org/apply" in desc
    assert "URL:https://example.org/apply" in lines and "LOCATION:서울" in lines


def test_same_notice_keeps_the_same_ids_so_saving_again_updates_it():
    a = [x for x in unfold(calendar(events(_notice(), "NOTIFY", "", stamp=STAMP))) if x.startswith("UID:")]
    b = [x for x in unfold(calendar(events(_notice(opp_id="OPP-009", version=2), "HOLD", "", stamp=STAMP))) if x.startswith("UID:")]
    c = [x for x in unfold(calendar(events(_notice(title="다른 해커톤"), "NOTIFY", "", stamp=STAMP))) if x.startswith("UID:")]
    assert a == b and a != c and len(set(a)) == 2


def test_only_the_dates_that_exist_and_other_sites_dates_are_noted():
    text = calendar(events(_notice(activity_period=None, raw_text="접수 마감: 2026-12-28"), "HOLD", "확인이 필요해요.",
                           other_dates=[{"source": "더팀스", "date": "2026-12-30", "kept": "2026-12-28"}], stamp=STAMP))
    lines = unfold(text)
    assert lines.count("BEGIN:VEVENT") == 1
    assert "SUMMARY:[마감] 2027 캠퍼스 AI 해커톤\\, 겨울\\; 본선" in lines
    desc = next(x for x in lines if x.startswith("DESCRIPTION:"))
    assert "자격 확인 필요" in desc and "더팀스에는 마감일이 12월 30일로 적혀 있어요" in desc
    assert events(_notice(deadline=None, activity_period=None), "NOTIFY", "", stamp=STAMP) == []


def test_download_name_keeps_korean_and_drops_path_characters():
    h = filename_header('봄날엔 / "공모전"?')
    assert h.startswith('attachment; filename="glimy.ics"; filename*=UTF-8\'\'')
    assert "%2F" not in h and "%22" not in h and h.endswith(".ics")
