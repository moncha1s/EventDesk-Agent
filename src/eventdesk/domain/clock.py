"""Time helpers. The org timezone is fixed for this single-org deployment (see seed.sql)."""

from datetime import datetime
from zoneinfo import ZoneInfo

ORG_TZ = ZoneInfo("America/New_York")


def now() -> datetime:
    """Current time in the org timezone. Routes depend on this so tests can pin it."""
    return datetime.now(ORG_TZ)


def parse_ts(value: str | datetime) -> datetime:
    """Parse a Postgres/PostgREST timestamptz string into an aware datetime."""
    if isinstance(value, datetime):
        return value
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def format_local(dt: datetime) -> str:
    """Human-readable time in the org timezone, e.g. 'Nov 20, 2026 8:00 PM EST'."""
    local = dt.astimezone(ORG_TZ)
    hour = local.hour % 12 or 12
    return f"{local:%b} {local.day}, {local.year} {hour}:{local:%M} {local:%p} {local:%Z}"
