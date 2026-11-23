"""Email redaction for traces and persisted run steps (CONTRACTS: "Traces redact emails")."""

from __future__ import annotations

import re
from typing import Any

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)+")
REDACTED = "[redacted-email]"


def redact(value: Any) -> Any:
    """Recursively replace email addresses in strings inside dicts/lists/tuples."""
    if isinstance(value, str):
        return EMAIL_RE.sub(REDACTED, value)
    if isinstance(value, dict):
        return {k: redact(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [redact(v) for v in value]
    return value


def contains_email(text: str) -> bool:
    return bool(EMAIL_RE.search(text or ""))
