"""Shared fixtures. Tests that need the local Supabase stack use `live_db` and skip if it is down.

Rules for DB tests (all workstreams): never run `supabase db reset` from tests, never modify seeded
rows permanently. Create your own rows (unique titles/emails) and delete them in teardown.
"""

import hashlib
import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from eventdesk.config import get_settings

EVAL_NOW = datetime(2026, 11, 21, 12, 0, tzinfo=ZoneInfo("America/New_York"))


def seed_id(kind: str, n: int) -> str:
    """UUID used by supabase/seed.sql: md5('<kind>-<n>')::uuid."""
    return str(uuid.UUID(hashlib.md5(f"{kind}-{n}".encode()).hexdigest()))


@pytest.fixture(scope="session")
def live_db():
    settings = get_settings()
    key = settings.supabase_secret_key.get_secret_value()
    if not key:
        pytest.skip("SUPABASE_SECRET_KEY not set")
    try:
        from supabase import create_client

        db = create_client(settings.supabase_url, key)
        db.table("organizations").select("id").limit(1).execute()
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"local Supabase not reachable: {exc}")
    return db


@pytest.fixture(scope="session")
def org_id(live_db):
    return live_db.table("organizations").select("id").eq(
        "slug", "nsbe-demo").single().execute().data["id"]


@pytest.fixture
def live_deps(live_db, org_id):
    from eventdesk.integrations.fakes import FakeCalendarClient
    from eventdesk.toolkit import ToolDeps

    deps = ToolDeps(db=live_db, org_id=org_id, now=EVAL_NOW, slack_channel_id="C_TEST",
                    calendar=FakeCalendarClient())
    yield deps
    for pid in deps.created_proposals:
        live_db.table("action_proposals").delete().eq("id", pid).execute()


@pytest.fixture
def make_auth_user(live_db):
    """Create real Supabase auth users (profiles.auth_user_id has an FK); deleted after the test."""
    created: list[str] = []

    def _make(email: str | None = None):
        from eventdesk.api.auth import AuthUser

        email = email or f"test-{uuid.uuid4().hex[:8]}@example.com"
        user = live_db.auth.admin.create_user(
            {"email": email, "password": uuid.uuid4().hex, "email_confirm": True}
        ).user
        created.append(user.id)
        return AuthUser(auth_user_id=user.id, email=email)

    yield _make
    for uid in created:
        live_db.table("profiles").update({"auth_user_id": None}).eq("auth_user_id", uid).execute()
        live_db.auth.admin.delete_user(uid)
