# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-5bf8df4510a22425bf44
import math

from tools.experiments.covering import check_pairwise, pairwise
from tools.experiments.stats import bootstrap_diff, holm, ips_snips, t_ci, wilson


def test_covering_array_covers_all_pairs():
    f = {"a": [1, 2, 3], "b": ["x", "y"], "c": [0, 1, 2, 3], "d": [True, False]}
    rows = pairwise(f, seed=1)
    assert check_pairwise(rows, f)
    assert len(rows) >= 12  # lower bound: 3 x 4


def test_holm_monotone():
    adj = holm({"a": 0.01, "b": 0.04, "c": 0.03})
    assert adj["a"] == 0.03
    assert adj["c"] == 0.06 and adj["b"] == 0.06


def test_ci_and_wilson():
    m, lo, hi = t_ci([1.0, 2.0, 3.0, 4.0])
    assert lo < m < hi and m == 2.5
    p, lo, hi = wilson(5, 10)
    assert lo < 0.5 < hi


def test_bootstrap_detects_difference():
    a = [1.0 + 0.01 * i for i in range(50)]
    b = [0.0 + 0.01 * i for i in range(50)]
    d, lo, hi, p = bootstrap_diff(a, b, iters=500)
    assert lo > 0.5 and p < 0.01


def test_ips_snips_uniform_logging():
    rows = [{"reward": 1.0 if i % 2 == 0 else 0.0, "propensity": 0.5, "a": i % 2} for i in range(100)]
    ips, snips = ips_snips(rows, lambda r: 1.0 if r["a"] == 0 else 0.0)
    assert math.isclose(ips, 1.0) and math.isclose(snips, 1.0)
