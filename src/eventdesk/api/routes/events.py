"""/api routes: events (officer only)."""

import io
from datetime import datetime
from uuid import UUID

import qrcode
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from supabase import Client

from eventdesk import toolkit
from eventdesk.api.deps import get_db
from eventdesk.api.roles import Profile, get_org_id, require_officer
from eventdesk.api.schemas import Event, EventCreate, EventDetail
from eventdesk.domain import clock
from eventdesk.repositories import events as repo

router = APIRouter(prefix="/api", tags=["events"])


def _event_or_404(db: Client, org_id: str, event_id: UUID) -> dict:
    row = repo.get_event_row(db, org_id, str(event_id))
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"No event with id {event_id}")
    return row


@router.get("/events", response_model=list[Event])
def list_events(
    from_: datetime | None = Query(None, alias="from"),
    to: datetime | None = None,
    q: str | None = None,
    limit: int = Query(100, ge=1, le=500),
    _: Profile = Depends(require_officer),
    db: Client = Depends(get_db),
    org_id: str = Depends(get_org_id),
) -> list[dict]:
    for name, value in (("from", from_), ("to", to)):
        if value is not None and value.tzinfo is None:
            raise HTTPException(status.HTTP_400_BAD_REQUEST,
                                f"'{name}' must include a timezone offset")
    return repo.list_events(db, org_id, from_, to, q, limit)


@router.post("/events", response_model=Event, status_code=status.HTTP_201_CREATED)
def create_event(
    body: EventCreate,
    officer: Profile = Depends(require_officer),
    db: Client = Depends(get_db),
    org_id: str = Depends(get_org_id),
) -> dict:
    return repo.to_event(repo.create_event(db, org_id, officer["id"], body.model_dump(mode="json")))


@router.get("/events/{event_id}", response_model=EventDetail)
def get_event(
    event_id: UUID,
    _: Profile = Depends(require_officer),
    db: Client = Depends(get_db),
    org_id: str = Depends(get_org_id),
) -> dict:
    row = _event_or_404(db, org_id, event_id)
    report = toolkit.get_attendance_report(
        toolkit.ToolDeps(db=db, org_id=org_id, now=clock.now()), row["id"])
    return {**repo.to_event(row), "attendees": repo.list_attendees(db, row["id"]),
            **{k: report[k] for k in ("submissions", "duplicates", "unresolved")}}


@router.get("/events/{event_id}/qr.png", response_class=Response,
            responses={200: {"content": {"image/png": {}}}})
def event_qr(
    event_id: UUID,
    _: Profile = Depends(require_officer),
    db: Client = Depends(get_db),
    org_id: str = Depends(get_org_id),
) -> Response:
    row = _event_or_404(db, org_id, event_id)
    buf = io.BytesIO()
    qrcode.make(repo.checkin_url(row["checkin_token"]), border=2).save(buf, format="PNG")
    return Response(buf.getvalue(), media_type="image/png",
                    headers={"Cache-Control": "private, max-age=300"})
