"""QR check-in API against the local Supabase stack (HANDOVER first-slice checks)."""

import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest
from fastapi import HTTPException, Request
from fastapi.testclient import TestClient

from eventdesk.api.app import app
from eventdesk.api.auth import AuthUser, require_user


@pytest.fixture
def client_for():
    """TestClient factory authenticated as a given AuthUser (bypasses JWT verification only).

    Requests carry a test header naming the user, so several users can act in one test.
    """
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


@pytest.fixture
def make_event(live_db, org_id):
    created: list[str] = []

    def _make(opens: timedelta = timedelta(hours=-1), closes: timedelta = timedelta(hours=1)):
        now = datetime.now(UTC)
        row = live_db.table("events").insert({
            "organization_id": org_id, "title": f"ws1-test-{uuid.uuid4().hex[:8]}",
            "starts_at": now.isoformat(), "ends_at": (now + timedelta(hours=1)).isoformat(),
            "checkin_opens_at": (now + opens).isoformat(),
            "checkin_closes_at": (now + closes).isoformat(),
        }).execute().data[0]
        created.append(row["id"])
        return row

    yield _make
    for eid in created:
        live_db.table("events").delete().eq("id", eid).execute()


@pytest.fixture
def new_member(live_db, make_auth_user):
    """A brand-new login with no profile yet; its profile is deleted afterwards."""
    emails: list[str] = []

    def _make():
        email = f"ws1-{uuid.uuid4().hex[:10]}@example.com"
        emails.append(email)
        return make_auth_user(email)

    yield _make
    for email in emails:
        live_db.table("profiles").delete().eq("email", email).execute()


def _profiles(db, email):
    return db.table("profiles").select("id").eq("email", email).execute().data


def _attendance(db, event_id, profile_id=None):
    q = db.table("attendance").select("profile_id").eq("event_id", event_id)
    if profile_id:
        q = q.eq("profile_id", profile_id)
    return q.execute().data


def test_public_info_has_no_attendee_data(make_event):
    ev = make_event()
    resp = TestClient(app).get(f"/api/checkin/{ev['checkin_token']}")
    assert resp.status_code == 200
    assert resp.json() == {"event_title": ev["title"], "starts_at": resp.json()["starts_at"],
                           "location": "", "window": "open"}


def test_unknown_token_is_404(live_db):  # needs the DB; skips when it is down
    assert TestClient(app).get("/api/checkin/no-such-token").status_code == 404


def test_post_requires_sign_in(make_event):
    assert TestClient(app).post(f"/api/checkin/{make_event()['checkin_token']}").status_code == 401


def test_first_checkin_creates_one_profile_and_one_record(live_db, make_event, new_member,
                                                          client_for):
    ev, user = make_event(), new_member()
    resp = client_for(user).post(f"/api/checkin/{ev['checkin_token']}")
    assert resp.status_code == 200 and resp.json()["status"] == "checked_in"
    profiles = _profiles(live_db, user.email)
    assert len(profiles) == 1
    assert len(_attendance(live_db, ev["id"])) == 1

    again = client_for(user).post(f"/api/checkin/{ev['checkin_token']}")
    assert again.json()["status"] == "already_checked_in"
    assert again.json()["checked_in_at"] == resp.json()["checked_in_at"]
    assert len(_attendance(live_db, ev["id"])) == 1
    subs = live_db.table("checkin_submissions").select("verified, source").eq(
        "event_id", ev["id"]).execute().data
    assert subs == [{"verified": True, "source": "qr"}] * 2


def test_same_person_at_three_events(live_db, make_event, new_member, client_for):
    user = new_member()
    events = [make_event() for _ in range(3)]
    for ev in events:
        assert client_for(user).post(f"/api/checkin/{ev['checkin_token']}").status_code == 200
    (profile,) = _profiles(live_db, user.email)
    rows = live_db.table("attendance").select("event_id").eq("profile_id", profile["id"]).execute()
    assert sorted(r["event_id"] for r in rows.data) == sorted(e["id"] for e in events)


def test_concurrent_duplicates_do_not_inflate(live_db, make_event, new_member, client_for):
    ev, user = make_event(), new_member()
    me = client_for(user).get("/api/me").json()  # link the profile before the race

    def post(_):
        return client_for(user).post(f"/api/checkin/{ev['checkin_token']}").json()["status"]

    with ThreadPoolExecutor(max_workers=8) as pool:
        statuses = list(pool.map(post, range(8)))
    assert statuses.count("checked_in") == 1 and statuses.count("already_checked_in") == 7
    assert len(_attendance(live_db, ev["id"], me["id"])) == 1
    subs = live_db.table("checkin_submissions").select("id").eq("event_id", ev["id"]).execute()
    assert len(subs.data) == 8


def test_closed_window_is_rejected(live_db, make_event, new_member, client_for):
    ev = make_event(opens=timedelta(hours=-3), closes=timedelta(hours=-1))
    assert TestClient(app).get(f"/api/checkin/{ev['checkin_token']}").json()["window"] == "closed"
    resp = client_for(new_member()).post(f"/api/checkin/{ev['checkin_token']}")
    assert resp.status_code == 409
    assert resp.json()["detail"].startswith(f"Check-in for {ev['title']} closed at ")
    assert _attendance(live_db, ev["id"]) == []


def test_not_yet_open_window_is_rejected(live_db, make_event, new_member, client_for):
    ev = make_event(opens=timedelta(hours=1), closes=timedelta(hours=3))
    info = TestClient(app).get(f"/api/checkin/{ev['checkin_token']}").json()
    assert info["window"] == "not_yet_open"
    resp = client_for(new_member()).post(f"/api/checkin/{ev['checkin_token']}")
    assert resp.status_code == 409 and " opens at " in resp.json()["detail"]
    assert _attendance(live_db, ev["id"]) == []
