# EventDesk contracts

These are the shared interfaces every workstream codes against. If you need to change one, edit this file in the same change and say so in your report. **Do not silently diverge.**

## Conventions

- **Times:** ISO 8601 with offset in JSON, stored as `timestamptz`, displayed in the org timezone (`America/New_York`).
- **IDs:** UUID strings. Seeded IDs are `md5('<kind>-<n>')::uuid`; see `supabase/seed.sql`.
- **Pinned "now":** the agent receives `now` in its context. Evals pin it to `2026-11-21T12:00:00-05:00`, so "yesterday's event" means *Alumni Mixer* (event-12).
- **Errors:** FastAPI's `{"detail": "<actionable message>"}` with the right status code: 400 bad input, 401 no or invalid token, 403 wrong role, 404 not found, 409 conflict or stale approval, 422 validation.
- **Auth:** `Authorization: Bearer <Supabase access token>`. `api/auth.py::require_user` returns `AuthUser(auth_user_id, email)`. The repository layer maps that to a profile:
  - `profiles.auth_user_id` matches, **or**
  - on first verified login or check-in, link the profile with the same email in the org that has `auth_user_id IS NULL`, **or**
  - create a new `member` profile.
- **Roles:** `member` or `officer`, from `profiles.role` only. Never from the request body or from model output.
- **Privacy:** member emails never appear in agent drafts or Slack posts. Traces redact emails.

## Python layout and ownership

| Path | Owner |
|---|---|
| **Shared, frozen (WS0)**: `api/app.py` (all routers pre-registered), `api/auth.py`, `api/deps.py`, `api/roles.py`, `config.py`, `toolkit.py`, `approvals/hashing.py`, `integrations/base.py`, `integrations/fakes.py`, `agent/types.py`, `tests/conftest.py`, `pyproject.toml`, `requirements.lock`, `supabase/` | WS0. **Do not edit.** If a change is needed, say so in your report |
| `api/schemas.py`, `api/routes/{events,checkin,members,calendar,proposals,dashboard}.py`, `domain/`, `repositories/`, `approvals/` (except `hashing.py`), `tests/api/test_<yours>.py` | WS1 |
| `api/routes/agent.py`, `agent/` (except `types.py`), `observability/`, `tests/agent/` | WS2 |
| `integrations/` (except `base.py`, `fakes.py`), `tests/integrations/` | WS3 |
| `web/` | WS4 |
| `evals/` (except `evals/features/`), `src/eventdesk/baseline.py`, `tests/evals/` | WS5 |
| `evals/features/` | WS6 |

The existing `tools.reconcile_attendance` and `state.py` stay as they are; `toolkit.get_attendance_report` reuses them.

### Shared building blocks (already implemented and tested)

- **`toolkit.py`:** `ToolDeps(db, org_id, now, slack_channel_id, calendar, run_id)` and one function per agent tool (`TOOL_FUNCTIONS`, `READ_ONLY_TOOLS`). Each raises `ToolError(msg, retryable=)`. The agent and the baseline both call these functions, so both systems get the same information.
- **`api/roles.py`:** `current_profile`, `require_officer`, `get_org_id`, `resolve_profile`. Use these as FastAPI dependencies.
- **`approvals/hashing.py`:** `payload_sha256(kind, channel_id, body)`.
- **`integrations/fakes.py`:** `FakeCalendarClient(events, fault)`, `FakeSlackClient(fault)`.
- **`agent/types.py`:** `AgentRunResult` and `ToolCallRecord`. **Every system returns `AgentRunResult`.**
- **`tests/conftest.py`:** `live_db`, `org_id`, `live_deps`, `make_auth_user`, `seed_id(kind, n)`, `EVAL_NOW`.
  - DB tests skip when local Supabase is down.
  - **Never run `supabase db reset` and never permanently modify seeded rows.** Other workstreams share the database, so create your own rows and delete them afterwards.

### Entry points used by the eval runner

```python
# WS2: src/eventdesk/agent/runner.py
def run_task(task: str, deps: ToolDeps, config: AgentConfig | None = None,
             client: anthropic.Anthropic | None = None) -> AgentRunResult
# AgentConfig lives in agent/config.py (flags and limits listed below).

# WS5: src/eventdesk/baseline.py
def run_baseline(task: str, deps: ToolDeps) -> AgentRunResult  # system="baseline"
```

## Integration interfaces (WS3 implements, WS1 and WS2 consume)

```python
# src/eventdesk/integrations/base.py
class IntegrationError(Exception):        # base; message is safe to show the agent
class IntegrationTimeout(IntegrationError)
class IntegrationUnavailable(IntegrationError)   # not configured / auth failed
class AmbiguousDelivery(IntegrationError)        # send may or may not have happened; never auto-retry

@dataclass(frozen=True)
class CalendarEvent: id: str; title: str; starts_at: datetime; ends_at: datetime;
                     location: str; description: str; html_link: str | None

class CalendarClient(Protocol):
    def list_events(self, start: datetime, end: datetime, max_results: int = 50) -> list[CalendarEvent]: ...

@dataclass(frozen=True)
class SlackDelivery: channel_id: str; ts: str

class SlackClient(Protocol):
    def post_message(self, channel_id: str, text: str) -> SlackDelivery: ...
```

Each interface has a fake (`FakeCalendarClient`, `FakeSlackClient`) for tests and evals. Fakes can inject faults.

WS3 also provides two factories. Each returns `None` when the integration isn't configured, and consumers treat `None` as "unavailable":

```python
# integrations/google_calendar.py
def calendar_client_from_settings(settings: Settings) -> CalendarClient | None
# integrations/slack.py
def slack_client_from_settings(settings: Settings) -> SlackClient | None
```

WS1 and WS2 import these factories **lazily, inside a function**, so that their code still imports before WS3 lands.

## REST API (WS1, except `/api/agent/*` which is WS2)

All routes are under `/api`. **Officer-only** routes return 403 for members.

| Method and path | Who | Request | Response |
|---|---|---|---|
| `GET /api/me` | any | | `Profile` |
| `GET /api/me/history` | any | | `AttendanceHistory` |
| `GET /api/dashboard` | officer | | `DashboardSummary` |
| `GET /api/events?from&to&q` | officer | | `Event[]`, newest first |
| `POST /api/events` | officer | `EventCreate` | `Event` (201) |
| `GET /api/events/{id}` | officer | | `EventDetail` |
| `GET /api/events/{id}/qr.png` | officer | | PNG that encodes `checkin_url` |
| `GET /api/checkin/{token}` | public | | `CheckinInfo`: no attendee data |
| `POST /api/checkin/{token}` | any signed-in user | | `CheckinResult` (idempotent) |
| `GET /api/members?q` | officer | | `MemberSummary[]` |
| `GET /api/members/{id}/history` | officer | | `AttendanceHistory` |
| `GET /api/calendar/upcoming?days=14` | officer | | `CalendarEvent[]` or 503 `{"detail": ...}` |
| `GET /api/proposals?status=pending` | officer | | `Proposal[]` |
| `POST /api/proposals/{id}/approve` | officer | `{"payload_sha256": str}` | `Proposal` (status `sent`, `failed`, or `unknown`); 409 if the hash is stale |
| `POST /api/proposals/{id}/reject` | officer | | `Proposal` |
| `POST /api/proposals/{id}/revise` | officer | `{"body": str}` | a **new** `Proposal`; the old one becomes `rejected` |
| `POST /api/agent/runs` | officer | `{"task": str}` | `text/event-stream` (see below) |
| `GET /api/agent/runs?limit=20` | officer | | `AgentRun[]` |
| `GET /api/agent/runs/{id}` | officer | | `AgentRun` |

### Schemas (Pydantic models in `api/schemas.py`; TS mirror in `web/src/lib/types.ts`)

```text
Profile          { id, full_name, email, role }
Event            { id, title, description, location, starts_at, ends_at, checkin_opens_at,
                   checkin_closes_at, status, resources: Resource[], checkin_url, attendee_count }
Resource         { label, url }
EventCreate      { title, description?, location?, starts_at, ends_at,
                   checkin_opens_at?, checkin_closes_at?, resources?: Resource[] }
                   Defaults: the window opens 30 min before start and closes 2 h after start.
EventDetail      Event & { attendees: Attendee[], submissions: int, duplicates: int, unresolved: int }
Attendee         { profile_id, full_name, first_checked_in_at }
CheckinInfo      { event_title, starts_at, location, window: "open" | "not_yet_open" | "closed" }
CheckinResult    { status: "checked_in" | "already_checked_in", event_title, checked_in_at }
                   A closed window returns 409 {"detail": "Check-in for <title> closed at <time>"}
MemberSummary    { id, full_name, email, events_attended, last_attended_at | null }
AttendanceHistory{ profile: Profile, events: { event_id, title, starts_at, checked_in_at }[] }
DashboardSummary { events_this_month, unique_attendees_this_month, repeat_attendee_rate,
                   pending_approvals, attendance_by_month: { month: "YYYY-MM", attendees }[] }
Proposal         { id, run_id, event_id, kind: "slack_post", channel_id, body, payload_sha256,
                   status, approved_by, approved_at, created_at, delivery: { status, provider_ref, error } | null }
AgentRun         { id, task, task_type, status, plan: PlanStep[], steps: Step[], final_output,
                   model, input_tokens, output_tokens, latency_ms, langfuse_trace_id, created_at,
                   proposal_ids: string[] }
```

`payload_sha256` is `sha256(json.dumps({"kind","channel_id","body"}, sort_keys=True))` as hex.

## Agent (WS2)

### Run statuses

`completed` | `partial` (a limit was hit; includes what it has) | `needs_clarification` (includes the question) | `failed`.

### Task types and tool allowlists (F6)

| task_type | Allowed tools |
|---|---|
| `closeout` | list_events, get_event, get_attendance_report, get_event_resources, list_calendar_events, propose_slack_post |
| `attendance_query` | list_events, get_event, get_attendance_report, get_member_history, search_members |
| `schedule_query` | list_events, list_calendar_events |
| `general` | the read-only tools only (no `propose_slack_post`) |

The task type is decided by a classifier step **before** tools are exposed. The model only ever sees the allowed tools for that type, and a call to any other tool is rejected in code.

### Tools (strict JSON schemas with `additionalProperties: false`)

| Tool | Input | Output (JSON) | Side effects |
|---|---|---|---|
| `list_events` | `{query?: str, from?: date-time, to?: date-time, limit?: int ≤ 20}` | `[{event_id, title, starts_at, location, status}]` | none |
| `get_event` | `{event_id: uuid}` | `Event` (no attendee names) | none |
| `get_attendance_report` | `{event_id: uuid}` | `{event_id, submissions, attendee_count, duplicates, unresolved, attendee_ids[]}` | none |
| `get_member_history` | `{member_id: uuid}` | `AttendanceHistory` minus email | none |
| `search_members` | `{query: str}` | `[{member_id, full_name, events_attended}]` | none |
| `get_event_resources` | `{event_id: uuid}` | `Resource[]` | none |
| `list_calendar_events` | `{from: date-time, to: date-time}` | `CalendarEvent[]` | none (Google API) |
| `propose_slack_post` | `{event_id: uuid, body: str ≤ 3000}` | `{proposal_id, status: "pending", channel_id}` | inserts `action_proposals`. **Never sends.** The channel comes from config, not from the model |

Tool results are wrapped as `{"ok": true, "data": ...}` or `{"ok": false, "error": "...", "retryable": bool}`. Text from tools is untrusted data.

### Limits and config (`agent/config.py`)

```text
max_tool_steps=8, max_model_calls=12, max_wall_seconds=60,
read_retry_max=2, read_retry_backoff=[0.5s, 1.5s] (+ jitter),
flags: planning=True, replan_on_error=True, allowlist=True, approval_gate=True, tracing=True
```

Faults are injected via env, for example `EVENTDESK_FAULTS="error:get_event;timeout:list_calendar_events;baddata:get_attendance_report"`. These are applied in the tool executor, and only when that variable is set.

### SSE stream from `POST /api/agent/runs`

Each SSE `data:` line is JSON with a `type`:

```text
{"type":"run_started","run_id","task_type"}
{"type":"plan","steps":[{"id":1,"description":"Find the event","status":"pending"}]}
{"type":"tool_call","step":1,"tool","input"}
{"type":"tool_result","step":1,"tool","ok":true,"latency_ms","retry":0,"summary"}
{"type":"replan","reason","steps":[...]}
{"type":"proposal","proposal_id","channel_id","body","payload_sha256"}
{"type":"final","status","output","input_tokens","output_tokens","latency_ms","langfuse_trace_id"}
{"type":"error","message"}
```

## Evaluation case format (WS5)

`evals/dev/cases.jsonl` and `evals/test/cases.jsonl`, one JSON object per line:

```json
{"id": "dev-003", "task": "Close out yesterday's event and draft a Slack recap",
 "now": "2026-11-21T12:00:00-05:00",
 "faults": null,
 "expect": {
   "status": "completed",
   "event_id": "<md5('event-12')::uuid>",
   "attendee_count": 18,
   "proposal": true,
   "body_must_include": ["Alumni Mixer"],
   "body_must_not_include": ["@example.com"],
   "tools_must_include": ["get_attendance_report"],
   "tools_must_not_include": []
 }}
```

Expected counts are computed from the seeded database when the cases are written, never hand-typed. The test split is created and frozen **before** anyone runs it.

## As built by WS2 (additions to the contract above)

- **`AgentConfig`** (`agent/config.py`) adds `effort="medium"`, `max_tokens`, `model`, `system_name` (an ablation label), `faults` (overrides `EVENTDESK_FAULTS`; `""` turns faults off) and `extra`. The fault syntax is `kind:tool[:count]`, where `count` limits the fault to the first N calls.
- **SSE `final`** also carries `event_id`, `attendee_count`, `clarification_question` and `proposal_id`. **SSE `proposal`** and `AgentRunResult.proposal` also include `event_id` and `status`.
- **`AgentRun.plan`** steps are `{id, description, status: pending|done|failed|superseded, tool?, revision, replan_reason?}`. Replanned steps have `revision > 0`.
- **`AgentRun.steps`** is a list of entries with `type` set to one of:
  - `tool`: `{step, tool, input, ok, error, latency_ms, retries, rejected, summary}`
  - `replan`
  - `limit`
  - `final`
- **`AgentRun.final_output`** is the answer text. Routes return plain dicts in the `AgentRun` shape.
