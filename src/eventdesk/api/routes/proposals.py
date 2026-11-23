"""/api routes: action proposals (officer only). Approval is bound to payload_sha256."""

from collections.abc import Callable
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from supabase import Client

from eventdesk.api.deps import get_db
from eventdesk.api.roles import Profile, get_org_id, require_officer
from eventdesk.api.schemas import ApproveRequest, Proposal, ProposalStatus, ReviseRequest
from eventdesk.approvals import service
from eventdesk.approvals.delivery import get_slack_client
from eventdesk.integrations.base import SlackClient

router = APIRouter(prefix="/api", tags=["proposals"])


def _call(fn: Callable[..., dict], *args: object) -> dict:
    try:
        return fn(*args)
    except service.ProposalError as exc:
        raise HTTPException(exc.status_code, str(exc)) from exc


@router.get("/proposals", response_model=list[Proposal])
def list_proposals(
    status_: ProposalStatus | None = Query(None, alias="status"),
    _: Profile = Depends(require_officer),
    db: Client = Depends(get_db),
    org_id: str = Depends(get_org_id),
) -> list[dict]:
    return service.list_proposals(db, org_id, status_)


@router.post("/proposals/{proposal_id}/approve", response_model=Proposal)
def approve(
    proposal_id: UUID,
    body: ApproveRequest,
    officer: Profile = Depends(require_officer),
    db: Client = Depends(get_db),
    org_id: str = Depends(get_org_id),
    slack: SlackClient | None = Depends(get_slack_client),
) -> dict:
    row = _call(service.get_proposal, db, org_id, str(proposal_id))
    _call(service.check_approvable, row, body.payload_sha256)
    if slack is None:  # checked before claiming, so the proposal stays pending
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE,
                            "Slack is not configured. Set SLACK_BOT_TOKEN and invite the bot "
                            "to the channel, then approve again.")
    return _call(service.approve_and_send, db, org_id, str(proposal_id), body.payload_sha256,
                 officer["id"], slack)


@router.post("/proposals/{proposal_id}/reject", response_model=Proposal)
def reject(
    proposal_id: UUID,
    _: Profile = Depends(require_officer),
    db: Client = Depends(get_db),
    org_id: str = Depends(get_org_id),
) -> dict:
    return _call(service.reject, db, org_id, str(proposal_id))


@router.post("/proposals/{proposal_id}/revise", response_model=Proposal)
def revise(
    proposal_id: UUID,
    body: ReviseRequest,
    _: Profile = Depends(require_officer),
    db: Client = Depends(get_db),
    org_id: str = Depends(get_org_id),
) -> dict:
    return _call(service.revise, db, org_id, str(proposal_id), body.body)
