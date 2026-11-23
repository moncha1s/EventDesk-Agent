"""In-memory fakes for tests and evals. Faults are opt-in per instance."""

from dataclasses import dataclass, field
from datetime import datetime

from eventdesk.integrations.base import (
    AmbiguousDelivery,
    CalendarEvent,
    IntegrationError,
    IntegrationTimeout,
    SlackDelivery,
)


@dataclass
class FakeCalendarClient:
    events: list[CalendarEvent] = field(default_factory=list)
    fault: str | None = None  # "error" | "timeout"
    calls: int = 0

    def list_events(
        self, start: datetime, end: datetime, max_results: int = 50
    ) -> list[CalendarEvent]:
        self.calls += 1
        if self.fault == "timeout":
            raise IntegrationTimeout("Google Calendar did not respond within the time limit")
        if self.fault == "error":
            raise IntegrationError("Google Calendar returned an error")
        hits = [e for e in self.events if start <= e.starts_at < end]
        return sorted(hits, key=lambda e: e.starts_at)[:max_results]


@dataclass
class FakeSlackClient:
    sent: list[tuple[str, str]] = field(default_factory=list)
    fault: str | None = None  # "error" | "ambiguous"

    def post_message(self, channel_id: str, text: str) -> SlackDelivery:
        if self.fault == "error":
            raise IntegrationError("Slack rejected the message")
        if self.fault == "ambiguous":
            raise AmbiguousDelivery("Slack timed out after the request was sent")
        self.sent.append((channel_id, text))
        return SlackDelivery(channel_id=channel_id, ts=f"{len(self.sent)}.000100")
