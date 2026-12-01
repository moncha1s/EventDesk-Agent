"""Shared helpers for the eval harness: paths, DB connection, case loading, ToolDeps per case."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from eventdesk.integrations.base import CalendarEvent
from eventdesk.integrations.fakes import FakeCalendarClient
from eventdesk.toolkit import ToolDeps

EVALS_DIR = Path(__file__).resolve().parent
REPO_ROOT = EVALS_DIR.parent
FIXTURE_PATH = EVALS_DIR / "fixtures" / "calendar_fixture.json"
RESULTS_DIR = EVALS_DIR / "results"
EVAL_CHANNEL = "C_EVAL"
ORG_TZ = ZoneInfo("America/New_York")
DEFAULT_NOW = "2026-11-21T12:00:00-05:00"
SPLITS = ("dev", "test", "f4", "f6")
FEATURE_SPLITS = ("f4", "f6")  # feature experiments live in evals/features/<split>/


def connect() -> tuple[Any, str]:
    """Supabase client (secret key) and the org id from settings. Raises RuntimeError if down."""
    from supabase import create_client

    from eventdesk.config import get_settings

    settings = get_settings()
    key = settings.supabase_secret_key.get_secret_value()
    if not key:
        raise RuntimeError("SUPABASE_SECRET_KEY is not set (.env / .env.local)")
    db = create_client(settings.supabase_url, key)
    rows = (db.table("organizations").select("id").eq("slug", settings.eventdesk_org_slug)
            .limit(1).execute().data)
    if not rows:
        raise RuntimeError(f"organization {settings.eventdesk_org_slug!r} not found; is the seed "
                           "loaded?")
    return db, rows[0]["id"]


def parse_now(value: str | None) -> datetime:
    dt = datetime.fromisoformat((value or DEFAULT_NOW).replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError(f"case 'now' must include an offset: {value!r}")
    return dt.astimezone(ORG_TZ)


def load_calendar_events(path: Path = FIXTURE_PATH) -> list[CalendarEvent]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return [
        CalendarEvent(id=e["id"], title=e["title"],
                      starts_at=datetime.fromisoformat(e["starts_at"]),
                      ends_at=datetime.fromisoformat(e["ends_at"]),
                      location=e.get("location", ""), description=e.get("description", ""),
                      html_link=e.get("html_link"))
        for e in data["events"]
    ]


def make_deps(db: Any, org_id: str, case: dict) -> ToolDeps:
    faults = case.get("faults") or {}
    calendar = FakeCalendarClient(events=load_calendar_events(), fault=faults.get("calendar"))
    return ToolDeps(db=db, org_id=org_id, now=parse_now(case.get("now")),
                    slack_channel_id=EVAL_CHANNEL, calendar=calendar)


def cases_path(split: str) -> Path:
    if split not in SPLITS:
        raise ValueError(f"split must be one of {SPLITS}")
    base = EVALS_DIR / "features" / split if split in FEATURE_SPLITS else EVALS_DIR / split
    return base / "cases.jsonl"


def load_cases(split: str) -> list[dict]:
    lines = cases_path(split).read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]
