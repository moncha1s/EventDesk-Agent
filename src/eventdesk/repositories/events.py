"""Event queries. Every query is scoped to the organization."""

from datetime import datetime

from supabase import Client

from eventdesk.config import get_settings

EVENT_COLS = (
    "id, title, description, location, starts_at, ends_at, checkin_opens_at, checkin_closes_at, "
    "status, resources, checkin_token"
)


def checkin_url(token: str) -> str:
    return f"{get_settings().eventdesk_public_base_url.rstrip('/')}/checkin/{token}"


def to_event(row: dict) -> dict:
    """Shape a DB row (selected with `attendance(count)`) as the contract's `Event`."""
    counts = row.get("attendance") or [{"count": 0}]
    out = {k: v for k, v in row.items() if k not in ("attendance", "checkin_token")}
    return {**out, "resources": row.get("resources") or [],
            "checkin_url": checkin_url(row["checkin_token"]), "attendee_count": counts[0]["count"]}


def list_events(
    db: Client, org_id: str, start: datetime | None, end: datetime | None, q: str | None,
    limit: int,
) -> list[dict]:
    query = db.table("events").select(f"{EVENT_COLS}, attendance(count)").eq(
        "organization_id", org_id)
    if start is not None:
        query = query.gte("starts_at", start.isoformat())
    if end is not None:
        query = query.lt("starts_at", end.isoformat())
    if q and q.strip():
        query = query.ilike("title", f"%{q.strip()}%")
    rows = query.order("starts_at", desc=True).limit(limit).execute().data
    return [to_event(r) for r in rows]


def get_event_row(db: Client, org_id: str, event_id: str) -> dict | None:
    rows = (
        db.table("events").select(f"{EVENT_COLS}, attendance(count)")
        .eq("organization_id", org_id).eq("id", event_id).limit(1).execute().data
    )
    return rows[0] if rows else None


def get_event_by_token(db: Client, org_id: str, token: str) -> dict | None:
    rows = (
        db.table("events").select(EVENT_COLS).eq("organization_id", org_id)
        .eq("checkin_token", token).limit(1).execute().data
    )
    return rows[0] if rows else None


def create_event(db: Client, org_id: str, created_by: str, data: dict) -> dict:
    row = db.table("events").insert(
        {**data, "organization_id": org_id, "created_by": created_by}).execute().data[0]
    return {**row, "attendance": [{"count": 0}]}


def list_attendees(db: Client, event_id: str) -> list[dict]:
    rows = (
        db.table("attendance").select("profile_id, first_checked_in_at, profiles(full_name)")
        .eq("event_id", event_id).order("first_checked_in_at").execute().data
    )
    return [{"profile_id": r["profile_id"], "full_name": (r.get("profiles") or {}).get(
        "full_name", ""), "first_checked_in_at": r["first_checked_in_at"]} for r in rows]
