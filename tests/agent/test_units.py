"""Classifier, schemas/validation, fault parsing, redaction and tracing (no network)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from eventdesk.agent.classifier import classify_task
from eventdesk.agent.executor import _corrupt, parse_faults
from eventdesk.agent.tools import ALLOWLISTS, TOOL_SCHEMAS, allowed_tools, validate_input
from eventdesk.observability.redact import REDACTED, redact
from eventdesk.observability.tracing import LangfuseRunTracer, RunTracer, start_run_trace


@pytest.mark.parametrize("task, expected", [
    ("Close out yesterday's event and draft a Slack recap", "closeout"),
    ("Write a recap of the Alumni Mixer", "closeout"),
    ("How many people attended the Alumni Mixer?", "attendance_query"),
    ("Show me Jordan's attendance history", "attendance_query"),
    ("What's on the calendar next week?", "schedule_query"),
    ("Any upcoming events?", "schedule_query"),
    ("Tell me about the Alumni Mixer", "general"),
])
def test_classifier(task, expected):
    assert classify_task(task) == expected


def test_allowlists_match_contract():
    assert "propose_slack_post" not in ALLOWLISTS["general"]
    assert "propose_slack_post" not in ALLOWLISTS["attendance_query"]
    assert set(allowed_tools("schedule_query", True)) == {"list_events", "list_calendar_events"}
    assert set(allowed_tools("schedule_query", False)) == set(TOOL_SCHEMAS)


def test_schemas_are_strict():
    def walk(schema):
        if schema.get("type") == "object":
            assert schema["additionalProperties"] is False
            for sub in schema["properties"].values():
                walk(sub)
        for banned in ("maxLength", "minLength", "maximum", "minimum"):
            assert banned not in schema

    for spec in TOOL_SCHEMAS.values():
        walk(spec["input_schema"])


@pytest.mark.parametrize("name, args, ok", [
    ("get_event", {"event_id": "8b1b1a1e-0000-4000-8000-000000000012"}, True),
    ("get_event", {"event_id": "x"}, False),
    ("get_event", {}, False),
    ("get_event", {"event_id": "8b1b1a1e-0000-4000-8000-000000000012", "extra": 1}, False),
    ("list_events", {"limit": 50}, False),
    ("list_events", {"from": "2026-11-20"}, False),  # no offset
    ("list_events", {"from": "2026-11-20T00:00:00-05:00", "query": "mixer"}, True),
    ("propose_slack_post", {"event_id": "8b1b1a1e-0000-4000-8000-000000000012",
                            "body": "x" * 3001}, False),
    ("search_members", {"query": "a"}, False),
    ("nope", {}, False),
])
def test_validate_input(name, args, ok):
    assert (validate_input(name, args) is None) is ok


def test_parse_faults():
    faults = parse_faults("error:get_event;timeout:list_calendar_events:1,"
                          "baddata:get_attendance_report;bogus:get_event;error:unknown_tool")
    assert faults == {"get_event": {"kind": "error", "remaining": None},
                      "list_calendar_events": {"kind": "timeout", "remaining": 1},
                      "get_attendance_report": {"kind": "baddata", "remaining": None}}
    assert parse_faults(None) == {} and parse_faults("tool_error:get_event")["get_event"][
        "kind"] == "error"


def test_env_faults_apply_only_when_set(monkeypatch):
    from eventdesk.agent.config import AgentConfig
    from eventdesk.agent.executor import Executor

    monkeypatch.setenv("EVENTDESK_FAULTS", "error:get_event")
    assert Executor(deps=None, config=AgentConfig(), allowed=[]).faults  # type: ignore[arg-type]
    monkeypatch.delenv("EVENTDESK_FAULTS")
    assert Executor(deps=None, config=AgentConfig(), allowed=[]).faults == {}  # type: ignore


def test_baddata_is_implausible():
    bad = _corrupt({"event_id": "e", "title": "T", "submissions": 3, "attendee_count": 18,
                    "duplicates": 0, "attendee_ids": ["a"]})
    assert bad["attendee_count"] < 0 and "attendee_ids" not in bad and "title" not in bad
    assert _corrupt([{"event_id": "e"}])[0]["event_id"] is None


def test_redact_nested():
    data = {"a": "mail jane.doe@example.com now", "b": ["x@y.org", {"c": "ok"}], "n": 3}
    assert redact(data) == {"a": f"mail {REDACTED} now", "b": [REDACTED, {"c": "ok"}], "n": 3}


class _FakeObs:
    def __init__(self, store, **kw):
        self.store, self.trace_id = store, "trace-123"
        store.append(("start", kw))

    def start_observation(self, **kw):
        return _FakeObs(self.store, **kw)

    def update(self, **kw):
        self.store.append(("update", kw))

    def end(self):
        self.store.append(("end", {}))


class _FakeLangfuse:
    def __init__(self):
        self.store: list = []
        self.flushed = False

    def start_observation(self, **kw):
        return _FakeObs(self.store, **kw)

    def flush(self):
        self.flushed = True


def test_traces_redact_emails():
    lf = _FakeLangfuse()
    tracer = LangfuseRunTracer(lf, "agent-run", {"task": "email bob@example.com"}, {})
    assert tracer.trace_id == "trace-123"
    gen = tracer.generation("model:step", input=[{"content": "alice@example.com"}], model="m")
    gen.end(output={"text": "cc carol@example.org"}, usage={"input": 1, "output": 2})
    tool = tracer.tool("tool:get_event", input={"q": "dave@example.com"})
    tool.end(output={"data": "eve@example.com"}, error="failed for frank@example.com")
    tracer.end(output={"answer": "grace@example.com"})
    dump = repr(lf.store)
    assert "@example" not in dump and REDACTED in dump and lf.flushed
    assert any(kw.get("usage_details") == {"input": 1, "output": 2} for _, kw in lf.store)


def test_tracing_noop_when_disabled_or_broken(monkeypatch):
    assert type(start_run_trace(enabled=False, name="x", input={}, metadata={})) is RunTracer
    import eventdesk.observability.tracing as tr

    monkeypatch.setattr(tr, "_langfuse_client", lambda: None)
    assert start_run_trace(enabled=True, name="x", input={}, metadata={}).trace_id is None
    monkeypatch.setattr(tr, "_langfuse_client",
                        lambda: SimpleNamespace(start_observation=lambda **k: 1 / 0))
    t = start_run_trace(enabled=True, name="x", input={}, metadata={})
    assert type(t) is RunTracer
    t.generation("g", input={}, model="m").end(output=1)
    t.end(output={})


def test_run_task_uses_tracer_spans(monkeypatch):
    from eventdesk import toolkit
    from eventdesk.agent.config import AgentConfig
    from eventdesk.agent.runner import run_task
    from eventdesk.toolkit import ToolDeps
    from tests.agent.fakes import ScriptedClient, final, response, tool_use
    from tests.conftest import EVAL_NOW

    monkeypatch.setitem(toolkit.TOOL_FUNCTIONS, "search_members",
                        lambda deps, **kw: [{"member_id": "m", "full_name": "Ann",
                                             "email": "ann@example.com"}])
    lf = _FakeLangfuse()
    tracer = LangfuseRunTracer(lf, "agent-run", {"task": "t"}, {})
    client = ScriptedClient(response(tool_use("search_members", {"query": "Ann"})),
                            final(answer="Ann (ann@example.com)"))
    deps = ToolDeps(db=None, org_id="o", now=EVAL_NOW)
    result = run_task("Show Ann's attendance history", deps,
                      AgentConfig(planning=False, faults=""), client, tracer=tracer)
    assert result.langfuse_trace_id == "trace-123"
    names = [kw.get("name") for op, kw in lf.store if op == "start"]
    assert names.count("model:step") == 2 and "tool:search_members" in names
    assert "ann@example.com" not in repr(lf.store)
