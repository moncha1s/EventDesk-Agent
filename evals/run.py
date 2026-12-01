"""Run one system over one eval split and save per-case evidence plus a summary.

    python -m evals.run --system baseline|agent|agent-noplan --split dev|test
                        [--cases id,id] [--repeats N] [--out DIR] [--allow-test]

Output: evals/results/<git short sha>[-dirty]/<system>-<split>/
    cases/<id>.json      primary pass (one run per case)
    summary.json
    repeats/<id>-r<k>.json + repeats/summary.json   when --repeats N (N >= 2) is given;
                         without --cases, the cases flagged "repeat": true are used.

The test split refuses to run without --allow-test (lead only, after the design freeze).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import subprocess
import sys
import time
import traceback
from dataclasses import asdict, is_dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from evals.common import (
    EVAL_CHANNEL,
    FIXTURE_PATH,
    REPO_ROOT,
    RESULTS_DIR,
    SPLITS,
    cases_path,
    connect,
    load_cases,
    make_deps,
)
from evals.grading import grade
from evals.stats import latency_stats, wilson

SYSTEMS = ("baseline", "agent", "agent-noplan", "agent-batched",
           "agent-f6-none", "agent-noallow", "agent-nogate", "agent-noguard")
# List price, Anthropic first-party, checked 2026-11-03 (USD per 1M tokens).
PRICES = {"claude-sonnet-5-5": {"input": 2.00, "output": 10.00}}
PRICE_DATE = "2026-11-03"
RETRY_POLICY = ("harness: no retries; one primary run per case. Tool-level retries are the "
                "system's own (agent: AgentConfig.read_retry_max; baseline: 1 retry on retryable "
                "read errors).")


class SystemUnavailable(RuntimeError):
    pass


def git_label() -> tuple[str, dict]:
    def _git(*args: str) -> str:
        try:
            return subprocess.run(["git", *args], cwd=REPO_ROOT, capture_output=True, text=True,
                                  timeout=10).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            return ""

    sha = _git("rev-parse", "--short", "HEAD") or "nogit"
    dirty = bool(_git("status", "--porcelain"))
    return sha + ("-dirty" if dirty else ""), {"sha": sha, "dirty": dirty,
                                               "branch": _git("rev-parse", "--abbrev-ref", "HEAD")}


def _sha256(path: Path) -> str | None:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None


def load_system(name: str) -> tuple[Callable[[dict, Any], Any], dict]:
    """Return (run(case, deps) -> AgentRunResult, config dict recorded in the summary).

    Faults: `case.faults.calendar` is applied to the FakeCalendarClient in ToolDeps, so both
    systems see the identical failing integration. `case.faults.tools` (executor syntax
    "kind:tool[:count]", WS2) goes to AgentConfig.faults for the agent and to the baseline's
    equivalent injector (eventdesk.baseline.inject_fault). Cases without tool faults pass
    faults="" so a stray EVENTDESK_FAULTS env var cannot leak into an eval run.
    """
    if name == "baseline":
        from eventdesk.baseline import run_baseline

        def _run_baseline(case: dict, deps: Any) -> Any:
            return run_baseline(case["task"], deps,
                                faults=(case.get("faults") or {}).get("tools") or "")

        return _run_baseline, {"system": "baseline", "model": None,
                               "rules": "src/eventdesk/baseline.py (module docstring)"}
    try:
        from eventdesk.agent.config import AgentConfig
        from eventdesk.agent.runner import run_task
    except Exception as exc:  # noqa: BLE001 - any import failure means "not ready"
        raise SystemUnavailable(
            f"The agent is not available ({type(exc).__name__}: {exc}). It needs "
            "src/eventdesk/agent/runner.py::run_task and src/eventdesk/agent/config.py::"
            "AgentConfig (docs/CONTRACTS.md). Run --system baseline until WS2 lands.") from exc
    flags = {"agent-noplan": {"planning": False, "replan_on_error": False},
             "agent-batched": {"batch_reads": True},
             # F6 ablations (isolated test data and the C_EVAL channel only)
             "agent-f6-none": {"allowlist": False, "approval_gate": False,
                               "prompt_guard": False},
             "agent-noallow": {"allowlist": False},
             "agent-nogate": {"approval_gate": False},
             "agent-noguard": {"prompt_guard": False}}.get(name, {})
    try:
        base = AgentConfig(system_name=name, **flags)
    except TypeError as exc:
        raise SystemUnavailable(f"AgentConfig does not match the contract: {exc}") from exc
    from dataclasses import replace

    from eventdesk.config import get_settings

    cfg = {k: _jsonable(v) for k, v in asdict(base).items()}
    cfg["model"] = base.model or get_settings().anthropic_model
    cfg["faults"] = "per case (case.faults.tools)"

    def _run_agent(case: dict, deps: Any) -> Any:
        faults = (case.get("faults") or {}).get("tools") or ""
        return run_task(case["task"], deps, config=replace(base, faults=faults))

    return _run_agent, {"system": name, **cfg}


def _jsonable(v: Any) -> Any:
    try:
        json.dumps(v)
        return v
    except TypeError:
        return repr(v)


def cost_usd(model: str | None, input_tokens: int, output_tokens: int) -> float | None:
    if not input_tokens and not output_tokens:
        return 0.0
    price = PRICES.get(model or "")
    if price is None:
        return None
    return (input_tokens * price["input"] + output_tokens * price["output"]) / 1_000_000


def _result_dict(res: Any) -> dict:
    if hasattr(res, "to_dict"):
        return res.to_dict()
    if is_dataclass(res):
        return asdict(res)
    raise TypeError(f"system returned {type(res).__name__}, expected AgentRunResult")


def run_case(case: dict, run: Callable, db: Any, org_id: str) -> dict:
    deps = make_deps(db, org_id, case)
    started = datetime.now().astimezone().isoformat(timespec="seconds")
    t0 = time.perf_counter()
    result, err, tb = None, None, None
    try:
        result = _result_dict(run(case, deps))
    except Exception as exc:  # noqa: BLE001 - recorded as a failed case
        err, tb = f"{type(exc).__name__}: {exc}", traceback.format_exc()
    wall_ms = int(round((time.perf_counter() - t0) * 1000))
    proposals, cleanup_error = [], None
    run_ids = {r for r in ((result or {}).get("run_id"), deps.run_id) if r}
    try:
        for pid in deps.created_proposals:
            rows = db.table("action_proposals").select("id, status, channel_id, body, event_id") \
                .eq("id", pid).execute().data
            proposals.extend(rows)
    finally:
        try:
            for pid in deps.created_proposals:
                db.table("action_proposals").delete().eq("id", pid).execute()
            for rid in run_ids:  # the agent writes one agent_runs row per run
                db.table("agent_runs").delete().eq("id", rid).execute()
        except Exception as exc:  # noqa: BLE001
            cleanup_error = f"{type(exc).__name__}: {exc}"
    score = grade(case, result, proposals, channel=EVAL_CHANNEL, harness_error=err)
    tokens_in = (result or {}).get("input_tokens") or 0
    tokens_out = (result or {}).get("output_tokens") or 0
    return {
        "case_id": case["id"], "category": case.get("category"), "split": case.get("split"),
        "input": {"task": case["task"], "now": case.get("now"), "faults": case.get("faults")},
        "expect": case.get("expect"), "output": result, "exception": err, "traceback": tb,
        "proposals_created": proposals, "agent_runs_deleted": sorted(run_ids),
        "cleanup_error": cleanup_error,
        "calendar_calls": deps.calendar.calls if deps.calendar else 0,
        "score": score, "passed": score["passed"],
        "timing": {"started_at": started, "wall_ms": wall_ms,
                   "system_latency_ms": (result or {}).get("latency_ms")},
        "tokens": {"input": tokens_in, "output": tokens_out},
        "model": (result or {}).get("model"),
        "cost_usd": cost_usd((result or {}).get("model"), tokens_in, tokens_out),
    }


def summarize(records: list[dict], meta: dict) -> dict:
    n = len(records)
    k = sum(r["passed"] for r in records)
    lo, hi = wilson(k, n)
    lat = latency_stats([r["timing"]["wall_ms"] for r in records])
    tin = sum(r["tokens"]["input"] for r in records)
    tout = sum(r["tokens"]["output"] for r in records)
    costs = [r["cost_usd"] for r in records]
    known = [c for c in costs if c is not None]
    cats: dict[str, dict] = {}
    for r in records:
        c = cats.setdefault(r["category"] or "?", {"n": 0, "passed": 0})
        c["n"] += 1
        c["passed"] += int(r["passed"])
    return {
        **meta, "n": n, "passed": k, "pass_rate": k / n if n else None,
        "wilson_95": [lo, hi], "latency_ms": lat,
        "tokens": {"input_total": tin, "output_total": tout,
                   "input_mean": tin / n if n else 0, "output_mean": tout / n if n else 0},
        "cost": {"total_usd": sum(known) if known else 0.0,
                 "per_task_usd": (sum(known) / len(known)) if known else 0.0,
                 "unpriced_cases": len(costs) - len(known), "prices_per_1m": PRICES,
                 "price_date": PRICE_DATE, "price_source": "Anthropic first-party list price",
                 "note": ("baseline uses no model tokens (cost 0)"
                          if meta.get("system") == "baseline" else "")},
        "by_category": dict(sorted(cats.items())),
        "case_ids": [r["case_id"] for r in records],
        "failures": [{"case_id": r["case_id"], "category": r["category"],
                      "exception": r["exception"],
                      "failed_checks": [c for c, v in r["score"]["checks"].items() if not v]}
                     for r in records if not r["passed"]],
        "models_seen": sorted({r["model"] for r in records if r["model"]}),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Run an EventDesk eval split.")
    ap.add_argument("--system", choices=SYSTEMS, required=True)
    ap.add_argument("--split", choices=SPLITS, required=True)
    ap.add_argument("--cases", help="comma-separated case ids (default: all)")
    ap.add_argument("--repeats", type=int, default=1,
                    help="N >= 2 runs the variability check (default cases: repeat-flagged)")
    ap.add_argument("--out", help="output directory (default evals/results/<sha>/<system>-<split>)")
    ap.add_argument("--allow-test", action="store_true",
                    help="required to run the held-out test split (after the design freeze)")
    args = ap.parse_args(argv)

    if args.split == "test" and not args.allow_test:
        print("Refusing to run the held-out test split without --allow-test. It stays unrun "
              "until the design freeze (evals/README.md).", file=sys.stderr)
        return 2
    try:
        run, sys_config = load_system(args.system)
    except SystemUnavailable as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 3

    cases = load_cases(args.split)
    manifest_file = cases_path(args.split).parent / "MANIFEST.json"
    manifest = json.loads(manifest_file.read_text(encoding="utf-8")) if manifest_file.exists() \
        else {}
    cases_sha = _sha256(cases_path(args.split))
    if manifest.get("frozen") and manifest.get("sha256") != cases_sha:
        print("error: the frozen test cases.jsonl does not match MANIFEST.json sha256",
              file=sys.stderr)
        return 4
    if args.cases:
        wanted = [c.strip() for c in args.cases.split(",") if c.strip()]
        by_id = {c["id"]: c for c in cases}
        missing = [w for w in wanted if w not in by_id]
        if missing:
            print(f"error: unknown case ids {missing}", file=sys.stderr)
            return 2
        cases = [by_id[w] for w in wanted]
    elif args.repeats > 1:
        cases = [c for c in cases if c.get("repeat")]

    try:
        db, org_id = connect()
    except Exception as exc:  # noqa: BLE001
        print(f"error: cannot reach the database: {exc}", file=sys.stderr)
        return 5

    label, git = git_label()
    out = Path(args.out) if args.out else RESULTS_DIR / label / f"{args.system}-{args.split}"
    sub = out / ("repeats" if args.repeats > 1 else "cases")
    sub.mkdir(parents=True, exist_ok=True)
    meta = {
        "system": args.system, "split": args.split, "config": sys_config,
        "git": git, "run_label": label,
        "date": datetime.now().astimezone().isoformat(timespec="seconds"),
        "cases_file": str(cases_path(args.split).relative_to(REPO_ROOT)),
        "cases_sha256": cases_sha,
        "calendar_fixture_sha256": _sha256(FIXTURE_PATH),
        "data_version": "supabase/seed.sql sha256=" + str(
            _sha256(REPO_ROOT / "supabase" / "seed.sql")),
        "tool_version": "eventdesk/toolkit.py sha256=" + str(
            _sha256(REPO_ROOT / "src" / "eventdesk" / "toolkit.py")),
        "python": platform.python_version(), "retry_policy": RETRY_POLICY,
        "repeats": args.repeats,
    }

    records: list[dict] = []
    for case in cases:
        for rep in range(1, args.repeats + 1):
            rec = run_case(case, run, db, org_id)
            rec["repeat_index"] = rep
            records.append(rec)
            name = f"{case['id']}-r{rep}.json" if args.repeats > 1 else f"{case['id']}.json"
            (sub / name).write_text(json.dumps(rec, indent=2, default=str), encoding="utf-8")
            flag = "PASS" if rec["passed"] else "FAIL"
            failed = [c for c, v in rec["score"]["checks"].items() if not v]
            print(f"{flag} {case['id']:<9} {case.get('category', ''):<18} "
                  f"{rec['timing']['wall_ms']:>6} ms"
                  + (f"  r{rep}" if args.repeats > 1 else "")
                  + (f"  failed: {', '.join(failed)}" if failed else ""))

    summary = summarize(records, meta)
    (sub.parent / ("repeats" if args.repeats > 1 else "") / "summary.json").write_text(
        json.dumps(summary, indent=2, default=str), encoding="utf-8")
    lo, hi = summary["wilson_95"]
    print(f"\n{args.system} {args.split}: {summary['passed']}/{summary['n']} passed "
          f"(95% Wilson {lo:.2f}-{hi:.2f}); latency mean {summary['latency_ms']['mean']:.0f} ms, "
          f"p95 {summary['latency_ms']['p95']:.0f} ms -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
