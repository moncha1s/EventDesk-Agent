"""/api routes: members (officer only). A member's own history is GET /api/me/history."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from supabase import Client

from eventdesk.api.deps import get_db
from eventdesk.api.roles import Profile, get_org_id, require_officer
from eventdesk.api.schemas import AttendanceHistory, MemberSummary
from eventdesk.repositories import attendance, members

router = APIRouter(prefix="/api", tags=["members"])


@router.get("/members", response_model=list[MemberSummary])
def list_members(
    q: str | None = None,
    _: Profile = Depends(require_officer),
    db: Client = Depends(get_db),
    org_id: str = Depends(get_org_id),
) -> list[dict]:
    return members.list_members(db, org_id, q)


@router.get("/members/{member_id}/history", response_model=AttendanceHistory)
def member_history(
    member_id: UUID,
    _: Profile = Depends(require_officer),
    db: Client = Depends(get_db),
    org_id: str = Depends(get_org_id),
) -> dict:
    profile = members.get_profile(db, org_id, str(member_id))
    if profile is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"No member with id {member_id}")
    return {"profile": profile, "events": attendance.history(db, org_id, profile["id"])}
