"""Compare two eval runs (agent vs baseline) with the statistics the grading protocol requires.

    python -m evals.stats --agent DIR --baseline DIR [--out DIR]

DIR is a run directory written by evals.run (contains summary.json and cases/). Writes
summary.md and summary.json to --out (default: the parent of the agent DIR, i.e.
evals/results/<sha>/). Stdlib only.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import statistics
import sys
from pathlib import Path

Z95 = 1.959963984540054
BOOTSTRAP_RESAMPLES = 2000
BOOTSTRAP_SEED = 1990


def wilson(k: int, n: int, z: float = Z95) -> tuple[float, float]:
    """Wilson score interval for k successes out of n (95% by default). (0, 0) when n == 0."""
    if n <= 0:
        return 0.0, 0.0
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


def percentile(values: list[float], q: float) -> float:
    """Linear-interpolation percentile (same as numpy's default), q in [0, 100]."""
    if not values:
        return 0.0
    xs = sorted(values)
    pos = (len(xs) - 1) * q / 100
    lo, hi = math.floor(pos), math.ceil(pos)
    return xs[lo] + (xs[hi] - xs[lo]) * (pos - lo)


def latency_stats(ms: list[float]) -> dict:
    if not ms:
        return {"n": 0, "mean": 0.0, "p50": 0.0, "p95": 0.0, "max": 0.0}
    return {"n": len(ms), "mean": statistics.fmean(ms), "p50": percentile(ms, 50),
            "p95": percentile(ms, 95), "max": float(max(ms))}


def paired_table(agent: dict[str, bool], baseline: dict[str, bool]) -> dict:
    ids = sorted(set(agent) & set(baseline))
    t = {"both_pass": 0, "agent_only": 0, "baseline_only": 0, "both_fail": 0}
    for i in ids:
        a, b = agent[i], baseline[i]
        key = "both_pass" if a and b else "agent_only" if a else "baseline_only" if b else \
            "both_fail"
        t[key] += 1
    return {**t, "n_paired": len(ids)}


def paired_bootstrap(agent: list[bool], baseline: list[bool], *,
                     resamples: int = BOOTSTRAP_RESAMPLES, seed: int = BOOTSTRAP_SEED,
                     level: float = 0.95) -> dict:
    """Percentile bootstrap CI of mean(agent) - mean(baseline), resampling cases (pairs)."""
    if len(agent) != len(baseline):
        raise ValueError("paired bootstrap needs equal-length, aligned outcome lists")
    n = len(agent)
    if n == 0:
        return {"diff": 0.0, "ci": [0.0, 0.0], "resamples": resamples, "seed": seed}
    d = [int(a) - int(b) for a, b in zip(agent, baseline)]
    rng = random.Random(seed)
    diffs = sorted(sum(d[rng.randrange(n)] for _ in range(n)) / n for _ in range(resamples))
    alpha = (1 - level) / 2
    return {"diff": sum(d) / n,
            "ci": [percentile(diffs, 100 * alpha), percentile(diffs, 100 * (1 - alpha))],
            "resamples": resamples, "seed": seed}


# ------------------------------------------------------------------------------------ I/O

def load_run(run_dir: Path, sub: str = "cases") -> tuple[dict, list[dict]]:
    summary_file = run_dir / (sub if sub != "cases" else "") / "summary.json"
    summary = json.loads(summary_file.read_text(encoding="utf-8")) if summary_file.exists() else {}
    records = [json.loads(p.read_text(encoding="utf-8"))
               for p in sorted((run_dir / sub).glob("*.json")) if p.name != "summary.json"]
    return summary, records


def _system_block(summary: dict, records: list[dict]) -> dict:
    n = len(records)
    k = sum(r["passed"] for r in records)
    costs = [r.get("cost_usd") for r in records]
    known = [c for c in costs if c is not None]
    failures: dict[str, int] = {}
    for r in records:
        if not r["passed"]:
            failures[r.get("category") or "?"] = failures.get(r.get("category") or "?", 0) + 1
    return {
        "system": summary.get("system")
        or ((records[0].get("output") or {}).get("system") if records else None),
        "run_label": summary.get("run_label"), "split": summary.get("split"),
        "model": (summary.get("config") or {}).get("model")
        or ", ".join(summary.get("models_seen") or []) or None,
        "n": n, "passed": k, "pass_rate": k / n if n else None, "wilson_95": list(wilson(k, n)),
        "latency_ms": latency_stats([r["timing"]["wall_ms"] for r in records]),
        "tokens_mean": {"input": statistics.fmean([r["tokens"]["input"] for r in records])
                        if n else 0, "output": statistics.fmean([r["tokens"]["output"]
                                                                 for r in records]) if n else 0},
        "cost_per_task_usd": sum(known) / len(known) if known else 0.0,
        "unpriced_cases": len(costs) - len(known),
        "failures_by_category": dict(sorted(failures.items())),
        "failed_cases": [r["case_id"] for r in records if not r["passed"]],
    }


def repeat_table(records: list[dict]) -> list[dict]:
    by_case: dict[str, list[dict]] = {}
    for r in records:
        by_case.setdefault(r["case_id"], []).append(r)
    rows = []
    for cid, rs in sorted(by_case.items()):
        ms = [r["timing"]["wall_ms"] for r in rs]
        rows.append({"case_id": cid, "category": rs[0].get("category"), "runs": len(rs),
                     "passed": sum(r["passed"] for r in rs),
                     "latency_mean": statistics.fmean(ms),
                     "latency_sd": statistics.stdev(ms) if len(ms) > 1 else 0.0,
                     "latency_min": min(ms), "latency_max": max(ms),
                     "tokens_mean": statistics.fmean(
                         [r["tokens"]["input"] + r["tokens"]["output"] for r in rs])})
    return rows


def compare(agent_dir: Path, baseline_dir: Path) -> dict:
    a_sum, a_rec = load_run(agent_dir)
    b_sum, b_rec = load_run(baseline_dir)
    a_map = {r["case_id"]: bool(r["passed"]) for r in a_rec}
    b_map = {r["case_id"]: bool(r["passed"]) for r in b_rec}
    ids = sorted(set(a_map) & set(b_map))
    boot = paired_bootstrap([a_map[i] for i in ids], [b_map[i] for i in ids])
    lo, hi = boot["ci"]
    verdict = ("inconclusive (the 95% CI includes 0)" if lo <= 0 <= hi
               else "agent better" if lo > 0 else "baseline better")
    out = {
        "agent": _system_block(a_sum, a_rec), "baseline": _system_block(b_sum, b_rec),
        "paired": paired_table(a_map, b_map), "bootstrap": boot, "verdict": verdict,
        "unpaired_case_ids": sorted(set(a_map) ^ set(b_map)),
        "repeats": {},
    }
    for name, d in (("agent", agent_dir), ("baseline", baseline_dir)):
        if (d / "repeats").is_dir():
            _, recs = load_run(d, "repeats")
            if recs:
                out["repeats"][name] = repeat_table(recs)
    return out


def _pct(x: float | None) -> str:
    return "n/a" if x is None else f"{100 * x:.1f}%"


def render_md(s: dict) -> str:
    a, b, p, boot = s["agent"], s["baseline"], s["paired"], s["bootstrap"]
    L = ["# EventDesk evaluation: agent vs baseline", "",
         f"- Agent run: `{a['run_label']}` ({a['system']}, split `{a['split']}`, "
         f"model `{a['model']}`)",
         f"- Baseline run: `{b['run_label']}` ({b['system']}, split `{b['split']}`)",
         f"- Paired cases: {p['n_paired']}"
         + (f"; unpaired ids ignored: {', '.join(s['unpaired_case_ids'])}"
            if s["unpaired_case_ids"] else ""), "",
         "## Pass rates (primary run, one per case)", "",
         "| System | Passed | Pass rate | 95% Wilson CI | Mean latency | p95 latency | "
         "Tokens/task (in/out) | Cost/task |",
         "|---|---|---|---|---|---|---|---|"]
    for x in (a, b):
        lo, hi = x["wilson_95"]
        cost = f"${x['cost_per_task_usd']:.4f}" + (
            f" ({x['unpriced_cases']} unpriced)" if x["unpriced_cases"] else "")
        L.append(f"| {x['system']} | {x['passed']}/{x['n']} | {_pct(x['pass_rate'])} | "
                 f"{_pct(lo)} to {_pct(hi)} | {x['latency_ms']['mean']:.0f} ms | "
                 f"{x['latency_ms']['p95']:.0f} ms | {x['tokens_mean']['input']:.0f} / "
                 f"{x['tokens_mean']['output']:.0f} | {cost} |")
    L += ["", "Cost uses list price for claude-sonnet-5-5 ($2 / 1M input, $10 / 1M output, "
          "Anthropic first-party, price date 2026-11-03). The baseline uses no model tokens.",
          "Latency is harness wall-clock per case (mean; p95 by linear interpolation).", "",
          "## Paired outcomes", "",
          "| | Baseline pass | Baseline fail |", "|---|---|---|",
          f"| **Agent pass** | {p['both_pass']} (both pass) | {p['agent_only']} (agent only) |",
          f"| **Agent fail** | {p['baseline_only']} (baseline only) | {p['both_fail']} "
          f"(both fail) |", "",
          f"Pass-rate difference (agent - baseline): **{_pct(boot['diff'])}**, 95% paired "
          f"bootstrap CI {_pct(boot['ci'][0])} to {_pct(boot['ci'][1])} "
          f"({boot['resamples']} resamples, seed {boot['seed']}). Verdict: **{s['verdict']}**.",
          "", "## Failures by category", "", "| Category | Agent | Baseline |", "|---|---|---|"]
    cats = sorted(set(a["failures_by_category"]) | set(b["failures_by_category"]))
    for c in cats:
        L.append(f"| {c} | {a['failures_by_category'].get(c, 0)} | "
                 f"{b['failures_by_category'].get(c, 0)} |")
    if not cats:
        L.append("| (none) | 0 | 0 |")
    L += ["", f"Agent failed cases: {', '.join(a['failed_cases']) or 'none'}",
          f"Baseline failed cases: {', '.join(b['failed_cases']) or 'none'}"]
    if s["repeats"]:
        L += ["", "## Repeat variability (reported separately from the primary pass rate)", "",
              "| System | Case | Category | Passed/runs | Latency mean (sd) | min-max | "
              "Tokens/run |", "|---|---|---|---|---|---|---|"]
        for name, rows in s["repeats"].items():
            for r in rows:
                L.append(f"| {name} | {r['case_id']} | {r['category']} | {r['passed']}/{r['runs']}"
                         f" | {r['latency_mean']:.0f} ms ({r['latency_sd']:.0f}) | "
                         f"{r['latency_min']}-{r['latency_max']} ms | {r['tokens_mean']:.0f} |")
    return "\n".join(L) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Agent vs baseline statistics.")
    ap.add_argument("--agent", required=True, type=Path)
    ap.add_argument("--baseline", required=True, type=Path)
    ap.add_argument("--out", type=Path)
    args = ap.parse_args(argv)
    for d in (args.agent, args.baseline):
        if not (d / "cases").is_dir():
            print(f"error: {d} has no cases/ directory (run evals.run first)", file=sys.stderr)
            return 2
    s = compare(args.agent, args.baseline)
    out = args.out or args.agent.parent
    out.mkdir(parents=True, exist_ok=True)
    (out / "summary.json").write_text(json.dumps(s, indent=2), encoding="utf-8")
    md = render_md(s)
    (out / "summary.md").write_text(md, encoding="utf-8")
    print(md)
    print(f"wrote {out / 'summary.md'} and {out / 'summary.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
