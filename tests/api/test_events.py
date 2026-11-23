"""Events, members, /me, dashboard and calendar routes against the local Supabase stack."""

import uuid
from datetime import datetime, timedelta

import pytest
from fastapi import HTTPException, Request
from fastapi.testclient import TestClient

from eventdesk.api.app import app
from eventdesk.api.auth import AuthUser, require_user
from eventdesk.api.roles import resolve_profile
from eventdesk.api.routes.calendar import get_calendar_client
from eventdesk.config import get_settings
from eventdesk.domain import clock
from eventdesk.integrations.base import CalendarEvent
from eventdesk.integrations.fakes import FakeCalendarClient
from tests.conftest import EVAL_NOW, seed_id

OFFICER_EMAILS = ("officer1@example.com", "officer2@example.com", "officer3@example.com")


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
    app.dependency_overrides.pop(get_calendar_client, None)
    app.dependency_overrides.pop(clock.now, None)


@pytest.fixture
def officer(live_db, org_id, make_auth_user):
    """A real auth user linked to a seeded officer profile (unlinked again on teardown)."""
    for email in OFFICER_EMAILS:  # other workstreams may hold one of these at the same moment
        try:
            user = make_auth_user(email)
            resolve_profile(live_db, org_id, user)
            return user
        except Exception:  # noqa: BLE001
            continue
    pytest.skip("no seeded officer profile is free to link")


@pytest.fixture
def member(live_db, make_auth_user):
    email = f"ws1-{uuid.uuid4().hex[:10]}@example.com"
    yield make_auth_user(email)
    live_db.table("profiles").delete().eq("email", email).execute()


@pytest.fixture
def cleanup_events(live_db):
    ids: list[str] = []
    yield ids
    for eid in ids:
        live_db.table("events").delete().eq("id", eid).execute()


def _create(client, cleanup, **extra):
    start = datetime.now(clock.ORG_TZ).replace(microsecond=0)
    payload = {"title": f"ws1-test-{uuid.uuid4().hex[:8]}", "starts_at": start.isoformat(),
               "ends_at": (start + timedelta(hours=1)).isoformat(), **extra}
    resp = client.post("/api/events", json=payload)
    if resp.status_code == 201:
        cleanup.append(resp.json()["id"])
    return resp


def test_member_gets_403_on_officer_routes(client_for, member):
    c = client_for(member)
    event = f"/api/events/{seed_id('event', 12)}"
    for path in ("/api/events", "/api/members", "/api/dashboard", "/api/proposals",
                 "/api/calendar/upcoming", f"/api/members/{seed_id('member', 1)}/history",
                 event, f"{event}/qr.png"):
        assert c.get(path).status_code == 403, path
    assert c.post("/api/events", json={}).status_code == 403


def test_member_reads_only_own_profile_and_history(client_for, member):
    c = client_for(member)
    me = c.get("/api/me").json()
    assert me["email"] == member.email and me["role"] == "member"
    history = c.get("/api/me/history").json()
    assert history == {"profile": me, "events": []}


def test_create_event_applies_default_window_and_checkin_url(client_for, officer,
                                                            cleanup_events):
    resp = _create(client_for(officer), cleanup_events,
                   resources=[{"label": "Slides", "url": "https://example.com/s"}])
    assert resp.status_code == 201, resp.text
    ev = resp.json()
    starts = datetime.fromisoformat(ev["starts_at"])
    assert datetime.fromisoformat(ev["checkin_opens_at"]) == starts - timedelta(minutes=30)
    assert datetime.fromisoformat(ev["checkin_closes_at"]) == starts + timedelta(hours=2)
    assert ev["resources"] == [{"label": "Slides", "url": "https://example.com/s"}]
    assert ev["attendee_count"] == 0 and ev["status"] == "scheduled"
    base = get_settings().eventdesk_public_base_url.rstrip("/")
    assert ev["checkin_url"].startswith(f"{base}/checkin/")


def test_create_event_validation(client_for, officer, cleanup_events):
    c = client_for(officer)
    start = datetime.now(clock.ORG_TZ)
    bad_end = _create(c, cleanup_events, ends_at=(start - timedelta(hours=1)).isoformat())
    assert bad_end.status_code == 422
    naive = _create(c, cleanup_events, starts_at="2026-12-01T18:00:00")
    assert naive.status_code == 422


def test_list_filter_detail_and_qr(client_for, officer, member, cleanup_events):
    oc = client_for(officer)
    ev = _create(oc, cleanup_events).json()
    token = ev["checkin_url"].rsplit("/", 1)[1]
    mc = client_for(member)
    assert mc.post(f"/api/checkin/{token}").status_code == 200
    assert mc.post(f"/api/checkin/{token}").status_code == 200  # duplicate scan

    listed = oc.get("/api/events", params={"q": ev["title"]}).json()
    assert [e["id"] for e in listed] == [ev["id"]] and listed[0]["attendee_count"] == 1

    all_events = oc.get("/api/events").json()
    starts = [e["starts_at"] for e in all_events]
    assert starts == sorted(starts, key=datetime.fromisoformat, reverse=True)
    nov = oc.get("/api/events", params={"from": "2026-11-01T00:00:00-04:00",
                                       "to": "2026-11-21T00:00:00-05:00"}).json()
    assert {seed_id("event", n) for n in (10, 11, 12)} <= {e["id"] for e in nov}
    assert oc.get("/api/events", params={"from": "2026-11-01T00:00:00"}).status_code == 400

    detail = oc.get(f"/api/events/{ev['id']}").json()
    assert detail["submissions"] == 2 and detail["duplicates"] == 1 and detail["unresolved"] == 0
    assert [a["full_name"] for a in detail["attendees"]] == [mc.get("/api/me").json()["full_name"]]

    png = oc.get(f"/api/events/{ev['id']}/qr.png")
    assert png.status_code == 200 and png.headers["content-type"] == "image/png"
    assert png.content.startswith(b"\x89PNG")


def test_unknown_event_is_404(client_for, officer):
    c = client_for(officer)
    assert c.get(f"/api/events/{uuid.uuid4()}").status_code == 404
    assert c.get(f"/api/events/{uuid.uuid4()}/qr.png").status_code == 404
    assert c.get("/api/events/not-a-uuid").status_code == 422


def test_members_list_and_history_match_db(live_db, client_for, officer):
    c = client_for(officer)
    jordans = c.get("/api/members", params={"q": "Jordan"}).json()
    assert {m["full_name"] for m in jordans} == {"Jordan Lee", "Jordan Leigh"}
    lee = next(m for m in jordans if m["full_name"] == "Jordan Lee")
    rows = live_db.table("attendance").select("event_id").eq("profile_id", lee["id"]).execute()
    assert lee["events_attended"] == len(rows.data)

    history = c.get(f"/api/members/{lee['id']}/history").json()
    assert history["profile"]["full_name"] == "Jordan Lee"
    assert {e["event_id"] for e in history["events"]} == {r["event_id"] for r in rows.data}
    assert c.get(f"/api/members/{uuid.uuid4()}/history").status_code == 404


def test_dashboard_pinned_to_eval_now(client_for, officer):
    app.dependency_overrides[clock.now] = lambda: EVAL_NOW
    out = client_for(officer).get("/api/dashboard").json()
    assert out["events_this_month"] >= 3  # seeded Nov events 10-12 (+ any test events)
    assert out["unique_attendees_this_month"] > 0
    assert 0.0 <= out["repeat_attendee_rate"] <= 1.0
    assert [m["month"] for m in out["attendance_by_month"]] == [
        "2026-06", "2026-07", "2026-08", "2026-09", "2026-10", "2026-11"]
    assert out["attendance_by_month"][3]["attendees"] > 0  # September has seeded attendance


def test_calendar_upcoming(client_for, officer):
    start = datetime.now(clock.ORG_TZ) + timedelta(days=2)
    item = CalendarEvent(id="g1", title="Winter Study Jam", starts_at=start,
                         ends_at=start + timedelta(hours=2), location="Van Pelt 4F")
    c = client_for(officer)
    app.dependency_overrides[get_calendar_client] = lambda: FakeCalendarClient(events=[item])
    out = c.get("/api/calendar/upcoming", params={"days": 7}).json()
    assert [e["title"] for e in out] == ["Winter Study Jam"] and out[0]["html_link"] is None

    app.dependency_overrides[get_calendar_client] = lambda: None
    resp = c.get("/api/calendar/upcoming")
    assert resp.status_code == 503 and "GOOGLE_CALENDAR_ID" in resp.json()["detail"]

    app.dependency_overrides[get_calendar_client] = lambda: FakeCalendarClient(fault="timeout")
    assert c.get("/api/calendar/upcoming").status_code == 503
