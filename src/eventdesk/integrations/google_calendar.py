"""Google Calendar adapter (read-only, service account).

Normalization rules (relied on by the API, agent, and evals):

- Every returned datetime is timezone-aware and converted to UTC. Compare/convert freely; format in
  the org zone (`America/New_York`) for display.
- All-day events (`{"date": "YYYY-MM-DD"}`) start at local midnight of that date and end at local
  midnight of the (exclusive) end date, in the calendar's own time zone as reported by the API
  (`timeZone` on the events.list response), falling back to `America/New_York`.
- Naive `start`/`end` arguments are interpreted in `America/New_York`.
- Error messages never contain secrets (no key material, no calendar id); they may name the service
  account email, which is needed to fix sharing problems.
"""

from __future__ import annotations

import json
import socket
from datetime import date, datetime, time, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from eventdesk.integrations.base import (
    CalendarEvent,
    IntegrationError,
    IntegrationTimeout,
    IntegrationUnavailable,
)

if TYPE_CHECKING:
    from eventdesk.config import Settings

SCOPES = ("https://www.googleapis.com/auth/calendar.readonly",)
DEFAULT_TZ = "America/New_York"
DEFAULT_TIMEOUT_S = 8.0
_PAGE_SIZE = 250


def _zone(name: str | None) -> ZoneInfo:
    try:
        return ZoneInfo(name or DEFAULT_TZ)
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo(DEFAULT_TZ)


def _aware(dt: datetime, tz: ZoneInfo) -> datetime:
    return dt.replace(tzinfo=tz) if dt.tzinfo is None else dt


def _rfc3339(dt: datetime) -> str:
    return _aware(dt, ZoneInfo(DEFAULT_TZ)).astimezone(timezone.utc).isoformat().replace(
        "+00:00", "Z"
    )


def _parse_when(when: dict[str, Any], cal_tz: ZoneInfo) -> datetime:
    if when.get("dateTime"):
        dt = datetime.fromisoformat(when["dateTime"].replace("Z", "+00:00"))
        if dt.tzinfo is None:  # should not happen per the API, but be safe
            dt = dt.replace(tzinfo=_zone(when.get("timeZone")) if when.get("timeZone") else cal_tz)
        return dt.astimezone(timezone.utc)
    if when.get("date"):
        day = date.fromisoformat(when["date"])
        return datetime.combine(day, time(0, 0), tzinfo=cal_tz).astimezone(timezone.utc)
    raise ValueError("event has neither dateTime nor date")


def normalize_event(item: dict[str, Any], calendar_tz: str | None = None) -> CalendarEvent:
    """Convert one events.list item into a CalendarEvent (UTC, tz-aware)."""
    tz = _zone(calendar_tz)
    starts_at = _parse_when(item.get("start") or {}, tz)
    ends_at = _parse_when(item.get("end") or {}, tz) if item.get("end") else starts_at
    return CalendarEvent(
        id=str(item.get("id", "")),
        title=item.get("summary") or "(no title)",
        starts_at=starts_at,
        ends_at=ends_at,
        location=item.get("location") or "",
        description=item.get("description") or "",
        html_link=item.get("htmlLink"),
    )


def _service_account_email(path: str) -> str | None:
    """The client_email in the key file is not secret; it's what the calendar is shared with."""
    try:
        return json.loads(Path(path).read_text(encoding="utf-8")).get("client_email")
    except (OSError, ValueError, AttributeError):
        return None


class GoogleCalendarClient:
    """CalendarClient backed by the Calendar v3 API with a read-only service account."""

    def __init__(
        self,
        calendar_id: str,
        service_account_file: str,
        *,
        timeout: float = DEFAULT_TIMEOUT_S,
        service: Any | None = None,
    ) -> None:
        self._calendar_id = calendar_id
        self._file = service_account_file
        self._timeout = timeout
        self._service = service  # injectable for tests

    @property
    def service_account_email(self) -> str | None:
        return _service_account_email(self._file)

    def _share_hint(self) -> str:
        email = self.service_account_email or "the service account's client_email"
        return (
            f"Check GOOGLE_CALENDAR_ID and share the calendar with {email} "
            "('See all event details')."
        )

    def _get_service(self) -> Any:
        if self._service is not None:
            return self._service
        if not Path(self._file).is_file():
            raise IntegrationUnavailable(
                "Google Calendar is unavailable: the service account key file set in "
                "GOOGLE_SERVICE_ACCOUNT_FILE does not exist. Download a JSON key for the service "
                "account and save it at that path."
            )
        import google_auth_httplib2
        import httplib2
        from google.oauth2 import service_account
        from googleapiclient.discovery import build

        try:
            creds = service_account.Credentials.from_service_account_file(
                self._file, scopes=list(SCOPES)
            )
        except (ValueError, KeyError, OSError) as exc:
            raise IntegrationUnavailable(
                "Google Calendar is unavailable: GOOGLE_SERVICE_ACCOUNT_FILE is not a valid "
                "service account JSON key."
            ) from exc
        http = google_auth_httplib2.AuthorizedHttp(creds, http=httplib2.Http(timeout=self._timeout))
        self._service = build("calendar", "v3", http=http, cache_discovery=False,
                              static_discovery=True)
        return self._service

    def list_events(
        self, start: datetime, end: datetime, max_results: int = 50
    ) -> list[CalendarEvent]:
        if max_results <= 0:
            return []
        service = self._get_service()
        events: list[CalendarEvent] = []
        page_token: str | None = None
        while len(events) < max_results:
            params: dict[str, Any] = {
                "calendarId": self._calendar_id,
                "timeMin": _rfc3339(start),
                "timeMax": _rfc3339(end),
                "singleEvents": True,
                "orderBy": "startTime",
                "maxResults": min(_PAGE_SIZE, max_results - len(events)),
            }
            if page_token:
                params["pageToken"] = page_token
            resp = self._execute(service.events().list(**params))
            cal_tz = resp.get("timeZone")
            for item in resp.get("items", []):
                if item.get("status") == "cancelled":
                    continue
                try:
                    events.append(normalize_event(item, cal_tz))
                except ValueError:
                    continue  # malformed item; skip rather than fail the whole listing
            page_token = resp.get("nextPageToken")
            if not page_token:
                break
        return events[:max_results]

    def _execute(self, request: Any) -> dict[str, Any]:
        from google.auth import exceptions as gauth_exc
        from googleapiclient.errors import HttpError

        try:
            import httplib2

            transport_errors: tuple[type[BaseException], ...] = (httplib2.HttpLib2Error,)
        except ImportError:  # pragma: no cover
            transport_errors = ()

        try:
            return request.execute(num_retries=0)
        except HttpError as exc:
            status = getattr(getattr(exc, "resp", None), "status", None)
            try:
                status = int(status) if status is not None else None
            except (TypeError, ValueError):
                status = None
            if status == 401:
                raise IntegrationUnavailable(
                    "Google Calendar rejected the service account credentials (401). Create a new "
                    "JSON key and update GOOGLE_SERVICE_ACCOUNT_FILE."
                ) from exc
            if status in (403, 404):
                raise IntegrationUnavailable(
                    f"Google Calendar denied access to the calendar ({status}). "
                    + self._share_hint()
                    + " Also make sure the Google Calendar API is enabled for the project."
                ) from exc
            if status == 429:
                raise IntegrationError(
                    "Google Calendar rate limit reached (429); try again shortly."
                ) from exc
            raise IntegrationError(
                f"Google Calendar returned an error (HTTP {status or 'unknown'})."
            ) from exc
        except gauth_exc.RefreshError as exc:
            raise IntegrationUnavailable(
                "Google could not authorize the service account (token refresh failed). Check that "
                "the key in GOOGLE_SERVICE_ACCOUNT_FILE is current and not deleted."
            ) from exc
        except (TimeoutError, socket.timeout) as exc:
            raise IntegrationTimeout(
                f"Google Calendar did not respond within {self._timeout:g}s."
            ) from exc
        except (gauth_exc.TransportError, OSError, *transport_errors) as exc:
            raise IntegrationTimeout(
                "Could not reach Google Calendar (network error); try again shortly."
            ) from exc


def calendar_client_from_settings(settings: Settings) -> GoogleCalendarClient | None:
    """None unless both GOOGLE_CALENDAR_ID and an existing GOOGLE_SERVICE_ACCOUNT_FILE are set."""
    calendar_id = (settings.google_calendar_id or "").strip()
    path = (settings.google_service_account_file or "").strip()
    if not calendar_id or not path or not Path(path).is_file():
        return None
    return GoogleCalendarClient(calendar_id, path)
