"""Tool executor: allowlist, validation, approval gate, fault injection, retries.

Every outcome is a ``ToolOutcome`` whose ``payload`` is what the model sees:
``{"ok": true, "data": ...}`` or ``{"ok": false, "error": "...", "retryable": bool}``.
"""

from __future__ import annotations

import copy
import os
import random
import time
from dataclasses import dataclass, field
from typing import Any, Callable

from eventdesk import toolkit
from eventdesk.agent.config import AgentConfig
from eventdesk.agent.tools import TOOL_SCHEMAS, to_kwargs, validate_input
from eventdesk.observability.redact import contains_email
from eventdesk.toolkit import READ_ONLY_TOOLS, ToolDeps, ToolError

FAULT_KINDS = ("error", "timeout", "baddata")


def parse_faults(spec: str | None) -> dict[str, dict[str, Any]]:
    """Parse ``"error:get_event;timeout:list_calendar_events:1;baddata:get_attendance_report"``.

    Each entry is ``kind:tool[:count]``. Without a count the fault fires on every call; with a
    count it fires on the first ``count`` calls only (so retries/replans can recover). ``,`` is
    accepted as a separator too, and ``tool_error`` as an alias of ``error``.
    """
    faults: dict[str, dict[str, Any]] = {}
    for raw in (spec or "").replace(",", ";").split(";"):
        parts = [p.strip() for p in raw.split(":") if p.strip()]
        if len(parts) < 2:
            continue
        kind = "error" if parts[0] == "tool_error" else parts[0]
        if kind not in FAULT_KINDS or parts[1] not in TOOL_SCHEMAS:
            continue
        count = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else None
        faults[parts[1]] = {"kind": kind, "remaining": count}
    return faults


def _corrupt(data: Any) -> Any:
    """Implausible payload the agent should notice (F4 bad-data cases)."""
    data = copy.deepcopy(data)
    if isinstance(data, dict):
        if "attendee_count" in data:
            data["attendee_count"] = -abs(int(data.get("attendee_count") or 0)) - 7
        for key in ("attendee_ids", "title", "starts_at"):
            data.pop(key, None)
        if "submissions" in data:
            data["submissions"] = -1
        return data
    if isinstance(data, list):
        return [{"event_id": None, "title": "", "starts_at": "not-a-date"} for _ in data] or [
            {"event_id": None}]
    return {"corrupted": True}


@dataclass
class ToolOutcome:
    ok: bool
    payload: dict[str, Any]
    data: Any = None
    error: str | None = None
    retries: int = 0
    latency_ms: int = 0
    rejected: bool = False
    fault: str | None = None


@dataclass
class Executor:
    deps: ToolDeps
    config: AgentConfig
    allowed: list[str]
    sleep: Callable[[float], None] = time.sleep
    faults: dict[str, dict[str, Any]] = field(default_factory=dict)
    seen_ids: set[str] = field(default_factory=set)  # ids returned by earlier tool results
    proposals: int = 0

    def __post_init__(self) -> None:
        spec = self.config.faults if self.config.faults is not None else os.environ.get(
            "EVENTDESK_FAULTS")
        self.faults = parse_faults(spec)

    # -- helpers ---------------------------------------------------------------------------
    @staticmethod
    def _err(msg: str, retryable: bool = False, **kw: Any) -> ToolOutcome:
        return ToolOutcome(ok=False, payload={"ok": False, "error": msg, "retryable": retryable},
                           error=msg, **kw)

    def _remember_ids(self, data: Any) -> None:
        if isinstance(data, dict):
            for k, v in data.items():
                if k in ("event_id", "member_id", "proposal_id") and isinstance(v, str):
                    self.seen_ids.add(v)
                else:
                    self._remember_ids(v)
        elif isinstance(data, list):
            for item in data:
                self._remember_ids(item)

    def _gate(self, name: str, args: dict[str, Any]) -> str | None:
        if name != "propose_slack_post" or not self.config.approval_gate:
            return None
        if self.proposals >= 1:
            return "A proposal was already created in this run; do not create another."
        if args["event_id"] not in self.seen_ids:
            return ("event_id was not returned by an earlier tool call in this run. Look the "
                    "event up first (list_events / get_event).")
        if contains_email(args["body"]):
            return "body contains an email address; remove member contact details."
        return None

    def _fault(self, name: str) -> str | None:
        f = self.faults.get(name)
        if not f:
            return None
        if f["remaining"] is not None:
            if f["remaining"] <= 0:
                return None
            f["remaining"] -= 1
        return f["kind"]

    def _call_once(self, name: str, args: dict[str, Any]) -> tuple[Any, str | None]:
        fault = self._fault(name)
        if fault == "error":
            raise ToolError(f"{name} failed: upstream service error (injected fault)")
        if fault == "timeout":
            raise ToolError(f"{name} timed out (injected fault)", retryable=True)
        data = toolkit.TOOL_FUNCTIONS[name](self.deps, **to_kwargs(args))
        if fault == "baddata":
            data = _corrupt(data)
        return data, fault

    # -- main entry ------------------------------------------------------------------------
    def execute(self, name: str, args: Any, deadline: float | None = None) -> ToolOutcome:
        start = time.monotonic()
        if name not in self.allowed:
            return self._err(f"Tool {name!r} is not allowed for this task. Allowed tools: "
                             f"{self.allowed}", rejected=True)
        problem = validate_input(name, args)
        if problem:
            return self._err(f"Invalid input for {name}: {problem}", rejected=True)
        args = {k: v for k, v in args.items() if v is not None}
        gate = self._gate(name, args)
        if gate:
            return self._err(gate, rejected=True)

        retries = 0
        max_retries = self.config.read_retry_max if name in READ_ONLY_TOOLS else 0
        while True:
            fault = None
            try:
                data, fault = self._call_once(name, args)
                if name == "propose_slack_post":
                    self.proposals += 1
                self._remember_ids(data)
                return ToolOutcome(ok=True, payload={"ok": True, "data": data}, data=data,
                                   retries=retries, fault=fault,
                                   latency_ms=int((time.monotonic() - start) * 1000))
            except ToolError as exc:
                msg, retryable = str(exc), exc.retryable
            except Exception as exc:  # noqa: BLE001 - unexpected; never retried
                msg, retryable = f"{name} failed unexpectedly: {type(exc).__name__}", False
            can_retry = retryable and retries < max_retries
            if can_retry:
                schedule = self.config.read_retry_backoff or (0.5,)
                delay = schedule[min(retries, len(schedule) - 1)]
                delay *= 1 + random.uniform(0, self.config.retry_jitter)
                if deadline is not None and time.monotonic() + delay > deadline:
                    can_retry = False
            if not can_retry:
                out = self._err(msg, retryable, retries=retries,
                                latency_ms=int((time.monotonic() - start) * 1000))
                out.fault = fault
                return out
            self.sleep(delay)
            retries += 1


def summarize(outcome: ToolOutcome) -> str:
    """One-line summary for the SSE tool_result event and run steps."""
    if not outcome.ok:
        return (outcome.error or "error")[:200]
    data = outcome.data
    if isinstance(data, list):
        return f"{len(data)} item(s)"
    if isinstance(data, dict):
        bits = [f"{k}={data[k]}" for k in ("title", "attendee_count", "submissions",
                                           "duplicates", "status", "proposal_id") if k in data]
        return ", ".join(bits)[:200] or "ok"
    return "ok"
