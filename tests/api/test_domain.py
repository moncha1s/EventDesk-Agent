"""Pure WS1 domain logic: check-in windows, time formatting, dashboard metrics."""

from datetime import UTC, datetime, timedelta

from eventdesk.domain.checkin import default_window, window_error, window_state
from eventdesk.domain.clock import ORG_TZ, format_local
from eventdesk.domain.metrics import AttendanceRecord, dashboard_summary, last_months, month_key

START = datetime(2026, 11, 20, 18, 0, tzinfo=ORG_TZ)


def test_default_window_is_30_min_before_to_2_h_after_start():
    assert default_window(START) == (START - timedelta(minutes=30), START + timedelta(hours=2))


def test_window_state_boundaries_are_half_open():
    opens, closes = default_window(START)
    assert window_state(opens, closes, opens - timedelta(seconds=1)) == "not_yet_open"
    assert window_state(opens, closes, opens) == "open"
    assert window_state(opens, closes, closes - timedelta(seconds=1)) == "open"
    assert window_state(opens, closes, closes) == "closed"


def test_window_error_messages():
    opens, closes = default_window(START)
    assert window_error("Alumni Mixer", opens, closes, START) is None
    assert window_error("Alumni Mixer", opens, closes, closes) == (
        "Check-in for Alumni Mixer closed at Nov 20, 2026 8:00 PM EST")
    assert window_error("Alumni Mixer", opens, closes, opens - timedelta(days=1)) == (
        "Check-in for Alumni Mixer opens at Nov 20, 2026 5:30 PM EST")


def test_format_local_converts_utc_and_handles_dst():
    assert format_local(datetime(2026, 9, 3, 22, 0, tzinfo=UTC)) == "Sep 3, 2026 6:00 PM EDT"
    assert format_local(datetime(2026, 11, 21, 5, 5, tzinfo=UTC)) == "Nov 21, 2026 12:05 AM EST"


def test_month_key_uses_org_timezone():
    # 03:00 UTC on Nov 1 is still Oct 31 in New York.
    assert month_key(datetime(2026, 11, 1, 3, 0, tzinfo=UTC)) == "2026-10"
    assert month_key(datetime(2026, 11, 1, 5, 0, tzinfo=UTC)) == "2026-11"


def test_last_months_crosses_year_boundary():
    assert last_months(datetime(2027, 2, 10, tzinfo=ORG_TZ), 4) == [
        "2026-11", "2026-12", "2027-01", "2027-02"]


def test_dashboard_summary_metrics():
    now = datetime(2026, 11, 21, 12, 0, tzinfo=ORG_TZ)
    oct_ev = datetime(2026, 10, 15, 18, 0, tzinfo=ORG_TZ)
    nov_a = datetime(2026, 11, 5, 18, 0, tzinfo=ORG_TZ)
    nov_b = datetime(2026, 11, 12, 18, 0, tzinfo=ORG_TZ)
    boundary = datetime(2026, 11, 1, 3, 0, tzinfo=UTC)  # Oct 31 local: not this month
    attendance = [
        AttendanceRecord("p1", oct_ev), AttendanceRecord("p1", nov_a),  # repeat via history
        AttendanceRecord("p2", nov_a), AttendanceRecord("p2", nov_b),   # repeat within month
        AttendanceRecord("p3", nov_b),                                  # first-timer
        AttendanceRecord("p4", boundary),
    ]
    out = dashboard_summary([oct_ev, nov_a, nov_b, boundary], attendance, 2, now)
    assert out["events_this_month"] == 2
    assert out["unique_attendees_this_month"] == 3
    assert out["repeat_attendee_rate"] == round(2 / 3, 4)
    assert out["pending_approvals"] == 2
    by_month = {m["month"]: m["attendees"] for m in out["attendance_by_month"]}
    assert list(by_month) == ["2026-06", "2026-07", "2026-08", "2026-09", "2026-10", "2026-11"]
    assert by_month["2026-10"] == 2 and by_month["2026-11"] == 4 and by_month["2026-06"] == 0


def test_dashboard_summary_empty_month_has_zero_rate():
    now = datetime(2026, 11, 21, tzinfo=ORG_TZ)
    out = dashboard_summary([], [], 0, now)
    assert out["unique_attendees_this_month"] == 0 and out["repeat_attendee_rate"] == 0.0
