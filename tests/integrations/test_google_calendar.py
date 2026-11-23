import json
import socket
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import httplib2
import pytest
from google.auth.exceptions import RefreshError
from googleapiclient.errors import HttpError

from eventdesk.config import Settings
from eventdesk.integrations.base import (
    IntegrationError,
    IntegrationTimeout,
    IntegrationUnavailable,
)
from eventdesk.integrations.google_calendar import (
    GoogleCalendarClient,
    calendar_client_from_settings,
    normalize_event,
)

ET = ZoneInfo("America/New_York")
UTC = timezone.utc


class FakeRequest:
    def __init__(self, result=None, exc=None):
        self.result, self.exc, self.num_retries = result, exc, None

    def execute(self, num_retries=0):
        self.num_retries = num_retries
        if self.exc:
            raise self.exc
        return self.result


class FakeService:
    """Mimics service.events().list(**params).execute()."""

    def __init__(self, pages=None, exc=None):
        self.pages = list(pages or [])
        self.exc = exc
        self.calls: list[dict] = []
        self.requests: list[FakeRequest] = []

    def events(self):
        return self

    def list(self, **params):
        self.calls.append(params)
        req = FakeRequest(self.pages.pop(0) if self.pages else {}, self.exc)
        self.requests.append(req)
        return req


def http_error(status: int) -> HttpError:
    return HttpError(httplib2.Response({"status": status}), b'{"error": {"message": "x"}}')


def client(service, key_file="missing.json") -> GoogleCalendarClient:
    return GoogleCalendarClient("cal@group.calendar.google.com", key_file, service=service)


START = datetime(2026, 11, 1, tzinfo=ET)
END = datetime(2026, 12, 1, tzinfo=ET)


def test_timed_event_normalized_to_utc_and_request_params():
    svc = FakeService([{
        "timeZone": "America/New_York",
        "items": [{
            "id": "e1", "summary": "GBM", "location": "Room 101", "description": "Pizza",
            "htmlLink": "https://calendar.google.com/x",
            "start": {"dateTime": "2026-11-20T18:00:00-05:00"},
            "end": {"dateTime": "2026-11-20T19:30:00-05:00"},
        }],
    }])
    [ev] = client(svc).list_events(START, END)
    assert ev.id == "e1" and ev.title == "GBM" and ev.location == "Room 101"
    assert ev.description == "Pizza" and ev.html_link == "https://calendar.google.com/x"
    assert ev.starts_at == datetime(2026, 11, 20, 23, 0, tzinfo=UTC)
    assert ev.starts_at.tzinfo is not None and ev.starts_at.utcoffset().total_seconds() == 0
    assert ev.ends_at == datetime(2026, 11, 21, 0, 30, tzinfo=UTC)
    p = svc.calls[0]
    assert p["singleEvents"] is True and p["orderBy"] == "startTime"
    assert p["timeMin"] == "2026-11-01T04:00:00Z" and p["timeMax"] == "2026-12-01T05:00:00Z"
    assert svc.requests[0].num_retries == 0


def test_all_day_event_uses_calendar_timezone():
    item = {"id": "a", "summary": "Retreat", "start": {"date": "2026-11-21"},
            "end": {"date": "2026-11-22"}}
    ev = normalize_event(item, "America/Los_Angeles")
    assert ev.starts_at == datetime(2026, 11, 21, tzinfo=ZoneInfo("America/Los_Angeles"))
    assert ev.ends_at == datetime(2026, 11, 22, tzinfo=ZoneInfo("America/Los_Angeles"))


def test_all_day_event_defaults_to_org_timezone():
    item = {"id": "a", "start": {"date": "2026-11-21"}, "end": {"date": "2026-11-22"}}
    ev = normalize_event(item, None)
    assert ev.starts_at == datetime(2026, 11, 21, tzinfo=ET)
    assert ev.starts_at.tzinfo == UTC
    assert ev.title == "(no title)"


def test_naive_bounds_are_interpreted_in_org_tz_and_cancelled_skipped():
    svc = FakeService([{"items": [
        {"id": "x", "status": "cancelled", "start": {"date": "2026-11-02"},
         "end": {"date": "2026-11-03"}},
        {"id": "y", "start": {"date": "2026-11-02"}, "end": {"date": "2026-11-03"}},
    ]}])
    events = client(svc).list_events(datetime(2026, 11, 1), datetime(2026, 11, 5))
    assert [e.id for e in events] == ["y"]
    assert svc.calls[0]["timeMin"] == "2026-11-01T04:00:00Z"


def test_pagination_and_max_results():
    def item(i):
        return {"id": f"e{i}", "start": {"date": "2026-11-02"}, "end": {"date": "2026-11-03"}}

    svc = FakeService([
        {"items": [item(1), item(2)], "nextPageToken": "p2"},
        {"items": [item(3), item(4)]},
    ])
    events = client(svc).list_events(START, END, max_results=3)
    assert [e.id for e in events] == ["e1", "e2", "e3"]
    assert svc.calls[1]["pageToken"] == "p2"
    assert svc.calls[0]["maxResults"] == 3 and svc.calls[1]["maxResults"] == 1


@pytest.mark.parametrize("status", [401, 403, 404])
def test_auth_errors_are_unavailable(status, tmp_path):
    key = tmp_path / "sa.json"
    key.write_text(json.dumps({"client_email": "bot@proj.iam.gserviceaccount.com"}))
    with pytest.raises(IntegrationUnavailable) as ei:
        client(FakeService(exc=http_error(status)), str(key)).list_events(START, END)
    msg = str(ei.value)
    assert "cal@group" not in msg  # calendar id is never echoed
    if status != 401:
        assert "bot@proj.iam.gserviceaccount.com" in msg and "share" in msg


@pytest.mark.parametrize("status", [400, 429, 500, 503])
def test_other_http_errors_are_integration_error(status):
    with pytest.raises(IntegrationError) as ei:
        client(FakeService(exc=http_error(status))).list_events(START, END)
    assert type(ei.value) is IntegrationError


@pytest.mark.parametrize("exc", [socket.timeout("timed out"), TimeoutError(),
                                 ConnectionResetError(), httplib2.ServerNotFoundError("dns")])
def test_network_errors_are_timeouts(exc):
    with pytest.raises(IntegrationTimeout):
        client(FakeService(exc=exc)).list_events(START, END)


def test_refresh_error_is_unavailable():
    with pytest.raises(IntegrationUnavailable):
        client(FakeService(exc=RefreshError("invalid_grant"))).list_events(START, END)


def test_missing_key_file_is_unavailable(tmp_path):
    c = GoogleCalendarClient("cal", str(tmp_path / "nope.json"))
    with pytest.raises(IntegrationUnavailable, match="GOOGLE_SERVICE_ACCOUNT_FILE"):
        c.list_events(START, END)


def test_invalid_key_file_is_unavailable(tmp_path):
    key = tmp_path / "sa.json"
    key.write_text("{}")
    with pytest.raises(IntegrationUnavailable, match="not a valid"):
        GoogleCalendarClient("cal", str(key)).list_events(START, END)


def _settings(**kw) -> Settings:
    base = {"google_service_account_file": "", "google_calendar_id": ""}
    base.update(kw)
    return Settings(_env_file=None, **base)


def test_factory_none_when_unconfigured(tmp_path):
    key = tmp_path / "sa.json"
    key.write_text("{}")
    assert calendar_client_from_settings(_settings()) is None
    assert calendar_client_from_settings(_settings(google_service_account_file=str(key))) is None
    assert calendar_client_from_settings(
        _settings(google_calendar_id="c", google_service_account_file=str(tmp_path / "x.json"))
    ) is None
    made = calendar_client_from_settings(
        _settings(google_calendar_id="c", google_service_account_file=str(key)))
    assert isinstance(made, GoogleCalendarClient)
