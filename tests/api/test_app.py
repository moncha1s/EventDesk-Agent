import time

import jwt
from fastapi.testclient import TestClient

from eventdesk.api.app import create_app
from eventdesk.config import Settings, get_settings

SECRET = "test-secret-with-at-least-32-characters!!"


def _client() -> TestClient:
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: Settings(
        _env_file=None, supabase_jwt_secret=SECRET
    )
    return TestClient(app)


def _token(**overrides) -> str:
    claims = {"sub": "user-1", "email": "a@example.com", "aud": "authenticated",
              "exp": int(time.time()) + 60} | overrides
    return jwt.encode(claims, SECRET, algorithm="HS256")


def test_health():
    assert _client().get("/health").json()["status"] == "ok"


def test_whoami_requires_token():
    assert _client().get("/api/whoami").status_code == 401


def test_whoami_accepts_valid_token():
    res = _client().get("/api/whoami", headers={"Authorization": f"Bearer {_token()}"})
    assert res.status_code == 200
    assert res.json() == {"auth_user_id": "user-1", "email": "a@example.com"}


def test_rejects_wrong_audience_and_expired():
    for bad in (_token(aud="anon"), _token(exp=int(time.time()) - 10)):
        res = _client().get("/api/whoami", headers={"Authorization": f"Bearer {bad}"})
        assert res.status_code == 401
