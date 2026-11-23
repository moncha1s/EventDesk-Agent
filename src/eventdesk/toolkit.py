"""Typed data tools shared by the agent (WS2) and the fixed baseline (WS5).

Both systems call these same functions so they get identical information (handout §4.2).
Functions take `ToolDeps` and plain arguments and return JSON-serializable dicts/lists.
They raise `ToolError` with an actionable message; `retryable` marks safe-to-retry failures.
Only `propose_slack_post` writes, and it never sends anything.
"""

from __future__ import annotations

import uuid
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from eventdesk.approvals.hashing import payload_sha256
from eventdesk.integrations.base import (
    CalendarClient,
    IntegrationError,
    IntegrationTimeout,
    IntegrationUnavailable,
)
from eventdesk.state import CheckIn, Member
from eventdesk.tools import reconcile_attendance

_EVENT_COLS = (
    "id, title, description, location, starts_at, ends_at, checkin_opens_at, "
    "checkin_closes_at, status, resources"
)


class ToolError(Exception):
    def __init__(self, message: str, *, retryable: bool = False):
        super().__init__(message)
        self.retryable = retryable


@dataclass
class ToolDeps:
    db: Any  # supabase.Client (secret key); every query is scoped to org_id
    org_id: str
    now: datetime
    slack_channel_id: str = ""
    calendar: CalendarClient | None = None
    run_id: str | None = None
    created_proposals: list[str] = field(default_factory=list)


def _uuid(value: str, name: str) -> str:
    try:
        return str(uuid.UUID(str(value)))
    except (ValueError, TypeError):
        raise ToolError(f"{name} must be a UUID, got {value!r}. Use list_events to find IDs.")


def _iso(value: datetime | str | None, name: str) -> str | None:
    if value is None or isinstance(value, str) and not value.strip():
        return None
    if isinstance(value, datetime):
        dt = value
    else:
        try:
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            raise ToolError(f"{name} must be an ISO 8601 date-time, got {value!r}")
    if dt.tzinfo is None:
        raise ToolError(f"{name} must include a timezone offset, got {value!r}")
    return dt.isoformat()


def _event_row(deps: ToolDeps, event_id: str) -> dict:
    rows = (
        deps.db.table("events").select(_EVENT_COLS).eq("organization_id", deps.org_id)
        .eq("id", _uuid(event_id, "event_id")).limit(1).execute().data
    )
    if not rows:
        raise ToolError(f"No event with id {event_id}. Use list_events to search by title or date.")
    return rows[0]


def list_events(
    deps: ToolDeps,
    query: str | None = None,
    from_: datetime | str | None = None,
    to: datetime | str | None = None,
    limit: int = 10,
) -> list[dict]:
    """Events newest first, optionally filtered by title substring and start-time range."""
    limit = max(1, min(int(limit), 20))
    q = deps.db.table("events").select("id, title, starts_at, location, status").eq(
        "organization_id", deps.org_id
    )
    if query and query.strip():
        q = q.ilike("title", f"%{query.strip()}%")
    if (start := _iso(from_, "from")) is not None:
        q = q.gte("starts_at", start)
    if (end := _iso(to, "to")) is not None:
        q = q.lt("starts_at", end)
    rows = q.order("starts_at", desc=True).limit(limit).execute().data
    return [{"event_id": r["id"], **{k: r[k] for k in ("title", "starts_at", "location", "status")}}
            for r in rows]


def get_event(deps: ToolDeps, event_id: str) -> dict:
    """Event details without attendee names or emails."""
    row = _event_row(deps, event_id)
    count = (
        deps.db.table("attendance").select("profile_id", count="exact")
        .eq("event_id", row["id"]).execute().count
    )
    return {"event_id": row["id"], **{k: v for k, v in row.items() if k != "id"},
            "attendee_count": count or 0}


def get_attendance_report(deps: ToolDeps, event_id: str) -> dict:
    """Deterministic counts from the raw submission log (reuses reconcile_attendance)."""
    row = _event_row(deps, event_id)
    subs = (
        deps.db.table("checkin_submissions").select("profile_id, verified")
        .eq("event_id", row["id"]).execute().data
    )
    profile_ids = {s["profile_id"] for s in subs if s["profile_id"]}
    known = []
    if profile_ids:
        known = (
            deps.db.table("profiles").select("id").eq("organization_id", deps.org_id)
            .in_("id", sorted(profile_ids)).execute().data
        )
    members = [Member(p["id"], "", "") for p in known]
    check_ins = [CheckIn(row["id"], s["profile_id"] or "", bool(s["verified"])) for s in subs]
    report = reconcile_attendance(row["id"], members, check_ins)
    return {
        "event_id": row["id"],
        "title": row["title"],
        "submissions": report.submissions,
        "attendee_count": len(report.member_ids),
        "duplicates": report.duplicates,
        "unresolved": report.unresolved,
        "attendee_ids": list(report.member_ids),
    }


def get_member_history(deps: ToolDeps, member_id: str) -> dict:
    mid = _uuid(member_id, "member_id")
    prof = (
        deps.db.table("profiles").select("id, full_name, role").eq("organization_id", deps.org_id)
        .eq("id", mid).limit(1).execute().data
    )
    if not prof:
        raise ToolError(f"No member with id {member_id}. Use search_members to find IDs.")
    rows = (
        deps.db.table("attendance").select("first_checked_in_at, events(id, title, starts_at)")
        .eq("profile_id", mid).execute().data
    )
    events = sorted(
        ({"event_id": r["events"]["id"], "title": r["events"]["title"],
          "starts_at": r["events"]["starts_at"], "checked_in_at": r["first_checked_in_at"]}
         for r in rows if r.get("events")),
        key=lambda e: e["starts_at"], reverse=True,
    )
    return {"member_id": mid, "full_name": prof[0]["full_name"], "role": prof[0]["role"],
            "events_attended": len(events), "events": events}


def search_members(deps: ToolDeps, query: str) -> list[dict]:
    if not query or len(query.strip()) < 2:
        raise ToolError("query must be at least 2 characters of a member's name")
    people = (
        deps.db.table("profiles").select("id, full_name").eq("organization_id", deps.org_id)
        .ilike("full_name", f"%{query.strip()}%").order("full_name").limit(10).execute().data
    )
    counts: Counter[str] = Counter()
    if people:
        att = (
            deps.db.table("attendance").select("profile_id")
            .in_("profile_id", [p["id"] for p in people]).execute().data
        )
        counts.update(a["profile_id"] for a in att)
    return [{"member_id": p["id"], "full_name": p["full_name"], "events_attended": counts[p["id"]]}
            for p in people]


def get_event_resources(deps: ToolDeps, event_id: str) -> list[dict]:
    return list(_event_row(deps, event_id).get("resources") or [])


def list_calendar_events(
    deps: ToolDeps, from_: datetime | str, to: datetime | str
) -> list[dict]:
    start, end = _iso(from_, "from"), _iso(to, "to")
    if start is None or end is None:
        raise ToolError("from and to are both required")
    if deps.calendar is None:
        raise ToolError("Google Calendar is not configured for this deployment")
    try:
        items = deps.calendar.list_events(
            datetime.fromisoformat(start), datetime.fromisoformat(end)
        )
    except IntegrationTimeout as exc:
        raise ToolError(str(exc), retryable=True) from exc
    except IntegrationUnavailable as exc:
        raise ToolError(str(exc)) from exc
    except IntegrationError as exc:
        raise ToolError(str(exc), retryable=True) from exc
    return [{"calendar_event_id": e.id, "title": e.title, "starts_at": e.starts_at.isoformat(),
             "ends_at": e.ends_at.isoformat(), "location": e.location} for e in items]


def propose_slack_post(deps: ToolDeps, event_id: str, body: str) -> dict:
    """Create a pending proposal for officer review. Never sends. Channel comes from config."""
    if not deps.slack_channel_id:
        raise ToolError("No Slack channel is configured; a recap cannot be proposed")
    body = (body or "").strip()
    if not body:
        raise ToolError("body must not be empty")
    if len(body) > 3000:
        raise ToolError(f"body is {len(body)} characters; the limit is 3000")
    if "@" in body and any(tok.count("@") == 1 and "." in tok.split("@")[1]
                           for tok in body.split()):
        raise ToolError("body appears to contain an email address; remove member contact details")
    row = _event_row(deps, event_id)
    created = (
        deps.db.table("action_proposals")
        .insert({"organization_id": deps.org_id, "run_id": deps.run_id, "event_id": row["id"],
                 "kind": "slack_post", "channel_id": deps.slack_channel_id, "body": body,
                 "payload_sha256": payload_sha256("slack_post", deps.slack_channel_id, body)})
        .execute().data
    )
    proposal_id = created[0]["id"]
    deps.created_proposals.append(proposal_id)
    return {"proposal_id": proposal_id, "status": "pending", "channel_id": deps.slack_channel_id}


# Registry used by the agent's executor and the baseline. Names match docs/CONTRACTS.md.
TOOL_FUNCTIONS = {
    "list_events": list_events,
    "get_event": get_event,
    "get_attendance_report": get_attendance_report,
    "get_member_history": get_member_history,
    "search_members": search_members,
    "get_event_resources": get_event_resources,
    "list_calendar_events": list_calendar_events,
    "propose_slack_post": propose_slack_post,
}
READ_ONLY_TOOLS = frozenset(TOOL_FUNCTIONS) - {"propose_slack_post"}
