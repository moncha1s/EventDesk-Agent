"""Proposal lifecycle: list, hash-bound approve-and-send, reject, revise.

Sending happens only here, only for a `pending` proposal whose hash the officer approved, and
never with an automatic retry. Status transitions use conditional updates (`status = pending`),
so two concurrent approvals cannot both send.
"""

import re
from datetime import UTC, datetime

from supabase import Client

from eventdesk.approvals.hashing import payload_sha256
from eventdesk.integrations.base import AmbiguousDelivery, IntegrationError, SlackClient

_COLS = (
    "id, run_id, event_id, kind, channel_id, body, payload_sha256, status, approved_by, "
    "approved_at, created_at, action_deliveries(status, provider_ref, error, created_at)"
)


_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")


class ProposalError(Exception):
    """A refused transition. `status_code` is the HTTP status the route should return."""

    def __init__(self, status_code: int, message: str):
        super().__init__(message)
        self.status_code = status_code


def _shape(row: dict) -> dict:
    deliveries = sorted(row.get("action_deliveries") or [], key=lambda d: d["created_at"])
    out = {k: v for k, v in row.items() if k != "action_deliveries"}
    last = deliveries[-1] if deliveries else None
    out["delivery"] = (
        {k: last[k] for k in ("status", "provider_ref", "error")} if last else None
    )
    return out


def list_proposals(db: Client, org_id: str, status: str | None) -> list[dict]:
    query = db.table("action_proposals").select(_COLS).eq("organization_id", org_id)
    if status:
        query = query.eq("status", status)
    return [_shape(r) for r in query.order("created_at", desc=True).limit(200).execute().data]


def get_proposal(db: Client, org_id: str, proposal_id: str) -> dict:
    rows = (
        db.table("action_proposals").select(_COLS).eq("organization_id", org_id)
        .eq("id", proposal_id).limit(1).execute().data
    )
    if not rows:
        raise ProposalError(404, f"No proposal with id {proposal_id}")
    return _shape(rows[0])


def _require_pending(row: dict) -> None:
    if row["status"] != "pending":
        raise ProposalError(409, f"Proposal is {row['status']}, not pending")


def _transition(db: Client, row: dict, changes: dict) -> bool:
    """Apply `changes` only if the proposal is still pending with the same hash."""
    updated = (
        db.table("action_proposals").update(changes).eq("id", row["id"])
        .eq("status", "pending").eq("payload_sha256", row["payload_sha256"]).execute().data
    )
    return bool(updated)


def check_approvable(row: dict, approved_hash: str) -> None:
    _require_pending(row)
    recomputed = payload_sha256(row["kind"], row["channel_id"], row["body"])
    if not (approved_hash == row["payload_sha256"] == recomputed):
        raise ProposalError(409, "stale approval: the proposal changed since it was reviewed; "
                                 "reload it and approve the current version")


def approve_and_send(
    db: Client, org_id: str, proposal_id: str, approved_hash: str, officer_id: str,
    slack: SlackClient,
) -> dict:
    row = get_proposal(db, org_id, proposal_id)
    check_approvable(row, approved_hash)
    claimed = _transition(db, row, {"status": "approved", "approved_by": officer_id,
                                    "approved_at": datetime.now(UTC).isoformat()})
    if not claimed:
        raise ProposalError(409, "stale approval: the proposal was changed or handled by "
                                 "someone else; reload it")
    try:
        sent = slack.post_message(row["channel_id"], row["body"])
        delivery = {"status": "sent", "provider_ref": sent.ts, "error": None}
    except AmbiguousDelivery as exc:  # may or may not have posted: never retry automatically
        delivery = {"status": "unknown", "provider_ref": None, "error": str(exc)}
    except IntegrationError as exc:
        delivery = {"status": "failed", "provider_ref": None, "error": str(exc)}
    except Exception:  # unexpected client failure mid-send: outcome unknown, do not retry
        delivery = {"status": "unknown", "provider_ref": None,
                    "error": "Unexpected error while sending; check Slack before resending"}
    db.table("action_deliveries").insert({"proposal_id": row["id"], **delivery}).execute()
    db.table("action_proposals").update({"status": delivery["status"]}).eq(
        "id", row["id"]).execute()
    return get_proposal(db, org_id, proposal_id)


def reject(db: Client, org_id: str, proposal_id: str) -> dict:
    row = get_proposal(db, org_id, proposal_id)
    _require_pending(row)
    if not _transition(db, row, {"status": "rejected"}):
        raise ProposalError(409, "Proposal was changed or handled by someone else; reload it")
    return get_proposal(db, org_id, proposal_id)


def revise(db: Client, org_id: str, proposal_id: str, body: str) -> dict:
    """Create a new pending proposal with the edited body; the old one becomes rejected."""
    body = body.strip()
    if not body:
        raise ProposalError(400, "body must not be empty")
    if _EMAIL.search(body):
        raise ProposalError(400, "body appears to contain an email address; remove member "
                                 "contact details")
    row = get_proposal(db, org_id, proposal_id)
    _require_pending(row)
    if not _transition(db, row, {"status": "rejected"}):
        raise ProposalError(409, "Proposal was changed or handled by someone else; reload it")
    created = (
        db.table("action_proposals")
        .insert({"organization_id": org_id, "run_id": row["run_id"], "event_id": row["event_id"],
                 "kind": row["kind"], "channel_id": row["channel_id"], "body": body,
                 "payload_sha256": payload_sha256(row["kind"], row["channel_id"], body)})
        .execute().data
    )
    return get_proposal(db, org_id, created[0]["id"])
