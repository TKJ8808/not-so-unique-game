# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-8c1dcf213f810620f11c
"""Greedy pairwise covering-array generator (AETG-style), no external dependencies.

Every level of every factor appears together with every level of every other
factor at least once. The lower bound on rows is the product of the two
largest level counts.
"""
from __future__ import annotations

import itertools
import random


def pairwise(factors: dict[str, list], seed: int = 0, candidates: int = 60) -> list[dict]:
    names = list(factors)
    levels = [list(factors[n]) for n in names]
    uncovered = set()
    for i, j in itertools.combinations(range(len(names)), 2):
        for a in range(len(levels[i])):
            for b in range(len(levels[j])):
                uncovered.add((i, a, j, b))
    rng = random.Random(seed)
    rows = []
    while uncovered:
        best_row, best_gain = None, -1
        # seed each candidate with one uncovered pair so progress is guaranteed
        seeds = rng.sample(sorted(uncovered), min(candidates, len(uncovered)))
        for (i, a, j, b) in seeds:
            row = [None] * len(names)
            row[i], row[j] = a, b
            order = [k for k in range(len(names)) if row[k] is None]
            rng.shuffle(order)
            for k in order:
                best_lv, best_cnt = 0, -1
                for lv in range(len(levels[k])):
                    cnt = 0
                    for m in range(len(names)):
                        if row[m] is None or m == k:
                            continue
                        key = (m, row[m], k, lv) if m < k else (k, lv, m, row[m])
                        if key in uncovered:
                            cnt += 1
                    if cnt > best_cnt or (cnt == best_cnt and rng.random() < 0.5):
                        best_lv, best_cnt = lv, cnt
                row[k] = best_lv
            gain = sum(1 for x, y in itertools.combinations(range(len(names)), 2)
                       if (x, row[x], y, row[y]) in uncovered)
            if gain > best_gain:
                best_row, best_gain = row, gain
        for x, y in itertools.combinations(range(len(names)), 2):
            uncovered.discard((x, best_row[x], y, best_row[y]))
        rows.append({names[k]: levels[k][best_row[k]] for k in range(len(names))})
    return rows


def check_pairwise(rows: list[dict], factors: dict[str, list]) -> bool:
    names = list(factors)
    for x, y in itertools.combinations(names, 2):
        need = {(a, b) for a in factors[x] for b in factors[y]}
        have = {(r[x], r[y]) for r in rows}
        if need - have:
            return False
    return True
