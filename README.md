# EventDesk Agent

EventDesk is an agent-assisted club management hub, built for the NSBE chapter as a CIS 1990 final project. Officers create events with QR check-in. Members check in with a verified email, so attendance history follows each member across events.

A Claude agent **closes out events**:
1. It plans its steps.
2. It looks up the event and reconciled attendance through typed tools.
3. It drafts a recap.
4. It **proposes** a Slack post that an officer must approve. Nothing is sent before approval.

> All data in this repository is a synthetic seed (invented people at `example.com`). No real member data is included.

## What works

- **Check-in:** native events with QR links and a server-enforced check-in window. Check-in requires a verified email (Supabase OTP). Duplicate scans never inflate attendance; a database unique key enforces this.
- **Officer dashboard (React):** KPIs, attendance trend, member histories, events, a live attendee count, an approvals inbox, and an agent console that streams the plan, each tool call, the final answer, and an approval card.
- **Agent** (`src/eventdesk/agent/`):
  - `claude-sonnet-5-5` with a manual tool loop and a deterministic task classifier.
  - Each task type gets its own **tool allowlist**.
  - A structured **plan** is written before the first tool call, and the agent **replans** after a failed step.
  - Read-only tools retry with backoff.
  - Limits of 8 tool steps, 12 model calls, or 60 s end the run with an explicit `partial` status.
  - Fault injection for experiments.
- **Approval gate:** an approval is bound to the sha256 of the exact channel and body. Editing the message creates a new proposal. Sends are never retried automatically; an ambiguous delivery is recorded as `unknown`.
- **Tracing:** every model and tool call goes to Langfuse with tokens and latency, and emails are redacted.
- **Evaluation:** 12 dev and 30 frozen held-out cases, graded programmatically against a fixed lookup-and-template baseline that uses the same tools. Statistics are in `evals/`; see `evals/README.md`.

**Real data sources at runtime:** Supabase Postgres (events, check-ins, attendance), Slack Web API (posting approved recaps), and Google Calendar API (upcoming events, when configured).

## Setup (Windows PowerShell; macOS/Linux equivalents work)

Prerequisites: Python 3.11+, Node 22+, Docker Desktop (for local Supabase).

```powershell
git clone https://github.com/moncha1s/EventDesk-Agent; cd EventDesk-Agent
.\tasks.ps1 setup            # venv + pinned Python deps (requirements.lock) + web deps (npm ci)
Copy-Item .env.example .env  # then fill in ANTHROPIC_API_KEY (and Slack/Langfuse/Calendar if used)
.\tasks.ps1 db               # start local Supabase, apply migrations + synthetic seed
```

After `tasks.ps1 db`, run `npx supabase status`. Put its publishable and secret keys either in `.env.local` (which overrides `.env`) or in `.env`. Put the publishable key in `web/.env.local` as `VITE_SUPABASE_PUBLISHABLE_KEY`; see `web/.env.example`.

## Run

**Run the agent on one task (one command):**

```powershell
.venv\Scripts\python.exe -m eventdesk agent "Close out the Alumni Mixer and draft a Slack recap"
```

**Run the full app:**

```powershell
.\tasks.ps1 api   # FastAPI on :8000
.\tasks.ps1 web   # dashboard on :5173 (set $env:EVENTDESK_API_URL if the API uses another port)
```

Sign in at `/login` with a seeded officer (`officer1@example.com`). Local sign-in codes arrive in Mailpit at http://127.0.0.1:54324.

## Evaluate

**Full reported evaluation (one command):** runs both systems on the frozen test split, the repeat cases, and the statistics.

```powershell
.venv\Scripts\python.exe -m evals.final
```

Results land in `evals/results/<git sha>/`: per-case JSON plus `summary.md`. Use `--split dev` for the development set. Protocol, case format and freeze rules are in [evals/README.md](evals/README.md).

**Tests and lint:**

```powershell
.\tasks.ps1 check  # ruff + pytest (DB tests skip if Supabase is down) + web build
```

## Repository map

```text
src/eventdesk/
  agent/          classifier, tool schemas + allowlists, executor (retries, faults, gate), runner
  api/            FastAPI app, auth (Supabase JWT), roles, routes, schemas
  approvals/      hash-bound approval, delivery
  domain/         pure logic: check-in windows, dashboard metrics, clock
  repositories/   Supabase queries
  integrations/   Google Calendar + Slack clients, fakes, snapshot tool, connectivity check
  observability/  Langfuse tracing + redaction
  toolkit.py      the data tools shared by the agent and the baseline
  baseline.py     fixed lookup-and-template baseline
evals/            cases (dev, frozen test), grading, runner, statistics, results
supabase/         migrations, synthetic seed, local auth config
web/              React + TypeScript dashboard (Vite, Tailwind, shadcn/ui)
docs/             Slack app manifest, live Slack and Calendar evidence
tests/            pytest suite (unit + live-DB)
```

## Security notes

- Secrets live only in git-ignored `.env` and `.env.local`. `.env.example` lists the variable names.
- The backend uses the Supabase secret key and checks roles in code. Row-level security is enabled as a second layer.
- Identity and roles come from verified tokens and the database, never from request bodies or model output.
- Tool output is treated as untrusted data. The agent can only propose a message; sending requires an officer to approve the exact hashed payload.
