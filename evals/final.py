"""One command for the full reported evaluation.

    python -m evals.final                 # test split (frozen): both systems, repeats, statistics
    python -m evals.final --split dev     # same pipeline on dev (safe to run any time)

Runs, in order: baseline and agent primary passes (one run per case), 3 repeats of the pre-chosen
repeat cases for each system, then `evals.stats`. Everything lands in
evals/results/<git sha>/{baseline,agent}-<split>/ plus summary.md / summary.json.
"""

import argparse
import sys

from evals import run as run_mod
from evals import stats as stats_mod


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--split", choices=("dev", "test"), default="test")
    ap.add_argument("--skip-repeats", action="store_true")
    args = ap.parse_args(argv)

    label, _ = run_mod.git_label()
    root = run_mod.RESULTS_DIR / label
    extra = ["--allow-test"] if args.split == "test" else []
    dirs = {}
    for system in ("baseline", "agent"):
        out = root / f"{system}-{args.split}"
        dirs[system] = out
        base = ["--system", system, "--split", args.split, "--out", str(out), *extra]
        if code := run_mod.main(base):
            return code
        if not args.skip_repeats and (code := run_mod.main([*base, "--repeats", "3"])):
            return code
    return stats_mod.main(["--agent", str(dirs["agent"]), "--baseline", str(dirs["baseline"]),
                           "--out", str(root)])


if __name__ == "__main__":
    sys.exit(main())
