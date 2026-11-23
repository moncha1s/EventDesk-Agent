"""Map a verified auth identity to an org profile and enforce roles.

Linking rule (docs/CONTRACTS.md): profile by auth_user_id; else link the unclaimed profile with
the same (OTP-verified) email in this org; else create a new member profile.
Role comes only from the DB.
"""

from functools import lru_cache
from typing import Any

from fastapi import Depends, HTTPException, status
from postgrest.exceptions import APIError
from supabase import Client

from eventdesk.api.auth import AuthUser, require_user
from eventdesk.api.deps import get_db
from eventdesk.config import get_settings

Profile = dict[str, Any]
_PROFILE_COLS = "id, organization_id, auth_user_id, full_name, email, role"


@lru_cache
def get_org_id() -> str:
    db = get_db()
    rows = (
        db.table("organizations").select("id").eq("slug", get_settings().eventdesk_org_slug)
        .limit(1).execute().data
    )
    if not rows:
        raise RuntimeError(f"Organization '{get_settings().eventdesk_org_slug}' not found")
    return rows[0]["id"]


def resolve_profile(db: Client, org_id: str, user: AuthUser) -> Profile:
    rows = (
        db.table("profiles").select(_PROFILE_COLS).eq("auth_user_id", user.auth_user_id)
        .limit(1).execute().data
    )
    if rows:
        return rows[0]
    if not user.email:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Your account has no verified email")
    email = user.email.strip().lower()
    claimed = (
        db.table("profiles").update({"auth_user_id": user.auth_user_id})
        .eq("organization_id", org_id).eq("email", email).is_("auth_user_id", "null")
        .execute().data
    )
    if claimed:
        return {k: claimed[0][k] for k in _PROFILE_COLS.split(", ")}
    existing = (
        db.table("profiles").select(_PROFILE_COLS).eq("organization_id", org_id)
        .eq("email", email).limit(1).execute().data
    )
    if existing:
        if existing[0]["auth_user_id"] == user.auth_user_id:  # a concurrent request linked it
            return existing[0]
        # Same email already linked to a different login: do not merge silently.
        raise HTTPException(status.HTTP_409_CONFLICT, "This email is linked to another account")
    name = email.split("@")[0].replace(".", " ").title()
    try:
        created = (
            db.table("profiles")
            .insert({"organization_id": org_id, "auth_user_id": user.auth_user_id,
                     "email": email, "full_name": name, "role": "member"})
            .execute().data
        )
    except APIError as exc:
        # Two first requests from a new login raced; the other one created the profile.
        if exc.code != "23505":
            raise
        rows = (
            db.table("profiles").select(_PROFILE_COLS).eq("auth_user_id", user.auth_user_id)
            .limit(1).execute().data
        )
        if not rows:
            raise HTTPException(status.HTTP_409_CONFLICT, "This email is linked to another account")
        return rows[0]
    return {k: created[0][k] for k in _PROFILE_COLS.split(", ")}


def current_profile(user: AuthUser = Depends(require_user)) -> Profile:
    return resolve_profile(get_db(), get_org_id(), user)


def require_officer(profile: Profile = Depends(current_profile)) -> Profile:
    if profile["role"] != "officer":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Officer access required")
    return profile
