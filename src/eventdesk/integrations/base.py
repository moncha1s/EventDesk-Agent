"""Integration interfaces (contract in docs/CONTRACTS.md). WS3 implements the real clients."""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol


class IntegrationError(Exception):
    """Base error. The message must be safe to show to the agent and the officer."""


class IntegrationTimeout(IntegrationError):
    pass


class IntegrationUnavailable(IntegrationError):
    """Not configured, or authentication/authorization failed."""


class AmbiguousDelivery(IntegrationError):
    """A send may or may not have happened. Never retry automatically."""


@dataclass(frozen=True)
class CalendarEvent:
    id: str
    title: str
    starts_at: datetime
    ends_at: datetime
    location: str = ""
    description: str = ""
    html_link: str | None = None


class CalendarClient(Protocol):
    def list_events(
        self, start: datetime, end: datetime, max_results: int = 50
    ) -> list[CalendarEvent]: ...


@dataclass(frozen=True)
class SlackDelivery:
    channel_id: str
    ts: str


class SlackClient(Protocol):
    def post_message(self, channel_id: str, text: str) -> SlackDelivery: ...
