"""Tool schemas, per-task allowlists, and input validation (docs/CONTRACTS.md "Tools").

Schemas sent to the API are strict (``additionalProperties: false``). Structured outputs do not
accept numeric/length constraints, so those live in ``_LIMITS`` and are checked in code by
``validate_input`` before any tool runs.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from eventdesk.toolkit import READ_ONLY_TOOLS, TOOL_FUNCTIONS

_UUID = {"type": "string", "format": "uuid"}
_DT = {"type": "string", "format": "date-time"}


def _obj(props: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {"type": "object", "properties": props, "required": required,
            "additionalProperties": False}


TOOL_SCHEMAS: dict[str, dict[str, Any]] = {
    "list_events": {
        "description": (
            "List the organization's events, newest first. Filter by a title substring and/or a "
            "start-time range [from, to). Use this to resolve which event the officer means, "
            "e.g. 'yesterday' -> from/to covering yesterday in the org timezone. limit <= 20."
        ),
        "input_schema": _obj({
            "query": {"type": "string", "description": "Case-insensitive title substring"},
            "from": {**_DT, "description": "Inclusive lower bound on starts_at, with offset"},
            "to": {**_DT, "description": "Exclusive upper bound on starts_at, with offset"},
            "limit": {"type": "integer", "description": "1-20, default 10"},
        }, []),
    },
    "get_event": {
        "description": "Event details (no attendee names) including attendee_count.",
        "input_schema": _obj({"event_id": _UUID}, ["event_id"]),
    },
    "get_attendance_report": {
        "description": (
            "Deterministic attendance reconciliation from the raw check-in log: submissions, "
            "unique attendee_count, duplicates, unresolved. Use this count in recaps."
        ),
        "input_schema": _obj({"event_id": _UUID}, ["event_id"]),
    },
    "get_member_history": {
        "description": "A member's attendance history (events attended, newest first).",
        "input_schema": _obj({"member_id": _UUID}, ["member_id"]),
    },
    "search_members": {
        "description": "Find members by part of their name (>= 2 characters).",
        "input_schema": _obj({"query": {"type": "string"}}, ["query"]),
    },
    "get_event_resources": {
        "description": "Links attached to an event (slides, photos, forms) as {label, url}.",
        "input_schema": _obj({"event_id": _UUID}, ["event_id"]),
    },
    "list_calendar_events": {
        "description": "Google Calendar events whose start falls in [from, to).",
        "input_schema": _obj({"from": _DT, "to": _DT}, ["from", "to"]),
    },
    "propose_slack_post": {
        "description": (
            "Create a PENDING Slack post for an officer to review and approve. This never sends "
            "anything. The channel is fixed by configuration. body <= 3000 characters, plain "
            "text, no member emails or contact details."
        ),
        "input_schema": _obj({"event_id": _UUID, "body": {"type": "string"}},
                             ["event_id", "body"]),
    },
}
assert set(TOOL_SCHEMAS) == set(TOOL_FUNCTIONS), "schemas must cover every toolkit function"

_LIMITS: dict[tuple[str, str], dict[str, int]] = {
    ("list_events", "limit"): {"min": 1, "max": 20},
    ("propose_slack_post", "body"): {"max_len": 3000, "min_len": 1},
    ("search_members", "query"): {"min_len": 2},
}

ALLOWLISTS: dict[str, frozenset[str]] = {
    "closeout": frozenset({"list_events", "get_event", "get_attendance_report",
                           "get_event_resources", "list_calendar_events", "propose_slack_post"}),
    "attendance_query": frozenset({"list_events", "get_event", "get_attendance_report",
                                   "get_member_history", "search_members"}),
    "schedule_query": frozenset({"list_events", "list_calendar_events"}),
    "general": READ_ONLY_TOOLS,
}

# Model-facing names that differ from toolkit keyword arguments.
_ARG_MAP = {"from": "from_"}


def allowed_tools(task_type: str, allowlist: bool) -> list[str]:
    names = ALLOWLISTS.get(task_type, ALLOWLISTS["general"]) if allowlist else set(TOOL_SCHEMAS)
    return [n for n in TOOL_SCHEMAS if n in names]  # stable order (prompt caching)


def api_tool_defs(names: list[str]) -> list[dict[str, Any]]:
    return [{"name": n, "description": TOOL_SCHEMAS[n]["description"], "strict": True,
             "input_schema": TOOL_SCHEMAS[n]["input_schema"]} for n in names]


def to_kwargs(args: dict[str, Any]) -> dict[str, Any]:
    return {_ARG_MAP.get(k, k): v for k, v in args.items()}


def _check_format(fmt: str | None, value: str) -> bool:
    if fmt == "uuid":
        try:
            uuid.UUID(value)
        except ValueError:
            return False
    elif fmt == "date-time":
        try:
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return False
        return dt.tzinfo is not None
    return True


def validate_input(name: str, args: Any) -> str | None:
    """Return an actionable error message, or None if ``args`` is valid for tool ``name``."""
    if name not in TOOL_SCHEMAS:
        return f"Unknown tool {name!r}"
    if not isinstance(args, dict):
        return "Tool input must be a JSON object"
    schema = TOOL_SCHEMAS[name]["input_schema"]
    props = schema["properties"]
    extra = sorted(set(args) - set(props))
    if extra:
        return f"Unexpected field(s) {extra}; allowed: {sorted(props)}"
    missing = [k for k in schema["required"] if k not in args]
    if missing:
        return f"Missing required field(s) {missing}"
    for key, value in args.items():
        spec = props[key]
        if value is None:
            if key in schema["required"]:
                return f"{key} must not be null"
            continue
        if spec["type"] == "string":
            if not isinstance(value, str):
                return f"{key} must be a string"
            if not _check_format(spec.get("format"), value):
                return f"{key} must be a valid {spec['format']} (ISO 8601 with offset for dates)"
        elif spec["type"] == "integer":
            if isinstance(value, bool) or not isinstance(value, int):
                return f"{key} must be an integer"
        lim = _LIMITS.get((name, key), {})
        if "min" in lim and value < lim["min"] or "max" in lim and value > lim["max"]:
            return f"{key} must be between {lim.get('min')} and {lim.get('max')}"
        if isinstance(value, str):
            n = len(value.strip())
            if "min_len" in lim and n < lim["min_len"]:
                return f"{key} must be at least {lim['min_len']} characters"
            if "max_len" in lim and len(value) > lim["max_len"]:
                return f"{key} is {len(value)} characters; the limit is {lim['max_len']}"
    return None
