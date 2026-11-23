import math

import pytest

from evals.stats import latency_stats, paired_bootstrap, paired_table, percentile, wilson


@pytest.mark.parametrize("k,n,lo,hi", [
    (5, 10, 0.2366, 0.7634),     # textbook value
    (0, 10, 0.0, 0.2775),
    (10, 10, 0.7225, 1.0),
    (81, 263, 0.2553, 0.3662),   # Wikipedia "Wilson score interval" worked example
    (12, 12, 0.7575, 1.0),
])
def test_wilson_known_values(k, n, lo, hi):
    got_lo, got_hi = wilson(k, n)
    assert got_lo == pytest.approx(lo, abs=5e-4)
    assert got_hi == pytest.approx(hi, abs=5e-4)


def test_wilson_empty():
    assert wilson(0, 0) == (0.0, 0.0)


def test_percentile_matches_numpy_linear():
    xs = [10, 20, 30, 40, 50]
    assert percentile(xs, 50) == 30
    assert percentile(xs, 95) == pytest.approx(48.0)
    assert latency_stats([100.0])["p95"] == 100.0


def test_paired_table():
    a = {"c1": True, "c2": True, "c3": False, "c4": False, "x": True}
    b = {"c1": True, "c2": False, "c3": True, "c4": False}
    assert paired_table(a, b) == {"both_pass": 1, "agent_only": 1, "baseline_only": 1,
                                  "both_fail": 1, "n_paired": 4}


def test_bootstrap_degenerate_cases():
    same = paired_bootstrap([True, False] * 10, [True, False] * 10)
    assert same["diff"] == 0 and same["ci"] == [0.0, 0.0]
    allwin = paired_bootstrap([True] * 15, [False] * 15)
    assert allwin["diff"] == 1 and allwin["ci"] == [1.0, 1.0]


def test_bootstrap_is_seeded_and_close_to_normal_approximation():
    # 30 pairs: 12 agent-only wins, 3 baseline-only, 15 ties -> diff = 0.3
    a = [True] * 12 + [False] * 3 + [True] * 8 + [False] * 7
    b = [False] * 12 + [True] * 3 + [True] * 8 + [False] * 7
    r1, r2 = paired_bootstrap(a, b), paired_bootstrap(a, b)
    assert r1 == r2 and r1["resamples"] == 2000 and r1["seed"] == 1990
    assert r1["diff"] == pytest.approx(0.3)
    d = [int(x) - int(y) for x, y in zip(a, b)]
    mean = sum(d) / len(d)
    se = math.sqrt(sum((x - mean) ** 2 for x in d) / len(d) / len(d))
    lo, hi = r1["ci"]
    assert lo < 0.3 < hi
    assert lo == pytest.approx(mean - 1.96 * se, abs=0.05)
    assert hi == pytest.approx(mean + 1.96 * se, abs=0.05)
    assert lo > 0  # clearly better -> not inconclusive


def test_bootstrap_requires_aligned_lists():
    with pytest.raises(ValueError):
        paired_bootstrap([True], [True, False])
