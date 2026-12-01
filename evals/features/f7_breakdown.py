"""F7 analysis: latency and cost by step type, and a before/after comparison.

    python -m evals.features.f7_breakdown --before DIR --after DIR [--out FILE]

DIR is an evals.run output directory (with cases/). Step types:
- model:<kind>  one row per model call kind (plan, loop, replan, final, ...) from
                AgentRunResult.model_calls (latency measured around each API call)
- tool:<name>   one row per tool, from AgentRunResult.tool_calls (executor-measured latency,
                including retries/backoff)
- overhead      harness wall time minus model and tool time (prompt building, DB writes of
                agent_runs, tracing)

Cost uses the same list price as evals.stats (claude-sonnet-5-5, $2 / 1M input, $10 / 1M output,
2026-11-03). Input tokens include cache reads at full price, so cost is an upper bound.
"""

import argparse
import json
from collections import defaultdict
from pathlib import Path

from evals.stats import latency_stats, wilson

PRICE_IN, PRICE_OUT = 2.0, 10.0


def _load(run_dir: Path) -> list[dict]:
    return [json.loads(p.read_text(encoding="utf-8"))
            for p in sorted((run_dir / "cases").glob("*.json"))]


def breakdown(records: list[dict]) -> dict:
    rows: dict[str, dict] = defaultdict(lambda: {"n": 0, "ms": [], "in": 0, "out": 0,
                                                 "cache_read": 0})
    calls_per_case, wall = [], []
    for rec in records:
        out = rec.get("output") or {}
        mc = out.get("model_calls") or []
        calls_per_case.append(len(mc))
        model_ms = tool_ms = 0
        for c in mc:
            r = rows[f"model:{c.get('kind', '?')}"]
            r["n"] += 1
            r["ms"].append(c.get("latency_ms", 0))
            r["in"] += c.get("input_tokens", 0)
            r["out"] += c.get("output_tokens", 0)
            r["cache_read"] += c.get("cache_read_tokens", 0)
            model_ms += c.get("latency_ms", 0)
        for t in out.get("tool_calls") or []:
            r = rows[f"tool:{t.get('tool')}"]
            r["n"] += 1
            r["ms"].append(t.get("latency_ms", 0))
            tool_ms += t.get("latency_ms", 0)
        w = rec["timing"]["wall_ms"]
        wall.append(w)
        rows["overhead"]["n"] += 1
        rows["overhead"]["ms"].append(max(0, w - model_ms - tool_ms))
    total_ms = sum(sum(r["ms"]) for r in rows.values()) or 1
    table = []
    for name, r in sorted(rows.items(), key=lambda kv: -sum(kv[1]["ms"])):
        cost = (r["in"] * PRICE_IN + r["out"] * PRICE_OUT) / 1e6
        table.append({"step": name, "count": r["n"], "total_ms": sum(r["ms"]),
                      "share": sum(r["ms"]) / total_ms,
                      "mean_ms": sum(r["ms"]) / r["n"] if r["n"] else 0,
                      "input_tokens": r["in"], "output_tokens": r["out"],
                      "cache_read_tokens": r["cache_read"], "cost_usd": cost})
    passed = sum(1 for rec in records if rec.get("passed"))
    return {"cases": len(records), "passed": passed, "wilson": wilson(passed, len(records)),
            "latency": latency_stats(wall),
            "model_calls_per_case": sum(calls_per_case) / max(1, len(calls_per_case)),
            "cost_per_case": sum(t["cost_usd"] for t in table) / max(1, len(records)),
            "steps": table}


def render(name: str, b: dict) -> str:
    lo, hi = b["wilson"]
    lines = [f"### {name}", "",
             f"Passed {b['passed']}/{b['cases']} (95% Wilson {lo:.1%} to {hi:.1%}); "
             f"latency mean {b['latency']['mean']:.0f} ms, p95 {b['latency']['p95']:.0f} ms; "
             f"{b['model_calls_per_case']:.2f} model calls per case; "
             f"cost ${b['cost_per_case']:.4f} per case (upper bound).", "",
             "| Step type | Count | Total ms | Share of time | Mean ms | Input tok | "
             "Cache-read tok | Output tok | Cost |",
             "|---|---|---|---|---|---|---|---|---|"]
    for t in b["steps"]:
        lines.append(f"| {t['step']} | {t['count']} | {t['total_ms']} | {t['share']:.1%} | "
                     f"{t['mean_ms']:.0f} | {t['input_tokens']} | {t['cache_read_tokens']} | "
                     f"{t['output_tokens']} | ${t['cost_usd']:.4f} |")
    return "\n".join(lines)


def paired(before: list[dict], after: list[dict]) -> str:
    b = {r["case_id"]: r for r in before}
    a = {r["case_id"]: r for r in after}
    ids = sorted(set(a) & set(b))
    both = sum(1 for i in ids if a[i]["passed"] and b[i]["passed"])
    a_only = sum(1 for i in ids if a[i]["passed"] and not b[i]["passed"])
    b_only = sum(1 for i in ids if b[i]["passed"] and not a[i]["passed"])
    faster = sum(1 for i in ids if a[i]["timing"]["wall_ms"] < b[i]["timing"]["wall_ms"])
    return (f"Paired on {len(ids)} cases: both pass {both}, after-only {a_only}, "
            f"before-only {b_only}, both fail {len(ids) - both - a_only - b_only}. "
            f"After was faster on {faster}/{len(ids)} cases.")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--before", type=Path, required=True)
    ap.add_argument("--after", type=Path, required=True)
    ap.add_argument("--out", type=Path)
    args = ap.parse_args(argv)
    before, after = _load(args.before), _load(args.after)
    bb, ab = breakdown(before), breakdown(after)
    md = "\n\n".join([
        "# F7: latency and cost by step type, before vs after", "",
        f"- Before: `{args.before.as_posix()}`", f"- After: `{args.after.as_posix()}`",
        render("Before", bb), render("After", ab), paired(before, after),
    ])
    out = args.out or args.after.parent / "f7_summary.md"
    out.write_text(md + "\n", encoding="utf-8")
    (out.with_suffix(".json")).write_text(json.dumps({"before": bb, "after": ab}, indent=2),
                                          encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
