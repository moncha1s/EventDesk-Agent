"""/api/agent routes with auth and the runner stubbed out."""

from __future__ import annotations

import json

from fastapi.testclient import TestClient

from eventdesk.api.app import create_app
from eventdesk.api.roles import require_officer
from eventdesk.toolkit import ToolDeps
from tests.conftest import EVAL_NOW


def _client(monkeypatch, captured):
    import eventdesk.agent.runner as runner
    import eventdesk.api.routes.agent as routes

    def fake_run_task(task, deps, *, on_event, created_by):
        captured.update(task=task, created_by=created_by)
        on_event({"type": "run_started", "run_id": "r1", "task_type": "closeout"})
        on_event({"type": "plan", "steps": [{"id": 1, "description": "Find", "status": "pending"}]})
        on_event({"type": "final", "status": "completed", "output": "ok", "input_tokens": 1,
                  "output_tokens": 1, "latency_ms": 5, "langfuse_trace_id": None})

    monkeypatch.setattr(runner, "run_task", fake_run_task)
    monkeypatch.setattr(routes, "build_deps", lambda: ToolDeps(db=None, org_id="o", now=EVAL_NOW))
    app = create_app()
    app.dependency_overrides[require_officer] = lambda: {"id": "officer-1", "role": "officer"}
    return TestClient(app)


def test_post_runs_streams_sse(monkeypatch):
    captured: dict = {}
    res = _client(monkeypatch, captured).post("/api/agent/runs", json={"task": "Close out it"})
    assert res.status_code == 200 and res.headers["content-type"].startswith("text/event-stream")
    events = [json.loads(line[6:]) for line in res.text.splitlines() if line.startswith("data: ")]
    assert [e["type"] for e in events] == ["run_started", "plan", "final"]
    assert captured == {"task": "Close out it", "created_by": "officer-1"}


def test_post_runs_validates_body(monkeypatch):
    assert _client(monkeypatch, {}).post("/api/agent/runs", json={}).status_code == 422


def test_routes_require_officer():
    client = TestClient(create_app())
    assert client.post("/api/agent/runs", json={"task": "hello"}).status_code == 401
    assert client.get("/api/agent/runs").status_code == 401
