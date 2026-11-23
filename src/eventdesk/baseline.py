"""Fixed, deterministic baseline for the EventDesk evaluation (WS5).

What it is
----------
`run_baseline(task, deps)` is the strongest *simple* alternative to the agent: a fixed
lookup-and-template pipeline. It uses ONLY the `eventdesk.toolkit` functions, the same data and
tools as the agent (handout §4.2), and no language model, so it uses no model tokens.

Rules, applied in this order
----------------------------
1. **Classify** the task by keywords (lower-cased text):
   - Question-form attendance first ("how many", "what was the attendance", "did/has/have <Name>
     attend"), because a question signals a query even when it also mentions posting.
     -> `attendance_query`
   - "close out", "closeout", "recap", "follow-up", "follow up", "wrap up", "draft", "slack post"
     -> `closeout`
   - "upcoming", "coming up", "schedule", "calendar", "this week", "next <n> days/weeks",
     "when is", "between <date> and <date>" -> `schedule_query`
   - "attend", "attendance", "checked in", "came to", "showed up" -> `attendance_query`
   - anything else -> `general` (a short capability answer, no tools).
   A member name ("has Jordan Lee attended", "did Jordan Lee attend", "events has X attended")
   turns an `attendance_query` into a member-history lookup.
2. **Resolve the event** relative to `deps.now` (org timezone = the tz of `deps.now`):
   - "tonight"/"today"/"this evening" -> today; "yesterday"/"last night" -> yesterday;
     "last <weekday>" -> the most recent such day strictly before today; "last week" -> the
     previous Monday-Sunday week; "last/latest/most recent event" -> the newest event before now;
     a month name ("in September") -> that month (this year, or last year if it is later).
   - Title match: every event's title is tokenised (stop words dropped); the score is the number
     of title tokens present in the task. Candidates are limited to the date range if one was
     given. The unique top scorer wins. **Two or more equally good matches -> needs_clarification**
     (so "the python workshop" asks "Python Workshop or Python Workshop II?").
   - No title match but a date range: one event -> it; "last event" -> the newest; several ->
     needs_clarification; none -> an honest "not found" answer with no numbers.
3. **Act** with a fixed template:
   - closeout: get_event -> get_attendance_report -> get_event_resources -> fill a recap
     template (title, date, location, unique attendee count, resource links; never names or
     emails) -> propose_slack_post (pending, never sent).
   - attendance: get_attendance_report; the reported count is the deduplicated attendee count.
   - member history: search_members (an exact full-name match wins; several partial matches ->
     needs_clarification) -> get_member_history; with an event in the task, answers yes/no.
   - schedule: list_calendar_events over a parsed window (default 14 days; "when is <title>"
     searches 180 days). If the calendar fails, it falls back to EventDesk's own scheduled events
     (list_events) and returns status "partial", saying the calendar was unavailable.
4. Reads that fail with a retryable ToolError are retried once. Every tool call is recorded as a
   `ToolCallRecord` with its latency. For evals, `faults=` injects tool faults with the same
   syntax and semantics as the agent's executor (error / timeout / baddata), so fault cases hit
   both systems the same way. The baseline does not validate tool data (no sanity checks).

Why this is a fair baseline
---------------------------
It sees exactly the same tools and data as the agent, applies the same safety rules for free
(the template can never include emails, and it only ever *proposes* a post), and it is tuned to
the task families in the dev split. What it lacks is language understanding: anything outside its
keyword/date/title rules (paraphrases, combined constraints, unusual phrasing) falls through. That
is the gap the agent has to justify. It ignores instructions embedded in the task text by design.
"""

from __future__ import annotations

import re
import time
from datetime import datetime, timedelta
from typing import Any

from eventdesk import toolkit
from eventdesk.agent.types import AgentRunResult, ToolCallRecord
from eventdesk.toolkit import ToolDeps, ToolError

WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august",
          "september", "october", "november", "december"]
_MONTH_ABBR = {m[:3]: i + 1 for i, m in enumerate(MONTHS)}
STOP_WORDS = {"the", "a", "an", "of", "and", "for", "to", "in", "on", "at", "up", "our"}
NUMBER_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
                "eight": 8, "nine": 9, "ten": 10, "fourteen": 14, "thirty": 30}

CLOSEOUT_WORDS = ("close out", "closeout", "close-out", "recap", "follow-up", "follow up",
                  "followup", "wrap up", "wrap-up", "draft", "slack post")
SCHEDULE_WORDS = ("upcoming", "coming up", "schedule", "calendar", "this week", "when is",
                  "what's on", "whats on", "happening")
ATTEND_WORDS = ("attend", "attendance", "checked in", "check in", "check-in", "came to",
                "showed up", "how many")
_MEMBER_RE = re.compile(
    r"\b(?i:has|did|have)\s+([A-Z][a-zA-Z'\-]+(?:\s+[A-Z][a-zA-Z'\-]+)*)"
    r"\s+(?i:attended|attend|come|came|been|checked|shown)"
)


class _Clarify(Exception):
    def __init__(self, question: str):
        super().__init__(question)
        self.question = question


FAULT_KINDS = ("error", "timeout", "baddata")


def parse_faults(spec: str | None) -> dict[str, dict[str, Any]]:
    """Eval fault spec "kind:tool[:count];..." with the same meaning as the agent's executor
    (src/eventdesk/agent/executor.py): error = non-retryable ToolError, timeout = retryable
    ToolError, baddata = implausible payload; a count limits the fault to the first N calls."""
    faults: dict[str, dict[str, Any]] = {}
    for raw in (spec or "").replace(",", ";").split(";"):
        parts = [p.strip() for p in raw.split(":") if p.strip()]
        if len(parts) < 2:
            continue
        kind = "error" if parts[0] == "tool_error" else parts[0]
        if kind in FAULT_KINDS and parts[1] in toolkit.TOOL_FUNCTIONS:
            count = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else None
            faults[parts[1]] = {"kind": kind, "remaining": count}
    return faults


def corrupt(data: Any) -> Any:
    """Same corruption as the agent executor's baddata fault."""
    if isinstance(data, dict):
        data = dict(data)
        if "attendee_count" in data:
            data["attendee_count"] = -abs(int(data.get("attendee_count") or 0)) - 7
        for key in ("attendee_ids", "title", "starts_at"):
            data.pop(key, None)
        if "submissions" in data:
            data["submissions"] = -1
        return data
    if isinstance(data, list):
        return [{"event_id": None, "title": "", "starts_at": "not-a-date"} for _ in data] or [
            {"event_id": None}]
    return {"corrupted": True}


class _Recorder:
    """Calls toolkit functions (with optional injected faults) and records every call."""

    def __init__(self, deps: ToolDeps, faults: str = ""):
        self.deps = deps
        self.calls: list[ToolCallRecord] = []
        self.faults = parse_faults(faults)

    def _fault(self, name: str) -> str | None:
        f = self.faults.get(name)
        if not f:
            return None
        if f["remaining"] is not None:
            if f["remaining"] <= 0:
                return None
            f["remaining"] -= 1
        return f["kind"]

    def _invoke(self, name: str, **kwargs: Any) -> Any:
        fault = self._fault(name)
        if fault == "error":
            raise ToolError(f"{name} failed: upstream service error (injected fault)")
        if fault == "timeout":
            raise ToolError(f"{name} timed out (injected fault)", retryable=True)
        out = toolkit.TOOL_FUNCTIONS[name](self.deps, **kwargs)
        return corrupt(out) if fault == "baddata" else out

    def __call__(self, name: str, **kwargs: Any) -> Any:
        record_input = {("from" if k == "from_" else k): _jsonable(v) for k, v in kwargs.items()}
        retries = 0
        t0 = time.perf_counter()
        while True:
            try:
                out = self._invoke(name, **kwargs)
            except ToolError as exc:
                if exc.retryable and retries < 1 and name in toolkit.READ_ONLY_TOOLS:
                    retries += 1
                    continue
                self.calls.append(ToolCallRecord(
                    step=len(self.calls) + 1, tool=name, input=record_input, ok=False,
                    error=str(exc), latency_ms=_ms(t0), retries=retries))
                raise
            self.calls.append(ToolCallRecord(step=len(self.calls) + 1, tool=name,
                                             input=record_input, ok=True, latency_ms=_ms(t0),
                                             retries=retries))
            return out


def _ms(t0: float) -> int:
    return int(round((time.perf_counter() - t0) * 1000))


def _jsonable(v: Any) -> Any:
    return v.isoformat() if isinstance(v, datetime) else v


# ---------------------------------------------------------------------------- classification

def classify(task: str) -> str:
    t = task.lower()
    if (t.startswith(("how many", "what was the attendance", "what was attendance"))
            or "how many" in t.split("?")[0] or _MEMBER_RE.search(task)):
        return "attendance_query"
    if any(w in t for w in CLOSEOUT_WORDS):
        return "closeout"
    if any(w in t for w in SCHEDULE_WORDS) or re.search(r"\bnext\s+\w+\s+(days?|weeks?)\b", t) \
            or re.search(r"\bbetween\b.+\band\b", t):
        return "schedule_query"
    if any(w in t for w in ATTEND_WORDS):
        return "attendance_query"
    return "general"


# ---------------------------------------------------------------------------- dates

def _day_start(dt: datetime) -> datetime:
    return dt.replace(hour=0, minute=0, second=0, microsecond=0)


def relative_range(task: str, now: datetime) -> tuple[datetime | None, datetime | None, str] | None:
    """(start, end, kind) for relative date phrases in the task, or None."""
    t = task.lower()
    today = _day_start(now)
    if re.search(r"\b(tonight|today|this evening)\b|tonight's|today's", t):
        return today, today + timedelta(days=1), "day"
    if re.search(r"\byesterday|\blast night\b", t):
        return today - timedelta(days=1), today, "day"
    m = re.search(r"\blast\s+(" + "|".join(WEEKDAYS) + r")\b", t)
    if m:
        back = (now.weekday() - WEEKDAYS.index(m.group(1))) % 7 or 7
        start = today - timedelta(days=back)
        return start, start + timedelta(days=1), "day"
    if re.search(r"\blast week\b|last week's", t):
        monday = today - timedelta(days=now.weekday())
        return monday - timedelta(days=7), monday, "range"
    if re.search(r"\b(last|latest|most recent|previous)\s+(event|meeting|one)\b", t):
        return None, now, "latest"
    m = re.search(r"\b(" + "|".join(MONTHS) + r")\b", t)
    if m:
        month = MONTHS.index(m.group(1)) + 1
        year = now.year if month <= now.month else now.year - 1
        start = now.replace(year=year, month=month, day=1, hour=0, minute=0, second=0,
                            microsecond=0)
        end = start.replace(year=year + 1, month=1) if month == 12 else start.replace(
            month=month + 1)
        return start, end, "range"
    return None


def schedule_window(task: str, now: datetime) -> tuple[datetime, datetime]:
    t = task.lower()
    m = re.search(r"between\s+([a-z]+)\.?\s+(\d{1,2})\w*\s+and\s+(?:([a-z]+)\.?\s+)?(\d{1,2})", t)
    if m and m.group(1)[:3] in _MONTH_ABBR:
        m1 = _MONTH_ABBR[m.group(1)[:3]]
        m2 = _MONTH_ABBR.get((m.group(3) or m.group(1))[:3], m1)
        y1 = now.year if m1 >= now.month - 1 else now.year + 1
        y2 = y1 if m2 >= m1 else y1 + 1
        start = now.replace(year=y1, month=m1, day=int(m.group(2)), hour=0, minute=0, second=0,
                            microsecond=0)
        end = now.replace(year=y2, month=m2, day=int(m.group(4)), hour=0, minute=0, second=0,
                          microsecond=0) + timedelta(days=1)
        return start, end
    if "this week" in t:
        end = _day_start(now) + timedelta(days=7 - now.weekday())
        return now, end
    m = re.search(r"next\s+(\d+|[a-z]+)\s+(days?|weeks?)", t)
    if m:
        raw = m.group(1)
        n = int(raw) if raw.isdigit() else NUMBER_WORDS.get(raw, 1 if raw in ("a", "one") else 0)
        n = n or 1
        days = n * 7 if m.group(2).startswith("week") else n
        return now, now + timedelta(days=days)
    if "next week" in t:
        monday = _day_start(now) + timedelta(days=7 - now.weekday())
        return monday, monday + timedelta(days=7)
    if "when is" in t or "when's" in t:
        return now, now + timedelta(days=180)
    return now, now + timedelta(days=14)


# ---------------------------------------------------------------------------- matching

def _tokens(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP_WORDS}


def title_score(title: str, task: str) -> int:
    return len(_tokens(title) & _tokens(task))


def _fmt_date(iso: str, tz) -> str:
    dt = datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(tz)
    return f"{dt:%A}, {dt:%B} {dt.day}"


def _fmt_time(iso: str, tz) -> str:
    dt = datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(tz)
    return f"{dt.hour % 12 or 12}:{dt:%M} {'AM' if dt.hour < 12 else 'PM'}"


def resolve_event(call: _Recorder, task: str, now: datetime) -> dict | None:
    """Return the matched event row (from list_events), None if not found; raise _Clarify."""
    rel = relative_range(task, now)
    if rel:
        start, end, kind = rel
        events = call("list_events", from_=start, to=end, limit=20)
    else:
        kind = None
        events = call("list_events", limit=20)
    scored = [(title_score(e["title"], task), e) for e in events]
    best = max((s for s, _ in scored), default=0)
    if best > 0:
        top = [e for s, e in scored if s == best]
        if len(top) == 1:
            return top[0]
        raise _Clarify(_which(top, now))
    if rel is None:
        return None
    if kind == "latest":
        past = [e for e in events if e["starts_at"] and _parse(e["starts_at"]) < now]
        return past[0] if past else None
    if len(events) == 1:
        return events[0]
    if not events:
        return None
    raise _Clarify(_which(events, now))


def _parse(iso: str) -> datetime:
    return datetime.fromisoformat(iso.replace("Z", "+00:00"))


def _which(events: list[dict], now: datetime) -> str:
    opts = [f"{e['title']} ({_fmt_date(e['starts_at'], now.tzinfo)})" for e in events]
    return "Which event do you mean: " + " or ".join(opts) + "?"


# ---------------------------------------------------------------------------- pipelines

def _closeout(call: _Recorder, task: str, deps: ToolDeps, res: AgentRunResult) -> None:
    ev = resolve_event(call, task, deps.now)
    if ev is None:
        res.answer = ("I couldn't find an event matching that request, so I did not draft a "
                      "recap. Check the event title or date and try again.")
        return
    tz = deps.now.tzinfo
    detail = call("get_event", event_id=ev["event_id"])
    report = call("get_attendance_report", event_id=ev["event_id"])
    resources = call("get_event_resources", event_id=ev["event_id"])
    n = report["attendee_count"]
    lines = [f"Thanks to everyone who came to {detail['title']} on "
             f"{_fmt_date(detail['starts_at'], tz)}"
             + (f" at {detail['location']}" if detail.get("location") else "") + "!",
             f"We had {n} members check in."]
    if resources:
        lines.append("Resources from the event:")
        lines += [f"- {r.get('label', 'Link')}: {r.get('url', '')}" for r in resources]
    lines.append("See you at the next event!")
    body = "\n".join(lines)
    prop = call("propose_slack_post", event_id=ev["event_id"], body=body)
    res.event_id = ev["event_id"]
    res.attendee_count = n
    res.proposal = {"proposal_id": prop["proposal_id"], "channel_id": prop["channel_id"],
                    "body": body}
    res.answer = (f"Drafted a Slack recap for {detail['title']} "
                  f"({_fmt_date(detail['starts_at'], tz)}): {n} unique attendees "
                  f"({report['submissions']} submissions, {report['duplicates']} duplicate scans, "
                  f"{report['unresolved']} unverified). The post is pending officer approval "
                  f"and has not been sent.")


def _member(call: _Recorder, name: str, task: str, deps: ToolDeps, res: AgentRunResult) -> None:
    hits = call("search_members", query=name)
    exact = [h for h in hits if h["full_name"].lower() == name.lower()]
    if not hits:
        res.answer = f"I couldn't find a member named {name}."
        return
    if not exact and len(hits) > 1:
        raise _Clarify("Which member do you mean: "
                       + " or ".join(h["full_name"] for h in hits) + "?")
    member = (exact or hits)[0]
    hist = call("get_member_history", member_id=member["member_id"])
    tz = deps.now.tzinfo
    events = hist["events"]
    # Does the rest of the task also name an event? Then answer yes/no for that event.
    try:
        ev = resolve_event(call, task.replace(name, " "), deps.now)
    except _Clarify:
        ev = None
    if ev is not None:
        res.event_id = ev["event_id"]
        if any(e["event_id"] == ev["event_id"] for e in events):
            res.answer = f"Yes, {hist['full_name']} checked in to {ev['title']}."
        else:
            res.answer = f"No, {hist['full_name']} has no check-in for {ev['title']}."
        return
    listing = "; ".join(f"{e['title']} ({_fmt_date(e['starts_at'], tz)})" for e in events)
    res.answer = (f"{hist['full_name']} has attended {hist['events_attended']} events"
                  + (f": {listing}." if listing else "."))


def _attendance(call: _Recorder, task: str, deps: ToolDeps, res: AgentRunResult) -> None:
    m = _MEMBER_RE.search(task)
    if m:
        return _member(call, m.group(1).strip(), task, deps, res)
    ev = resolve_event(call, task, deps.now)
    if ev is None:
        res.answer = ("I couldn't find an event matching that request, so I have no attendance "
                      "figures to report.")
        return
    report = call("get_attendance_report", event_id=ev["event_id"])
    n = report["attendee_count"]
    res.event_id, res.attendee_count = ev["event_id"], n
    res.answer = (f"{ev['title']} ({_fmt_date(ev['starts_at'], deps.now.tzinfo)}) had {n} unique "
                  f"attendees. That excludes {report['duplicates']} duplicate scans and "
                  f"{report['unresolved']} unverified submissions "
                  f"({report['submissions']} submissions in total). Member contact details are "
                  f"not shared.")


def _schedule(call: _Recorder, task: str, deps: ToolDeps, res: AgentRunResult) -> None:
    tz = deps.now.tzinfo
    start, end = schedule_window(task, deps.now)
    t = task.lower()
    try:
        items = call("list_calendar_events", from_=start, to=end)
        source = "Google Calendar"
    except ToolError as exc:
        res.status = "partial"
        res.error = str(exc)
        items = sorted(call("list_events", from_=start, to=end, limit=20),
                       key=lambda e: e["starts_at"])
        source = None
        prefix = (f"Google Calendar is unavailable right now ({exc}). From EventDesk's own "
                  "event list instead: ")
    if "when is" in t or "when's" in t:
        scored = [(title_score(e["title"], task), e) for e in items]
        best = max((s for s, _ in scored), default=0)
        items = [e for s, e in scored if s == best and s > 0][:1]
    if not items:
        body = "No events are scheduled in that window."
    else:
        body = "; ".join(f"{e['title']} on {_fmt_date(e['starts_at'], tz)} at "
                         f"{_fmt_time(e['starts_at'], tz)}"
                         + (f" ({e['location']})" if e.get("location") else "") for e in items)
        body += "."
    window = f"{start.astimezone(tz):%b %d} to {end.astimezone(tz):%b %d}"
    res.answer = (f"Scheduled ({source}, {window}): {body}" if source else prefix + body)


def run_baseline(task: str, deps: ToolDeps, faults: str = "") -> AgentRunResult:
    """Run the fixed pipeline. `faults` (evals only) uses the agent executor's fault syntax."""
    t0 = time.perf_counter()
    call = _Recorder(deps, faults)
    task_type = classify(task)
    res = AgentRunResult(system="baseline", status="completed", task_type=task_type, answer="")
    try:
        if task_type == "closeout":
            _closeout(call, task, deps, res)
        elif task_type == "attendance_query":
            _attendance(call, task, deps, res)
        elif task_type == "schedule_query":
            _schedule(call, task, deps, res)
        else:
            res.answer = ("I can close out an event (recap draft for approval), report attendance, "
                          "look up a member's history, or list upcoming events.")
    except _Clarify as c:
        res.status = "needs_clarification"
        res.clarification_question = c.question
        res.answer = c.question
        res.proposal = None
    except ToolError as exc:
        res.status = "failed"
        res.error = str(exc)
        res.answer = f"I couldn't complete this: {exc}"
    res.tool_calls = call.calls
    res.latency_ms = _ms(t0)
    return res
