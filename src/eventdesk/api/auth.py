"""Supabase JWT verification.

Supabase signs user access tokens either with asymmetric signing keys (ES256/RS256, verified
against the project's JWKS) or, on older/local setups, with a shared HS256 secret. Both are
supported. Identity always comes from a verified token, never from request bodies or model output.
"""

from dataclasses import dataclass
from functools import lru_cache

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from eventdesk.config import Settings, get_settings

_bearer = HTTPBearer(auto_error=False)
AUDIENCE = "authenticated"


@dataclass(frozen=True)
class AuthUser:
    """The verified Supabase auth identity. Map to a profile/role in the repository layer."""

    auth_user_id: str
    email: str | None


@lru_cache(maxsize=4)
def _jwks_client(supabase_url: str) -> jwt.PyJWKClient:
    return jwt.PyJWKClient(f"{supabase_url.rstrip('/')}/auth/v1/.well-known/jwks.json")


def verify_token(token: str, settings: Settings) -> AuthUser:
    try:
        alg = jwt.get_unverified_header(token).get("alg", "")
        if alg.startswith("HS"):
            secret = settings.supabase_jwt_secret.get_secret_value()
            if not secret:
                raise jwt.InvalidTokenError("HS256 token but SUPABASE_JWT_SECRET is not set")
            claims = jwt.decode(token, secret, algorithms=["HS256"], audience=AUDIENCE)
        else:
            key = _jwks_client(settings.supabase_url).get_signing_key_from_jwt(token)
            claims = jwt.decode(token, key, algorithms=["ES256", "RS256"], audience=AUDIENCE)
    except jwt.PyJWTError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token") from exc
    sub = claims.get("sub")
    if not sub:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Token has no subject")
    return AuthUser(auth_user_id=sub, email=claims.get("email"))


def require_user(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    settings: Settings = Depends(get_settings),
) -> AuthUser:
    if creds is None or creds.scheme.lower() != "bearer":
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing bearer token")
    return verify_token(creds.credentials, settings)
