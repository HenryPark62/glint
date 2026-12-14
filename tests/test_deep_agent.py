"""Deep Agents 판정기 연결 검사. API 키 없이 실제 create_deep_agent 그래프를 돌린다.

모델 자리에는 각본대로 움직이는 가짜 채팅 모델을 넣는다. 가짜 모델은 첫 요청에서 읽기 도구 다섯 개를
부르고, 도구 결과(ToolMessage)만 보고 임시 규칙 판정기와 같은 논리로 JudgeResult 를 낸다.
그래서 여기서 확인하는 것은 도구 왕복·구조화 출력·서버 검증·장부 기록의 연결이지, 모델의 판단력이 아니다.
"""

import json

import pytest

pytest.importorskip("deepagents")

from langchain_core.language_models.chat_models import BaseChatModel  # noqa: E402
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage  # noqa: E402
from langchain_core.outputs import ChatGeneration, ChatResult  # noqa: E402

from glint.judge import load_judge  # noqa: E402
from glint.judge.deep_agent import READ_TOOLS, DeepAgentJudge, task_message  # noqa: E402
from glint.judge.stub import RuleStubJudge  # noqa: E402
from glint.scenarios import run_scenarios  # noqa: E402
from glint.schema import JudgeContext, Profile  # noqa: E402

from test_glint import judgment, make, notice_event, play_all  # noqa: E402,F401


def _content(m: ToolMessage):
    return json.loads(m.content) if isinstance(m.content, str) else m.content


class Scripted(BaseChatModel):
    """도구 다섯 개를 부른 뒤, 돌려받은 자료로만 판정하는 가짜 모델."""

    calls_tools: bool = True
    loop_forever: bool = False
    bound: list = []
    requests: int = 0
    tasks: list = []

    @property
    def _llm_type(self) -> str:
        return "glint-scripted"

    def bind_tools(self, tools, **kwargs):
        self.bound = [t.get("name") if isinstance(t, dict) else getattr(t, "name", None) for t in tools]
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        self.requests += 1
        task = next(m.content for m in messages if isinstance(m, HumanMessage))
        self.tasks.append(task)
        ctx = JudgeContext.model_validate_json(task.split("요청: ", 1)[1].split("\n", 1)[0])
        results = {m.name: _content(m) for m in messages if isinstance(m, ToolMessage)}
        if self.loop_forever or (self.calls_tools and not results):
            calls = []
            for i, name in enumerate(READ_TOOLS):
                args = {} if name == "get_profile" else {"opp_id": ctx.opp_id}
                if name == "read_notice":
                    args["version"] = ctx.version
                calls.append({"name": name, "args": args, "id": f"c{self.requests}-{i}"})
            return ChatResult(generations=[ChatGeneration(message=AIMessage(content="", tool_calls=calls))])
        profile = dict(results.get("get_profile") or {})
        profile.pop("profile_version", None)
        notice = results.get("read_notice") or {"spans": [], "activity_period": None, "deadline": None,
                                                 "category": None, "location": None, "title": ""}
        result = RuleStubJudge()._decide(ctx, notice, Profile(**profile) if profile else Profile(degree="학부", status="재학"),
                                         results.get("read_reply", []))
        call = {"name": "JudgeResult", "args": result.model_dump(mode="json"), "id": f"r{self.requests}"}
        msg = AIMessage(content="", tool_calls=[call],
                        usage_metadata={"input_tokens": 100, "output_tokens": 20, "total_tokens": 120})
        return ChatResult(generations=[ChatGeneration(message=msg)])


def test_real_graph_runs_all_planned_scenarios():
    failed = [f"{c.scenario}: {c.detail}" for c in run_scenarios(DeepAgentJudge(model=Scripted())) if not c.ok]
    assert not failed


def test_model_sees_only_read_tools_and_structured_output(make):
    model = Scripted()
    r = make([notice_event("A")], judge=DeepAgentJudge(model=model))
    play_all(r)
    assert sorted(model.bound) == sorted([*READ_TOOLS, "JudgeResult"])
    j = judgment(r, "A")
    assert (j["decision"], j["verified"], j["decided_by"]) == ("NOTIFY", 1, "deep_agent")
    a = r.db.one("SELECT * FROM attempts WHERE event_id='A'")
    assert a["ok"] == 1 and a["run_id"] and (a["input_tokens"], a["output_tokens"]) == (100, 20)


def test_rules_finish_without_calling_the_model(make):
    model = Scripted()
    r = make([notice_event("A", deadline="2026년 12월 1일")], judge=DeepAgentJudge(model=model))
    play_all(r)
    assert judgment(r, "A")["reason_code"] == "closed"
    assert model.requests == 0
    assert r.db.one("SELECT model FROM attempts WHERE event_id='A'")["model"] == "rules"


def test_skipping_read_tools_is_an_error_not_a_decision(make):
    r = make([notice_event("A")], judge=DeepAgentJudge(model=Scripted(calls_tools=False)))
    play_all(r)
    j = judgment(r, "A")
    assert (j["status"], j["decision"]) == ("error", None)
    assert "읽기 도구를 호출하지 않았습니다" in r.db.one("SELECT errors FROM attempts")["errors"][0]


def test_call_limit_stops_a_looping_agent(make):
    model = Scripted(loop_forever=True)
    r = make([notice_event("A")], judge=DeepAgentJudge(model=model, max_calls=3))
    play_all(r)
    assert judgment(r, "A")["status"] == "error"
    assert model.requests == 3 * 2  # 상한 3회 × 서버의 시도 2회
    assert "상한" in r.db.one("SELECT errors FROM attempts")["errors"][0]


def test_retry_tells_the_agent_what_failed():
    ctx = JudgeContext(opp_id="OPP-001", version=1, profile_version=1, trigger="new_notice", now="2026-12-14T09:00")
    text = task_message(ctx, ["s99: 원문에 없는 구간입니다"])
    assert JudgeContext.model_validate_json(text.split("요청: ", 1)[1].split("\n", 1)[0]) == ctx
    assert text.endswith("이전 시도의 문제: s99: 원문에 없는 구간입니다")


def test_selected_by_environment(monkeypatch):
    monkeypatch.setenv("GLINT_JUDGE", "glint.judge.deep_agent:build")
    assert load_judge().name == "deep_agent"


def test_missing_model_setting_is_reported(make, monkeypatch):
    monkeypatch.delenv("GLINT_MODEL", raising=False)
    r = make([notice_event("A")], judge=DeepAgentJudge())
    play_all(r)
    assert "GLINT_MODEL" in r.db.one("SELECT errors FROM attempts")["errors"][0]
