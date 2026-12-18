"""하루 모델 요청 한도와 미리 판정해 둔 장부."""

import json
import sys
from types import SimpleNamespace

import pytest

from glint import __main__ as cli
from glint.judge.limit import VISITOR, DailyLimit, with_daily_limit
from glint.judge.stub import RuleStubJudge
from glint.ledger import Ledger
from glint.replay import DATASETS, build_seed, fingerprint, seed_matches


class Model:
    """판정 한 번에 모델 요청 2회를 쓰는 가짜 판정기."""

    name = "deep_agent"
    calls = 0

    def judge(self, ctx, reader, feedback):
        self.calls += 1
        return SimpleNamespace(steps=[{"type": "rules", "result": "pass"}, {"type": "model_request", "n": 1}, {"type": "model_request", "n": 2}])


class Rules:
    name = "stub"
    calls = 0

    def judge(self, ctx, reader, feedback):
        self.calls += 1
        return SimpleNamespace(steps=[{"type": "rules", "result": "closed"}])


def test_falls_back_to_rules_when_the_day_is_used_up(tmp_path):
    day = ["2026-12-15"]
    usage = tmp_path / "usage.json"
    model, rules = Model(), Rules()
    j = DailyLimit(model, rules, limit=3, path=usage, today=lambda: day[0])
    assert j.name == "deep_agent"
    j.judge(None, None, [])
    j.judge(None, None, [])  # 2회 쓴 뒤 한도 3 안이라 한 번 더 모델을 부른다
    assert j.usage() == {"used": 4, "limit": 3, "reached": True} and j.name == "stub"
    j.judge(None, None, [])
    assert (model.calls, rules.calls) == (2, 1)
    assert json.loads(usage.read_text()) == {"day": "2026-12-15", "requests": 4}
    # 서버를 다시 켜도 같은 날이면 이어서 막는다
    assert DailyLimit(Model(), Rules(), limit=3, path=usage, today=lambda: day[0]).reached
    day[0] = "2026-12-16"
    assert not j.reached and j.name == "deep_agent"


def test_failed_attempts_count_the_requests_they_sent():
    class Broken(Model):
        def judge(self, ctx, reader, feedback):
            e = TimeoutError("모델 응답 없음")
            e.judge_trace = {"steps": [{"type": "model_request", "n": 1}]}
            raise e

    j = DailyLimit(Broken(), Rules(), limit=5)
    with pytest.raises(TimeoutError):
        j.judge(None, None, [])
    assert j.usage()["used"] == 1


def test_rule_judge_is_not_limited(monkeypatch):
    monkeypatch.setenv("GLINT_DAILY_REQUESTS", "1")
    stub = RuleStubJudge()
    assert with_daily_limit(stub) is stub
    assert with_daily_limit(Model()).limit == 1


def test_prebuilt_ledger_matches_only_same_data_and_judge(tmp_path):
    _, events, profile = DATASETS["sample"]
    path = tmp_path / "sample.db"
    build_seed(path, events, profile, RuleStubJudge(), "sample")
    assert seed_matches(path, events, profile, "stub")
    assert not seed_matches(path, events, profile, "deep_agent")
    changed = tmp_path / "events.jsonl"
    changed.write_bytes(events.read_bytes().replace("해커톤".encode(), "공모전".encode(), 1))
    assert not seed_matches(path, changed, profile, "stub")
    crlf = tmp_path / "crlf.jsonl"
    crlf.write_bytes(events.read_bytes().replace(b"\n", b"\r\n"))
    assert fingerprint(crlf, profile) == fingerprint(events, profile)
    assert not seed_matches(tmp_path / "none.db", events, profile, "stub")


def test_seed_command_writes_both_ledgers(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["glint", "--judge", "stub", "seed", "--out", str(tmp_path)])
    assert cli.main() == 0
    for key in DATASETS:
        with Ledger(tmp_path / f"{key}.db", readonly=True) as db:
            assert db.get_meta("dataset") == key and db.get_meta("judge") == "stub"
    assert "실제 공고: 이벤트 51건" in capsys.readouterr().out


def test_screen_says_when_the_day_is_used_up(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from glint import web

    limited = DailyLimit(Model(), RuleStubJudge(), limit=0, path=None)
    monkeypatch.setattr(web, "judge", limited)
    monkeypatch.setattr(web, "SESSIONS", tmp_path)
    monkeypatch.setattr(web, "_seeds", {})
    s = TestClient(web.app).get("/api/state").json()
    assert s["judge"] == "stub" and s["limit"] == {"used": 0, "limit": 0, "reached": True}
    assert len(s["week"]) == 12  # 한도를 다 써도 키워드 규칙으로 화면은 그대로 돈다


def test_each_visitor_has_its_own_daily_limit():
    day = ["2026-12-18"]
    model, rules = Model(), Rules()
    j = DailyLimit(model, rules, limit=100, today=lambda: day[0], per_visitor=3)
    t = VISITOR.set("a")
    try:
        for _ in range(3):
            j.judge(None, None, [])
        assert (model.calls, rules.calls) == (2, 1)  # 2회씩 두 번 쓴 뒤 한도 3에 닿아 세 번째는 규칙이 판단
        assert j.usage()["visitor"] == {"used": 4, "limit": 3, "reached": True} and j.name == "stub"
    finally:
        VISITOR.reset(t)
    t = VISITOR.set("b")
    try:
        assert j.name == "deep_agent" and j.usage()["visitor"]["used"] == 0  # 다른 사람은 따로 센다
        j.judge(None, None, [])
        assert model.calls == 3
    finally:
        VISITOR.reset(t)
    # 화면 밖(명령줄, 미리 판정)은 접속자 한도를 세지 않고 서버 한도만 센다
    assert j.usage() == {"used": 6, "limit": 100, "reached": False} and j.name == "deep_agent"
    day[0] = "2026-12-19"
    t = VISITOR.set("a")
    try:
        assert not j.visitor_reached and j.usage()["visitor"]["used"] == 0  # 날이 바뀌면 다시 0부터
    finally:
        VISITOR.reset(t)


def test_visitor_limit_comes_from_the_environment(monkeypatch):
    monkeypatch.setenv("GLINT_VISITOR_REQUESTS", "7")
    assert with_daily_limit(Model()).per_visitor == 7


class CostlyRules(RuleStubJudge):
    """키워드 규칙으로 판단하지만 비용이 드는 판정기인 척한다. 누가 불렀는지 적어 둔다."""

    name = "deep_agent"

    def __init__(self):
        super().__init__()
        self.seen = []

    def judge(self, ctx, reader, feedback):
        self.seen.append(VISITOR.get())
        return super().judge(ctx, reader, feedback)


def test_first_ledger_never_calls_the_model_and_each_visitor_is_limited(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from glint import web

    inner = CostlyRules()
    monkeypatch.setattr(web, "judge", DailyLimit(inner, RuleStubJudge(), limit=100, per_visitor=2))
    monkeypatch.setattr(web, "SESSIONS", tmp_path)
    monkeypatch.setattr(web, "_seeds", {})
    a = TestClient(web.app)
    s = a.get("/api/state").json()
    # 미리 판정한 장부가 없으면 첫 장부는 키워드 규칙으로 채운다. 모델은 부르지 않는다
    assert inner.seen == [] and len(s["week"]) == 12
    assert s["judge"] == "deep_agent" and s["seed_judge"] == "stub"
    assert s["limit"]["visitor"] == {"used": 0, "limit": 2, "reached": False}
    assert a.post("/api/act", json={"action": "dataset", "dataset": "field"}).status_code == 200
    assert inner.seen == []  # 실제 공고로 바꿔도 마찬가지
    a.post("/api/act", json={"action": "dataset", "dataset": "sample"})
    a.post("/api/act", json={"action": "reset"})
    s = a.post("/api/act", json={"action": "play"}).json()["state"]
    sid = a.cookies.get(web.COOKIE)
    # 한 사람이 쓸 수 있는 2회를 다 쓰면 그 사람의 남은 판정은 키워드 규칙이 맡는다
    assert inner.seen == [sid, sid]
    assert s["limit"]["visitor"] == {"used": 2, "limit": 2, "reached": True} and s["judge"] == "stub"
    assert s["seed_judge"] is None  # 처음부터 다시 받았으므로
    b = TestClient(web.app)
    t = b.get("/api/state").json()
    assert t["judge"] == "deep_agent" and t["limit"]["visitor"]["used"] == 0 and t["limit"]["used"] == 2


def test_screen_knows_whether_langsmith_tracing_is_on(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from glint import web

    monkeypatch.setattr(web, "SESSIONS", tmp_path)
    monkeypatch.setattr(web, "_seeds", {})
    for k in ("LANGSMITH_TRACING", "LANGCHAIN_TRACING_V2", "LANGSMITH_API_KEY", "LANGCHAIN_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    c = TestClient(web.app)
    assert c.get("/api/state").json()["tracing"] is False  # 꺼져 있으면 화면은 「실행 ID」라고 쓴다
    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    assert c.get("/api/state").json()["tracing"] is False  # 키가 없으면 올라가지 않는다
    monkeypatch.setenv("LANGSMITH_API_KEY", "lsv2_test")
    assert c.get("/api/state").json()["tracing"] is True
