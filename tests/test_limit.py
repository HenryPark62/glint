"""하루 모델 요청 한도와 미리 판정해 둔 장부."""

import json
import sys
from types import SimpleNamespace

import pytest

from glint import __main__ as cli
from glint.judge.limit import VISITOR, DailyLimit, service_error, with_daily_limit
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


# --- 모델이 답하지 못하면 키워드 규칙이 대신 판단한다 ---------------------------------------


class ServiceDown(Exception):
    """제공사의 요청 한도 초과처럼 상태 코드 429 를 단 오류."""

    status_code = 429


class DownModel(RuleStubJudge):
    """부를 때마다 make() 가 만든 오류를 내는 모델 판정기. 실패하기 전에 모델 요청 1회를 보냈다고 적는다."""

    name = "deep_agent"

    def __init__(self, make):
        super().__init__()
        self.make, self.calls = make, 0

    def judge(self, ctx, reader, feedback):
        self.calls += 1
        e = self.make()
        e.judge_trace = {"model": "gemini-test", "steps": [{"type": "rules", "result": "pass"}, {"type": "model_request", "n": 1}]}
        raise e


def test_service_errors_are_told_apart_from_answer_problems():
    class GoogleRateLimitError(Exception):
        pass

    class Wrapped(Exception):
        pass

    assert service_error(TimeoutError("응답 없음"))
    assert service_error(ConnectionError("연결 끊김"))
    assert service_error(ServiceDown("429 RESOURCE_EXHAUSTED"))
    assert service_error(GoogleRateLimitError("요청 한도"))
    try:
        try:
            raise ServiceDown("429")
        except ServiceDown as cause:
            raise Wrapped("감싼 오류") from cause
    except Wrapped as e:
        assert service_error(e)  # 감싼 예외는 원인까지 따라간다
    # 판정기의 답 검사는 모델 서비스 오류가 아니다. 이런 오류는 전처럼 한 번 더 시도한다
    assert not service_error(ValueError("구조화된 판정 결과가 없습니다"))
    assert not service_error(RuntimeError("모델 요청 상한(8회)에 도달했습니다"))


def test_model_pauses_after_a_service_error_and_comes_back():
    now = [1000.0]
    model, rules = DownModel(lambda: ServiceDown("429")), Rules()
    j = DailyLimit(model, rules, limit=100, pause=120, clock=lambda: now[0])
    with pytest.raises(ServiceDown):
        j.judge(None, None, [])
    assert j.usage() == {"used": 1, "limit": 100, "reached": False, "paused": 120} and j.name == "stub"
    j.judge(None, None, [])
    assert (model.calls, rules.calls) == (1, 1)  # 멈춘 동안은 모델을 부르지 않는다
    now[0] += 121
    assert "paused" not in j.usage() and j.name == "deep_agent"
    with pytest.raises(ServiceDown):
        j.judge(None, None, [])
    assert model.calls == 2
    # 답 검사 오류는 멈추지 않는다
    j = DailyLimit(DownModel(lambda: ValueError("구조화된 판정 결과가 없습니다")), rules, limit=100, clock=lambda: now[0])
    with pytest.raises(ValueError):
        j.judge(None, None, [])
    assert "paused" not in j.usage() and j.name == "deep_agent"


def _play(tmp_path, monkeypatch, judge):
    """첫 장부를 받은 뒤 처음부터 다시 받아 시연 예제를 모두 판단한다. 화면 상태를 돌려준다."""
    from fastapi.testclient import TestClient

    from glint import web

    monkeypatch.setattr(web, "judge", judge)
    monkeypatch.setattr(web, "SESSIONS", tmp_path)
    monkeypatch.setattr(web, "_seeds", {})
    c = TestClient(web.app)
    c.get("/api/state")
    c.post("/api/act", json={"action": "reset"})
    return c.post("/api/act", json={"action": "play"}).json()["state"]


def test_rules_judge_instead_when_the_model_service_is_down(tmp_path, monkeypatch):
    model = DownModel(lambda: ServiceDown("Error calling model 'gemini-test' (RESOURCE_EXHAUSTED): 429 RESOURCE_EXHAUSTED"))
    s = _play(tmp_path, monkeypatch, DailyLimit(model, RuleStubJudge(), limit=100, per_visitor=40))
    assert model.calls == 1  # 첫 오류 뒤로는 다시 시도하지도, 다음 공고에서 부르지도 않는다
    assert not [f for f in s["feed"] if f.get("code") == "FAILED"]  # 「확인하지 못했어요」가 없다
    assert len(s["week"]) == 12 and s["judge"] == "stub" and s["limit"]["paused"] > 0
    hows = [f["how"] for f in s["feed"] if f.get("how")]
    first = [h for h in hows if len(h["tries"]) == 2]
    assert len(first) == 1
    failed, ruled = first[0]["tries"]
    assert failed["judge"] == "deep_agent" and not failed["ok"] and failed["problem"] == "모델 제공사의 요청 한도에 걸렸어요"
    assert ruled["judge"] == "stub" and ruled["ok"] and ruled["steps"] == [{"type": "instead", "why": "error"}]
    rest = [h for h in hows if len(h["tries"]) == 1]
    assert rest and all(h["tries"][0]["steps"] == [{"type": "instead", "why": "paused"}] for h in rest)


def test_rules_judge_instead_after_the_model_fails_twice(tmp_path, monkeypatch):
    model = DownModel(lambda: ValueError("구조화된 판정 결과가 없습니다"))
    s = _play(tmp_path, monkeypatch, DailyLimit(model, RuleStubJudge(), limit=100, per_visitor=40))
    assert not [f for f in s["feed"] if f.get("code") == "FAILED"] and "paused" not in s["limit"]
    hows = [f["how"] for f in s["feed"] if f.get("how")]
    assert hows and all([t["judge"] for t in h["tries"]] == ["deep_agent", "deep_agent", "stub"] for h in hows)
    assert all(h["tries"][-1]["steps"] == [{"type": "instead", "why": "error"}] for h in hows)
    assert model.calls == 2 * len(hows)  # 답 검사 오류는 전처럼 한 번 더 시도한 뒤 대신한다


def test_screen_says_why_the_model_failed():
    from glint import web

    assert web._problem("GoogleRateLimitError: Error calling model 'x' (RESOURCE_EXHAUSTED): 429 RESOURCE_EXHAUSTED") == "모델 제공사의 요청 한도에 걸렸어요"
    assert web._problem("TimeoutError: 모델 응답 없음") == "모델이 제시간에 답하지 않았어요"
    assert web._problem("GoogleAuthenticationError: API key not valid") == "모델 키를 확인하지 못했어요"
    assert web._problem("ChatGoogleGenerativeAIError: 503 UNAVAILABLE") == "모델 서버에 오류가 났어요"
    assert web._problem("RuntimeError: 모델 요청 상한(8회)에 도달했습니다") == "모델 요청 상한(8회)에 도달했습니다"
    assert web._problem("ValueError: 구조화된 판정 결과가 없습니다") == "구조화된 판정 결과가 없습니다"
