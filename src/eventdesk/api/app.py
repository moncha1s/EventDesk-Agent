"""FastAPI application. Run: uvicorn eventdesk.api.app:app --reload --port 8000"""

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from eventdesk import __version__
from eventdesk.api.auth import AuthUser, require_user
from eventdesk.config import get_settings


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="EventDesk API", version=__version__)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    @app.get("/api/whoami")
    def whoami(user: AuthUser = Depends(require_user)) -> dict[str, str | None]:
        return {"auth_user_id": user.auth_user_id, "email": user.email}

    # WS1/WS2 register their routers here, e.g.:
    # from eventdesk.api.routes import events; app.include_router(events.router)
    return app


app = create_app()
