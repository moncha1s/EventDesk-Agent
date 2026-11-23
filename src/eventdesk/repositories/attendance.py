"""Check-in writes and attendance reads."""

from supabase import Client

from eventdesk.repositories.common import fetch_all


def record_checkin(db: Client, event_id: str, profile: dict) -> tuple[bool, str]:
    """Log the submission, then insert attendance idempotently.

    Returns (created, first_checked_in_at). The (event_id, profile_id) primary key makes
    concurrent duplicates harmless: only one insert wins, the rest are ignored.
    """
    db.table("checkin_submissions").insert(
        {"event_id": event_id, "profile_id": profile["id"], "submitted_email": profile["email"],
         "verified": True, "source": "qr"}
    ).execute()
    inserted = (
        db.table("attendance")
        .upsert({"event_id": event_id, "profile_id": profile["id"]},
                on_conflict="event_id,profile_id", ignore_duplicates=True)
        .execute().data
    )
    if inserted:
        return True, inserted[0]["first_checked_in_at"]
    existing = (
        db.table("attendance").select("first_checked_in_at").eq("event_id", event_id)
        .eq("profile_id", profile["id"]).limit(1).execute().data
    )
    return False, existing[0]["first_checked_in_at"]


def history(db: Client, org_id: str, profile_id: str) -> list[dict]:
    """Events a person attended in this org, newest first."""
    rows = (
        db.table("attendance")
        .select("first_checked_in_at, events!inner(id, title, starts_at, organization_id)")
        .eq("profile_id", profile_id).eq("events.organization_id", org_id).execute().data
    )
    events = [{"event_id": r["events"]["id"], "title": r["events"]["title"],
               "starts_at": r["events"]["starts_at"], "checked_in_at": r["first_checked_in_at"]}
              for r in rows]
    return sorted(events, key=lambda e: e["starts_at"], reverse=True)


def org_attendance(db: Client, org_id: str) -> list[dict]:
    """Every attendance record in the org with its event's start time."""
    return fetch_all(
        lambda: db.table("attendance")
        .select("profile_id, event_id, events!inner(starts_at, organization_id, status)")
        .eq("events.organization_id", org_id).order("event_id").order("profile_id")
    )
