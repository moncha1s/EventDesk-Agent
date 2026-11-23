"""Connectivity check for the real integrations. Never prints secret values.

    python -m eventdesk.integrations.check          # config status, next 5 events, Slack auth.test
    python -m eventdesk.integrations.check --post   # also post a test message to SLACK_CHANNEL_ID
    python -m eventdesk.integrations.check --post --test-channel   # ...to SLACK_TEST_CHANNEL_ID

Exit code 0 when every integration is configured and working, 1 otherwise.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Callable
from zoneinfo import ZoneInfo

from eventdesk.integrations.base import IntegrationError

if TYPE_CHECKING:
    from eventdesk.config import Settings

ORG_TZ = ZoneInfo("America/New_York")
TEST_MESSAGE = "EventDesk connectivity test"


def calendar_config_problems(settings: Settings) -> list[str]:
    problems = []
    path = (settings.google_service_account_file or "").strip()
    if not path:
        problems.append("set GOOGLE_SERVICE_ACCOUNT_FILE to the service account JSON key path "
                        "(e.g. data/private/google-service-account.json)")
    elif not Path(path).is_file():
        problems.append("GOOGLE_SERVICE_ACCOUNT_FILE is set but no file exists at that path; "
                        "save the service account JSON key there")
    if not (settings.google_calendar_id or "").strip():
        problems.append("set GOOGLE_CALENDAR_ID (Calendar settings -> Integrate calendar -> "
                        "Calendar ID)")
    return problems


def slack_config_problems(settings: Settings, channel_var: str) -> list[str]:
    problems = []
    if not settings.slack_bot_token.get_secret_value().strip():
        problems.append("set SLACK_BOT_TOKEN (Bot User OAuth Token, xoxb-..., scope chat:write)")
    if not (getattr(settings, channel_var.lower()) or "").strip():
        problems.append(f"set {channel_var} (channel details -> channel ID, C...)")
    return problems


def check_calendar(settings: Settings, out: Callable[[str], None], now: datetime) -> bool:
    from eventdesk.integrations.google_calendar import GoogleCalendarClient

    out("Google Calendar")
    problems = calendar_config_problems(settings)
    if problems:
        out("  not configured:")
        for p in problems:
            out(f"    - {p}")
        return False
    out("  configured: GOOGLE_SERVICE_ACCOUNT_FILE (file found), GOOGLE_CALENDAR_ID")
    client = GoogleCalendarClient(settings.google_calendar_id.strip(),
                                  settings.google_service_account_file.strip())
    if client.service_account_email:
        out(f"  service account: {client.service_account_email}")
    try:
        events = client.list_events(now, now + timedelta(days=90), max_results=5)
    except IntegrationError as exc:
        out(f"  FAILED ({type(exc).__name__}): {exc}")
        return False
    out(f"  OK: next {len(events)} event(s) in the coming 90 days")
    for e in events:
        out(f"    - {e.starts_at.astimezone(ORG_TZ):%a %b %d %Y %I:%M %p %Z}  {e.title}")
    return True


def check_slack(settings: Settings, out: Callable[[str], None], *, post: bool,
                channel_var: str) -> bool:
    from eventdesk.integrations.slack import SlackApiClient

    out("Slack")
    problems = slack_config_problems(settings, channel_var)
    token = settings.slack_bot_token.get_secret_value().strip()
    if problems:
        out("  not configured:")
        for p in problems:
            out(f"    - {p}")
        if not token:
            return False
    else:
        out(f"  configured: SLACK_BOT_TOKEN, {channel_var}")
    client = SlackApiClient(token)
    try:
        who = client.verify()
    except IntegrationError as exc:
        out(f"  FAILED token check ({type(exc).__name__}): {exc}")
        return False
    out(f"  OK: token valid for workspace '{who['team']}' as bot '{who['user']}'")
    if problems:
        return False
    if not post:
        out("  (skipped posting; pass --post to send a test message)")
        return True
    channel = getattr(settings, channel_var.lower()).strip()
    try:
        delivery = client.post_message(channel, TEST_MESSAGE)
    except IntegrationError as exc:
        out(f"  FAILED post ({type(exc).__name__}): {exc}")
        return False
    out(f"  OK: posted '{TEST_MESSAGE}' to {channel_var} (ts {delivery.ts})")
    return True


def main(argv: list[str] | None = None, out: Callable[[str], None] = print) -> int:
    parser = argparse.ArgumentParser(prog="python -m eventdesk.integrations.check")
    parser.add_argument("--post", action="store_true",
                        help=f"post '{TEST_MESSAGE}' to the Slack channel")
    parser.add_argument("--test-channel", action="store_true",
                        help="use SLACK_TEST_CHANNEL_ID instead of SLACK_CHANNEL_ID")
    args = parser.parse_args(argv)

    from eventdesk.config import get_settings

    settings = get_settings()
    channel_var = "SLACK_TEST_CHANNEL_ID" if args.test_channel else "SLACK_CHANNEL_ID"
    now = datetime.now(timezone.utc)
    ok_cal = check_calendar(settings, out, now)
    out("")
    ok_slack = check_slack(settings, out, post=args.post, channel_var=channel_var)
    out("")
    out("All integrations OK." if ok_cal and ok_slack else
        "Some integrations are not ready; fix the items above in .env (see .env.example).")
    return 0 if ok_cal and ok_slack else 1


if __name__ == "__main__":
    raise SystemExit(main())
