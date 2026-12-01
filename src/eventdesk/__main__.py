"""EventDesk command line.

    python -m eventdesk agent "Close out the Alumni Mixer and draft a Slack recap"
    python -m eventdesk agent "..." --now 2026-11-21T12:00:00-05:00   # pin "now" like the evals
    python -m eventdesk demo        # original offline reconciliation example (no keys, no DB)

`agent` runs the real agent (Claude + tools) against the configured Supabase database, prints the
answer, and writes the full structured result as JSON. Proposals are created for officer review in
the UI; nothing is ever sent from the command line.
"""

import argparse
import json
import sys
from dataclasses import asdict
from datetime import datetime


def _demo() -> None:
    from eventdesk.graph import close_out_event
    from eventdesk.state import CheckIn, Event, Member

    event = Event("demo-workshop", "Demo Python Workshop")
    members = [
        Member("member-1", "Alex Example", "alex@example.com"),
        Member("member-2", "Sam Example", "sam@example.com"),
    ]
    check_ins = [
        CheckIn(event.id, "member-1", verified=True),
        CheckIn(event.id, "member-1", verified=True),
        CheckIn(event.id, "member-2", verified=True),
        CheckIn(event.id, "unknown", verified=True),
    ]
    print(json.dumps(asdict(close_out_event(event, members, check_ins)), indent=2))


def _agent(task: str, now: str | None) -> int:
    from dataclasses import replace

    from eventdesk.agent.runner import run_task
    from eventdesk.api.routes.agent import build_deps

    deps = build_deps()
    if now:
        deps = replace(deps, now=datetime.fromisoformat(now))
    result = run_task(task, deps)
    print(f"[{result.status}] {result.answer}\n", file=sys.stderr)
    print(json.dumps(result.to_dict(), indent=2, default=str))
    return 0 if result.status in ("completed", "needs_clarification") else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m eventdesk", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd")
    run = sub.add_parser("agent", help="run the agent on one officer task")
    run.add_argument("task")
    run.add_argument("--now", help="ISO 8601 time with offset to treat as 'now'")
    sub.add_parser("demo", help="offline reconciliation example")
    args = ap.parse_args(argv)
    if args.cmd == "agent":
        return _agent(args.task, args.now)
    _demo()  # default keeps `python -m eventdesk` working offline (CI uses it)
    return 0


if __name__ == "__main__":
    sys.exit(main())
