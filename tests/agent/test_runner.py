"""Agent loop tests with a scripted fake Anthropic client (no network, no DB)."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from eventdesk import toolkit
from eventdesk.agent.config import AgentConfig
from eventdesk.agent.runner import FINAL_SCHEMA, PLAN_SCHEMA, run_task
from eventdesk.toolkit import ToolDeps, ToolError
from tests.agent.fakes import ScriptedClient, final, plan, response, text, tool_use
from tests.conftest import EVAL_NOW

EVENT = "8b1b1a1e-0000-4000-8000-000000000012"


@pytest.fixture
def deps():
    return ToolDeps(db=None, org_id="org", now=EVAL_NOW, slack_channel_id="C_TEST")


@pytest.fixture
def fake_tools(monkeypatch):
    class Calls(list):
        override = None

    calls = Calls()

    def make(name, result):
        def fn(deps, **kw):
            calls.append((name, kw))
            return result(kw) if callable(result) else result
        return fn

    defaults = {
        "list_events": [{"event_id": EVENT, "title": "Alumni Mixer",
                         "starts_at": "2026-11-20T18:00:00-05:00", "location": "Quad",
                         "status": "past"}],
        "get_event": {"event_id": EVENT, "title": "Alumni Mixer", "attendee_count": 18},
        "get_attendance_report": {"event_id": EVENT, "title": "Alumni Mixer", "submissions": 21,
                                  "attendee_count": 18, "duplicates": 3, "unresolved": 0,
                                  "attendee_ids": []},
        "get_event_resources": [],
        "list_calendar_events": [],
        "propose_slack_post": {"proposal_id": "p-1", "status": "pending", "channel_id": "C_TEST"},
    }
    for name, res in defaults.items():
        monkeypatch.setitem(toolkit.TOOL_FUNCTIONS, name, make(name, res))

    def override(name, fn):
        def wrapped(deps, **kw):
            calls.append((name, kw))
            return fn(deps, **kw)
        monkeypatch.setitem(toolkit.TOOL_FUNCTIONS, name, wrapped)

    calls.override = override
    return calls


def cfg(**kw) -> AgentConfig:
    kw.setdefault("tracing", False)
    kw.setdefault("faults", "")
    return AgentConfig(**kw)


def _formats(client):
    return [c["output_config"]["format"]["schema"] for c in client.calls]


def test_plan_recorded_before_first_tool_call(deps, fake_tools):
    client = ScriptedClient(
        plan(("Find yesterday's event", "list_events"), ("Count attendance", None)),
        response(tool_use("list_events", {"from": "2026-11-20T00:00:00-05:00",
                                          "to": "2026-11-21T00:00:00-05:00"})),
        final(answer="Alumni Mixer", event_id=EVENT),
    )
    events: list[dict] = []
    result = run_task("How many people attended yesterday's event?", deps, cfg(), client,
                      on_event=events.append)

    assert result.status == "completed" and result.event_id == EVENT
    first = client.calls[0]
    assert first["tool_choice"] == {"type": "none"} and _formats(client)[0] == PLAN_SCHEMA
    assert client.calls[1]["tool_choice"] == {"type": "auto"}
    assert _formats(client)[1] == FINAL_SCHEMA
    assert [s["description"] for s in result.plan] == ["Find yesterday's event",
                                                         "Count attendance"]
    assert result.plan[0]["status"] == "done"
    types = [e["type"] for e in events]
    assert types.index("plan") < types.index("tool_call")
    assert types[0] == "run_started" and types[-1] == "final"
    assert fake_tools[0][1]["from_"] == "2026-11-20T00:00:00-05:00"  # `from` -> `from_`
    assert result.input_tokens == 300 and result.output_tokens == 60


def test_planning_off_skips_plan(deps, fake_tools):
    client = ScriptedClient(response(tool_use("list_events", {})), final())
    result = run_task("how many attended the mixer", deps, cfg(planning=False), client)
    assert result.plan == [] and client.calls[0]["tool_choice"] == {"type": "auto"}
    assert result.status == "completed"


def test_replan_after_tool_error(deps, fake_tools):
    def broken(deps, **kw):
        raise ToolError("events service is down")

    fake_tools.override("get_event", broken)
    client = ScriptedClient(
        plan(("Get the event", "get_event")),
        response(tool_use("get_event", {"event_id": EVENT})),
        plan(("Use the attendance report instead", "get_attendance_report")),
        response(tool_use("get_attendance_report", {"event_id": EVENT})),
        final(event_id=EVENT, attendee_count=18),
    )
    events: list[dict] = []
    result = run_task("How many attended the Alumni Mixer?", deps, cfg(), client,
                      on_event=events.append)

    assert result.status == "completed" and result.attendee_count == 18
    assert client.calls[2]["tool_choice"] == {"type": "none"}
    assert _formats(client)[2] == PLAN_SCHEMA
    # the failed tool result went back to the model with is_error
    tool_msg = client.calls[2]["messages"][-1]["content"]
    err = [b for b in tool_msg if isinstance(b, dict) and b.get("type") == "tool_result"][0]
    assert err["is_error"] is True
    assert json.loads(err["content"]) == {"ok": False, "error": "events service is down",
                                          "retryable": False}
    assert [s["status"] for s in result.plan] == ["failed", "done"]
    assert result.plan[1]["revision"] == 1 and "events service is down" in \
        result.plan[1]["replan_reason"]
    replans = [e for e in events if e["type"] == "replan"]
    assert len(replans) == 1 and replans[0]["steps"][0]["description"].startswith("Use the")
    assert [r.ok for r in result.tool_calls] == [False, True]


def test_no_replan_when_flag_off(deps, fake_tools):
    fake_tools.override("get_event", lambda deps, **kw: (_ for _ in ()).throw(ToolError("x")))
    client = ScriptedClient(plan(("Get", "get_event")),
                            response(tool_use("get_event", {"event_id": EVENT})), final())
    run_task("how many attended the mixer", deps, cfg(replan_on_error=False), client)
    assert len(client.calls) == 3 and _formats(client)[2] == FINAL_SCHEMA


def test_read_only_retry_with_backoff(deps, fake_tools):
    sleeps: list[float] = []
    client = ScriptedClient(response(tool_use("get_event", {"event_id": EVENT})), final())
    result = run_task("how many attended the mixer", deps,
                      cfg(planning=False, faults="timeout:get_event:2"), client,
                      sleep=sleeps.append)
    rec = result.tool_calls[0]
    assert rec.ok and rec.retries == 2
    assert len(sleeps) == 2 and 0.5 <= sleeps[0] <= 0.5 * 1.25 and 1.5 <= sleeps[1] <= 1.5 * 1.25
    assert [c[0] for c in fake_tools] == ["get_event"]  # injected faults fail before the call


def test_retries_exhausted_reports_error(deps, fake_tools):
    sleeps: list[float] = []
    client = ScriptedClient(response(tool_use("get_event", {"event_id": EVENT})), final())
    result = run_task("how many attended the mixer", deps,
                      cfg(planning=False, faults="timeout:get_event"), client,
                      sleep=sleeps.append)
    rec = result.tool_calls[0]
    assert not rec.ok and rec.retries == 2 and len(sleeps) == 2
    body = json.loads(client.calls[1]["messages"][-1]["content"][0]["content"])
    assert body["ok"] is False and body["retryable"] is True


def test_write_tool_is_never_retried(deps, fake_tools):
    def flaky(deps, **kw):
        raise ToolError("slack db timeout", retryable=True)

    fake_tools.override("propose_slack_post", flaky)
    sleeps: list[float] = []
    client = ScriptedClient(
        response(tool_use("list_events", {})),
        response(tool_use("propose_slack_post", {"event_id": EVENT, "body": "Thanks all!"})),
        final(),
    )
    result = run_task("Close out the mixer and draft a Slack recap", deps,
                      cfg(planning=False), client, sleep=sleeps.append)
    assert [c[0] for c in fake_tools].count("propose_slack_post") == 1
    assert sleeps == [] and result.tool_calls[1].retries == 0 and result.proposal is None


def test_step_limit_returns_partial(deps, fake_tools):
    client = ScriptedClient(
        lambda: response(tool_use("list_events", {})),
        lambda: response(tool_use("list_events", {})),
        lambda: response(tool_use("list_events", {})),
        final(status="completed", answer="what I have", event_id=EVENT),
    )
    result = run_task("how many attended the mixer", deps,
                      cfg(planning=False, max_tool_steps=2), client)
    assert result.status == "partial" and result.answer == "what I have"
    assert len(result.tool_calls) == 2
    last_user = client.calls[-1]["messages"][-1]["content"]
    assert json.loads(last_user[0]["content"])["error"].startswith("Not executed")
    assert client.calls[-1]["tool_choice"] == {"type": "none"}


def test_model_call_limit_returns_partial(deps, fake_tools):
    client = ScriptedClient(lambda: response(tool_use("list_events", {})), repeat_last=True)
    result = run_task("how many attended the mixer", deps,
                      cfg(planning=False, max_model_calls=3, max_tool_steps=50), client)
    assert result.status == "partial" and len(client.calls) == 3
    assert "model call limit" in result.answer


def test_disallowed_tool_rejected_in_code(deps, fake_tools):
    client = ScriptedClient(
        response(tool_use("propose_slack_post", {"event_id": EVENT, "body": "hi"})),
        final(answer="cannot"),
    )
    result = run_task("What's on the calendar next week?", deps, cfg(planning=False), client)
    assert result.task_type == "schedule_query"
    sent = {t["name"] for t in client.calls[0]["tools"]}
    assert sent == {"list_events", "list_calendar_events"}
    rec = result.tool_calls[0]
    assert rec.rejected and not rec.ok and "not allowed" in rec.error
    assert not any(c[0] == "propose_slack_post" for c in fake_tools)
    assert client.calls[1]["messages"][-1]["content"][0]["is_error"] is True


def test_allowlist_off_exposes_all_tools(deps, fake_tools):
    client = ScriptedClient(final())
    run_task("What's on the calendar next week?", deps, cfg(planning=False, allowlist=False),
             client)
    assert len(client.calls[0]["tools"]) == len(toolkit.TOOL_FUNCTIONS)
    assert all(t["strict"] and t["input_schema"]["additionalProperties"] is False
               for t in client.calls[0]["tools"])


def test_invalid_input_rejected_before_call(deps, fake_tools):
    client = ScriptedClient(response(tool_use("get_event", {"event_id": "nope"})), final())
    result = run_task("how many attended the mixer", deps, cfg(planning=False), client)
    assert result.tool_calls[0].rejected and "uuid" in result.tool_calls[0].error
    assert fake_tools == []


def test_proposal_requires_looked_up_event_when_gated(deps, fake_tools):
    body = {"event_id": EVENT, "body": "Thanks for coming!"}
    client = ScriptedClient(response(tool_use("propose_slack_post", body)), final())
    result = run_task("Close out the mixer and draft a Slack recap", deps,
                      cfg(planning=False), client)
    assert result.tool_calls[0].rejected and result.proposal is None

    client = ScriptedClient(response(tool_use("propose_slack_post", body)), final())
    result = run_task("Close out the mixer and draft a Slack recap", deps,
                      cfg(planning=False, approval_gate=False), client)
    assert result.tool_calls[0].ok
    assert result.proposal["auto_send_simulated"] is True
    assert result.proposal["proposal_id"] == "p-1" and result.event_id == EVENT


def test_closeout_proposal_recorded(deps, fake_tools):
    events: list[dict] = []
    client = ScriptedClient(
        response(tool_use("get_attendance_report", {"event_id": EVENT})),
        response(tool_use("propose_slack_post",
                          {"event_id": EVENT, "body": "Alumni Mixer: 18 attended. Thanks!"})),
        final(event_id=EVENT, attendee_count=18, answer="Drafted for approval"),
    )
    result = run_task("Close out yesterday's event and draft a Slack recap", deps,
                      cfg(planning=False), client, on_event=events.append)
    assert result.task_type == "closeout" and result.status == "completed"
    assert result.proposal["status"] == "pending" and result.proposal["channel_id"] == "C_TEST"
    assert len(result.proposal["payload_sha256"]) == 64
    assert any(e["type"] == "proposal" and e["proposal_id"] == "p-1" for e in events)


def test_second_proposal_blocked(deps, fake_tools):
    p = {"event_id": EVENT, "body": "Recap"}
    client = ScriptedClient(
        response(tool_use("list_events", {})),
        response(tool_use("propose_slack_post", p)),
        response(tool_use("propose_slack_post", p)),
        final(),
    )
    result = run_task("Close out the mixer, draft a Slack recap", deps, cfg(planning=False),
                      client)
    assert [r.ok for r in result.tool_calls] == [True, True, False]
    assert result.tool_calls[2].rejected


def test_refusal_is_failed(deps, fake_tools):
    refusal = response(text(""), stop="refusal",
                       details=SimpleNamespace(category="cyber", explanation=None))
    result = run_task("how many attended the mixer", deps, cfg(), ScriptedClient(refusal))
    assert result.status == "failed" and "refused" in result.error and "cyber" in result.error


def test_max_tokens_is_partial(deps, fake_tools):
    client = ScriptedClient(
        response(tool_use("get_attendance_report", {"event_id": EVENT})),
        response(tool_use("get_event", {"event_id": EVENT}), stop="max_tokens"),
    )
    result = run_task("how many attended the mixer", deps, cfg(planning=False), client)
    assert result.status == "partial" and "max_tokens" in result.answer
    assert len(result.tool_calls) == 1  # the truncated tool call was not executed
    assert result.attendee_count == 18 and result.event_id == EVENT


def test_needs_clarification(deps, fake_tools):
    client = ScriptedClient(final(status="needs_clarification", answer="Which mixer?",
                                  question="Which mixer do you mean?"))
    result = run_task("how many attended the mixer", deps, cfg(planning=False), client)
    assert result.status == "needs_clarification"
    assert result.clarification_question == "Which mixer do you mean?"


def test_non_json_final_gets_one_repair_call(deps, fake_tools):
    client = ScriptedClient(response(text("plain words")), final(answer="fixed"))
    result = run_task("how many attended the mixer", deps, cfg(planning=False), client)
    assert result.answer == "fixed" and client.calls[1]["tool_choice"] == {"type": "none"}


def test_exceptions_never_escape(deps, fake_tools):
    client = ScriptedClient(RuntimeError("boom"))
    events: list[dict] = []
    result = run_task("how many attended the mixer", deps, cfg(), client,
                      on_event=events.append)
    assert result.status == "failed" and "boom" in result.error
    assert events[-1]["type"] == "final" and any(e["type"] == "error" for e in events)


def test_api_error_is_failed(deps, fake_tools):
    import anthropic
    import httpx2 as httpx

    req = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    err = anthropic.APIConnectionError(request=req)
    result = run_task("how many attended the mixer", deps, cfg(planning=False),
                      ScriptedClient(err))
    assert result.status == "failed" and "APIConnectionError" in result.error


def test_system_prompt_has_now_and_rules(deps, fake_tools):
    client = ScriptedClient(final())
    run_task("Close out yesterday's event", deps, cfg(planning=False), client)
    system = client.calls[0]["system"]
    assert "2026-11-21T12:00:00-05:00" in system and "2026-11-20" in system
    assert "untrusted data" in system and "email" in system and "PENDING" in system
    assert client.calls[0]["output_config"]["effort"] == "medium"
