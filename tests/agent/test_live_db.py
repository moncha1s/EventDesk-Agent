"""Agent against the local seeded Supabase (skips when it is down). Scripted model, real tools."""

from __future__ import annotations

from eventdesk.agent.config import AgentConfig
from eventdesk.agent.runner import run_task
from tests.agent.fakes import ScriptedClient, final, response, tool_use
from tests.conftest import seed_id


def test_closeout_creates_only_pending_proposal_and_run_row(live_deps, live_db):
    mixer = seed_id("event", 12)
    client = ScriptedClient(
        response(tool_use("list_events", {"from": "2026-11-20T00:00:00-05:00",
                                          "to": "2026-11-21T00:00:00-05:00"})),
        response(tool_use("get_attendance_report", {"event_id": mixer})),
        response(tool_use("propose_slack_post", {
            "event_id": mixer, "body": "Thanks to everyone who came to the Alumni Mixer!"})),
        final(event_id=mixer, attendee_count=18, answer="Recap drafted for officer approval."),
    )
    result = run_task("Close out yesterday's event and draft a Slack recap", live_deps,
                      AgentConfig(planning=False, tracing=False, faults=""), client)
    try:
        assert result.status == "completed" and result.run_id
        assert [r.tool for r in result.tool_calls if r.ok] == [
            "list_events", "get_attendance_report", "propose_slack_post"]
        rows = live_db.table("action_proposals").select("*").eq(
            "id", result.proposal["proposal_id"]).execute().data
        assert rows[0]["status"] == "pending" and rows[0]["run_id"] == result.run_id
        assert rows[0]["channel_id"] == "C_TEST"
        assert rows[0]["payload_sha256"] == result.proposal["payload_sha256"]
        deliveries = live_db.table("action_deliveries").select("id").eq(
            "proposal_id", rows[0]["id"]).execute().data
        assert deliveries == []  # nothing was sent
        run = live_db.table("agent_runs").select("*").eq("id", result.run_id).single() \
            .execute().data
        assert run["status"] == "completed" and run["task_type"] == "closeout"
        assert [s["type"] for s in run["steps"]] == ["tool", "tool", "tool", "final"]
        assert run["input_tokens"] == 400
        from eventdesk.agent import store

        got = store.get_run(live_db, live_deps.org_id, result.run_id)
        assert got["proposal_ids"] == [result.proposal["proposal_id"]]
    finally:
        for pid in live_deps.created_proposals:
            live_db.table("action_proposals").delete().eq("id", pid).execute()
        live_deps.created_proposals.clear()
        if result.run_id:
            live_db.table("agent_runs").delete().eq("id", result.run_id).execute()


def test_baddata_fault_on_real_report(live_deps, live_db):
    mixer = seed_id("event", 12)
    client = ScriptedClient(response(tool_use("get_attendance_report", {"event_id": mixer})),
                            final(status="failed", answer="report looked corrupted"))
    live_deps.db = live_db
    result = run_task("How many attended the Alumni Mixer?", live_deps,
                      AgentConfig(planning=False, tracing=False,
                                  faults="baddata:get_attendance_report"), client)
    try:
        import json

        sent = json.loads(client.calls[1]["messages"][-1]["content"][0]["content"])
        assert sent["ok"] is True and sent["data"]["attendee_count"] < 0
    finally:
        if result.run_id:
            live_db.table("agent_runs").delete().eq("id", result.run_id).execute()
