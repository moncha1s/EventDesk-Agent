"""Hash-bound approval and Slack delivery against the local Supabase stack."""

import uuid
from dataclasses import dataclass, field

import pytest
from fastapi import HTTPException, Request
from fastapi.testclient import TestClient

from eventdesk.api.app import app
from eventdesk.api.auth import AuthUser, require_user
from eventdesk.api.roles import resolve_profile
from eventdesk.approvals.delivery import get_slack_client
from eventdesk.approvals.hashing import payload_sha256
from eventdesk.integrations.fakes import FakeSlackClient
from tests.conftest import seed_id

OFFICER_EMAILS = ("officer1@example.com", "officer2@example.com", "officer3@example.com")


@dataclass
class CountingSlack:
    """Wraps the fake to count send attempts (a fault-raising fake records nothing)."""

    inner: FakeSlackClient = field(default_factory=FakeSlackClient)
    calls: int = 0

    def post_message(self, channel_id: str, text: str):
        self.calls += 1
        return self.inner.post_message(channel_id, text)


@pytest.fixture
def client_for():
    users: dict[str, AuthUser] = {}

    def _resolve(request: Request) -> AuthUser:
        if "x-test-user" not in request.headers:
            raise HTTPException(401, "Missing bearer token")
        return users[request.headers["x-test-user"]]

    def _for(user: AuthUser) -> TestClient:
        users[user.auth_user_id] = user
        return TestClient(app, headers={"x-test-user": user.auth_user_id})

    app.dependency_overrides[require_user] = _resolve
    yield _for
    app.dependency_overrides.pop(require_user, None)
    app.dependency_overrides.pop(get_slack_client, None)


@pytest.fixture
def officer(live_db, org_id, make_auth_user, client_for):
    for email in OFFICER_EMAILS:  # other workstreams may hold one of these at the same moment
        try:
            user = make_auth_user(email)
            resolve_profile(live_db, org_id, user)
            return client_for(user)
        except Exception:  # noqa: BLE001
            continue
    pytest.skip("no seeded officer profile is free to link")


@pytest.fixture
def slack():
    fake = CountingSlack()
    app.dependency_overrides[get_slack_client] = lambda: fake
    return fake


@pytest.fixture
def channel(live_db):
    """A unique channel id; every proposal on it (including revisions) is deleted afterwards."""
    cid = f"C_WS1_{uuid.uuid4().hex[:8].upper()}"
    yield cid
    live_db.table("action_proposals").delete().eq("channel_id", cid).execute()


@pytest.fixture
def make_proposal(live_db, org_id, channel):
    def _make(body: str = "Thanks to everyone who came to the Alumni Mixer!") -> dict:
        return live_db.table("action_proposals").insert({
            "organization_id": org_id, "event_id": seed_id("event", 12), "kind": "slack_post",
            "channel_id": channel, "body": body,
            "payload_sha256": payload_sha256("slack_post", channel, body),
        }).execute().data[0]

    return _make


def _approve(client, proposal_id, sha):
    return client.post(f"/api/proposals/{proposal_id}/approve", json={"payload_sha256": sha})


def test_list_pending(officer, make_proposal):
    p = make_proposal()
    pending = officer.get("/api/proposals", params={"status": "pending"}).json()
    mine = next(x for x in pending if x["id"] == p["id"])
    assert mine["delivery"] is None and mine["payload_sha256"] == p["payload_sha256"]
    assert officer.get("/api/proposals", params={"status": "bogus"}).status_code == 422


def test_approve_sends_once_and_records_delivery(live_db, officer, slack, make_proposal):
    p = make_proposal()
    resp = _approve(officer, p["id"], p["payload_sha256"])
    assert resp.status_code == 200, resp.text
    out = resp.json()
    assert out["status"] == "sent" and out["approved_by"] and out["approved_at"]
    assert out["delivery"] == {"status": "sent", "provider_ref": "1.000100", "error": None}
    assert slack.inner.sent == [(p["channel_id"], p["body"])]
    # A second approval cannot resend.
    assert _approve(officer, p["id"], p["payload_sha256"]).status_code == 409
    assert slack.calls == 1


def test_edited_proposal_cannot_be_sent_under_old_hash(live_db, officer, slack, make_proposal):
    p = make_proposal()
    old_hash = p["payload_sha256"]
    assert _approve(officer, p["id"], "0" * 64).status_code == 409

    revised = officer.post(f"/api/proposals/{p['id']}/revise",
                           json={"body": "Edited recap for the Alumni Mixer."})
    assert revised.status_code == 200
    new = revised.json()
    assert new["id"] != p["id"] and new["status"] == "pending"
    assert new["payload_sha256"] == payload_sha256("slack_post", p["channel_id"], new["body"])
    assert new["payload_sha256"] != old_hash
    rejected = officer.get("/api/proposals", params={"status": "rejected"}).json()
    assert p["id"] in {x["id"] for x in rejected}

    stale = _approve(officer, new["id"], old_hash)
    assert stale.status_code == 409 and "stale approval" in stale.json()["detail"]
    assert _approve(officer, p["id"], old_hash).status_code == 409  # old one is rejected
    assert slack.calls == 0
    assert _approve(officer, new["id"], new["payload_sha256"]).json()["status"] == "sent"


def test_body_tampered_in_db_is_stale(live_db, officer, slack, make_proposal):
    p = make_proposal()
    live_db.table("action_proposals").update({"body": "tampered"}).eq("id", p["id"]).execute()
    resp = _approve(officer, p["id"], p["payload_sha256"])
    assert resp.status_code == 409 and "stale approval" in resp.json()["detail"]
    assert slack.calls == 0


def test_ambiguous_slack_result_is_unknown_and_not_retried(officer, slack, make_proposal):
    slack.inner.fault = "ambiguous"
    p = make_proposal()
    out = _approve(officer, p["id"], p["payload_sha256"]).json()
    assert out["status"] == "unknown" and out["delivery"]["status"] == "unknown"
    assert out["delivery"]["provider_ref"] is None and out["delivery"]["error"]
    assert _approve(officer, p["id"], p["payload_sha256"]).status_code == 409
    assert slack.calls == 1


def test_slack_error_is_failed(officer, slack, make_proposal):
    slack.inner.fault = "error"
    p = make_proposal()
    out = _approve(officer, p["id"], p["payload_sha256"]).json()
    assert out["status"] == "failed"
    assert out["delivery"] == {"status": "failed", "provider_ref": None,
                               "error": "Slack rejected the message"}


def test_unconfigured_slack_is_503_and_stays_pending(live_db, officer, make_proposal):
    app.dependency_overrides[get_slack_client] = lambda: None
    p = make_proposal()
    resp = _approve(officer, p["id"], p["payload_sha256"])
    assert resp.status_code == 503 and "Slack is not configured" in resp.json()["detail"]
    row = live_db.table("action_proposals").select("status, approved_by").eq(
        "id", p["id"]).single().execute().data
    assert row == {"status": "pending", "approved_by": None}


def test_reject_and_revise_rules(officer, make_proposal):
    p = make_proposal()
    bad = officer.post(f"/api/proposals/{p['id']}/revise",
                       json={"body": "ping jordan.lee@example.com"})
    assert bad.status_code == 400
    assert officer.post(f"/api/proposals/{p['id']}/reject").json()["status"] == "rejected"
    assert officer.post(f"/api/proposals/{p['id']}/reject").status_code == 409
    assert officer.post(f"/api/proposals/{p['id']}/revise", json={"body": "x"}).status_code == 409
    assert officer.post(f"/api/proposals/{uuid.uuid4()}/reject").status_code == 404


def test_member_cannot_approve(client_for, make_auth_user, live_db, make_proposal, slack):
    email = f"ws1-{uuid.uuid4().hex[:10]}@example.com"
    member = client_for(make_auth_user(email))
    try:
        p = make_proposal()
        assert _approve(member, p["id"], p["payload_sha256"]).status_code == 403
        assert member.post(f"/api/proposals/{p['id']}/reject").status_code == 403
        assert slack.calls == 0
    finally:
        live_db.table("profiles").delete().eq("email", email).execute()
