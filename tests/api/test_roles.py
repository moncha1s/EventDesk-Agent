import pytest
from fastapi import HTTPException

from eventdesk.api.roles import resolve_profile


def test_first_login_claims_seeded_profile_then_is_stable(live_db, org_id, make_auth_user):
    # Auth emails are lowercase; the seeded profile is matched case-insensitively.
    user = make_auth_user("amara.okafor@example.com")
    first = resolve_profile(live_db, org_id, user)
    again = resolve_profile(live_db, org_id, user)
    assert first["full_name"] == "Amara Okafor" and first["role"] == "member"
    assert first["id"] == again["id"]


def test_second_login_with_claimed_email_is_rejected(live_db, org_id, make_auth_user):
    resolve_profile(live_db, org_id, make_auth_user("darius.grant@example.com"))
    from eventdesk.api.auth import AuthUser

    impostor = make_auth_user()  # a different login...
    with pytest.raises(HTTPException) as err:  # ...claiming the same email
        claim = AuthUser(impostor.auth_user_id, "darius.grant@example.com")
        resolve_profile(live_db, org_id, claim)
    assert err.value.status_code == 409


def test_unknown_email_creates_member(live_db, org_id, make_auth_user):
    user = make_auth_user()
    try:
        prof = resolve_profile(live_db, org_id, user)
        assert prof["role"] == "member" and prof["email"] == user.email
    finally:
        live_db.table("profiles").delete().eq("email", user.email).execute()


def test_concurrent_first_requests_create_one_profile(live_db, org_id, make_auth_user):
    from concurrent.futures import ThreadPoolExecutor

    user = make_auth_user()
    try:
        with ThreadPoolExecutor(6) as pool:
            ids = set(pool.map(lambda _: resolve_profile(live_db, org_id, user)["id"], range(6)))
        assert len(ids) == 1
    finally:
        live_db.table("profiles").delete().eq("email", user.email).execute()
