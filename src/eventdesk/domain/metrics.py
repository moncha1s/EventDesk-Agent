"""Dashboard metrics (pure). Months are calendar months in the org timezone.

Definitions:
- events_this_month: non-cancelled events whose start falls in the current month.
- unique_attendees_this_month: distinct people with attendance at those events.
- repeat_attendee_rate: share of this month's unique attendees with 2+ attendance records in
  total (all time), in [0, 1]; 0.0 when nobody attended this month.
- attendance_by_month: attendance records (one per person per event) bucketed by the event's
  start month, for the last `months` months including the current one, oldest first.
"""

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime

from eventdesk.domain.clock import ORG_TZ


@dataclass(frozen=True)
class AttendanceRecord:
    profile_id: str
    event_starts_at: datetime


def month_key(dt: datetime) -> str:
    return f"{dt.astimezone(ORG_TZ):%Y-%m}"


def last_months(now: datetime, months: int) -> list[str]:
    local = now.astimezone(ORG_TZ)
    index = local.year * 12 + local.month - 1
    return [f"{i // 12:04d}-{i % 12 + 1:02d}" for i in range(index - months + 1, index + 1)]


def dashboard_summary(
    event_starts: Iterable[datetime],
    attendance: Iterable[AttendanceRecord],
    pending_approvals: int,
    now: datetime,
    months: int = 6,
) -> dict:
    current = month_key(now)
    records = list(attendance)
    totals = Counter(r.profile_id for r in records)
    this_month = {r.profile_id for r in records if month_key(r.event_starts_at) == current}
    repeat = sum(1 for p in this_month if totals[p] >= 2)
    by_month = Counter(month_key(r.event_starts_at) for r in records)
    return {
        "events_this_month": sum(1 for s in event_starts if month_key(s) == current),
        "unique_attendees_this_month": len(this_month),
        "repeat_attendee_rate": round(repeat / len(this_month), 4) if this_month else 0.0,
        "pending_approvals": pending_approvals,
        "attendance_by_month": [{"month": m, "attendees": by_month[m]}
                                for m in last_months(now, months)],
    }
