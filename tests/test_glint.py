import json
import sqlite3
import unicodedata
from datetime import date

import pytest

from glint.dedup import match_activity
from glint.evaluate import check_data, evaluate
from glint.judge import JudgeRun
from glint.judge.stub import RuleStubJudge, mentions
from glint.ledger import Ledger, LedgerReader
from glint.normalize import clean_text, extract_deadline, extract_host, extract_period, make_spans, ro
from glint.pipeline import MAX_ATTEMPTS, NotReady
from glint.replay import DATASETS, FIELD_EVENTS, FIELD_PROFILE, MALANXIN_EVENTS, SAMPLE_EVENTS, SAMPLE_PROFILE, Replayer, load_events, load_profile
from glint.scenarios import run_followups, run_scenarios
from glint.schema import Event, Notice, NoticePayload, Period, Profile

REF = date(2026, 12, 14)


@pytest.fixture
def make(tmp_path):
    """이벤트 목록과 판정기로 재생기를 만든다."""
    opened = []

    def _make(events=None, judge=None, **profile):
        path = SAMPLE_EVENTS
        if events is not None:
            path = tmp_path / f"events{len(opened)}.jsonl"
            path.write_text("\n".join(json.dumps(e, ensure_ascii=False) for e in events), encoding="utf-8")
        db = Ledger(tmp_path / f"ledger{len(opened)}.db")
        opened.append(db)
        r = Replayer(db, judge or RuleStubJudge())
        r.reset(path, load_profile(SAMPLE_PROFILE).model_copy(update=profile))
        return r

    yield _make
    for db in opened:
        db.close()


def notice_event(eid, elig="지원 자격: 국내 대학생 (졸업 예정자 포함)", deadline="2026년 12월 28일", source="학교 공지",
                 title="2027 테스트 해커톤", at="2026-12-14T09:00", category="해커톤", extra="", type_="new_notice"):
    raw = f"{title}\n{elig}\n접수 마감: {deadline}\n대회 기간: 2027년 1월 9일 ~ 10일\n장소: 서울\n제출 서류: 참가 신청서\n{extra}"
    return {"event_id": eid, "type": type_, "at": at,
            "payload": {"title": title, "host": "가상대", "category": category, "source": source, "raw_text": raw}}


def play_all(r):
    return list(r.play())


def judgment(r, event_id):
    return r.db.one("SELECT * FROM judgments WHERE event_id=? ORDER BY judgment_id DESC LIMIT 1", event_id)


# --- 정규화 ---------------------------------------------------------------------


def test_spans_point_at_exact_source_text():
    raw = clean_text(unicodedata.normalize("NFD", "★ 모집 ★\r\n\r\n  대상: 재학생 입니다. 마감은 2026. 12. 28. 입니다!  문의 주세요 🔥\r\n---\r\n장소: 서울"))
    spans = make_spans(raw)
    assert [s.text for s in spans] == [
        "★ 모집 ★", "대상: 재학생 입니다.", "마감은 2026. 12. 28. 입니다!", "문의 주세요 🔥", "장소: 서울",
    ]
    assert all(raw[s.start:s.end] == s.text for s in spans)


@pytest.mark.parametrize("text, expected", [
    ("접수 마감: 2026년 12월 28일 18:00", date(2026, 12, 28)),
    ("접수 기간 : ~ 2026. 12. 28.(월) 18시까지", date(2026, 12, 28)),
    ("접수 마감 12/28", date(2026, 12, 28)),
    ("모집 기간: 2026-12-14 ~ 2027-01-15", date(2027, 1, 15)),
    ("모집 기간: 12월 20일 ~ 1월 5일", date(2027, 1, 5)),
    ("1월 8일까지 신청이고 3월~6월 활동이에요", date(2027, 1, 8)),
    ("접수 마감: 2026년 12월 22일 (기존 12월 28일에서 변경)", date(2026, 12, 22)),
    ("신청 마감 : '26.12.28", date(2026, 12, 28)),
    ("지원기간 26.12.14~27.01.08", date(2027, 1, 8)),
    ("총 상금 3.5억 / 접수 ~ 12.28 까지", date(2026, 12, 28)),
    ("상시 모집 (선착순 마감)", None),
    ("결과 발표: 2027년 1월 3일까지 개별 안내", None),
    # 공고문 표의 일정 줄과 짧은 머리말(PDF 공고에 많다)
    ("접수 2026. 12. 21.(월) ~ 2027. 1. 15.(금) 18:00 온라인 접수", date(2027, 1, 15)),
    ("서류 접수: 2027. 1. 15.(금) 18:00", date(2027, 1, 15)),
    ("모집: 12/21~1/15", date(2027, 1, 15)),
    ("접수 | 2026.12.21 ~ 2027.01.15", date(2027, 1, 15)),
    ("접수처: 가상대학교 302호", None),
    ("지원 자격: 2027년 2월 졸업 예정자", None),
    ("모집 인원: 30명", None),
])
def test_deadline(text, expected):
    assert extract_deadline(make_spans(text), REF) == expected


@pytest.mark.parametrize("text, expected", [
    ("활동 기간: 2027년 3월 ~ 6월", (date(2027, 3, 1), date(2027, 6, 30))),
    ("대회 기간: 2027년 1월 9일 ~ 1월 10일 (1박 2일)", (date(2027, 1, 9), date(2027, 1, 10))),
    ("대회 일시: 2027년 1월 29일 ~ 30일", (date(2027, 1, 29), date(2027, 1, 30))),
    ("교육 기간 '27.1.4 ~ 2.26 (8주)", (date(2027, 1, 4), date(2027, 2, 26))),
    ("활동 기간: 2026.12 ~ 2027.02", (date(2026, 12, 1), date(2027, 2, 28))),
])
def test_period(text, expected):
    p = extract_period(make_spans(text), REF)
    assert (p.start, p.end) == expected


# --- 중복 판별 --------------------------------------------------------------------


def _n(title, host="가상대", deadline=date(2026, 12, 28)):
    return Notice(opp_id="x", version=1, title=title, host=host, source="s", raw_text="", deadline=deadline)


@pytest.mark.parametrize("a, b, expected", [
    (_n("2027 AI 해커톤"), _n("[정정] 2027년 AI 해커톤 참가자 모집 (~12/28)"), "same"),
    (_n("2027 AI 해커톤"), _n("2027 AI 해커톤", deadline=date(2026, 12, 20)), "same"),  # 마감만 달라도 같은 활동
    (_n("AI 해커톤 3기"), _n("AI 해커톤 4기"), "different"),
    (_n("2026 AI 해커톤"), _n("2027 AI 해커톤"), "different"),
    (_n("AI 해커톤 3기"), _n("AI 해커톤", host=None), "same"),  # 빠진 항목은 마감일로 보조 확인
    (_n("AI 해커톤 3기"), _n("AI 해커톤", host=None, deadline=None), "candidate"),
    (_n("AI 해커톤"), _n("AI 해커톤", host="다른재단", deadline=date(2027, 2, 1)), "candidate"),
    (_n("AI 해커톤"), _n("해양 모빌리티 아이디어톤"), "different"),
])
def test_match_activity(a, b, expected):
    assert match_activity(a, b) == expected
    assert match_activity(b, a) == expected


def test_event_type_label_is_not_used_to_detect_duplicates(make):
    """repost·correction 이라는 표시를 지워도 결과가 같아야 시스템이 스스로 판별한 것이다."""
    events = [e.model_dump(mode="json") for e in load_events(SAMPLE_EVENTS)]
    blind = [{**e, "type": "new_notice"} if e["type"] in ("repost", "correction") else e for e in events]
    a, b = make(events), make(blind)
    assert [s.note for s in play_all(a)] == [s.note for s in play_all(b)]


def test_same_source_reverting_the_deadline_is_a_change_not_a_stale_repost(make):
    r = make([
        notice_event("A"),
        notice_event("B", deadline="2026년 12월 22일"),
        notice_event("C", deadline="2026년 12월 28일", source="링커리어"),
        notice_event("D", deadline="2026년 12월 28일"),
    ])
    play_all(r)
    matches = {a["event_id"]: a["match"] for a in r.db.all("SELECT event_id, match FROM arrivals")}
    assert matches == {"A": "new", "B": "changed", "C": "stale_repost", "D": "changed"}


def test_repost_that_adds_missing_eligibility_triggers_a_new_judgment(make):
    r = make([notice_event("A", elig="많은 관심 바랍니다"), notice_event("B", source="링커리어")])
    play_all(r)
    assert judgment(r, "A")["decision"] == "HOLD"
    assert judgment(r, "B")["decision"] == "NOTIFY"


# 게시처마다 제목이 다른 같은 활동 (권인석 님 12/17 재현: D11 은 세 곳, D12 는 두 곳에 제목이 달리 올라왔다)
D31, D17 = date(2026, 12, 31), date(2026, 12, 17)


@pytest.mark.parametrize("a, b, expected", [
    # 홍보 문구를 붙이거나 활동명을 괄호에 넣은 제목
    (_n("봄날엔 Ai런 맛 어때? AI 영상 이미지 공모전", "봄날엔", D31), _n("봄날엔 [봄날엔, Ai런 맛 어때?] 공모전", "봄날엔", D31), "same"),
    (_n("봄날엔 Ai런 맛 어때? AI 영상 이미지 공모전", "봄날엔", D31),
     _n("[총 상금 400만원] 봄날엔 Ai런 맛 어때? AI 영상 이미지 공모전", "(주)봄날엔", D31), "same"),
    # 영어 표기와 한글 표기
    (_n("헤어스트로 토닉 숏폼 챌린지 크리에이터 모집", "한국테라케어", D17), _n("HAIRSTRO 숏폼 챌린지 공모전", "한국테라케어", D17), "same"),
    # 마감일이 다르면 합치지 않고 비슷한 공고로만 둔다
    (_n("봄날엔 Ai런 맛 어때? AI 영상 이미지 공모전", "봄날엔", D31), _n("봄날엔 [봄날엔, Ai런 맛 어때?] 공모전", "봄날엔", D17), "candidate"),
    # 부문이 다른 별개 공고일 수 있는 것
    (_n("데이터 분석 공모전", "가상재단", D31), _n("데이터 시각화 공모전", "가상재단", D31), "candidate"),
    (_n("청소년 숏폼 영상 공모전", "가상재단", D31), _n("대학생 숏폼 영상 공모전", "가상재단", D31), "different"),
    (_n("AI 해커톤", "가상대", D31), _n("데이터 해커톤", "가상대", D31), "different"),  # 활동 형태만 겹친다
    # 주최가 다르고 겹치는 말이 하나뿐인 실제 공고 (D18 · M39, X01 · X06)
    (_n("2027년 종로청년창업센터 입주경진대회", "성균관대학교 종로청년창업센터", date(2026, 12, 22)),
     _n("한국장학재단 2027년 창업기숙사 입주생 모집", "한국장학재단", date(2026, 12, 22)), "different"),
    (_n("신용보증재단중앙회 캐릭터공모전", "신용보증재단중앙회", date(2026, 12, 14)),
     _n("우리 동네 무명 공간 명칭 공모", "가평군", date(2026, 12, 14)), "different"),
])
def test_match_activity_across_sites(a, b, expected):
    assert match_activity(a, b) == expected
    assert match_activity(b, a) == expected


def test_same_activity_with_different_titles_is_one_card(make):
    titles = [("캠퍼스픽", "봄날엔 Ai런 맛 어때? AI 영상 이미지 공모전"), ("링커리어", "봄날엔 [봄날엔, Ai런 맛 어때?] 공모전"),
              ("위비티", "[총 상금 400만원] 봄날엔 Ai런 맛 어때? AI 영상 이미지 공모전")]
    events = [notice_event(f"D11{s[0]}", title=t, source=s, deadline="2026년 12월 31일", category="공모전") for s, t in titles]
    r = make(events)
    play_all(r)
    assert r.db.one("SELECT COUNT(*) AS n FROM notices")["n"] == 1
    assert r.db.sources("OPP-001") == ["캠퍼스픽", "링커리어", "위비티"]
    for eid in ("D11링", "D11위"):
        assert (judgment(r, eid)["reason_code"], judgment(r, eid)["affects_state"]) == ("duplicate", 0)
    # 활동명이 정리하고도 다르면 왜 같은 활동으로 봤는지 밝힌다. 상금 꼬리표만 붙은 제목은 원래 같은 이름이다
    assert "제목은 「봄날엔 [봄날엔, Ai런 맛 어때?] 공모전」으로 달랐지만 주최와 마감일이 같은 활동" in judgment(r, "D11링")["reason"]
    assert judgment(r, "D11위")["reason"].startswith("이미 받은 공고와 같은 활동")


def _conflict_events():
    return [json.loads(line) for line in (FIELD_EVENTS.parent / "conflict.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]


def test_a_later_deadline_on_another_site_is_not_a_correction(make):
    """M22: 위비티는 1/29, 더팀스 목록은 1/30. 바꿨다는 말이 없으니 정정이 아니라 게시처마다 다른 것으로 보고 이른 날짜를 지킨다."""
    r = make(_conflict_events())
    play_all(r)
    a = r.db.one("SELECT match, note FROM arrivals WHERE event_id='DEMO_CONFLICT'")
    assert a["match"] == "deadline_conflict"
    assert a["note"]["deadline"] == {"source": "더팀스", "date": "2027-01-30", "kept": "2027-01-29"}
    assert r.db.notice("OPP-001").deadline == date(2027, 1, 29)
    assert r.db.notice("OPP-001").version == 1
    j = judgment(r, "DEMO_CONFLICT")
    assert (j["decision"], j["reason_code"], j["affects_state"]) == ("SILENT", "deadline_conflict", 0)
    assert "더 이른 1월 29일로 안내해요" in j["reason"]
    assert r.db.deadline_notes("OPP-001") == [a["note"]["deadline"]]


def test_an_earlier_deadline_on_another_site_is_kept_and_marked(make):
    """순서가 거꾸로 오면 이른 날짜가 새로 온 것이다. 마감일을 앞당기고 다시 판단하되, 정정이 아니라 다른 게시처 표기라고 남긴다."""
    first, second = _conflict_events()
    r = make([{**second, "event_id": "A"}, {**first, "event_id": "B"}])
    play_all(r)
    a = r.db.one("SELECT match, note FROM arrivals WHERE event_id='B'")
    assert a["match"] == "changed"
    n = r.db.notice("OPP-001")
    assert (n.deadline, n.version) == (date(2027, 1, 29), 2)
    assert r.db.version_changes("OPP-001")["deadline"]["other_source"] == "위비티"


def test_an_announced_extension_on_another_site_is_still_a_change(make):
    r = make([
        notice_event("A", deadline="2026년 12월 28일"),
        notice_event("B", deadline="2027년 1월 5일 (접수 기간 연장)", source="링커리어"),
    ])
    play_all(r)
    assert r.db.one("SELECT match FROM arrivals WHERE event_id='B'")["match"] == "changed"
    assert r.db.notice("OPP-001").deadline == date(2027, 1, 5)


# --- 근거 검증과 실패 처리 -----------------------------------------------------------


class Tampering:
    """임시 판정기의 결과를 바꿔 거짓 근거를 흉내 낸다."""

    name = "tampering"

    def __init__(self, tamper, times=99):
        self.tamper, self.times, self.feedback = tamper, times, []

    def judge(self, ctx, reader, feedback):
        self.feedback.append(feedback)
        run = RuleStubJudge().judge(ctx, reader, feedback)
        if len(self.feedback) <= self.times:
            self.tamper(run.result)
        return run


def _set(field, value):
    return lambda res: setattr(res.evidence[0], field, value)


@pytest.mark.parametrize("tamper", [
    _set("span_id", "s99"),
    _set("quote", "누구나 지원 가능합니다"),
    _set("quote", "  "),
    _set("version", 7),
    _set("source_id", "OPP-999"),
    _set("source_type", "organizer_reply"),
    lambda res: res.evidence.clear(),
    lambda res: setattr(res.next_action, "checklist", []),
    lambda res: setattr(res.next_action.checklist[0].evidence, "span_id", "s99"),
])
def test_unverifiable_result_is_never_shown_as_a_decision(make, tamper):
    r = make([notice_event("A")], judge=Tampering(tamper))
    play_all(r)
    j = judgment(r, "A")
    assert (j["status"], j["decision"], j["verified"], j["alert"]) == ("unverified", None, 0, None)
    attempts = r.db.all("SELECT * FROM attempts")
    assert len(attempts) == MAX_ATTEMPTS and all(a["errors"] and not a["ok"] for a in attempts)


def test_retry_gets_the_reason_and_can_recover(make):
    judge = Tampering(_set("quote", "누구나 지원 가능합니다"), times=1)
    r = make([notice_event("A")], judge=judge)
    play_all(r)
    assert judge.feedback[0] == [] and "누구나 지원 가능합니다" in judge.feedback[1][0]
    j = judgment(r, "A")
    assert j["decision"] == "NOTIFY"
    assert j["evidence"][0]["quote"] == "지원 자격: 국내 대학생 (졸업 예정자 포함)"


def test_judge_crash_is_recorded_and_replay_continues(make):
    class Flaky(RuleStubJudge):
        def judge(self, ctx, reader, feedback):
            if ctx.opp_id == "OPP-001":
                raise TimeoutError("API 응답 없음")
            return super().judge(ctx, reader, feedback)

    r = make([notice_event("A"), notice_event("B", title="다른 대회 아이디어톤")], judge=Flaky())
    play_all(r)
    assert judgment(r, "A")["status"] == "error"
    assert "API 응답 없음" in r.db.one("SELECT errors FROM attempts")["errors"][0]
    assert judgment(r, "B")["decision"] == "NOTIFY"


def test_reader_cannot_write_and_wraps_every_tool(make):
    r = make([notice_event("A")])
    play_all(r)
    with Ledger(r.db.path, readonly=True) as ro, pytest.raises(sqlite3.OperationalError):
        ro.conn.execute("DELETE FROM judgments")
    reader = LedgerReader(r.db.path)
    assert [t.__name__ for t in reader.tools()] == ["read_notice", "get_profile", "get_history", "read_faq", "read_reply"]
    assert reader.read_notice("OPP-001", 1)["spans"][1]["span_id"] == "s02"
    assert "error" in reader.read_notice("OPP-001", 9)
    json.dumps([reader.get_profile(), reader.get_history("OPP-001"), reader.read_faq("OPP-001"), reader.read_reply("OPP-001")])


def test_bad_event_is_marked_failed_and_does_not_block_the_rest(make):
    bad = notice_event("A")
    bad["payload"]["raw_text"] = "   "
    r = make([bad, notice_event("B")])
    steps = play_all(r)
    assert [s.ok for s in steps] == [False, True]
    assert r.db.one("SELECT status FROM events WHERE event_id='A'")["status"] == "failed"


# --- 사용자 행동 --------------------------------------------------------------------

UNCLEAR = "지원 자격: 국내 대학교 재학생"


def hold_event(eid, deadline="2026년 12월 28일", **kw):
    e = notice_event(eid, elig=UNCLEAR, deadline=deadline, **kw)
    e["payload"]["raw_text"] = e["payload"]["raw_text"].replace("2027년 1월 9일 ~ 10일", "2027년 3월 ~ 6월")
    return e


def test_declined_inquiry_is_not_pushed_again(make):
    r = make([hold_event("A"), hold_event("B", deadline="2026년 12월 22일")])
    r.step()
    r.pipeline.reject_draft(r.db.latest_draft("OPP-001")["draft_id"])
    r.step()
    j = judgment(r, "B")
    assert (j["decision"], j["alert"]) == ("HOLD", None)
    assert r.db.latest_draft("OPP-001")["status"] == "rejected"


def test_reply_waits_for_approval(make):
    reply = {"event_id": "R", "type": "organizer_reply", "at": "2026-12-15T09:00",
             "payload": {"in_reply_to": "A", "raw_text": "졸업 예정자는 참여가 불가합니다."}}
    r = make([hold_event("A"), reply])
    assert [s.event_id for s in play_all(r)] == ["A"]
    with pytest.raises(NotReady):
        r.pipeline.process(Event(**reply))
    draft = r.db.latest_draft("OPP-001")
    r.pipeline.approve_draft(draft["draft_id"], body="고친 문구")
    assert r.db.latest_draft("OPP-001")["body"] == "고친 문구"
    with pytest.raises(ValueError):
        r.pipeline.approve_draft(draft["draft_id"])
    assert [s.event_id for s in play_all(r)] == ["R"]
    j = judgment(r, "R")
    assert (j["decision"], j["reason_code"], j["alert"]) == ("SILENT", "ineligible", "no_longer_available")


def test_excluded_notice_stays_silent_until_restored(make):
    r = make([notice_event("A"), notice_event("B", deadline="2026년 12월 22일"), notice_event("C", title="다른 대회 아이디어톤")])
    r.step()
    r.pipeline.exclude_once("OPP-001")
    play_all(r)
    assert judgment(r, "B")["reason_code"] == "excluded_by_user"
    assert judgment(r, "C")["decision"] == "NOTIFY"  # 같은 유형의 다른 공고는 그대로 알린다
    r.pipeline.restore("OPP-001")
    assert r.db.current_judgment("OPP-001")["decision"] == "NOTIFY"


def test_already_notified_notice_that_becomes_ineligible_is_alerted(make):
    r = make([notice_event("A"), notice_event("B", elig="지원 자격: 대학원생만 지원 가능")])
    play_all(r)
    j = judgment(r, "B")
    assert (j["previous_decision"], j["decision"], j["alert"]) == ("NOTIFY", "SILENT", "no_longer_available")


def test_block_type_only_touches_that_type_and_can_be_undone(make):
    r = make([notice_event("A"), notice_event("B", title="가상 창업 캠프", category="창업")])
    play_all(r)
    calls = r.db.one("SELECT COUNT(*) AS n FROM attempts")["n"]
    r.pipeline.block_type("해커톤", "OPP-001")
    assert r.db.current_judgment("OPP-001")["reason_code"] == "type_blocked"
    assert r.db.current_judgment("OPP-002")["decision"] == "NOTIFY"
    assert r.db.one("SELECT COUNT(*) AS n FROM attempts")["n"] == calls
    _, p = r.db.profile()
    r.pipeline.update_profile(p.model_copy(update={"blocked_types": []}))
    assert r.db.current_judgment("OPP-001")["decision"] == "NOTIFY"


def test_profile_change_skips_closed_notices(make):
    r = make([notice_event("A", deadline="2026년 12월 15일"),
              notice_event("B", title="다른 대회 아이디어톤", at="2026-12-17T09:00")])
    play_all(r)
    _, p = r.db.profile()
    r.pipeline.update_profile(p.model_copy(update={"expected_graduation": "2028-02"}))
    rejudged = r.db.all("SELECT opp_id FROM judgments WHERE event_id LIKE 'USER-%'")
    assert [x["opp_id"] for x in rejudged] == ["OPP-002"]


def test_missing_graduation_date_asks_the_user_instead_of_the_host(make):
    r = make([hold_event("A")], expected_graduation=None)
    play_all(r)
    assert judgment(r, "A")["next_action"]["type"] == "ask_user"
    assert r.db.latest_draft("OPP-001") is None


def test_inbox_goes_through_the_same_flow(make):
    r = make([notice_event("A")])
    play_all(r)
    r.pipeline.add_to_inbox(NoticePayload(**notice_event("x", source="수신함")["payload"]))
    assert judgment(r, "INBOX-001")["reason_code"] == "duplicate"


def test_deadline_reminder_is_sent_once(make):
    tick = {"type": "deadline_tick", "payload": {}}
    r = make([notice_event("A"), {**tick, "event_id": "T1", "at": "2026-12-26T09:00"}, {**tick, "event_id": "T2", "at": "2026-12-27T09:00"}])
    play_all(r)
    assert [x["event_id"] for x in r.db.all("SELECT event_id FROM reminders")] == ["T1"]


# --- 시나리오와 재현성 ----------------------------------------------------------------


def test_eval_reports_each_notice_as_soon_as_it_is_judged():
    judged, seen = [], []

    class Counting(RuleStubJudge):
        def judge(self, ctx, reader, feedback):
            judged.append(ctx.opp_id)
            return super().judge(ctx, reader, feedback)

    expected = SAMPLE_EVENTS.with_name("events.sample.expected.jsonl")
    res = evaluate(Counting(), SAMPLE_EVENTS, expected, SAMPLE_PROFILE, on_row=lambda x, n, total: seen.append((x, n, total, len(judged))))
    assert [x["event_id"] for x, *_ in seen] == [x["event_id"] for x in res["rows"]]
    assert [n for _, n, _, _ in seen] == list(range(1, 13)) and {total for *_, total, _ in seen} == {12}
    assert seen[0][3] == 1 < len(judged)  # 첫 줄은 나머지를 판정하기 전에 나온다


def test_followups_after_replies_and_corrections():
    seen = []
    checks = run_followups(RuleStubJudge(), seen.append)
    assert seen == checks and [c.scenario for c in checks] == ["9", "10", "11", "12", "13", "14"]
    # 12 는 회신 속 추가 서류를 읽어야 한다. 키워드 규칙은 공고의 서류만 찾으므로 실제 판정기로만 통과할 수 있다
    assert [c.scenario for c in checks if not c.ok] == ["12"]


def test_topic_words_do_not_match_inside_other_words():
    assert mentions("2027 ai 공모전", "AI") and mentions("생성형AI로 만든 영상", "AI")
    assert not mentions("email 로 available 한 접수", "AI")


def test_planned_scenarios():
    failed = [f"{c.scenario}: {c.detail}" for c in run_scenarios(RuleStubJudge()) if not c.ok]
    assert not failed


@pytest.mark.parametrize("elig, degree, status, expected", [
    ("학부 재학생만 지원 가능", "석사", "재학", "SILENT"),
    ("대학원생 지원 가능", "석사", "재학", "NOTIFY"),
    ("대학생 대상", "석사", "재학", "HOLD"),
    ("휴학생 지원 불가", "학부", "휴학", "SILENT"),
])
def test_eligibility_cases_from_the_plan(make, elig, degree, status, expected):
    r = make([notice_event("A", elig=elig)], degree=degree, status=status, expected_graduation="2028-02")
    play_all(r)
    assert judgment(r, "A")["decision"] == expected


def test_ledger_file_made_before_the_steps_column_still_opens(tmp_path):
    path = tmp_path / "old.db"
    with Ledger(path) as db:
        db.conn.execute("ALTER TABLE attempts DROP COLUMN steps")
        db.conn.commit()
    with Ledger(path) as db:
        db.insert("attempts", event_id="E", opp_id="OPP-001", version=1, profile_version=1, n=1, judge="x", ok=1,
                  steps=[{"type": "rules", "result": "pass"}], recorded_at="2026-12-15T00:00:00")
        db.conn.commit()
        assert db.one("SELECT steps FROM attempts")["steps"] == [{"type": "rules", "result": "pass"}]


def test_reset_gives_identical_results(make):
    r = make()
    sql = "SELECT opp_id, version, event_id, decision, reason, alert, at FROM judgments ORDER BY judgment_id"
    play_all(r)
    first = r.db.all(sql)
    r.pipeline.exclude_once("OPP-001")
    r.reset()
    assert r.db.all(sql) == []
    play_all(r)
    assert r.db.all(sql) == first


def test_check_data_finds_common_mistakes(tmp_path):
    assert check_data(SAMPLE_EVENTS) == []
    wrong_deadline = notice_event("A")
    wrong_deadline["payload"]["deadline"] = "2026-12-29"
    partial = notice_event("A", type_="correction", at="2026-12-13T09:00")
    partial["payload"]["raw_text"] = "접수 마감이 2026년 12월 22일로 변경되었습니다."
    orphan = {"event_id": "R", "type": "organizer_reply", "at": "2026-12-15T09:00", "payload": {"in_reply_to": "Z", "raw_text": "네"}}
    f = tmp_path / "bad.jsonl"
    f.write_text("\n".join(json.dumps(e, ensure_ascii=False) for e in (wrong_deadline, partial, orphan)), encoding="utf-8")
    text = "\n".join(check_data(f))
    for expected in ("원문에서 읽은 마감일 2026-12-28", "중복", "이릅니다", "전문을 넣어야", "Z 이(가) 앞에 없습니다"):
        assert expected in text


def test_profile_rejects_bad_graduation():
    with pytest.raises(ValueError):
        Profile(degree="학부", status="재학", expected_graduation="2027년 2월")
    assert Profile(degree="학부", status="재학", expected_graduation="2027.2").expected_graduation == "2027-02"
    assert Profile(degree="학부", status="재학", expected_graduation="미정").expected_graduation is None


def test_judge_run_is_serialisable(make):
    r = make([notice_event("A")])
    play_all(r)
    raw = r.db.one("SELECT result FROM attempts")["result"]
    assert JudgeRun(result=json.loads(raw)).result.decision.value == "NOTIFY"


# 알려진 점검 경고는 없다. (12/17 권인석 님 검토안에서 M30 원문을 고쳐 「일정」 줄 오탐이 사라졌다)
KNOWN_DATA_WARNINGS: set[str] = set()


def test_field_data_is_ready_to_replay():
    """권인석 님과 마란신 님의 실제 공고: 형식 점검을 통과하고, 기대 결과가 공고와 하나씩 짝을 이룬다."""
    for name in ("events", "dev20", "malanxin21"):
        events = FIELD_EVENTS.with_name(f"{name}.jsonl")
        assert set(check_data(events)) <= KNOWN_DATA_WARNINGS, name
        ids = [e.event_id for e in load_events(events)]
        expected = [json.loads(x)["event_id"] for x in FIELD_EVENTS.with_name(f"{name}.expected.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
        assert sorted(ids) == sorted(expected) and len(set(ids)) == len(ids), name
    assert len(load_events(FIELD_EVENTS)) == 30 and len(load_events(MALANXIN_EVENTS)) == 21
    load_profile(FIELD_PROFILE)


def test_real_notices_on_screen_join_both_collections():
    """화면의 「실제 공고」는 두 사람이 모은 51건을 받은 시각 순서로 합친 것이다. 합쳐도 형식 점검을 통과한다."""
    label, files, profile = DATASETS["field"]
    events = load_events(files)
    assert label == "실제 공고" and len(events) == 51 and profile == FIELD_PROFILE
    assert [e.at for e in events] == sorted(e.at for e in events)
    assert {e.event_id[0] for e in events} == {"D", "X", "M"}
    assert set(check_data(files)) <= KNOWN_DATA_WARNINGS


def test_keyword_judge_decides_every_real_notice(tmp_path):
    """화면은 아직 임시 키워드 규칙이 판단한다. 실제 공고 51건이 하나도 「확인 불가」로 남지 않아야 한다."""
    _, files, profile = DATASETS["field"]
    with Ledger(tmp_path / "x.db") as db:
        r = Replayer(db, RuleStubJudge())
        r.reset(files, profile)
        assert all(s.ok for s in r.play())
        latest = db.all("SELECT * FROM judgments WHERE judgment_id IN (SELECT MAX(judgment_id) FROM judgments GROUP BY opp_id)")
        assert len(latest) == 51 and all(j["decision"] for j in latest), [j["event_id"] for j in latest if not j["decision"]]


def test_keyword_judge_cites_a_bare_schedule_line(make):
    """「일정: …」처럼 활동 이름 없이 적힌 줄에서 기간을 읽은 공고도 그 줄을 근거로 든다.
    예전에는 그 줄을 근거로 들지 못해 서버 근거 검사에서 두 번 다 막혔다(마란신 님 공고 M23 옛 원문)."""
    raw = "2027 일정 해커톤\n지원 자격: 국내 대학생\n접수 마감: 2026년 12월 28일\n일정: 2027년 1월 6일 ~ 1월 20일\n장소: 서울"
    ev = {"event_id": "S1", "type": "new_notice", "at": "2026-12-14T09:00",
          "payload": {"title": "2027 일정 해커톤", "host": "가상대", "category": "해커톤", "source": "학교 공지", "raw_text": raw}}
    r = make([ev])
    play_all(r)
    j = judgment(r, "S1")
    assert j["decision"], "근거 검사에서 막히면 안 된다"
    roles = [e["role"] for e in json.loads(j["evidence"])] if isinstance(j["evidence"], str) else [e["role"] for e in j["evidence"]]
    assert "period" in roles


def test_joined_event_files_must_not_share_ids(tmp_path):
    a, b = tmp_path / "a.jsonl", tmp_path / "b.jsonl"
    line = SAMPLE_EVENTS.read_text(encoding="utf-8").splitlines()[0]
    a.write_text(line, encoding="utf-8")
    b.write_text(line, encoding="utf-8")
    with pytest.raises(ValueError, match="같은 event_id"):
        load_events([a, b])


# --- 키워드 규칙에 옮긴 김범구 님 판단 기준 (12/16, glint/judge/deep_agent.py 의 PROMPT) ---------------------
# 키워드 규칙은 AI 가 아니다. 정해진 표현만 알아본다. 실제 모델이 꺼져 있을 때와 하루 한도를 다 쓴 날 화면이 이 규칙으로 판단한다.

GRAD = "(졸업 예정자 포함)"


@pytest.mark.parametrize("elig, profile, decision, code", [
    # 나이: 프로필에 값이 있으면 비교하고, 없으면 묻는다
    (f"지원 자격: 만 19세 이상 대학생 {GRAD}", {}, "HOLD", "profile_incomplete"),
    (f"지원 자격: 만 19세 이상 대학생 {GRAD}", {"age": 23}, "NOTIFY", "all_match"),
    (f"지원 자격: 만 19세 이상 대학생 {GRAD}", {"age": 17}, "SILENT", "ineligible"),
    (f"지원 자격: 만 18세 이상 만 22세 이하 대학생 {GRAD}", {"age": 23}, "SILENT", "ineligible"),
    # 나이로 부문만 나누는 줄은 자격 조건이 아니다
    (f"지원 자격: 국내 대학생 {GRAD}\n만 30세 미만은 청년 부문으로 접수", {}, "NOTIFY", "all_match"),
    # 거주 지역. 「해외」는 국내 거주가 아니다
    (f"지원 자격: 국내 거주 대학생 {GRAD}", {}, "HOLD", "profile_incomplete"),
    (f"지원 자격: 국내 거주 대학생 {GRAD}", {"residence": "서울"}, "NOTIFY", "all_match"),
    (f"지원 자격: 국내 거주 대학생 {GRAD}", {"residence": "해외"}, "SILENT", "ineligible"),
    (f"지원 자격: 대학생 {GRAD} (한국 거주자도 가능)", {}, "NOTIFY", "all_match"),
    # 소속 대학. 「국내 대학 재학생」은 조건이 아니다
    (f"지원 자격: 가상대학교 재학생 {GRAD}", {}, "HOLD", "profile_incomplete"),
    (f"지원 자격: 가상대학교 재학생 {GRAD}", {"school": "가상대학교"}, "NOTIFY", "all_match"),
    (f"지원 자격: 가상대학교 재학생 {GRAD}", {"school": "다른대학교"}, "SILENT", "ineligible"),
    # 대학 부문과 지역 부문 중 하나만 맞아도 된다
    (f"지원 자격: 가상대학교 재학생 {GRAD} / 인천 지역 거주자", {"residence": "인천"}, "NOTIFY", "all_match"),
    # 초·중·고 학생만. 대학생 부문이 있으면 거르지 않는다
    ("지원 자격: 전국 고등학생 팀", {}, "SILENT", "ineligible"),
    (f"지원 자격: 고등학생 또는 대학생 {GRAD}", {}, "NOTIFY", "all_match"),
    # 졸업 시기로 빼는 공고 (마란신 님 공고 M39)
    ("지원 자격: 국내 대학생 (2027년 2월 졸업 예정자는 포함하지 않음)", {}, "SILENT", "ineligible"),
    # 팀. 지원할 때부터 팀이 있어야 하면 묻고, 혼자도 되면 알린다
    (f"지원 자격: 대학생 3~5명으로 구성된 팀 {GRAD}", {}, "HOLD", "other"),
    (f"지원 자격: 대학생 개인 또는 팀 {GRAD}", {}, "NOTIFY", "all_match"),
    (f"지원 자격: 대학생 {GRAD} *팀 단위 지원 불가", {}, "NOTIFY", "all_match"),
    # 프로필에 칸이 없는 필수 자격은 충족했다고 보지 않는다
    (f"지원 자격: 대학생 {GRAD} 중 업력 3년 미만 창업 기업 대표", {}, "HOLD", "profile_incomplete"),
])
def test_keyword_judge_checks_conditions_the_profile_answers(make, elig, profile, decision, code):
    r = make([notice_event("A", elig=elig)], **profile)
    play_all(r)
    j = judgment(r, "A")
    assert (j["status"], j["decision"], j["reason_code"]) == ("ok", decision, code), j["reason"]
    if decision == "HOLD":
        action = j["next_action"]
        assert action["type"] == "ask_user" and action["question"], "짐작하지 않고 물어야 한다"


def test_keyword_judge_asks_the_most_decisive_question_first(make):
    """알 수 없는 조건이 여럿이면 하나만 묻고 나머지는 이유에 적는다."""
    r = make([notice_event("A", elig=f"지원 자격: 만 19세 이상 국내 거주 대학생 {GRAD}")])
    play_all(r)
    j = judgment(r, "A")
    assert "살고 있나요" in j["next_action"]["question"]
    assert "나이도 확인이 필요해요" in j["reason"]


def test_keyword_judge_puts_the_team_choice_in_the_checklist(make):
    r = make([notice_event("A", elig=f"지원 자격: 대학생 개인 또는 팀 {GRAD}"),
              notice_event("B", title="2027 혼자 공모전", elig=f"지원 자격: 대학생 {GRAD} *팀 단위 지원 불가")])
    play_all(r)
    labels = {e: [c["label"] for c in judgment(r, e)["next_action"]["checklist"]] for e in "AB"}
    assert "팀으로 낼지 혼자 낼지 정하기" in labels["A"]
    assert any(label.startswith("혼자 신청하기") for label in labels["B"])


def test_keyword_judge_holds_first_come_notices(make):
    r = make([notice_event("A", extra="선착순 100명 접수 후 마감")])
    play_all(r)
    j = judgment(r, "A")
    assert (j["decision"], j["reason_code"]) == ("HOLD", "other")
    assert "접수할 수 있는지" in j["reason"]


def test_keyword_judge_holds_a_same_day_deadline_without_a_time(make):
    """마감 당일인데 마감 시각이 원문에 없으면 묻고, 화면은 이유 앞의 말을 띠로 보여 준다."""
    r = make([notice_event("A", deadline="2026년 12월 14일"), notice_event("B", title="2027 시각 해커톤", deadline="2026년 12월 14일 18:00")])
    play_all(r)
    a, b = judgment(r, "A"), judgment(r, "B")
    assert a["decision"] == "HOLD" and a["reason"].startswith("오늘 마감 · 마감 시간 확인 필요")
    assert b["decision"] == "NOTIFY"


@pytest.mark.parametrize("busy, regions, decision, code", [
    ({"start": "2027-01-08", "end": "2027-01-12"}, None, "SILENT", "schedule_conflict"),  # 활동 기간 전체가 안 되는 기간
    ({"start": "2027-01-10", "end": "2027-01-15"}, None, "HOLD", "schedule_conflict"),  # 하루만 겹친다
    ({"start": "2027-01-10", "end": "2027-01-15"}, ["부산"], "SILENT", "region_mismatch"),  # 제외할 이유가 먼저다
])
def test_keyword_judge_only_silences_a_fully_blocked_schedule(make, busy, regions, decision, code):
    profile = {"unavailable_periods": [Period(**busy)]} | ({"regions": regions} if regions else {})
    r = make([notice_event("A")], **profile)
    play_all(r)
    j = judgment(r, "A")
    assert (j["decision"], j["reason_code"]) == (decision, code), j["reason"]


# --- 붙여 넣은 글의 주최와 조사 ---------------------------------------------------
# 마란신 님이 배포 주소에서 찾은 것(12/19): 주최와 마감일이 같고 제목만 다른 글이 따로 남음, 문의 메일의 「…대학원생」로


@pytest.mark.parametrize("line", [
    "주최: 가상데이터재단", "주최 : 가상데이터재단", "주최기관: 가상데이터재단", "주최 기관: 가상데이터재단", "주최/주관: 가상데이터재단",
    "주최 및 주관 : 가상데이터재단", "■ 주최: 가상데이터재단", "- 주최: 가상데이터재단", "1. 주최: 가상데이터재단", "가. 주최: 가상데이터재단",
    "[주최] 가상데이터재단", "【주최/주관】 가상데이터재단", "주 최: 가상데이터재단", "주최 | 가상데이터재단 | 주관 | 가상협회", "주최\t가상데이터재단",
])
def test_host_is_read_from_common_labels(line):
    assert extract_host(make_spans(f"공모전 안내\n{line}\n마감: 1월 15일")) == "가상데이터재단"


@pytest.mark.parametrize("line", [
    "주최 측에 문의해 주세요: 02-000-0000", "자세한 일정은 주최 측 사정에 따라 바뀔 수 있습니다.", "주 최대 3회: 온라인", "주최:", "주관: 가상협회",
    "주최사의 결정에 따릅니다",
])
def test_other_lines_are_not_read_as_the_host(line):
    assert extract_host(make_spans(f"공모전 안내\n{line}")) is None


PASTED = ("참가 자격: 공고일 기준 국내 대학 재학생\n대회 기간: 2027년 3월 2일 ~ 4월 30일\n"
          "모집 기간: 2026년 12월 14일 ~ 2027년 1월 15일\n제출 서류: 참가 신청서")


@pytest.mark.parametrize("title, host_line, match", [
    ("가상데이터재단 캠퍼스 데이터 공모전", "■ 주최기관: 가상데이터재단", "duplicate"),
    ("2027 데이터 챌린지 참가자 모집", "[주최] 가상데이터재단", "duplicate"),
    ("가상데이터재단 캠퍼스 데이터 공모전", "", "new"),  # 주최를 모르면 합치지 않는다
    ("가상데이터재단 캠퍼스 데이터 공모전", "주최: 다른재단", "new"),
    ("전국 대학생 데이터 분석 경진대회", "주최: 가상데이터재단", "new"),  # 같은 주최의 다른 대회일 수 있다
])
def test_pasted_notice_with_another_title(make, title, host_line, match):
    """주최와 마감일이 같고 제목의 고유한 낱말이 충분히 겹치면 한 카드로 묶고, 하나라도 모자라면 따로 둔다."""
    r = make()
    play_all(r)
    r.pipeline.add_to_inbox(NoticePayload(title=title, raw_text=f"{host_line}\n{PASTED}", source="수신함"))
    assert r.db.one("SELECT match FROM arrivals ORDER BY rowid DESC LIMIT 1")["match"] == match


@pytest.mark.parametrize("text, particle", [
    ("지원 자격: 전국 대학생 및 대학원생", "으로"), ("국내 대학교 재학생을 대상으로 합니다.", "로"), ("대학생 누구나", "로"),
    ("국내 대학생 (졸업 예정자 포함)", "으로"), ("서울", "로"), ("부산", "으로"), ("12월 28일", "로"), ("만 30", "으로"), ("2027", "로"), ("", "로"),
])
def test_particle_follows_the_last_sound(text, particle):
    assert ro(text) == particle


def test_inquiry_draft_uses_the_right_particle(make):
    r = make([notice_event("P1", elig="지원 자격: 전국 대학생 및 대학원생")], status="휴학")
    play_all(r)
    body = r.db.one("SELECT body FROM drafts")["body"]
    assert "「지원 자격: 전국 대학생 및 대학원생」으로 안내되어 있습니다" in body
