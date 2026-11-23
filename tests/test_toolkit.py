import pytest

from eventdesk.approvals.hashing import payload_sha256
from eventdesk.integrations.base import IntegrationTimeout
from eventdesk.integrations.fakes import FakeCalendarClient
from eventdesk.toolkit import (
    ToolError,
    get_attendance_report,
    get_event,
    get_member_history,
    list_calendar_events,
    list_events,
    propose_slack_post,
    search_members,
)
from tests.conftest import seed_id


def test_hash_is_stable_and_payload_bound():
    a = payload_sha256("slack_post", "C1", "hi")
    assert a == payload_sha256("slack_post", "C1", "hi")
    assert a != payload_sha256("slack_post", "C1", "hi!")
    assert a != payload_sha256("slack_post", "C2", "hi")


def test_list_events_filters_by_title(live_deps):
    hits = list_events(live_deps, query="python")
    assert [h["title"] for h in hits] == ["Python Workshop II", "Python Workshop"]


def test_attendance_report_matches_attendance_table(live_deps):
    report = get_attendance_report(live_deps, seed_id("event", 12))
    assert report["title"] == "Alumni Mixer"
    assert report["attendee_count"] == get_event(live_deps, seed_id("event", 12))["attendee_count"]
    assert report["submissions"] == (
        report["attendee_count"] + report["duplicates"] + report["unresolved"]
    )


def test_member_history_and_similar_names_are_distinct(live_deps):
    hits = search_members(live_deps, "Jordan Le")
    assert {h["full_name"] for h in hits} == {"Jordan Lee", "Jordan Leigh"}
    hist = get_member_history(live_deps, seed_id("member", 1))
    assert hist["full_name"] == "Jordan Lee" and hist["events_attended"] == len(hist["events"])
    assert "email" not in hist


def test_bad_ids_give_actionable_errors(live_deps):
    with pytest.raises(ToolError, match="UUID"):
        get_event(live_deps, "alumni-mixer")
    with pytest.raises(ToolError, match="No event"):
        get_event(live_deps, seed_id("event", 999))


def test_calendar_timeout_is_retryable(live_deps):
    live_deps.calendar = FakeCalendarClient(fault="timeout")
    with pytest.raises(ToolError) as err:
        list_calendar_events(live_deps, "2026-11-01T00:00:00-05:00", "2026-12-01T00:00:00-05:00")
    assert err.value.retryable
    assert isinstance(err.value.__cause__, IntegrationTimeout)


def test_proposal_is_pending_and_blocks_emails(live_deps, live_db):
    out = propose_slack_post(live_deps, seed_id("event", 12), "Thanks for coming to the mixer!")
    row = live_db.table("action_proposals").select("*").eq("id", out["proposal_id"]).single()
    row = row.execute().data
    assert row["status"] == "pending" and row["channel_id"] == "C_TEST"
    assert row["payload_sha256"] == payload_sha256("slack_post", "C_TEST", row["body"])
    with pytest.raises(ToolError, match="email"):
        propose_slack_post(live_deps, seed_id("event", 12), "Ping jordan.lee@example.com")
