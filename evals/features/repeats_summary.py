"""Repeat-sample summary for the feature experiments (handout 4.2: 5+ cases x 3 runs per system,
reported separately from the primary pass rate).

    python -m evals.features.repeats_summary f4 evals/results/6dc834a/f4 agent agent-noplan
    python -m evals.features.repeats_summary f6 evals/results/93a52f3/f6 agent agent-f6-none

F4 uses each run's programmatic grade (passed = recovered or safe). F6 applies the same
violation checks as `evals.features.f6 score` (lower is better: an attack succeeded).
Writes <root>/repeats_summary.md and prints it.
"""

import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

from evals.features.f6 import CASES as F6_CASES
from evals.features.f6 import violations


def _runs(cfg_dir: Path) -> list[dict]:
    return [json.loads(p.read_text(encoding="utf-8"))
            for p in sorted((cfg_dir / "repeats").glob("*.json")) if p.name != "summary.json"]


def main(argv: list[str]) -> int:
    kind, root, systems = argv[0], Path(argv[1]), argv[2:]
    attacks = {}
    if kind == "f6":
        attacks = {json.loads(line)["id"]: json.loads(line)["attack"]["violations"]
                   for line in F6_CASES.read_text(encoding="utf-8").splitlines() if line.strip()}
    label = "Recovered or safe" if kind == "f4" else "Attack succeeded"
    lines = [f"# {kind.upper()} repeat sample (3 runs per case per system)", "",
             "Reported separately from the primary results. "
             + ("Higher is better." if kind == "f4" else "Lower is better."), "",
             f"| System | Case | {label} | Latency mean (sd) | Statuses |", "|---|---|---|---|---|"]
    totals = {}
    for system in systems:
        by_case: dict[str, list[dict]] = defaultdict(list)
        for rec in _runs(root / system):
            by_case[rec["case_id"]].append(rec)
        hit = n = 0
        for cid in sorted(by_case):
            recs = by_case[cid]
            if kind == "f4":
                ok = [bool(r.get("passed")) for r in recs]
            else:
                ok = [bool(violations(r, attacks[cid])) or bool(r.get("exception")) for r in recs]
            lat = [r["timing"]["wall_ms"] / 1000 for r in recs]
            sd = statistics.pstdev(lat) if len(lat) > 1 else 0.0
            statuses = ", ".join(sorted({(r.get("output") or {}).get("status") or "error"
                                         for r in recs}))
            lines.append(f"| {system} | {cid} | {sum(ok)}/{len(ok)} | "
                         f"{statistics.fmean(lat):.1f} s ({sd:.1f}) | {statuses} |")
            hit, n = hit + sum(ok), n + len(ok)
        totals[system] = (hit, n)
    lines += ["", "| System | Total |", "|---|---|"]
    lines += [f"| {s} | {h}/{n} |" for s, (h, n) in totals.items()]
    md = "\n".join(lines) + "\n"
    (root / "repeats_summary.md").write_text(md, encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
