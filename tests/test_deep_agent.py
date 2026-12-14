"""Deep Agents 판정기 연결 검사. API 키 없이 실제 create_deep_agent 그래프를 돌린다.

모델 자리에는 각본대로 움직이는 가짜 채팅 모델을 넣는다. 가짜 모델은 읽기 도구 다섯 개를 부르고,
돌려받은 도구 결과(ToolMessage)만 보고 임시 규칙 판정기와 같은 논리로 JudgeResult 를 낸다.
그래서 여기서 확인하는 것은 도구 왕복·구조화 출력·서버 검증·장부 기록의 연결과, 모델이 규칙을
어겼을 때 판정기가 막는지다. 모델의 판단력은 확인하지 않는다.
"""

import json

import pytest

pytest.importorskip("deepagents")

from langchain_core.language_models.chat_models import BaseChatModel  # noqa: E402
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage  # noqa: E402
from langchain_core.outputs import ChatGeneration, ChatResult  # noqa: E402

from glint.judge import load_judge  # noqa: E402
from glint.judge.deep_agent import READ_TOOLS, DeepAgentJudge, scope_problem, task_message  # noqa: E402
from glint.judge.stub import RuleStubJudge  # noqa: E402
from glint.scenarios import run_scenarios  # noqa: E402
from glint.schema import JudgeContext, Profile  # noqa: E402

from test_glint import judgment, make, notice_event, play_all  # noqa: E402,F401


def _reads(ctx, opp_id=None, tag="c"):
    calls = []
    for i, name in enumerate(READ_TOOLS):
        args = {} if name == "get_profile" else {"opp_id": opp_id or ctx.opp_id}
        if name == "read_notice":
            args["version"] = ctx.version
        calls.append({"name": name, "args": args, "id": f"{tag}{i}"})
    return calls


def _guess(ctx):
    """자료를 보지 않고 지어낸 답. span_id 는 대부분의 공고에 있는 값이다."""
    ev = {"source_type": "notice", "source_id": ctx.opp_id, "version": ctx.version, "span_id": "s02",
          "role": "eligibility", "quote": "지원 자격: 국내 대학생 (졸업 예정자 포함)"}
    return {"decision": "NOTIFY", "reason_code": "all_match", "reason": "읽지 않고 낸 답", "evidence": [ev],
            "next_action": {"type": "checklist", "checklist": [{"label": "신청하기", "evidence": ev}]}}


def _answer(ctx, results, quote=True):
    """도구 결과만으로 임시 규칙 판정기처럼 판단하고, 진짜 모델처럼 인용문을 원문에서 옮겨 적는다."""
    profile = dict(results["get_profile"])
    profile.pop("profile_version")
    notice, docs = results["read_notice"], results["read_faq"] + results["read_reply"]
    result = RuleStubJudge()._decide(ctx, notice, Profile(**profile), results["read_reply"])
    text = {("notice", notice["opp_id"], s["span_id"]): s["text"] for s in notice["spans"]}
    text.update({(d["source_type"], d["source_id"], s["span_id"]): s["text"] for d in docs for s in d["spans"]})
    if quote:
        for ev in result.evidence + [c.evidence for c in result.next_action.checklist]:
            ev.quote = text[(ev.source_type, ev.source_id, ev.span_id)]
    return result.model_dump(mode="json")


class Scripted(BaseChatModel):
    mode: str = "ok"
    bound: list = []
    requests: int = 0
    seen: list = []  # 마지막 요청에서 모델이 본 도구 결과 (이름, 상태, 내용 앞부분)

    @property
    def _llm_type(self) -> str:
        return "glint-scripted"

    def bind_tools(self, tools, **kwargs):
        self.bound = [t.get("name") if isinstance(t, dict) else getattr(t, "name", None) for t in tools]
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        self.requests += 1
        task = next(m.content for m in messages if isinstance(m, HumanMessage))
        ctx = JudgeContext.model_validate_json(task.split("요청: ", 1)[1].split("\n", 1)[0])
        tool_messages = [m for m in messages if isinstance(m, ToolMessage)]
        self.seen = [(m.name, m.status, str(m.content)[:40]) for m in tool_messages]
        results = {m.name: json.loads(m.content) if isinstance(m.content, str) else m.content
                   for m in tool_messages if m.status == "success" and m.name in READ_TOOLS}

        def say(*tool_calls, usage=None):
            return ChatResult(generations=[ChatGeneration(message=AIMessage(content="", tool_calls=list(tool_calls), usage_metadata=usage))])

        def final(args):
            return {"name": "JudgeResult", "args": args, "id": f"r{self.requests}"}

        first = self.requests == 1
        if self.mode == "no_reads":
            return say(final(_guess(ctx)))
        if self.mode == "answer_with_reads" and first:
            return say(*_reads(ctx), final(_guess(ctx)))
        if self.mode == "other_notice_only":
            return say(*_reads(ctx, opp_id="OPP-OTHER", tag=f"o{self.requests}")) if first else say(final(_guess(ctx)))
        if self.mode == "other_notice_first" and first:
            return say(*_reads(ctx, opp_id="OPP-OTHER", tag="o"))
        if self.mode == "hidden_tool" and first:
            return say({"name": "write_file", "args": {"file_path": "/notes.txt", "content": "x"}, "id": "w"})
        if self.mode == "loop" or len(results) < len(READ_TOOLS):
            return say(*_reads(ctx, tag=f"c{self.requests}-"))
        return say(final(_answer(ctx, results, quote=self.mode != "no_quote")),
                   usage={"input_tokens": 100, "output_tokens": 20, "total_tokens": 120})


def run_one(make, mode, **judge_kw):
    model = Scripted(mode=mode)
    r = make([notice_event("A")], judge=DeepAgentJudge(model=model, **judge_kw))
    play_all(r)
    return r, model, judgment(r, "A"), r.db.all("SELECT * FROM attempts ORDER BY n")


# --- 연결 -----------------------------------------------------------------------


def test_real_graph_runs_all_planned_scenarios():
    failed = [f"{c.scenario}: {c.detail}" for c in run_scenarios(DeepAgentJudge(model=Scripted())) if not c.ok]
    assert not failed


def test_model_sees_only_read_tools_and_structured_output(make):
    r, model, j, attempts = run_one(make, "ok")
    assert sorted(model.bound) == sorted([*READ_TOOLS, "JudgeResult"])
    assert (j["decision"], j["verified"], j["decided_by"]) == ("NOTIFY", 1, "deep_agent")
    assert model.requests == 2
    a = attempts[0]
    assert a["ok"] == 1 and a["run_id"] and a["model"] == "Scripted"
    assert (a["input_tokens"], a["output_tokens"]) == (100, 20)


def test_selected_by_environment(monkeypatch):
    monkeypatch.setenv("GLINT_JUDGE", "glint.judge.deep_agent:build")
    assert load_judge().name == "deep_agent"


def test_missing_model_setting_is_reported(make, monkeypatch):
    monkeypatch.delenv("GLINT_MODEL", raising=False)
    r = make([notice_event("A")], judge=DeepAgentJudge())
    play_all(r)
    assert "GLINT_MODEL" in r.db.one("SELECT errors FROM attempts")["errors"][0]


def test_retry_tells_the_agent_what_failed():
    ctx = JudgeContext(opp_id="OPP-001", version=1, profile_version=1, trigger="new_notice", now="2026-12-14T09:00")
    text = task_message(ctx, ["s99: 원문에 없는 구간입니다"])
    assert JudgeContext.model_validate_json(text.split("요청: ", 1)[1].split("\n", 1)[0]) == ctx
    assert text.endswith("이전 시도의 문제: s99: 원문에 없는 구간입니다")


# --- 규칙 검사 ------------------------------------------------------------------


def test_rules_finish_without_calling_the_model(make):
    model = Scripted()
    r = make([notice_event("A", deadline="2026년 12월 1일")], judge=DeepAgentJudge(model=model))
    play_all(r)
    assert judgment(r, "A")["reason_code"] == "closed"
    assert model.requests == 0
    assert r.db.one("SELECT model FROM attempts WHERE event_id='A'")["model"] == "rules"


def test_rule_result_without_evidence_goes_to_the_agent_on_retry(make):
    # 마감일은 데이터 항목에만 있고 원문에는 규칙이 찾는 마감 문장이 없다. 규칙은 근거 없이 closed 를 낸다.
    e = notice_event("A")
    e["payload"]["deadline"] = "2026-12-01"
    e["payload"]["raw_text"] = "2027 테스트 해커톤\n지원 자격: 국내 대학생 (졸업 예정자 포함)\n신청은 12월 1일에 끝났습니다\n장소: 서울"
    model = Scripted()
    r = make([e], judge=DeepAgentJudge(model=model))
    play_all(r)
    attempts = r.db.all("SELECT model, ok, errors FROM attempts ORDER BY n")
    assert [a["model"] for a in attempts] == ["rules", "Scripted"]
    assert "원문 근거가 필요합니다" in attempts[0]["errors"][0] and model.requests == 2


# --- 모델이 규칙을 어길 때 ---------------------------------------------------------


@pytest.mark.parametrize("mode", ["no_reads", "other_notice_only"])
def test_answer_given_without_reading_is_an_error_not_a_decision(make, mode):
    r, model, j, attempts = run_one(make, mode)
    assert (j["status"], j["decision"]) == ("error", None)
    assert all("답하기 전에 읽지 않은 자료" in a["errors"][0] for a in attempts)


def test_answer_in_the_same_turn_as_the_reads_is_rejected_then_retried(make):
    # 첫 시도: 읽기 호출과 답을 한 차례에 낸다(결과를 보기 전의 답). 두 번째 시도: 읽은 뒤에 답한다.
    r, model, j, attempts = run_one(make, "answer_with_reads")
    assert attempts[0]["ok"] == 0 and "답하기 전에 읽지 않은 자료" in attempts[0]["errors"][0]
    assert attempts[1]["ok"] == 1 and j["decision"] == "NOTIFY" and j["reason"] != "읽지 않고 낸 답"


def test_other_notices_cannot_be_read(make):
    r, model, j, attempts = run_one(make, "other_notice_first")
    assert j["decision"] == "NOTIFY" and model.requests == 3
    refused = [s for s in model.seen if s[1] == "error"]
    assert [s[0] for s in refused] == ["read_notice", "get_history", "read_faq", "read_reply"]
    assert all("OPP-001 만 읽을 수 있습니다" in s[2] for s in refused)


def test_hidden_deep_agents_tools_do_not_run(make):
    r, model, j, attempts = run_one(make, "hidden_tool")
    assert j["decision"] == "NOTIFY"
    assert ("write_file", "error") in [(s[0], s[1]) for s in model.seen]
    assert "쓸 수 없습니다" in next(s[2] for s in model.seen if s[0] == "write_file")


def test_evidence_without_quote_is_an_error(make):
    r, model, j, attempts = run_one(make, "no_quote")
    assert (j["status"], j["decision"]) == ("error", None)
    assert "인용문(quote)이 없는 근거" in attempts[0]["errors"][0]


@pytest.mark.parametrize("max_calls", [3, 8])
def test_call_limit_stops_a_looping_agent(make, max_calls):
    r, model, j, attempts = run_one(make, "loop", max_calls=max_calls)
    assert j["status"] == "error"
    assert model.requests == max_calls * len(attempts)
    assert all("상한" in a["errors"][0] for a in attempts)


def test_scope_problem():
    ctx = JudgeContext(opp_id="OPP-001", version=2, profile_version=1, trigger="new_notice", now="2026-12-14T09:00")
    assert scope_problem(ctx, "read_notice", {"opp_id": "OPP-001", "version": 2}) is None
    assert scope_problem(ctx, "read_notice", {"opp_id": "OPP-001", "version": 2.0}) is None
    assert scope_problem(ctx, "read_notice", {"opp_id": "OPP-001", "version": "2"}) is None
    assert scope_problem(ctx, "get_profile", {}) is None
    assert scope_problem(ctx, "read_reply", {"opp_id": "OPP-001"}) is None
    assert "버전 2" in scope_problem(ctx, "read_notice", {"opp_id": "OPP-001", "version": 1})
    assert "버전 2" in scope_problem(ctx, "read_notice", {"opp_id": "OPP-001"})
    assert "OPP-001" in scope_problem(ctx, "read_faq", {"opp_id": "OPP-002"})
    assert "쓸 수 없습니다" in scope_problem(ctx, "write_file", {"file_path": "/x"})
