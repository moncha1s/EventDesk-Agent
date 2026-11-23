"""Persistence for ``agent_runs`` (best-effort: a DB failure never fails a run)."""

from __future__ import annotations

import logging
from typing import Any

from eventdesk.observability.redact import redact

log = logging.getLogger(__name__)

_RUN_COLS = ("id, task, task_type, status, plan, steps, final_output, model, input_tokens, "
             "output_tokens, latency_ms, langfuse_trace_id, created_at")


def create_run(db: Any, org_id: str, task: str, task_type: str, model: str,
               created_by: str | None = None) -> str | None:
    try:
        row = {"organization_id": org_id, "task": task, "task_type": task_type,
               "status": "running", "model": model}
        if created_by:
            row["created_by"] = created_by
        return db.table("agent_runs").insert(row).execute().data[0]["id"]
    except Exception:  # noqa: BLE001
        log.warning("could not create agent_runs row", exc_info=True)
        return None


def finish_run(db: Any, run_id: str, fields: dict[str, Any]) -> None:
    try:
        db.table("agent_runs").update(redact(fields)).eq("id", run_id).execute()
    except Exception:  # noqa: BLE001
        log.warning("could not update agent_runs row %s", run_id, exc_info=True)


def _with_proposals(db: Any, runs: list[dict]) -> list[dict]:
    ids = [r["id"] for r in runs]
    by_run: dict[str, list[str]] = {i: [] for i in ids}
    if ids:
        props = (db.table("action_proposals").select("id, run_id, created_at")
                 .in_("run_id", ids).order("created_at").execute().data)
        for p in props:
            by_run.setdefault(p["run_id"], []).append(p["id"])
    return [{**r, "proposal_ids": by_run.get(r["id"], [])} for r in runs]


def list_runs(db: Any, org_id: str, limit: int = 20) -> list[dict]:
    runs = (db.table("agent_runs").select(_RUN_COLS).eq("organization_id", org_id)
            .order("created_at", desc=True).limit(max(1, min(limit, 100))).execute().data)
    return _with_proposals(db, runs)


def get_run(db: Any, org_id: str, run_id: str) -> dict | None:
    rows = (db.table("agent_runs").select(_RUN_COLS).eq("organization_id", org_id)
            .eq("id", run_id).limit(1).execute().data)
    return _with_proposals(db, rows)[0] if rows else None
