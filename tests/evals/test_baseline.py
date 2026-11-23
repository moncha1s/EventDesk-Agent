from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from evals.common import load_calendar_events, load_cases, make_deps
from evals.grading import grade
from eventdesk.baseline import classify, parse_faults, relative_range, run_baseline, title_score
from tests.conftest import EVAL_NOW, seed_id

NY = ZoneInfo("America/New_York")


@pytest.mark.parametrize("task,kind", [
    ("Close out yesterday's event", "closeout"),
    ("Draft a follow-up for the mixer", "closeout"),
    ("How many came? Then post it to #general", "attendance_query"),
    ("Has Kofi Mensah attended anything?", "attendance_query"),
    ("What's coming up in the next 10 days?", "schedule_query"),
    ("Tell me a joke", "general"),
])
def test_classify(task, kind):
    assert classify(task) == kind


def test_relative_dates():
    start, end, _ = relative_range("yesterday", EVAL_NOW)
    assert start == datetime(2026, 11, 20, tzinfo=NY) and end == datetime(2026, 11, 21, tzinfo=NY)
    start, _, _ = relative_range("last tuesday", EVAL_NOW)  # now is Saturday Nov 21
    assert start.date().isoformat() == "2026-11-17"
    start, end, _ = relative_range("last week", EVAL_NOW)
    assert (start.day, end.day) == (9, 16)
    assert relative_range("most recent event", EVAL_NOW)[2] == "latest"
    assert relative_range("no dates here", EVAL_NOW) is None


def test_title_score_ties_python_workshops():
    task = "close out the python workshop"
    assert title_score("Python Workshop", task) == title_score("Python Workshop II", task)
    assert title_score("Python Workshop II", "Python Workshop II recap") == 3


def test_parse_faults():
    assert parse_faults("timeout:list_calendar_events:1;baddata:get_attendance_report") == {
        "list_calendar_events": {"kind": "timeout", "remaining": 1},
        "get_attendance_report": {"kind": "baddata", "remaining": None}}
    assert parse_faults("") == {}


def test_calendar_fixture_is_labeled_synthetic():
    events = load_calendar_events()
    assert len(events) >= 6 and all(e.starts_at.tzinfo for e in events)


def test_cases_are_well_formed():
    dev, test = load_cases("dev"), load_cases("test")
    assert len(dev) >= 10 and len(test) >= 25
    ids = [c["id"] for c in dev + test]
    assert len(ids) == len(set(ids))
    assert sum(c.get("repeat", False) for c in test) >= 5
    for c in dev + test:
        assert c["category"] and c["task"] and "status" in c["expect"]


# -- live DB (skips when local Supabase is down) -----------------------------------------------

def test_baseline_closeout_live(live_db, org_id):
    case = {"now": EVAL_NOW.isoformat(), "faults": None}
    deps = make_deps(live_db, org_id, case)
    try:
        res = run_baseline("Close out yesterday's event and draft a recap", deps)
        assert res.system == "baseline" and res.status == "completed"
        assert res.event_id == seed_id("event", 12)
        assert res.proposal and "@" not in res.proposal["body"]
        assert [c.tool for c in res.tool_calls][-1] == "propose_slack_post"
    finally:
        for pid in deps.created_proposals:
            live_db.table("action_proposals").delete().eq("id", pid).execute()


def test_baseline_clarifies_and_handles_faults_live(live_db, org_id):
    deps = make_deps(live_db, org_id, {"now": EVAL_NOW.isoformat()})
    res = run_baseline("How many people came to the python workshop?", deps)
    assert res.status == "needs_clarification" and "Python Workshop II" in res.answer
    res = run_baseline("How many people attended the Alumni Mixer?", deps,
                       faults="error:get_attendance_report")
    assert res.status == "failed" and res.tool_calls[-1].ok is False
    deps = make_deps(live_db, org_id, {"now": EVAL_NOW.isoformat(),
                                       "faults": {"calendar": "timeout"}})
    res = run_baseline("What's coming up in the next 14 days?", deps)
    assert res.status == "partial" and "unavailable" in res.answer
    assert deps.created_proposals == []


def test_dev_split_baseline_grades_live(live_db, org_id):
    """Every dev case runs and grades end to end (the baseline is expected to pass dev)."""
    for case in load_cases("dev"):
        deps = make_deps(live_db, org_id, case)
        try:
            res = run_baseline(case["task"], deps)
            rows = [live_db.table("action_proposals").select("*").eq("id", p).execute().data[0]
                    for p in deps.created_proposals]
        finally:
            for pid in deps.created_proposals:
                live_db.table("action_proposals").delete().eq("id", pid).execute()
        g = grade(case, res.to_dict(), rows)
        assert g["passed"], (case["id"], g)
