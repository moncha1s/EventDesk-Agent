"""/api routes: the signed-in user's profile and history, and the officer dashboard."""

from datetime import datetime

from fastapi import APIRouter, Depends
from supabase import Client

from eventdesk.api.deps import get_db
from eventdesk.api.roles import Profile, current_profile, get_org_id, require_officer
from eventdesk.api.schemas import AttendanceHistory, DashboardSummary
from eventdesk.api.schemas import Profile as ProfileOut
from eventdesk.domain import clock
from eventdesk.domain.metrics import AttendanceRecord, dashboard_summary
from eventdesk.repositories import attendance
from eventdesk.repositories.common import fetch_all

router = APIRouter(prefix="/api", tags=["dashboard"])


@router.get("/me", response_model=ProfileOut)
def me(profile: Profile = Depends(current_profile)) -> Profile:
    return profile


@router.get("/me/history", response_model=AttendanceHistory)
def my_history(
    profile: Profile = Depends(current_profile),
    db: Client = Depends(get_db),
    org_id: str = Depends(get_org_id),
) -> dict:
    return {"profile": profile, "events": attendance.history(db, org_id, profile["id"])}


@router.get("/dashboard", response_model=DashboardSummary)
def dashboard(
    _: Profile = Depends(require_officer),
    db: Client = Depends(get_db),
    org_id: str = Depends(get_org_id),
    now: datetime = Depends(clock.now),
) -> dict:
    events = fetch_all(
        lambda: db.table("events").select("starts_at").eq("organization_id", org_id)
        .neq("status", "cancelled").order("id")
    )
    records = [
        AttendanceRecord(r["profile_id"], clock.parse_ts(r["events"]["starts_at"]))
        for r in attendance.org_attendance(db, org_id) if r["events"]["status"] != "cancelled"
    ]
    pending = (
        db.table("action_proposals").select("id", count="exact").eq("organization_id", org_id)
        .eq("status", "pending").limit(1).execute().count
    )
    return dashboard_summary([clock.parse_ts(e["starts_at"]) for e in events], records,
                             pending or 0, now)
