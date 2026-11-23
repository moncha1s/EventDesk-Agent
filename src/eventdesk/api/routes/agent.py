"""/api/agent routes (WS2): start a run with an SSE stream, list runs, get one run."""

from __future__ import annotations

import json
import logging
import queue
import threading
from collections.abc import Iterator
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from eventdesk.agent import store
from eventdesk.api.deps import get_db
from eventdesk.api.roles import Profile, get_org_id, require_officer
from eventdesk.config import get_settings
from eventdesk.toolkit import ToolDeps

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["agent"])
ORG_TZ = ZoneInfo("America/New_York")
_DONE = object()


class AgentRunRequest(BaseModel):
    task: str = Field(min_length=3, max_length=2000)


def _calendar_client() -> Any | None:
    """Lazy import: WS3 owns integrations.google_calendar; missing/None means unavailable."""
    try:
        from eventdesk.integrations.google_calendar import calendar_client_from_settings

        return calendar_client_from_settings(get_settings())
    except Exception:  # noqa: BLE001 - ImportError or misconfiguration
        log.info("Google Calendar unavailable for agent run", exc_info=True)
        return None


def build_deps() -> ToolDeps:
    return ToolDeps(db=get_db(), org_id=get_org_id(), now=datetime.now(ORG_TZ),
                    slack_channel_id=get_settings().slack_channel_id,
                    calendar=_calendar_client())


def _sse(event: dict[str, Any]) -> str:
    return f"data: {json.dumps(event, default=str)}\n\n"


@router.post("/agent/runs")
def start_run(body: AgentRunRequest, profile: Profile = Depends(require_officer)):
    from eventdesk.agent.runner import run_task

    deps = build_deps()
    events: queue.Queue = queue.Queue()

    def worker() -> None:
        try:
            run_task(body.task.strip(), deps, on_event=events.put, created_by=profile["id"])
        except Exception as exc:  # noqa: BLE001 - run_task should never raise; belt and braces
            events.put({"type": "error", "message": f"{type(exc).__name__}"})
        finally:
            events.put(_DONE)

    threading.Thread(target=worker, name="agent-run", daemon=True).start()

    def stream() -> Iterator[str]:
        while True:
            try:
                item = events.get(timeout=15)
            except queue.Empty:
                yield ": keep-alive\n\n"
                continue
            if item is _DONE:
                return
            yield _sse(item)

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/agent/runs")
def list_runs(limit: int = Query(20, ge=1, le=100), _: Profile = Depends(require_officer)):
    return store.list_runs(get_db(), get_org_id(), limit)


@router.get("/agent/runs/{run_id}")
def get_run(run_id: str, _: Profile = Depends(require_officer)):
    import uuid

    try:
        uuid.UUID(run_id)
    except ValueError:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "run_id must be a UUID")
    run = store.get_run(get_db(), get_org_id(), run_id)
    if run is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"No agent run with id {run_id}")
    return run
