"""Record real Google Calendar results to a documented snapshot, and replay them in evals.

    python -m eventdesk.integrations.snapshot calendar --from 2026-11-01 --to 2026-12-15 \
        --out evals/fixtures/calendar_snapshot.json

The file stores `captured_at` (UTC) and a SHA-256 of the calendar id (never the raw id), so an eval
can cite exactly which data it replayed. `load_calendar_snapshot(path)` returns a
FakeCalendarClient serving those events.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from eventdesk.integrations.base import CalendarEvent, IntegrationError
from eventdesk.integrations.fakes import FakeCalendarClient

SNAPSHOT_VERSION = 1
ORG_TZ = ZoneInfo("America/New_York")


def calendar_id_hash(calendar_id: str) -> str:
    return hashlib.sha256(calendar_id.encode("utf-8")).hexdigest()


def event_to_dict(e: CalendarEvent) -> dict[str, Any]:
    return {
        "id": e.id,
        "title": e.title,
        "starts_at": e.starts_at.isoformat(),
        "ends_at": e.ends_at.isoformat(),
        "location": e.location,
        "description": e.description,
        "html_link": e.html_link,
    }


def event_from_dict(d: dict[str, Any]) -> CalendarEvent:
    def _dt(s: str) -> datetime:
        dt = datetime.fromisoformat(s)
        return dt if dt.tzinfo else dt.replace(tzinfo=ORG_TZ)

    return CalendarEvent(
        id=str(d["id"]),
        title=d.get("title", ""),
        starts_at=_dt(d["starts_at"]),
        ends_at=_dt(d["ends_at"]),
        location=d.get("location", "") or "",
        description=d.get("description", "") or "",
        html_link=d.get("html_link"),
    )


def build_calendar_snapshot(
    events: list[CalendarEvent],
    *,
    calendar_id: str,
    start: datetime,
    end: datetime,
    captured_at: datetime | None = None,
) -> dict[str, Any]:
    return {
        "version": SNAPSHOT_VERSION,
        "source": "google_calendar",
        "captured_at": (captured_at or datetime.now(timezone.utc)).isoformat(),
        "calendar_id_sha256": calendar_id_hash(calendar_id),
        "window": {"from": start.isoformat(), "to": end.isoformat()},
        "event_count": len(events),
        "events": [event_to_dict(e) for e in events],
    }


def write_calendar_snapshot(snapshot: dict[str, Any], out: str | Path) -> Path:
    path = Path(out)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(snapshot, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def load_calendar_snapshot(path: str | Path) -> FakeCalendarClient:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if data.get("source") != "google_calendar":
        raise ValueError(f"{path} is not a Google Calendar snapshot")
    return FakeCalendarClient(events=[event_from_dict(d) for d in data.get("events", [])])


def _parse_iso(s: str) -> datetime:
    dt = datetime.fromisoformat(s)
    return dt if dt.tzinfo else dt.replace(tzinfo=ORG_TZ)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m eventdesk.integrations.snapshot")
    sub = parser.add_subparsers(dest="kind", required=True)
    cal = sub.add_parser("calendar", help="record Google Calendar events in a window")
    cal.add_argument("--from", dest="start", required=True, help="ISO date/datetime (naive = ET)")
    cal.add_argument("--to", dest="end", required=True, help="ISO date/datetime (naive = ET)")
    cal.add_argument("--out", required=True, help="output JSON path")
    cal.add_argument("--max", type=int, default=500, help="max events (default 500)")
    args = parser.parse_args(argv)

    from eventdesk.config import get_settings
    from eventdesk.integrations.google_calendar import calendar_client_from_settings

    try:
        start, end = _parse_iso(args.start), _parse_iso(args.end)
    except ValueError:
        print("error: --from/--to must be ISO dates or datetimes", file=sys.stderr)
        return 2
    if end <= start:
        print("error: --to must be after --from", file=sys.stderr)
        return 2

    settings = get_settings()
    client = calendar_client_from_settings(settings)
    if client is None:
        print("error: Google Calendar is not configured; run `python -m "
              "eventdesk.integrations.check` for setup guidance", file=sys.stderr)
        return 1
    try:
        events = client.list_events(start, end, max_results=args.max)
    except IntegrationError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    snap = build_calendar_snapshot(
        events, calendar_id=settings.google_calendar_id, start=start, end=end
    )
    path = write_calendar_snapshot(snap, args.out)
    print(f"wrote {len(events)} events to {path} (captured_at {snap['captured_at']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
