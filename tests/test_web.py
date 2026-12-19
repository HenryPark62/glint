"""웹 서버 테스트. 시연 순서, 접속자 사이의 분리, 잘못된 입력을 확인한다."""

import json
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from glint import web
from glint.ledger import Ledger, LedgerReader


@pytest.fixture
def visitor(tmp_path, monkeypatch):
    monkeypatch.setattr(web, "SESSIONS", tmp_path)
    monkeypatch.setattr(web, "_seeds", {})

    def new(empty=True):
        c = TestClient(web.app)
        if empty:
            act(c, "reset")
        return c

    return new


def ledgers(path):
    return [p for p in path.glob("*.db") if not p.name.startswith("seed")]


def act(c, action, status=200, **kw):
    r = c.post("/api/act", json={"action": action, **kw})
    assert r.status_code == status, r.text
    return r.json()


def card(s, title):
    return next(x for x in s["cards"] if title in x["title"])


def test_demo_story(visitor):
    c = visitor()
    assert c.get("/api/state").json()["cards"] == []
    assert act(c, "step")["judged"][0]["decision"] == "NOTIFY"
    assert act(c, "step")["judged"][0]["reason_code"] == "duplicate"
    s = act(c, "step")["state"]
    hold = card(s, "예비 창업가")
    assert hold["decision"] == "HOLD" and hold["days_left"] == 24
    assert [x["text"] for x in hold["original"] if x["used"]] == [x["quote"] for x in hold["evidence"]]
    act(c, "approve", draft_id=hold["draft"]["draft_id"])
    s = act(c, "play")["state"]
    assert card(s, "예비 창업가")["confirmed"]
    assert card(s, "예비 창업가")["checklist"]
    assert not s["replay"]["can_step"]
    assert len(s["week"]) == 12
    assert card(s, "AI 해커톤")["changes"]["deadline"]
    todo = [x["label"] for x in card(s, "AI 해커톤")["checklist"]]
    assert len(todo) == len(set(todo)) and {"제출 서류 준비하기", "신청 방법 확인하기"} <= set(todo)


def test_reply_waits_for_approval(visitor):
    c = visitor()
    s = act(c, "play")["state"]
    assert s["replay"]["waiting_reply"] and not s["replay"]["can_step"] and s["replay"]["reply_for"] == []
    hold = card(s, "예비 창업가")
    s = act(c, "approve", draft_id=hold["draft"]["draft_id"])["state"]
    assert s["replay"]["reply_for"] == [hold["opp_id"]]  # 화면은 이때만 「주최 측 회신을 받아 보세요」라고 한다
    assert act(c, "step")["judged"][0]["before"] == "HOLD"


def test_guide_knows_which_mail_gets_a_reply(visitor):
    """처음 온 사람용 둘러보기는 회신을 준비해 둔 공고의 메일을 먼저 연다. 다른 메일을 승인하면 회신이 오지 않는다."""
    c = visitor()
    s = act(c, "play")["state"]
    drafts = [x for x in s["cards"] if x["decision"] == "HOLD" and x["draft"] and x["draft"]["status"] == "pending"]
    hold = card(s, "예비 창업가")
    assert len(drafts) == 2 and s["replay"]["reply_prepared_for"] == [hold["opp_id"]]
    other = next(x for x in drafts if x["opp_id"] != hold["opp_id"])
    s = act(c, "approve", draft_id=other["draft"]["draft_id"])["state"]
    assert s["replay"]["reply_for"] == [] and s["replay"]["reply_prepared_for"] == [hold["opp_id"]]
    s = act(c, "approve", draft_id=hold["draft"]["draft_id"])["state"]
    assert s["replay"]["reply_for"] == [hold["opp_id"]]
    s = act(c, "step")["state"]
    assert s["replay"]["reply_prepared_for"] == [] and card(s, "예비 창업가")["confirmed"]


def test_feed_splits_instant_alerts_from_the_daily_bundle(visitor):
    """급한 알림(마감 변경, 마감 임박, 주최 측 회신)은 바로, 나머지 새 알림과 자격 확인 필요는 다음 오전 9시 묶음.
    알리지 않은 판단과 사용자가 직접 한 일에는 알림이 없다. 실제로 휴대폰 알림을 보내지는 않는다."""
    c = visitor()
    s = act(c, "play")["state"]
    hold = card(s, "예비 창업가")
    act(c, "approve", draft_id=hold["draft"]["draft_id"])
    feed = act(c, "step")["state"]["feed"]
    by = lambda **kw: [f for f in feed if all(f.get(k) == v for k, v in kw.items())]
    assert [f["delivery"] for f in by(alert="changed")] == ["instant"]
    assert {f["delivery"] for f in by(kind="reminder")} == {"instant"}
    assert [f["delivery"] for f in by(trigger="organizer_reply")] == ["instant"]
    first = by(kind="judgment", alert="new")[0]
    assert (first["at"], first["delivery"], first["bundle_at"]) == ("2026-12-14T09:00", "digest", "2026-12-15T09:00")
    assert {f["delivery"] for f in by(kind="judgment", alert="needs_check")} == {"digest"}
    assert {f["delivery"] for f in feed if f["kind"] == "judgment" and not f["alert"]} == {None}
    assert {f["delivery"] for f in by(kind="action")} == {None}
    # 붙여 넣은 공고는 사용자가 화면 앞에 있으니 알림을 보내지 않는다
    s = act(c, "inbox", title="2027 붙여 넣은 해커톤",
            text="2027 붙여 넣은 해커톤\n지원 자격: 국내 대학생 (졸업 예정자 포함)\n접수 마감: 2027년 1월 20일\n장소: 서울")["state"]
    pasted = [f for f in s["feed"] if f["kind"] == "judgment" and "붙여 넣은" in (f["title"] or "")]
    assert pasted and {f["delivery"] for f in pasted} == {None}


def test_feed_tells_what_happened_in_order(visitor):
    c = visitor()
    assert c.get("/api/state").json()["feed"] == []
    s = act(c, "play")["state"]
    feed = s["feed"]
    assert [f["at"] for f in feed] == sorted(f["at"] for f in feed)
    assert [f["code"] for f in feed[:3]] == ["NOTIFY", "SILENT", "HOLD"]
    assert feed[1]["source"] == "링커리어" and feed[1]["reason_code"] == "duplicate"
    assert feed[-1]["kind"] == "reminder" and "AI 해커톤" in feed[-1]["title"]
    act(c, "approve", draft_id=card(s, "예비 창업가")["draft"]["draft_id"])
    last = act(c, "step")["state"]["feed"][-1]
    assert (last["trigger"], last["before"], last["alert"]) == ("organizer_reply", "HOLD", "confirmed")
    feed = c.get("/api/state").json()["feed"]
    assert [f["code"] for f in feed if f["kind"] == "action"] == ["approve"]


def test_feed_shows_how_each_notice_was_judged(visitor):
    c = visitor()
    feed = act(c, "play")["state"]["feed"]
    first, repost = feed[0], feed[1]
    # 임시 키워드 규칙은 단계를 남기지 않는다. 화면은 「규칙으로 판단」 한 줄을 쓴다
    assert first["how"]["judge"] == "stub" and first["how"]["requests"] == 0
    assert first["how"]["tries"] == [{"judge": "stub", "ok": True, "answered": True, "steps": None, "problem": None, "run_id": None}]
    # 이미 본 공고는 판정기를 부르기 전에 걸러서 판단 과정이 없다
    assert repost["reason_code"] == "duplicate" and repost["how"] is None
    assert all("how" not in f for f in feed if f["kind"] != "judgment")


def test_feed_shows_deep_agent_steps_and_retries(visitor, monkeypatch):
    from glint.judge import JudgeRun
    from glint.judge.stub import RuleStubJudge

    class Agentish:
        """Deep Agents 판정기처럼 단계를 남긴다. 첫 시도는 오류로 멈추고, 다시 부르면 답한다."""

        name = "deep_agent"

        def __init__(self):
            self.calls = 0

        def judge(self, ctx, reader, feedback):
            self.calls += 1
            if not feedback:
                e = RuntimeError("모델 서버 오류 key=AIzaSyA-not-a-real-key-0123456789")
                e.judge_trace = {"run_id": "6f1c2d3e-0000-4000-8000-00000000000a", "model": "gemini-test",
                                 "steps": [{"type": "rules", "result": "pass"}, {"type": "model_request", "n": 1}]}
                raise e
            run = RuleStubJudge().judge(ctx, reader, feedback)
            steps = [
                {"type": "rules", "result": "skipped_on_retry"},
                {"type": "model_request", "n": 1, "input_tokens": 900, "output_tokens": 40},
                {"type": "tool", "name": "read_notice", "args": {"opp_id": ctx.opp_id}, "ok": True, "chars": 1200},
                {"type": "tool", "name": "get_profile", "args": {}, "ok": True, "chars": 300},
                {"type": "tool", "name": "write_file", "args": {}, "ok": False, "refused": "write_file 은(는) 쓸 수 없습니다"},
                {"type": "model_request", "n": 2},
                {"type": "answer", "by": "result_tool", "decision": run.result.decision.value, "reason_code": run.result.reason_code},
            ]
            return JudgeRun(result=run.result, run_id="r-1", model="gemini-test", input_tokens=900, output_tokens=40, steps=steps)

    monkeypatch.setattr(web, "judge", Agentish())
    c = visitor()
    h = act(c, "step")["state"]["feed"][0]["how"]
    assert (h["judge"], h["model"], h["requests"], h["tokens"]) == ("deep_agent", "gemini-test", 3, 940)
    failed, ok = h["tries"]
    assert (failed["ok"], failed["answered"]) == (False, False)
    assert failed["problem"].startswith("모델 서버 오류") and "AIza" not in failed["problem"]  # 예외 이름은 빼고, 키처럼 보이는 글자는 가린다
    assert ok["ok"] and [s["type"] for s in ok["steps"]] == ["rules", "model_request", "tool", "tool", "tool", "model_request", "answer"]
    # 도구 인자와 읽은 글자 수는 화면에 보내지 않는다. 막은 도구는 이유를 남긴다
    assert ok["steps"][2] == {"type": "tool", "name": "read_notice", "ok": True}
    assert ok["steps"][4] == {"type": "tool", "name": "write_file", "ok": False, "refused": "write_file 은(는) 쓸 수 없습니다"}
    # 시도마다 LangSmith 기록 ID 를 보낸다. 실패한 시도도 그때까지의 ID 가 있다
    assert (failed["run_id"], ok["run_id"]) == ("6f1c2d3e-0000-4000-8000-00000000000a", "r-1")


def test_judge_trail_sends_only_well_formed_run_ids():
    base = {"judge": "deep_agent", "ok": 1, "result": "{}", "steps": [], "errors": [], "model": "m",
            "input_tokens": None, "output_tokens": None, "elapsed_ms": 0}
    ids = [web.judge_trail([{**base, "run_id": r}])["tries"][0]["run_id"]
           for r in ("3f2a9c1e-7b4d-4e8a-9c0f-1a2b3c4d5e6f", "<img src=x>", "a" * 65, None, 7)]
    assert ids == ["3f2a9c1e-7b4d-4e8a-9c0f-1a2b3c4d5e6f", None, None, None, None]


def test_first_visit_shows_a_filled_wall(visitor):
    s = visitor(empty=False).get("/api/state").json()
    assert [c["decision"] for c in s["cards"]].count("HOLD") == 2 and len(s["silent"]) == 8
    assert s["replay"]["waiting_reply"]


def test_switch_to_real_notices_and_back(visitor):
    c = visitor(empty=False)
    s = c.get("/api/state").json()
    assert s["dataset"] == "sample" and s["datasets"] == {"sample": "시연 예제", "field": "실제 공고"}
    s = act(c, "dataset", dataset="field")["state"]
    assert s["dataset"] == "field" and len(s["week"]) == 51 and not s["replay"]["can_step"]
    s = act(c, "reset")["state"]
    assert s["dataset"] == "field" and s["replay"] == {**s["replay"], "done": 0, "total": 51}
    assert act(c, "step")["judged"][0]["title"] == "ax해커톤 1기"
    s = act(c, "dataset", dataset="sample")["state"]
    assert s["dataset"] == "sample" and len(s["week"]) == 12
    assert "없는 공고 묶음" in act(c, "dataset", 400, dataset="nope")["detail"]


def test_server_copies_a_prebuilt_ledger_instead_of_judging(visitor, tmp_path, monkeypatch):
    ready = tmp_path / "prebuilt"
    from glint.replay import build_seed

    for key, (_, events, profile) in web.DATASETS.items():
        build_seed(ready / f"{key}.db", events, profile, web.judge, key)
        with Ledger(ready / f"{key}.db") as db, db.tx():
            db.set_meta("marker", key)  # 복사했는지 알아보는 표시
    monkeypatch.setattr(web, "PREBUILT", ready)
    calls = []
    monkeypatch.setattr(web.judge, "judge", lambda *a: calls.append(a))  # 판정기를 부르면 실패한다
    c = visitor(empty=False)
    s = c.get("/api/state").json()
    assert s["dataset"] == "sample" and len(s["week"]) == 12
    s = act(c, "dataset", dataset="field")["state"]
    assert s["dataset"] == "field" and len(s["week"]) == 51 and calls == []
    for db_path in ledgers(tmp_path):
        with Ledger(db_path, readonly=True) as db:
            assert db.get_meta("marker") == "field"


def test_visitors_do_not_share_a_ledger(visitor):
    a, b = visitor(empty=False), visitor(empty=False)
    act(a, "reset")
    assert b.get("/api/state").json()["replay"]["done"] > 0
    assert a.get("/api/state").json()["replay"]["done"] == 0


def test_original_text_is_complete(visitor):
    c = visitor(empty=False)
    s = c.get("/api/state").json()
    for opp in {x["opp_id"] for x in s["silent"]} | {x["opp_id"] for x in s["cards"]}:
        n = c.get(f"/api/notice/{opp}").json()
        text = "".join(x["text"] for x in n["original"])
        assert n["evidence"] == [] or all(x["quote"] in text for x in n["evidence"] if x["source_type"] == "notice")
        assert "\n" in text
    assert c.get("/api/notice/OPP-999").status_code == 404


def test_page_and_assets(visitor):
    c = visitor()
    page = c.get("/")
    assert page.status_code == 200 and "script-src" not in page.headers["content-security-policy"]
    for path in re.findall(r'"(/static/[^"]+)"', page.text):
        assert c.get(path).status_code == 200, path


def test_forged_session_id_is_replaced(visitor, tmp_path):
    c = visitor(empty=False)
    r = c.get("/api/state", headers={"cookie": "glint_sid=../../outside"})
    assert r.status_code == 200 and "glint_sid=" in r.headers["set-cookie"]
    assert len(ledgers(tmp_path)) == 1


def test_exclude_restore_block_and_profile(visitor):
    c = visitor()
    s = act(c, "step")["state"]
    opp = s["cards"][0]["opp_id"]
    s = act(c, "exclude", opp_id=opp)["state"]
    assert s["cards"] == [] and s["silent"][0]["can_restore"]
    assert act(c, "restore", opp_id=opp)["state"]["cards"]
    s = act(c, "block", opp_id=opp)["state"]
    assert s["cards"] == [] and s["profile"]["blocked_types"] == ["해커톤"]
    out = act(c, "profile", profile={**s["profile"], "blocked_types": []})
    assert out["state"]["cards"] and out["judged"][0]["before"] == "SILENT"


def test_inbox(visitor):
    c = visitor()
    out = act(c, "inbox", title="교내 아이디어 공모전", text="지원 자격: 대학원생만 지원 가능합니다.\n접수 마감: 2027년 1월 5일")
    assert out["judged"][0]["decision"] == "SILENT"
    assert "공고 제목" in act(c, "inbox", 400, title=" ", text="")["detail"]


def test_pasted_post_from_another_site_joins_the_same_card(visitor):
    """실제 공고 D11(캠퍼스픽)을 링커리어 제목으로 붙여 넣으면 같은 카드에 합쳐지고, 늦은 마감일은 정정이 아니라 다른 표기로 보인다."""
    c = visitor()
    s = act(c, "dataset", dataset="field")["state"]
    before = len(s["cards"])
    text = "주최: 봄날엔\n참가 자격: 만 14세 이상 국내 거주 내국인\n접수 마감: 2026-12-31"
    out = act(c, "inbox", title="봄날엔 [봄날엔, Ai런 맛 어때?] 공모전", text=text)
    assert out["judged"][0]["decision"] == "SILENT"
    s = out["state"]
    assert len(s["cards"]) == before
    d11 = card(s, "봄날엔 Ai런")
    assert d11["sources"][-1] == "수신함" and d11["deadline_notes"] == []
    # 같은 제목인데 마감일만 늦게 적힌 글: 합치되 이른 날짜를 지키고 다르게 적혔다고 알린다
    later = text.replace("2026-12-31", "2027-01-05")
    out = act(c, "inbox", title="봄날엔 Ai런 맛 어때? AI 영상 이미지 공모전", text=later)
    d11 = card(out["state"], "봄날엔 Ai런")
    assert d11["deadline"] == "2026-12-31"
    assert d11["deadline_notes"] == [{"source": "수신함", "date": "2027-01-05", "kept": "2026-12-31"}]
    assert len(out["state"]["cards"]) == before
    # 제목도 마감일도 다르면 확신할 수 없어 따로 두고, 비슷한 공고라고만 알린다
    out = act(c, "inbox", title="봄날엔 [봄날엔, Ai런 맛 어때?] 공모전", text=later)
    assert len(out["state"]["cards"]) == before + 1
    assert card(out["state"], "[봄날엔, Ai런")["similar"] == [d11["title"]]


def test_calendar_download(visitor):
    c = visitor()
    s = act(c, "step")["state"]
    k = next(x for x in s["cards"] if x["decision"] == "NOTIFY")
    assert k["calendar"] and s["calendar_count"] == 1
    r = c.get(f"/api/calendar/{k['opp_id']}.ics")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/calendar")
    assert r.headers["content-disposition"].startswith("attachment;")
    body = r.text.replace("\r\n ", "")
    assert body.startswith("BEGIN:VCALENDAR\r\n") and body.endswith("END:VCALENDAR\r\n")
    assert re.search(r"SUMMARY:\[마감( \d\d:\d\d)?\] " + re.escape(k["title"]), body)
    assert f"DTSTART;VALUE=DATE:{k['deadline'].replace('-', '')}" in body
    every = c.get("/api/calendar.ics")
    assert every.status_code == 200 and every.text.count("BEGIN:VEVENT") == r.text.count("BEGIN:VEVENT")
    assert c.get("/api/calendar/OPP-999.ics").status_code == 404


def test_calendar_only_for_open_alerts_and_holds(visitor):
    c = visitor()
    s = act(c, "play")["state"]
    open_ = [x for x in s["cards"] if x["calendar"]]
    assert open_ and all(x["decision"] in ("NOTIFY", "HOLD") and (x["days_left"] is None or x["days_left"] >= 0) for x in open_)
    assert s["calendar_count"] == len(open_)
    every = c.get("/api/calendar.ics").text.replace("\r\n ", "")
    assert every.count("UID:") == sum(1 + bool(x["activity_period"]) for x in open_)
    silent = next(x["opp_id"] for x in s["silent"] if all(k["opp_id"] != x["opp_id"] for k in s["cards"]))
    assert c.get(f"/api/calendar/{silent}.ics").status_code == 404


def make_pdf(lines):
    """글자층이 있는 한 쪽짜리 PDF. 기본 글꼴만 써서 영문으로 만든다."""
    content = "BT /F1 12 Tf 72 720 Td 14 TL " + " ".join(f"({x}) Tj T*" for x in lines) + " ET"
    objs = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        f"<< /Length {len(content)} >>\nstream\n{content}\nendstream",
    ]
    out, offsets = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n{o}\nendobj\n".encode()
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{n:010d} 00000 n \n".encode() for n in offsets)
    return out + f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()


def upload(c, data, status=200):
    r = c.post("/api/pdf", content=data, headers={"content-type": "application/pdf"})
    assert r.status_code == status, r.text
    return r.json()


def test_pdf_upload(visitor):
    c = visitor()
    out = upload(c, make_pdf(["Global Startup Camp 2027", "Open to all university students.", "Apply by 2027-01-20."]))
    assert [j["title"] for j in out["judged"]] == ["Global Startup Camp 2027"]
    assert out["state"]["feed"][-1]["source"] == "PDF 파일"
    opp = out["judged"][0]["opp_id"]
    assert "Apply by 2027-01-20." in "".join(x["text"] for x in c.get(f"/api/notice/{opp}").json()["original"])


def test_pdf_upload_explains_what_it_cannot_read(visitor):
    """모델이 없는 서버(키워드 규칙)에서는 스캔본과 사진을 읽지 못한다고 알린다."""
    c = visitor()
    assert c.get("/api/state").json()["reads_scans"] is False
    assert "PDF나 사진" in upload(c, b"hello", status=400)["detail"]
    assert "스캔한 PDF" in upload(c, make_pdf([]), status=400)["detail"]
    assert "사진 속 글자" in upload(c, PNG, status=400)["detail"]
    assert "10MB" in upload(c, b"%PDF-" + b"0" * web.pdf.MAX_BYTES, status=413)["detail"]
    assert c.get("/api/state").json()["feed"] == []


PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 64
SCANS = {
    "application/pdf": "2027 가상 포스터 공모전\n주최: 가상문화재단\n대상: 대학 재학생 누구나\n접수: 2027. 1. 20.까지\n신청 방법: 누리집",
    "image/png": "2027 가상 사진 챌린지\n주최: 가상사진협회\n대상: 대학(원)생 누구나\n접수 기간: 2027. 1. 25.까지",
}


@pytest.fixture
def scanner(visitor, monkeypatch):
    """모델로 판정하는 서버. 글자 읽기는 가짜로 바꾸고, 판정은 비용이 드는 판정기처럼 센다."""
    from glint.judge.limit import DailyLimit
    from glint.judge.stub import RuleStubJudge

    calls = []

    def fake(data, mime, model=None):
        calls.append(mime)
        return SCANS[mime]

    monkeypatch.setattr(web.ocr, "transcribe", fake)
    limit = DailyLimit(RuleStubJudge(), RuleStubJudge(), limit=100, per_visitor=10)
    monkeypatch.setattr(web, "judge", limit)
    return visitor, calls, limit, monkeypatch


def test_scanned_pdf_and_photo_are_read_once_and_counted(scanner):
    visitor, calls, limit, _ = scanner
    c = visitor()
    assert c.get("/api/state").json()["reads_scans"] is True
    out = upload(c, make_pdf([]))
    assert calls == ["application/pdf"] and out["read_by_model"] is True
    assert out["judged"][-1]["title"] == "2027 가상 포스터 공모전"
    s = out["state"]
    assert s["feed"][-1]["source"] == "스캔한 PDF"
    k = card(s, "가상 포스터 공모전")
    assert k["deadline"] == "2027-01-20" and "주최: 가상문화재단" in "".join(x["text"] for x in k["original"])
    used = s["limit"]["visitor"]["used"]
    out = upload(c, PNG)
    assert calls == ["application/pdf", "image/png"] and out["state"]["feed"][-1]["source"] == "포스터 사진"
    assert out["state"]["limit"]["visitor"]["used"] == used + 2  # 글자 읽기 1회 + 판정 1회
    # 글자가 든 PDF 는 모델로 읽지 않는다
    out = upload(c, make_pdf(["Global Startup Camp 2027", "Open to all university students.", "Apply by 2027-01-20."]))
    assert calls == ["application/pdf", "image/png"] and out["read_by_model"] is False


def test_scans_stop_at_the_daily_limit(scanner):
    visitor, calls, limit, _ = scanner
    limit.limit = 0
    c = visitor()
    assert "횟수를 다 썼어요" in upload(c, make_pdf([]), status=400)["detail"]
    assert calls == [] and c.get("/api/state").json()["feed"] == []


def test_scan_errors_are_explained_and_pause_the_model(scanner):
    visitor, calls, limit, monkeypatch = scanner
    c = visitor()

    def no_text(data, mime, model=None):
        raise ValueError(web.ocr.NO_TEXT)

    monkeypatch.setattr(web.ocr, "transcribe", no_text)
    assert "공고 글자를 찾지 못했어요" in upload(c, PNG, status=400)["detail"]

    def slow(data, mime, model=None):
        raise TimeoutError("model timed out")

    monkeypatch.setattr(web.ocr, "transcribe", slow)
    assert "읽지 못했어요" in upload(c, PNG, status=400)["detail"]
    assert "잠시 불안정해요" in upload(c, PNG, status=400)["detail"]  # 오류 뒤 2분은 부르지 않는다
    assert limit.usage()["used"] == 2 and c.get("/api/state").json()["feed"] == []


def test_profile_keeps_optional_age_residence_and_school(visitor):
    c = visitor()
    s = c.get("/api/state").json()
    assert (s["profile"]["age"], s["profile"]["residence"], s["profile"]["school"]) == (None, None, None)  # 예전 프로필은 비어 있다
    out = act(c, "profile", profile={**s["profile"], "age": 24, "residence": "서울", "school": " 가상대학교 "})
    assert (out["state"]["profile"]["age"], out["state"]["profile"]["residence"], out["state"]["profile"]["school"]) == (24, "서울", "가상대학교")
    out = act(c, "profile", profile={**s["profile"], "school": "  "})
    assert out["state"]["profile"]["school"] is None
    act(c, "profile", 422, profile={**s["profile"], "age": 0})


def test_profile_keeps_topics(visitor):
    c = visitor()
    old = c.get("/api/state").json()["profile"]
    assert old["topics"] == []  # 예전 프로필은 비어 있다
    out = act(c, "profile", profile={**old, "topics": [" AI ", "의료", "AI", ""]})
    assert out["state"]["profile"]["topics"] == ["AI", "의료"]
    act(c, "profile", 422, profile={**old, "topics": ["가" * 21]})


@pytest.mark.parametrize(
    "body",
    [
        {"action": "exclude"},
        {"action": "exclude", "opp_id": "OPP-999"},
        {"action": "approve", "draft_id": 999},
        {"action": "approve"},
        {"action": "profile"},
        {"action": "block", "opp_id": "x"},
    ],
)
def test_bad_request_is_explained(visitor, body):
    r = visitor().post("/api/act", json=body)
    assert r.status_code == 400 and isinstance(r.json()["detail"], str)


def test_double_click_is_processed_in_order(visitor):
    c = visitor()
    c.get("/api/state")
    with ThreadPoolExecutor(6) as ex:
        codes = [r.status_code for r in ex.map(lambda _: c.post("/api/act", json={"action": "step"}), range(6))]
    assert codes == [200] * 6
    assert c.get("/api/state").json()["replay"]["done"] == 6


def test_old_ledgers_are_removed(visitor, tmp_path):
    visitor().get("/api/state")
    old = ledgers(tmp_path)[0]
    os.utime(old, (time.time() - 2 * web.KEEP_SECONDS,) * 2)
    visitor().get("/api/state")
    assert not old.exists() and len(ledgers(tmp_path)) == 1


def test_phone_view_frames_the_app(visitor):
    c = visitor(empty=False)
    page = c.get("/phone")
    assert page.status_code == 200 and page.headers["content-type"].startswith("text/html")
    assert '<iframe id="screen" src="/"' in page.text
    assets = re.findall(r'"(/static/[^"]+)"', page.text)
    assert {"/static/phone.css", "/static/phone.js", "/static/phone-qr.svg"} <= set(assets)
    for path in assets:
        assert c.get(path).status_code == 200, path
    # 서비스 화면은 같은 주소의 휴대폰 보기 안에만 들어갈 수 있다
    app = c.get("/")
    assert re.search(r"frame-ancestors 'self'(;|$)", app.headers["content-security-policy"])
    assert "x-frame-options" not in app.headers
    assert "<script>" not in page.text and "style=" not in page.text  # 스크립트와 스타일은 파일로만


def test_reply_button_only_when_a_reply_can_arrive(visitor):
    """회신을 준비하지 않은 문의를 보내도 「주최 측 회신 받기」가 생기지 않는다."""
    c = visitor()
    s = act(c, "play")["state"]
    other = next(x for x in s["cards"] if x["draft"] and x["draft"]["status"] == "pending" and "예비 창업가" not in x["title"])
    s = act(c, "approve", draft_id=other["draft"]["draft_id"])["state"]
    assert not s["replay"]["can_step"] and s["replay"]["reply_for"] == []


def on_screen(s):
    """화면에 보이는 것: 벽에 걸린 마감 전 카드의 판단별 수와, 「알림에서 제외한 공고」 칸의 항목 수."""
    wall = [x for x in s["cards"] if x["days_left"] is None or x["days_left"] >= 0]
    count = {k: sum(x["decision"] == k for x in wall) for k in ("NOTIFY", "HOLD")}
    return {**count, "SILENT": len(s["silent"]), "FAILED": sum(x["decision"] is None for x in wall)}


def test_header_counts_follow_what_is_on_screen(visitor):
    """맨 위 건수는 공고가 도착했을 때의 판단이 아니라 지금 화면에 보이는 것을 세고, 판단이 바뀌면 따라 바뀐다."""
    c = visitor(empty=False)
    s = c.get("/api/state").json()
    # 정정 공고는 원래 공고와 카드 하나다. 도착한 글마다 세던 때는 카드 3장에 알림 2 · 보류 2 로 나왔다
    assert len(s["cards"]) == 3 and s["counts"] == on_screen(s) == {"NOTIFY": 1, "HOLD": 2, "SILENT": 8, "FAILED": 0}
    # 주최 측 회신으로 보류가 알림이 된다
    s = act(c, "approve", draft_id=card(s, "예비 창업가")["draft"]["draft_id"])["state"]
    s = act(c, "step")["state"]
    assert s["counts"] == on_screen(s) and (s["counts"]["NOTIFY"], s["counts"]["HOLD"]) == (2, 1)
    # 이번 활동 제외: 알림에서 빠져 제외 칸으로 간다
    s = act(c, "exclude", opp_id=card(s, "예비 창업가")["opp_id"])["state"]
    assert s["counts"] == on_screen(s) and (s["counts"]["NOTIFY"], s["counts"]["SILENT"]) == (1, 9)
    # 이 유형 추천 끄기
    s = act(c, "block", opp_id=card(s, "AI 해커톤")["opp_id"])["state"]
    assert s["counts"] == on_screen(s) and s["counts"]["NOTIFY"] == 0
    # 프로필 변경: 졸업이 늦어지면 보류가 알림이 된다
    s = act(c, "profile", profile={**s["profile"], "blocked_types": [], "expected_graduation": "2027-08"})["state"]
    assert s["counts"] == on_screen(s) and s["counts"]["HOLD"] == 0
    # 처음부터 다시 보기와 다음 공고 받기
    s = act(c, "reset")["state"]
    assert s["counts"] == on_screen(s) == {"NOTIFY": 0, "HOLD": 0, "SILENT": 0, "FAILED": 0}
    s = act(c, "step")["state"]
    assert s["counts"] == on_screen(s) == {"NOTIFY": 1, "HOLD": 0, "SILENT": 0, "FAILED": 0}
    s = act(c, "step")["state"]  # 다른 경로로 다시 올라온 같은 공고는 제외 칸에 하나 더 놓인다
    assert s["counts"] == on_screen(s) == {"NOTIFY": 1, "HOLD": 0, "SILENT": 1, "FAILED": 0}
    # 공고 묶음 바꾸기
    s = act(c, "dataset", dataset="field")["state"]
    assert s["counts"] == on_screen(s) and sum(s["counts"].values()) == len(s["cards"]) + len(s["silent"])


def test_nickname_is_kept_apart_from_the_judging_profile(visitor, tmp_path):
    """부르는 이름은 판정 프로필 밖에 두어 판정기가 받지 않고, 처음부터 다시 보기와 공고 묶음 바꾸기에도 남는다."""
    c = visitor(empty=False)
    s = c.get("/api/state").json()
    assert s["nickname"] == "란신"
    out = act(c, "profile", profile=s["profile"], nickname="  우진 \t 박  ")
    assert out["state"]["nickname"] == "우진 박" and out["judged"] == []
    assert act(c, "reset")["state"]["nickname"] == "우진 박"
    s = act(c, "dataset", dataset="field")["state"]
    assert s["nickname"] == "우진 박"
    profile = LedgerReader(ledgers(tmp_path)[0]).get_profile()  # 판정기가 읽는 프로필
    assert "nickname" not in profile and "우진" not in json.dumps(profile, ensure_ascii=False)
    assert "20자" in act(c, "profile", 400, profile=s["profile"], nickname="가" * 21)["detail"]
    act(c, "profile", 400, profile=s["profile"], nickname="우\u202e진")  # 글자 방향을 바꾸는 보이지 않는 문자
    act(c, "profile", 422, profile={**s["profile"], "nickname": "우진"})  # 판정 프로필 안에는 넣을 수 없다
    assert c.get("/api/state").json()["nickname"] == "우진 박"
    assert act(c, "profile", profile=s["profile"], nickname="")["state"]["nickname"] == ""  # 이름 없이 인사한다
    assert act(c, "profile", profile=s["profile"])["state"]["nickname"] == ""  # 이름을 보내지 않으면 그대로
    assert visitor(empty=False).get("/api/state").json()["nickname"] == "란신"  # 다른 접속자와 섞이지 않는다


def test_nickname_can_be_restored_after_the_server_forgets(visitor):
    """무료 서버가 잠들어 장부가 지워지면, 화면이 브라우저에 적어 둔 이름을 nickname 으로 한 번 되살려 보낸다."""
    c = visitor(empty=False)
    s = c.get("/api/state").json()
    assert (s["nickname"], s["nickname_saved"]) == ("란신", False)  # 기본 이름: 되살릴 차례
    assert act(c, "reset")["state"]["nickname_saved"] is False  # 처음부터 다시 봐도 저장한 것으로 치지 않는다
    out = act(c, "nickname", nickname=" 우진 ")
    assert (out["state"]["nickname"], out["state"]["nickname_saved"], out["judged"]) == ("우진", True, [])
    assert c.get("/api/state").json()["feed"] == []  # 판단도 이벤트도 생기지 않는다
    assert "20자" in act(c, "nickname", 400, nickname="가" * 21)["detail"]
    act(c, "nickname", 400)
    s = act(c, "nickname", nickname="")["state"]  # 지운 이름도 저장한 것이다. 기본 이름으로 돌아가지 않는다
    assert (s["nickname"], s["nickname_saved"]) == ("", True)
    assert act(c, "dataset", dataset="field")["state"]["nickname_saved"] is True


def test_silent_items_carry_the_poster_category(visitor):
    """「알림에서 제외한 공고」 칸은 흐린 포스터로 보여 준다. 벽의 포스터와 같은 그림이 되도록 활동 유형을 함께 보낸다."""
    s = visitor(empty=False).get("/api/state").json()
    by_title = {x["title"]: x["category"] for x in s["silent"]}
    assert by_title["가상전자 대학생 서포터즈 7기"] == "서포터즈" and by_title["2027 겨울 스타트업 캠프"] == "창업"
    assert all("category" in x for x in s["silent"])


def test_service_page_has_no_inline_script_or_style(visitor):
    """CSP(default-src 'self')가 막는 인라인 스크립트와 스타일을 화면 파일에 쓰지 않는다."""
    page = visitor(empty=False).get("/").text
    assert "style=" not in page and "<style" not in page
    assert all('src="/static/' in tag for tag in re.findall(r"<script[^>]*>", page))
    js = "".join(p.read_text(encoding="utf-8") for p in Path(web.WEB).glob("*.js"))
    assert 'setAttribute("style"' not in js and "setAttribute('style'" not in js
    assert "https://" not in (Path(web.WEB) / "style.css").read_text(encoding="utf-8")  # 글꼴과 그림은 같은 주소에서만


# --- CV ---------------------------------------------------------------------------

CV_SAMPLE = (Path(web.WEB) / "cv-sample.txt").read_text(encoding="utf-8")


def post_cv(c, text, status=200):
    r = c.post("/api/cv", json={"text": text})
    assert r.status_code == status, r.text
    return r.json()


def test_cv_suggests_without_saving_the_profile_or_judging(visitor, tmp_path):
    c = visitor(empty=False)
    before = c.get("/api/state").json()
    out = post_cv(c, CV_SAMPLE)
    assert out["judged"] == [] and out["state"]["profile"] == before["profile"]  # 고르기 전에는 프로필을 바꾸지 않는다
    assert out["found"]["suggest"]["major"]["value"] == "산업공학" and out["found"]["hidden"] == 5
    assert out["state"]["cv"]["experiences"] == 5
    fits = {x["title"]: [f["label"] for f in x["fit"]] for x in out["state"]["cards"]}
    assert fits["[정정] 2027 캠퍼스 AI 해커톤"] == ["해커톤", "AI"]
    assert all("fit" in x for x in before["cards"]) and all(x["fit"] == [] for x in before["cards"])
    # 장부에는 연락처를 지운 줄만 남는다
    (path,) = ledgers(tmp_path)
    with Ledger(path) as db:
        kept = db.get_meta("cv")
    assert kept and "010-0000-0000" not in kept and "example.com" not in kept and "가상로" not in kept


def test_cv_survives_reset_and_dataset_switch_and_can_be_cleared(visitor):
    c = visitor(empty=False)
    post_cv(c, CV_SAMPLE)
    assert act(c, "reset")["state"]["cv"] is not None
    s = act(c, "dataset", dataset="field")["state"]
    assert s["cv"] is not None and any(x["fit"] for x in s["cards"])
    s = act(c, "cv_clear")["state"]
    assert s["cv"] is None and all(x["fit"] == [] for x in s["cards"])


def test_cv_input_errors(visitor):
    c = visitor(empty=False)
    assert "CV 내용" in post_cv(c, "  ", 400)["detail"]
    assert "학력이나 경험" in post_cv(c, "안녕하세요 반갑습니다 잘 부탁드립니다", 400)["detail"]
    assert c.post("/api/cv", json={"text": "가" * 30001}).status_code == 422
    r = c.post("/api/cv/pdf", content=make_pdf([]), headers={"content-type": "application/pdf"})
    assert r.status_code == 400 and "CV 글을 붙여 넣어" in r.json()["detail"]


def test_cv_pdf(visitor):
    c = visitor(empty=False)
    r = c.post("/api/cv/pdf", content=make_pdf(["Experience", "2025 AI hackathon team lead", "Data analysis club"]),
               headers={"content-type": "application/pdf"})
    assert r.status_code == 200, r.text
    found = r.json()["found"]
    assert [x["value"] for x in found["suggest"]["interests"]] == ["해커톤"] and "AI" in [x["value"] for x in found["suggest"]["topics"]]


def test_outline_endpoint(visitor):
    c = visitor(empty=False)
    opp = next(x["opp_id"] for x in c.get("/api/state").json()["cards"] if "데이터 챌린지" in x["title"])
    bare = c.get(f"/api/outline/{opp}").json()
    assert not bare["has_cv"] and bare["sections"][1]["cv"] == []
    post_cv(c, CV_SAMPLE)
    o = c.get(f"/api/outline/{opp}").json()
    assert o["has_cv"] and any("데이터 분석 동아리" in x for x in o["sections"][1]["cv"])
    assert c.get("/api/outline/nope").status_code == 404


def attempts(path):
    with Ledger(ledgers(path)[0]) as db:
        return db.one("SELECT COUNT(*) AS n FROM attempts")["n"]


def test_missed_moves_a_silent_notice_to_alerts_and_back(visitor, tmp_path):
    """「이건 알려 줬어야 해요」: 이유를 남기고 알림으로 옮긴다. 판정기는 부르지 않고, 되돌리면 원래 판단으로 돌아간다."""
    c = visitor()
    s = act(c, "play")["state"]
    item = next(x for x in s["silent"] if x["can_missed"])
    before, tried = s["counts"], attempts(tmp_path)
    note = "학교 공지에는   우리 과도 된다고 했어요"
    s = act(c, "missed", opp_id=item["opp_id"], why="eligible", note=note)["state"]
    k = next(x for x in s["cards"] if x["opp_id"] == item["opp_id"])
    assert (k["decision"], k["reason_code"]) == ("NOTIFY", "user_missed")
    assert k["missed"] == {"why": "eligible", "note": "학교 공지에는 우리 과도 된다고 했어요", "was": item["reason_code"]}
    assert k["reason"].startswith("알려 주신 대로 알림으로 옮겼어요.") and item["reason"].rstrip(".") in k["reason"]
    assert all(x["opp_id"] != item["opp_id"] for x in s["silent"])
    assert s["counts"]["NOTIFY"] == before["NOTIFY"] + 1 and s["counts"]["SILENT"] == before["SILENT"] - 1
    assert any(f["kind"] == "action" and f["code"] == "missed" for f in s["feed"])
    due = [i for i in k["checklist"] if "마감 전에" in i["label"]]
    assert all("마감" in i["quote"] for i in due)  # 「접수 시작」 줄이 아니라 마감이 적힌 줄
    assert attempts(tmp_path) == tried  # 모델을 부르지 않았다
    # 프로필을 바꿔 다시 판단해도 사용자가 옮긴 공고는 그대로 둔다
    p = {**s["profile"], "regions": [*s["profile"]["regions"], "제주"]}
    s = act(c, "profile", profile=p)["state"]
    assert next(x for x in s["cards"] if x["opp_id"] == item["opp_id"])["reason_code"] == "user_missed"
    # 되돌리기: 그 사이 프로필이 바뀌었으므로 다시 판단한다
    s = act(c, "missed_undo", opp_id=item["opp_id"])["state"]
    back = next(x for x in s["silent"] if x["opp_id"] == item["opp_id"])
    assert back["reason_code"] == item["reason_code"] and back["can_missed"]
    assert all(x["opp_id"] != item["opp_id"] for x in s["cards"])


def test_missed_undo_without_changes_reuses_the_old_judgment(visitor, tmp_path):
    c = visitor()
    s = act(c, "play")["state"]
    item = next(x for x in s["silent"] if x["can_missed"])
    act(c, "missed", opp_id=item["opp_id"], why="interested")
    tried = attempts(tmp_path)
    s = act(c, "missed_undo", opp_id=item["opp_id"])["state"]
    back = next(x for x in s["silent"] if x["opp_id"] == item["opp_id"])
    assert (back["reason_code"], back["reason"]) == (item["reason_code"], item["reason"])
    assert attempts(tmp_path) == tried
    hist = c.get(f"/api/notice/{item['opp_id']}").json()["timeline"]
    assert [t["code"] for t in hist if t["kind"] == "action"] == ["missed", "missed_undo"]
    assert next(t for t in hist if t["code"] == "missed")["detail"]["why"] == "interested"


def test_missed_only_where_it_makes_sense(visitor):
    c = visitor()
    s = act(c, "play")["state"]
    for x in s["silent"]:
        if x["reason_code"] in ("duplicate", "stale_repost", "deadline_conflict", "excluded_by_user", "type_blocked", "closed"):
            assert not x["can_missed"], x["reason_code"]
    alert = next(x for x in s["cards"] if x["decision"] == "NOTIFY")
    assert "알림으로 옮길 수 없는" in act(c, "missed", 400, opp_id=alert["opp_id"], why="other")["detail"]
    item = next(x for x in s["silent"] if x["can_missed"])
    assert "이유를 골라" in act(c, "missed", 400, opp_id=item["opp_id"])["detail"]
    act(c, "missed", 422, opp_id=item["opp_id"], why="because")
    assert "옮긴 공고가 아니" in act(c, "missed_undo", 400, opp_id=item["opp_id"])["detail"]
    # 사용자가 제외한 공고는 「제외 취소」가 따로 있다
    s = act(c, "exclude", opp_id=alert["opp_id"])["state"]
    mine = next(x for x in s["silent"] if x["opp_id"] == alert["opp_id"])
    assert mine["can_restore"] and not mine["can_missed"]
