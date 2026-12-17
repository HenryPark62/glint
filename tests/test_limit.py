"""하루 모델 요청 한도와 미리 판정해 둔 장부."""

import json
import sys
from types import SimpleNamespace

import pytest

from glint import __main__ as cli
from glint.judge.limit import DailyLimit, with_daily_limit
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
