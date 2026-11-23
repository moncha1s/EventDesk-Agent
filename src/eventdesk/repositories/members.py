"""Member (profile) queries, scoped to the organization."""

from supabase import Client

from eventdesk.domain.clock import parse_ts
from eventdesk.repositories.common import fetch_all

PROFILE_COLS = "id, full_name, email, role"


def get_profile(db: Client, org_id: str, profile_id: str) -> dict | None:
    rows = (
        db.table("profiles").select(PROFILE_COLS).eq("organization_id", org_id)
        .eq("id", profile_id).limit(1).execute().data
    )
    return rows[0] if rows else None


def list_members(db: Client, org_id: str, q: str | None) -> list[dict]:
    """Profiles with attendance counts, sorted by name. `q` matches name or email."""

    def build():
        query = db.table("profiles").select(
            "id, full_name, email, attendance(first_checked_in_at)").eq("organization_id", org_id)
        term = "".join(ch for ch in (q or "").strip() if ch not in ",()*%")
        if term:
            query = query.or_(f"full_name.ilike.*{term}*,email.ilike.*{term}*")
        return query.order("full_name").order("id")

    out = []
    for row in fetch_all(build):
        times = [a["first_checked_in_at"] for a in row.get("attendance") or []]
        out.append({"id": row["id"], "full_name": row["full_name"], "email": row["email"],
                    "events_attended": len(times),
                    "last_attended_at": max(times, key=parse_ts, default=None)})
    return out
