"""Check-in window rules (pure)."""

from datetime import datetime, timedelta
from typing import Literal

from eventdesk.domain.clock import format_local

WindowState = Literal["open", "not_yet_open", "closed"]

DEFAULT_OPENS_BEFORE = timedelta(minutes=30)
DEFAULT_CLOSES_AFTER = timedelta(hours=2)


def default_window(starts_at: datetime) -> tuple[datetime, datetime]:
    """The default window opens 30 min before start and closes 2 h after start."""
    return starts_at - DEFAULT_OPENS_BEFORE, starts_at + DEFAULT_CLOSES_AFTER


def window_state(opens_at: datetime, closes_at: datetime, now: datetime) -> WindowState:
    """The window is the half-open interval [opens_at, closes_at)."""
    if now < opens_at:
        return "not_yet_open"
    if now >= closes_at:
        return "closed"
    return "open"


def window_error(title: str, opens_at: datetime, closes_at: datetime, now: datetime) -> str | None:
    """The user-facing reason a check-in is refused, or None when the window is open."""
    state = window_state(opens_at, closes_at, now)
    if state == "closed":
        return f"Check-in for {title} closed at {format_local(closes_at)}"
    if state == "not_yet_open":
        return f"Check-in for {title} opens at {format_local(opens_at)}"
    return None
