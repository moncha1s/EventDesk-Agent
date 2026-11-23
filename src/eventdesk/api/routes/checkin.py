"""/api routes: QR check-in. GET is public (no attendee data); POST needs a signed-in user."""

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from supabase import Client

from eventdesk.api.deps import get_db
from eventdesk.api.roles import Profile, current_profile, get_org_id
from eventdesk.api.schemas import CheckinInfo, CheckinResult
from eventdesk.domain import clock
from eventdesk.domain.checkin import window_error, window_state
from eventdesk.repositories import attendance
from eventdesk.repositories.events import get_event_by_token

router = APIRouter(prefix="/api", tags=["checkin"])


def _event_or_404(db: Client, org_id: str, token: str) -> dict:
    event = get_event_by_token(db, org_id, token)
    if event is None or event["status"] == "cancelled":
        raise HTTPException(status.HTTP_404_NOT_FOUND,
                            "This check-in link is not valid. Ask an officer for the QR code.")
    return event


def _window(event: dict) -> tuple[datetime, datetime]:
    return clock.parse_ts(event["checkin_opens_at"]), clock.parse_ts(event["checkin_closes_at"])


@router.get("/checkin/{token}", response_model=CheckinInfo)
def checkin_info(
    token: str,
    db: Client = Depends(get_db),
    org_id: str = Depends(get_org_id),
    now: datetime = Depends(clock.now),
) -> dict:
    event = _event_or_404(db, org_id, token)
    return {"event_title": event["title"], "starts_at": event["starts_at"],
            "location": event["location"], "window": window_state(*_window(event), now)}


@router.post("/checkin/{token}", response_model=CheckinResult)
def check_in(
    token: str,
    profile: Profile = Depends(current_profile),
    db: Client = Depends(get_db),
    org_id: str = Depends(get_org_id),
    now: datetime = Depends(clock.now),
) -> dict:
    event = _event_or_404(db, org_id, token)
    if (reason := window_error(event["title"], *_window(event), now)) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, reason)
    created, checked_in_at = attendance.record_checkin(db, event["id"], profile)
    return {"status": "checked_in" if created else "already_checked_in",
            "event_title": event["title"], "checked_in_at": checked_in_at}
