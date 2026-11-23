import json
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from pydantic import SecretStr

from eventdesk.config import Settings
from eventdesk.integrations import check, snapshot
from eventdesk.integrations.base import CalendarEvent
from eventdesk.integrations.fakes import FakeCalendarClient

ET = ZoneInfo("America/New_York")
UTC = timezone.utc

EVENTS = [
    CalendarEvent(id="a", title="GBM", starts_at=datetime(2026, 11, 20, 23, tzinfo=UTC),
                  ends_at=datetime(2026, 11, 21, 0, 30, tzinfo=UTC), location="Rm 1",
                  description="d", html_link="https://x"),
    CalendarEvent(id="b", title="Retreat", starts_at=datetime(2026, 11, 22, 5, tzinfo=UTC),
                  ends_at=datetime(2026, 11, 23, 5, tzinfo=UTC)),
]


def test_snapshot_round_trip(tmp_path):
    cal_id = "secret-calendar@group.calendar.google.com"
    snap = snapshot.build_calendar_snapshot(
        EVENTS, calendar_id=cal_id, start=datetime(2026, 11, 1, tzinfo=ET),
        end=datetime(2026, 12, 1, tzinfo=ET), captured_at=datetime(2026, 11, 22, tzinfo=UTC))
    path = snapshot.write_calendar_snapshot(snap, tmp_path / "sub" / "cal.json")
    raw = path.read_text(encoding="utf-8")
    assert cal_id not in raw
    data = json.loads(raw)
    assert data["calendar_id_sha256"] == snapshot.calendar_id_hash(cal_id)
    assert data["captured_at"].startswith("2026-11-22") and data["event_count"] == 2

    fake = snapshot.load_calendar_snapshot(path)
    assert isinstance(fake, FakeCalendarClient)
    assert fake.events == EVENTS
    hits = fake.list_events(datetime(2026, 11, 21, tzinfo=ET), datetime(2026, 11, 30, tzinfo=ET))
    assert [e.id for e in hits] == ["b"]


def test_snapshot_cli_unconfigured_writes_nothing(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr("eventdesk.config.get_settings", lambda: Settings(_env_file=None))
    out = tmp_path / "cal.json"
    rc = snapshot.main(["calendar", "--from", "2026-11-01", "--to", "2026-12-01",
                        "--out", str(out)])
    assert rc == 1 and not out.exists()
    assert "not configured" in capsys.readouterr().err


def _unconfigured() -> Settings:
    return Settings(_env_file=None, google_service_account_file="", google_calendar_id="",
                    slack_bot_token=SecretStr(""), slack_channel_id="")


def test_check_reports_unconfigured_without_values(monkeypatch):
    monkeypatch.setattr("eventdesk.config.get_settings", _unconfigured)
    lines: list[str] = []
    rc = check.main([], out=lines.append)
    text = "\n".join(lines)
    assert rc == 1
    for var in ("GOOGLE_SERVICE_ACCOUNT_FILE", "GOOGLE_CALENDAR_ID", "SLACK_BOT_TOKEN",
                "SLACK_CHANNEL_ID"):
        assert f"set {var}" in text


def test_check_lists_events_and_posts(monkeypatch, tmp_path):
    key = tmp_path / "sa.json"
    key.write_text("{}")
    settings = Settings(_env_file=None, google_service_account_file=str(key),
                        google_calendar_id="cal-id-value", slack_bot_token=SecretStr("xoxb-t"),
                        slack_channel_id="C999")
    monkeypatch.setattr("eventdesk.config.get_settings", lambda: settings)

    from eventdesk.integrations import google_calendar, slack

    monkeypatch.setattr(google_calendar.GoogleCalendarClient, "list_events",
                        lambda self, s, e, max_results=50: EVENTS[:max_results])
    posted = []
    monkeypatch.setattr(slack.SlackApiClient, "verify", lambda self: {"team": "T", "user": "b"})
    monkeypatch.setattr(slack.SlackApiClient, "post_message",
                        lambda self, ch, text: posted.append((ch, text)) or
                        slack.SlackDelivery(channel_id=ch, ts="1.2"))
    lines: list[str] = []
    rc = check.main(["--post"], out=lines.append)
    text = "\n".join(lines)
    assert rc == 0, text
    assert "GBM" in text and "Retreat" in text
    assert posted == [("C999", check.TEST_MESSAGE)]
    assert "cal-id-value" not in text and "xoxb-t" not in text and "C999" not in text
