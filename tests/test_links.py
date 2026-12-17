"""신청 페이지 주소(url) 점검.

시연 예제는 지어낸 공고라 신청 페이지가 없다. 가짜 주소를 넣으면 화면의 「신청 페이지 열기」가 아무 데도 가지 않으므로
주소를 비워 두고, 화면은 주소가 없는 공고에 신청 안내를 보여 준다. 주소를 비워도 중복·정정 판별과 판단은 그대로여야 한다.
"""

from pathlib import Path
from urllib.parse import urlparse

import pytest
from fastapi.testclient import TestClient

from glint import web
from glint.evaluate import evaluate
from glint.judge.stub import RuleStubJudge
from glint.ledger import Ledger
from glint.replay import FIELD_EVENTS, MALANXIN_EVENTS, SAMPLE_EVENTS, SAMPLE_PROFILE, Replayer, load_events

# 예시용으로 남겨 둔 이름(RFC 2606, 6761). 눌러도 실제 신청 페이지로 가지 않는다
RESERVED = ("example.com", "example.org", "example.net", "localhost")
RESERVED_TLDS = (".example", ".test", ".invalid", ".localhost")


def is_real(url: str) -> bool:
    u = urlparse(url)
    host = u.hostname or ""
    reserved = host in RESERVED or host.endswith(tuple(f".{d}" for d in RESERVED)) or host.endswith(RESERVED_TLDS)
    return u.scheme in ("http", "https") and "." in host and not reserved


def notice_urls(path: Path) -> dict[str, str | None]:
    """공고 글(new_notice · repost · correction)마다 적힌 주소."""
    return {e.event_id: e.payload.get("url") for e in load_events(path) if "raw_text" in e.payload and "in_reply_to" not in e.payload}


def test_url_check_itself():
    assert is_real("https://linkareer.com/activity/370903") and is_real("https://www.skku.edu/x")
    assert not any(map(is_real, ["https://example.com/notice/1", "https://board.example.org", "http://localhost:8000", "https://a.test", "javascript:alert(1)"]))


def test_demo_notices_have_no_made_up_application_page():
    urls = notice_urls(SAMPLE_EVENTS)
    assert len(urls) == 12 and all(u is None for u in urls.values()), urls


@pytest.mark.parametrize("path", [FIELD_EVENTS, MALANXIN_EVENTS], ids=["권인석 30건", "마란신 21건"])
def test_real_notices_link_to_real_sites(path):
    urls = notice_urls(path)
    assert any(urls.values()) and all(is_real(u) for u in urls.values() if u), urls


def test_reposts_and_correction_are_still_matched_without_urls(tmp_path):
    """같은 활동은 주소가 아니라 제목 · 주최 · 날짜로 찾는다. E002 는 E001 재게시, E012 는 정정, E013 은 정정 전 글이다."""
    with Ledger(tmp_path / "x.db") as db:
        r = Replayer(db, RuleStubJudge())
        r.reset(SAMPLE_EVENTS, SAMPLE_PROFILE)
        assert all(s.ok for s in r.play())
        got = {a["event_id"]: (a["opp_id"], a["match"], a["version"]) for a in db.all("SELECT * FROM arrivals")}
    assert got["E002"] == ("OPP-001", "duplicate", 1)
    assert got["E010"] == ("OPP-002", "duplicate", 1)
    assert got["E012"] == ("OPP-001", "changed", 2)
    assert got["E013"] == ("OPP-001", "stale_repost", 2)
    assert [m for _, m, _ in got.values()].count("new") == 8


def test_demo_eval_is_unchanged():
    res = evaluate(RuleStubJudge(), SAMPLE_EVENTS, SAMPLE_EVENTS.with_name("events.sample.expected.jsonl"), SAMPLE_PROFILE)
    assert (res["matched"], res["total"], res["false_alert"], res["missed"]) == (12, 12, 0, 0)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(web, "SESSIONS", tmp_path)
    monkeypatch.setattr(web, "_seeds", {})
    return TestClient(web.app)


def test_notice_without_url_still_reaches_the_screen(client):
    """주소가 없는 공고도 카드와 상세가 빠짐없이 온다. 화면은 url 이 비면 「신청 안내」를 띄운다."""
    s = client.get("/api/state").json()
    notify = [c for c in s["cards"] if c["decision"] == "NOTIFY"]
    assert s["dataset"] == "sample" and notify and all(c["checklist"] for c in notify)
    for c in s["cards"]:
        n = client.get(f"/api/notice/{c['opp_id']}").json()
        assert c["url"] is None and n["url"] is None and n["title"] == c["title"] and n["original"]

    text = "교내 아이디어 공모전\n지원 자격: 국내 대학생 누구나, 졸업 예정자 포함\n접수 마감: 2027년 1월 12일\n장소: 온라인\n신청 방법: 학과 사무실에 신청서 제출"
    out = client.post("/api/act", json={"action": "inbox", "title": "교내 아이디어 공모전", "text": text}).json()
    pasted = next(c for c in out["state"]["cards"] if c["source"] == "수신함")
    assert pasted["decision"] == "NOTIFY" and pasted["url"] is None

    s = client.post("/api/act", json={"action": "dataset", "dataset": "field"}).json()["state"]
    links = [c["url"] for c in s["cards"] if c["decision"] == "NOTIFY"]
    assert any(links) and all(is_real(u) for u in links if u), links


def test_screen_code_has_no_placeholder_links():
    for path in Path(web.WEB).glob("*.js"):
        assert "example.com" not in path.read_text(encoding="utf-8"), path.name
