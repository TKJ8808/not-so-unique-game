# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-52d74220eeb7c9a59fb6
"""Statistics helpers: confidence intervals, multiple-comparison correction, OPE."""
from __future__ import annotations

import math
import random


def mean(xs):
    xs = [x for x in xs if x is not None and not (isinstance(x, float) and math.isnan(x))]
    return sum(xs) / len(xs) if xs else float("nan")


def t_ci(xs, z: float = 1.96):
    """Normal-approximation 95% CI of the mean (careers are the independent units)."""
    xs = [x for x in xs if x is not None and not math.isnan(x)]
    n = len(xs)
    if n < 2:
        m = xs[0] if xs else float("nan")
        return m, m, m
    m = sum(xs) / n
    sd = math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1))
    h = z * sd / math.sqrt(n)
    return m, m - h, m + h


def wilson(k: int, n: int, z: float = 1.96):
    if n == 0:
        return float("nan"), float("nan"), float("nan")
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return p, c - h, c + h


def bootstrap_diff(a, b, iters: int = 4000, seed: int = 0):
    """Bootstrap mean difference a - b with 95% CI and a two-sided p-value."""
    rng = random.Random(seed)
    a = [x for x in a if not math.isnan(x)]
    b = [x for x in b if not math.isnan(x)]
    if len(a) < 2 or len(b) < 2:
        return float("nan"), float("nan"), float("nan"), float("nan")
    obs = mean(a) - mean(b)
    diffs = []
    for _ in range(iters):
        sa = [a[rng.randrange(len(a))] for _ in a]
        sb = [b[rng.randrange(len(b))] for _ in b]
        diffs.append(mean(sa) - mean(sb))
    diffs.sort()
    lo, hi = diffs[int(0.025 * iters)], diffs[int(0.975 * iters) - 1]
    p = 2 * min(sum(1 for d in diffs if d <= 0) / iters, sum(1 for d in diffs if d >= 0) / iters)
    return obs, lo, hi, min(1.0, p)


def holm(pvals: dict) -> dict:
    """Holm step-down adjusted p-values."""
    items = sorted(pvals.items(), key=lambda kv: kv[1])
    m = len(items)
    adj, running = {}, 0.0
    for i, (k, p) in enumerate(items):
        running = max(running, min(1.0, (m - i) * p))
        adj[k] = running
    return adj


def ips_snips(rows, target_prob):
    """Off-policy value of a target policy from logged rows (reward, propensity, context).

    target_prob(row) returns the target policy's probability of the logged action.
    """
    num = den = 0.0
    n = 0
    for r in rows:
        if r["propensity"] <= 0:
            continue
        w = target_prob(r) / r["propensity"]
        num += w * r["reward"]
        den += w
        n += 1
    if n == 0:
        return float("nan"), float("nan")
    return num / n, (num / den if den > 0 else float("nan"))
