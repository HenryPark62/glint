"""웹 서버 테스트. 시연 순서, 접속자 사이의 분리, 잘못된 입력을 확인한다."""

import os
import re
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from glint import web


@pytest.fixture
def visitor(tmp_path, monkeypatch):
    monkeypatch.setattr(web, "SESSIONS", tmp_path)
    monkeypatch.setattr(web, "_seed", None)

    def new(empty=True):
        c = TestClient(web.app)
        if empty:
            act(c, "reset")
        return c

    return new


def ledgers(path):
    return [p for p in path.glob("*.db") if p.name != "seed.db"]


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


def test_reply_waits_for_approval(visitor):
    c = visitor()
    s = act(c, "play")["state"]
    assert s["replay"]["waiting_reply"] and not s["replay"]["can_step"]
    act(c, "approve", draft_id=card(s, "예비 창업가")["draft"]["draft_id"])
    assert act(c, "step")["judged"][0]["before"] == "HOLD"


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


def test_first_visit_shows_a_filled_wall(visitor):
    s = visitor(empty=False).get("/api/state").json()
    assert [c["decision"] for c in s["cards"]].count("HOLD") == 2 and len(s["silent"]) == 8
    assert s["replay"]["waiting_reply"]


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
