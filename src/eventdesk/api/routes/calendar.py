"""/api routes: upcoming Google Calendar events (officer only)."""

from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, status

from eventdesk.api.roles import Profile, require_officer
from eventdesk.api.schemas import CalendarEvent
from eventdesk.config import get_settings
from eventdesk.domain import clock
from eventdesk.integrations.base import CalendarClient, IntegrationError

router = APIRouter(prefix="/api", tags=["calendar"])

NOT_CONFIGURED = (
    "Google Calendar is not configured. Set GOOGLE_SERVICE_ACCOUNT_FILE and GOOGLE_CALENDAR_ID, "
    "and share the calendar with the service account."
)


def get_calendar_client() -> CalendarClient | None:
    """The configured calendar client, or None. Tests override this dependency."""
    try:
        from eventdesk.integrations.google_calendar import calendar_client_from_settings
    except ImportError:
        return None
    return calendar_client_from_settings(get_settings())


@router.get("/calendar/upcoming", response_model=list[CalendarEvent])
def upcoming(
    days: int = Query(14, ge=1, le=90),
    _: Profile = Depends(require_officer),
    calendar: CalendarClient | None = Depends(get_calendar_client),
    now: datetime = Depends(clock.now),
) -> list:
    if calendar is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, NOT_CONFIGURED)
    try:
        return calendar.list_events(now, now + timedelta(days=days))
    except IntegrationError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE,
                            f"Google Calendar is unavailable: {exc}. Try again shortly.") from exc
