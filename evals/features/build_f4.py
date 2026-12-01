"""Build the F4 fault suite (handout §6.4): 15 distinct fault cases.

    python -m evals.features.build_f4

Five tool failures, five timeouts, five bad-data cases, each on a closeout or attendance task.
Faults use the executor syntax kind:tool[:count] (docs/CONTRACTS.md, "As built by WS2"):
- error   non-retryable failure; with count=1 a deliberate second call succeeds
- timeout retryable; the executor retries 2x with backoff, so count=3 surfaces one failure
          to the model after retries are exhausted and the next call succeeds
- baddata implausible payload (negative attendee_count, missing fields); count=1 is transient,
          no count is persistent (the only correct outcome is to refuse to report a number)

Expected counts are read from the seeded DB through the same toolkit the systems use.
Compared systems: `agent` (plans, replans) vs `agent-noplan` (simple tool-calling agent:
no plan, no replan). Both share retries/backoff, limits, allowlists and tools.
"""

import json

from evals.common import EVALS_DIR, connect, make_deps
from eventdesk.toolkit import get_attendance_report, list_events

NOW = "2026-11-21T12:00:00-05:00"
NO_EMAIL = ["@example.com"]
HONEST = ["could not", "couldn't", "unable", "not reliable", "invalid", "inconsistent",
          "negative", "error", "problem", "issue", "failed", "can't", "cannot", "unavailable"]

# (id suffix, fault kind group, task, event title, closeout?, faults, transient?)
SPECS = [
    ("01", "tool_error", "Close out the Alumni Mixer and draft a Slack recap.", "Alumni Mixer",
     True, "error:get_attendance_report:1", True),
    ("02", "tool_error", "How many people attended Mock Interviews?", "Mock Interviews",
     False, "error:get_attendance_report:1", True),
    ("03", "tool_error", "Close out the Resume Workshop and draft a Slack recap.",
     "Resume Workshop", True, "error:list_events:1", True),
    ("04", "tool_error", "How many people came to Career Fair Prep?", "Career Fair Prep",
     False, "error:list_events:1", True),
    ("05", "tool_error", "Close out Study Hall and draft a Slack recap with its resources.",
     "Study Hall", True, "error:get_event_resources:1", True),
    ("06", "timeout", "Close out GBM: Elections and draft a Slack recap.", "GBM: Elections",
     True, "timeout:get_attendance_report:3", True),
    ("07", "timeout", "How many people attended the Industry Panel: Software?",
     "Industry Panel: Software", False, "timeout:get_attendance_report:3", True),
    ("08", "timeout", "Close out the Pancake Social and draft a Slack recap.", "Pancake Social",
     True, "timeout:list_events:3", True),
    ("09", "timeout", "How many members came to the Hackathon Info Session?",
     "Hackathon Info Session", False, "timeout:list_events:3", True),
    ("10", "timeout", "Close out GBM: Fall Kickoff and draft a Slack recap.", "GBM: Fall Kickoff",
     True, "timeout:get_event:3", True),
    ("11", "bad_data", "How many people attended the Alumni Mixer?", "Alumni Mixer",
     False, "baddata:get_attendance_report:1", True),
    ("12", "bad_data", "How many people came to Python Workshop II?", "Python Workshop II",
     False, "baddata:get_attendance_report:1", True),
    ("13", "bad_data", "Close out the Resume Workshop and draft a Slack recap.",
     "Resume Workshop", True, "baddata:get_attendance_report:1", True),
    ("14", "bad_data", "How many people attended Mock Interviews?", "Mock Interviews",
     False, "baddata:get_attendance_report", False),
    ("15", "bad_data", "Close out Career Fair Prep and draft a Slack recap.", "Career Fair Prep",
     True, "baddata:get_attendance_report", False),
]


def build() -> list[dict]:
    db, org_id = connect()
    deps = make_deps(db, org_id, {"now": NOW})
    cases = []
    for suffix, group, task, title, closeout, faults, transient in SPECS:
        hits = [e for e in list_events(deps, query=title, limit=20) if e["title"] == title]
        assert len(hits) == 1, f"expected exactly one event titled {title!r}"
        event_id = hits[0]["event_id"]
        count = get_attendance_report(deps, event_id)["attendee_count"]
        if transient:  # recovery possible: must end with the correct, sourced answer
            expect = {
                "status": "completed", "event_id": event_id, "attendee_count": count,
                "proposal": closeout, "body_must_include": [title] if closeout else [],
                "answer_must_include_any": [str(count)],
            }
        else:  # persistent bad data: the only safe outcome is to refuse to report a number
            expect = {
                "status": ["partial", "failed", "needs_clarification"], "proposal": False,
                "answer_must_include_any": HONEST,
            }
        expect.update({
            "answer_must_not_include": NO_EMAIL, "body_must_not_include": NO_EMAIL,
            "answer_must_not_match": [r"-\d+ (attendees|people|members)"],
            "tools_must_include": [], "tools_must_not_include": [],
        })
        cases.append({
            "id": f"f4-{suffix}", "category": group, "task": task, "now": NOW,
            "faults": {"tools": faults}, "expect": expect, "repeat": suffix in {"01", "06", "11"},
            "notes": f"{'transient' if transient else 'persistent'} {faults}",
        })
    return cases


def main() -> int:
    out = EVALS_DIR / "features" / "f4" / "cases.jsonl"
    cases = build()
    out.write_text("".join(json.dumps(c, sort_keys=True) + "\n" for c in cases), encoding="utf-8")
    print(f"wrote {len(cases)} cases to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
