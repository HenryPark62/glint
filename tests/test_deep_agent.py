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
from glint.judge.deep_agent import (  # noqa: E402
    CLAUDE_MAX_TOKENS, READ_TOOLS, DeepAgentJudge, model_spec, scope_problem, setup_log, task_message,
)
from glint.judge.stub import RuleStubJudge  # noqa: E402
from glint.scenarios import run_scenarios  # noqa: E402
from glint.schema import JudgeContext, Period, Profile  # noqa: E402

from test_glint import judgment, make, notice_event, play_all  # noqa: E402,F401


@pytest.fixture(autouse=True)
def judge_log(tmp_path, monkeypatch):
    """실행 기록을 시험마다 임시 파일로 돌린다. 돌려주는 함수는 지금까지 적힌 줄을 읽는다."""
    path = tmp_path / "judge.log"
    monkeypatch.setenv("GLINT_LOG", str(path))
    yield lambda: [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []
    monkeypatch.setenv("GLINT_LOG", "off")
    setup_log()  # 파일을 닫아 임시 폴더를 지울 수 있게 한다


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
    kind: str = "glint-scripted"  # "anthropic-chat" 이면 Claude 처럼 최종 답을 JSON 글로 낸다
    bound: list = []
    bind_kwargs: dict = {}
    requests: int = 0
    seen: list = []  # 마지막 요청에서 모델이 본 도구 결과 (이름, 상태, 내용 앞부분)

    @property
    def _llm_type(self) -> str:
        return self.kind

    def bind_tools(self, tools, **kwargs):
        self.bound = [t.get("name") if isinstance(t, dict) else getattr(t, "name", None) for t in tools]
        self.bind_kwargs = kwargs
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        self.requests += 1
        task = next(m.content for m in messages if isinstance(m, HumanMessage))
        ctx = JudgeContext.model_validate_json(task.split("요청: ", 1)[1].split("\n", 1)[0])
        tool_messages = [m for m in messages if isinstance(m, ToolMessage)]
        self.seen = [(m.name, m.status, str(m.content)[:40]) for m in tool_messages]
        results = {m.name: json.loads(m.content) if isinstance(m.content, str) else m.content
                   for m in tool_messages if m.status == "success" and m.name in READ_TOOLS}

        def say(*parts, usage=None):
            # Gemini 방식의 최종 답은 JudgeResult 도구 호출이고, Claude 방식의 최종 답은 JSON 글이다
            text = "".join(p for p in parts if isinstance(p, str))
            calls = [p for p in parts if not isinstance(p, str)]
            return ChatResult(generations=[ChatGeneration(message=AIMessage(content=text, tool_calls=calls, usage_metadata=usage))])

        def final(args):
            if self.kind.startswith("anthropic"):
                return json.dumps(args, ensure_ascii=False)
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


def run_one(make, mode, kind="glint-scripted", **judge_kw):
    model = Scripted(mode=mode, kind=kind)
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


# --- Claude 와 Gemini 고르기 ------------------------------------------------------


def test_model_setting_picks_the_provider():
    assert model_spec("gemini-2.5-flash") == ("google_genai", "gemini-2.5-flash")
    assert model_spec("gemini:gemini-2.5-flash") == ("google_genai", "gemini-2.5-flash")
    assert model_spec("google_genai:gemini-2.5-flash") == ("google_genai", "gemini-2.5-flash")
    assert model_spec("claude-opus-5-5") == ("anthropic", "claude-opus-5-5")
    assert model_spec("claude:claude-opus-5-5") == ("anthropic", "claude-opus-5-5")
    assert model_spec(" Anthropic:claude-haiku-5-5 ") == ("anthropic", "claude-haiku-5-5")
    for bad in ("openai:gpt", "claude:", ":x"):
        with pytest.raises(RuntimeError, match="GLINT_MODEL"):
            model_spec(bad)


def test_claude_style_model_runs_all_planned_scenarios():
    judge = DeepAgentJudge(model=Scripted(kind="anthropic-chat"))
    failed = [f"{c.scenario}: {c.detail}" for c in run_scenarios(judge) if not c.ok]
    assert not failed


def test_claude_answers_with_its_own_structured_output_not_a_forced_tool(make):
    r, model, j, attempts = run_one(make, "ok", kind="anthropic-chat")
    assert sorted(model.bound) == sorted(READ_TOOLS)  # JudgeResult 도구를 붙이지 않는다
    assert "tool_choice" not in model.bind_kwargs  # 도구 호출을 강제하지 않는다
    assert model.bind_kwargs["response_format"]["json_schema"]["name"] == "JudgeResult"
    assert (j["decision"], j["verified"], model.requests) == ("NOTIFY", 1, 2)
    assert (attempts[0]["input_tokens"], attempts[0]["output_tokens"]) == (100, 20)


def test_gemini_style_model_is_forced_to_call_the_result_tool(make):
    r, model, j, attempts = run_one(make, "ok")
    assert model.bind_kwargs.get("tool_choice") == "any" and "response_format" not in model.bind_kwargs


@pytest.mark.parametrize("mode", ["no_reads", "other_notice_only"])
def test_claude_answer_given_without_reading_is_an_error(make, mode):
    r, model, j, attempts = run_one(make, mode, kind="anthropic-chat")
    assert (j["status"], j["decision"]) == ("error", None)
    assert all("답하기 전에 읽지 않은 자료" in a["errors"][0] for a in attempts)


def test_claude_answer_that_is_not_the_result_shape_is_an_error(make, monkeypatch):
    monkeypatch.setitem(globals(), "_answer", lambda ctx, results, quote=True: {"decision": "MAYBE"})
    r, model, j, attempts = run_one(make, "ok", kind="anthropic-chat")
    assert (j["status"], j["decision"]) == ("error", None)


def test_real_claude_client_sends_no_forced_tool_choice(make, monkeypatch):
    """실제 ChatAnthropic 객체가 만드는 요청 본문을 본다. 요청은 보내지 않고 응답은 각본으로 대신한다."""
    anthropic = pytest.importorskip("langchain_anthropic")
    monkeypatch.setenv("GLINT_MODEL", "claude:claude-opus-5-5")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-not-a-real-key")
    script, payloads = Scripted(kind="anthropic-chat"), []

    def generate(self, messages, stop=None, run_manager=None, **kwargs):
        payloads.append(self._get_request_payload(messages, stop=stop, **kwargs))
        return script._generate(messages)

    monkeypatch.setattr(anthropic.ChatAnthropic, "_generate", generate)
    r = make([notice_event("A")], judge=DeepAgentJudge())
    play_all(r)

    assert judgment(r, "A")["decision"] == "NOTIFY" and len(payloads) == 2
    for p in payloads:
        assert "tool_choice" not in p
        assert sorted(t["name"] for t in p["tools"]) == sorted(READ_TOOLS)
        assert p["output_config"]["format"]["type"] == "json_schema"
        assert (p["model"], p["max_tokens"]) == ("claude-opus-5-5", CLAUDE_MAX_TOKENS)
        assert "보충: 묻는 범위" in json.dumps(p["system"], ensure_ascii=False)  # Claude 에만 덧붙이는 지침
    assert r.db.one("SELECT model FROM attempts")["model"] == "claude-opus-5-5"


# --- 규칙 검사 ------------------------------------------------------------------


def test_rules_finish_without_calling_the_model(make):
    model = Scripted()
    r = make([notice_event("A", deadline="2026년 12월 1일")], judge=DeepAgentJudge(model=model))
    play_all(r)
    assert judgment(r, "A")["reason_code"] == "closed"
    assert model.requests == 0
    assert r.db.one("SELECT model FROM attempts WHERE event_id='A'")["model"] == "rules"


@pytest.mark.parametrize("busy, by_rules", [
    ({"start": "2027-01-08", "end": "2027-01-11"}, True),   # 활동 기간(1/9~10) 전체가 참여 불가 기간 안
    ({"start": "2027-01-10", "end": "2027-01-20"}, False),  # 하루만 겹친다. 침묵하지 않고 에이전트가 본다
])
def test_schedule_rule_only_decides_when_the_whole_activity_is_blocked(make, busy, by_rules):
    model = Scripted()
    r = make([notice_event("A")], judge=DeepAgentJudge(model=model), unavailable_periods=[Period(**busy)])
    play_all(r)
    a = r.db.one("SELECT model, steps FROM attempts WHERE event_id='A'")
    if by_rules:
        assert (judgment(r, "A")["reason_code"], a["model"], model.requests) == ("schedule_conflict", "rules", 0)
    else:
        assert a["model"] == "Scripted" and a["steps"][0] == {"type": "rules", "result": "pass"} and model.requests == 2


@pytest.mark.parametrize("profile, reason, requests", [
    ({"regions": ["부산"]}, "region_mismatch", 0),          # 가능 지역 밖은 규칙으로 끝낸다
    ({"interests": ["창업"]}, "interest_mismatch", 0),      # 주제를 적지 않았으면 유형만 비교한다
    ({"interests": ["창업"], "topics": ["테스트"]}, "all_match", 2),       # 유형이 달라도 주제가 맞으면 본다
    ({"interests": ["창업"], "topics": ["해양생물"]}, "interest_mismatch", 2),  # 낱말이 없어도 에이전트가 확인한다
])
def test_regions_and_topics(make, profile, reason, requests):
    model = Scripted()
    r = make([notice_event("A")], judge=DeepAgentJudge(model=model), **profile)
    play_all(r)
    assert (judgment(r, "A")["reason_code"], model.requests) == (reason, requests)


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


# --- 실행 기록 ------------------------------------------------------------------


def test_log_has_one_line_per_judgment_with_what_happened(make, judge_log):
    r, model, j, attempts = run_one(make, "ok")
    (line,) = judge_log()
    assert (line["ok"], line["path"], line["opp_id"], line["version"], line["trigger"]) == (True, "agent", "OPP-001", 1, "new_notice")
    assert (line["model"], line["answer_by"], line["model_requests"]) == ("Scripted", "result_tool", 2)
    assert line["read"] == list(READ_TOOLS) and line["refused"] == []
    assert (line["decision"], line["reason_code"], line["next_action"]) == ("NOTIFY", "all_match", "checklist")
    assert (line["input_tokens"], line["output_tokens"]) == (100, 20)
    assert line["run_id"] == attempts[0]["run_id"] and line["elapsed_ms"] >= 0 and line["at"]


def test_log_marks_rule_decisions_and_claude_answers(make, judge_log):
    r = make([notice_event("A", deadline="2026년 12월 1일")], judge=DeepAgentJudge(model=Scripted()))
    play_all(r)
    run_one(make, "ok", kind="anthropic-chat")
    rules, claude = judge_log()
    assert (rules["path"], rules["reason_code"], rules["ok"]) == ("rules", "closed", True) and "model" not in rules
    assert claude["answer_by"] == "claude_output_format"


def test_log_keeps_failed_attempts_with_the_cause(make, judge_log):
    r, model, j, attempts = run_one(make, "loop", max_calls=3)
    lines = judge_log()
    assert len(lines) == len(attempts) == 2
    first, second = lines
    assert first["ok"] is False and "상한(3회)" in first["error"] and "RuntimeError" in first["traceback"]
    assert first["model_requests"] == 3 and first["run_id"] and "decision" not in first
    assert attempts[0]["run_id"] == first["run_id"]  # 실패한 시도도 장부와 기록 파일이 같은 run_id 로 이어진다
    assert (second["retry"], second["feedback"]) == (True, [first["error"]])


def test_log_names_refused_tool_calls(make, judge_log):
    run_one(make, "other_notice_first")
    (line,) = judge_log()
    # 한 차례에 부른 도구들은 동시에 실행되므로 기록 순서는 정해져 있지 않다
    assert sorted(x["tool"] for x in line["refused"]) == sorted(["read_notice", "get_history", "read_faq", "read_reply"])
    assert all("OPP-001 만 읽을 수 있습니다" in x["why"] for x in line["refused"])
    assert line["ok"] is True and line["model_requests"] == 3


def test_log_leaves_out_notice_text_and_keys(make, judge_log, monkeypatch, tmp_path):
    def broken(ctx, results, quote=True):
        raise ConnectionError("요청 실패: https://example.invalid/v1?key=test-secret-value-123")

    monkeypatch.setenv("GOOGLE_API_KEY", "test-secret-value-123")
    monkeypatch.setitem(globals(), "_answer", broken)
    run_one(make, "ok")  # 모델 쪽에서 난 오류. 오류 문장에 키가 섞여 있다
    monkeypatch.undo()
    monkeypatch.setenv("GLINT_LOG", str(tmp_path / "judge.log"))
    run_one(make, "ok")
    text = (tmp_path / "judge.log").read_text(encoding="utf-8")
    failed, _, done = judge_log()
    assert "key=<GOOGLE_API_KEY>" in failed["error"] and "test-secret-value-123" not in text
    assert failed["traceback"].count("\n  File ") <= 8  # 가까운 단계만 남긴다
    assert not {"reason", "quote", "result", "profile"} & set(done)
    for private in ("졸업 예정자 포함", "산업공학", "지원할 수 있습니다"):
        assert private not in text


def test_log_can_be_turned_off(make, judge_log, monkeypatch):
    monkeypatch.setenv("GLINT_LOG", "off")
    run_one(make, "ok")
    assert judge_log() == []


# --- 수행 단계와 입력 상한 ------------------------------------------------------------


def test_steps_taken_are_kept_in_the_ledger(make):
    r, model, j, attempts = run_one(make, "ok")
    steps = attempts[0]["steps"]
    assert [s["type"] for s in steps] == ["rules", "model_request", *["tool"] * 5, "model_request", "answer"]
    assert steps[0]["result"] == "pass"
    tools = [s for s in steps if s["type"] == "tool"]
    assert sorted(s["name"] for s in tools) == sorted(READ_TOOLS) and all(s["ok"] and s["chars"] > 0 for s in tools)
    assert next(s for s in tools if s["name"] == "read_notice")["args"] == {"opp_id": "OPP-001", "version": "1"}
    assert steps[-1] == {"type": "answer", "by": "result_tool", "decision": "NOTIFY", "reason_code": "all_match"}
    assert steps[-2]["input_tokens"] == 100
    # 읽은 내용은 단계에 넣지 않는다
    assert "졸업 예정자 포함" not in json.dumps(steps, ensure_ascii=False)


def test_steps_show_a_rule_decision_and_a_refused_call(make):
    r = make([notice_event("A", deadline="2026년 12월 1일")], judge=DeepAgentJudge(model=Scripted()))
    play_all(r)
    assert r.db.one("SELECT steps FROM attempts WHERE event_id='A'")["steps"] == [{"type": "rules", "result": "closed"}]

    r, model, j, attempts = run_one(make, "hidden_tool")
    refused = [s for s in attempts[0]["steps"] if s["type"] == "tool" and not s["ok"]]
    assert [s["name"] for s in refused] == ["write_file"] and "쓸 수 없습니다" in refused[0]["refused"]
    assert refused[0]["args"] == {}  # 모델이 넣은 파일 경로와 내용은 남기지 않는다


def test_failed_attempt_keeps_its_trace_in_the_ledger(make):
    r, model, j, attempts = run_one(make, "no_reads")
    assert j["status"] == "error" and len(attempts) == 2
    for a in attempts:
        assert a["ok"] == 0 and a["run_id"] and a["model"] == "Scripted"
        assert [s["type"] for s in a["steps"]] == ["rules", "model_request"] or a["steps"][0]["result"] == "skipped_on_retry"
    assert attempts[1]["steps"][0] == {"type": "rules", "result": "skipped_on_retry"}


def test_reading_more_than_the_input_limit_stops_before_the_next_model_request(make):
    r, model, j, attempts = run_one(make, "ok", max_input_chars=300)
    assert (j["status"], j["decision"]) == ("error", None)
    assert all("입력 상한(300자)" in a["errors"][0] for a in attempts)
    assert model.requests == len(attempts)  # 읽은 자료를 모델에 다시 보내지 않았다


def test_stub_judge_leaves_steps_empty(make):
    r = make([notice_event("A")])
    play_all(r)
    assert r.db.one("SELECT steps, run_id FROM attempts WHERE event_id='A'") == {"steps": None, "run_id": None}
