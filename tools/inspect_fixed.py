# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-a41962261cf7c39c0249
"""Inspect the fixed-plan sweep: match advantage, combat volume and outcomes per plan.

    python -m tools.inspect_fixed
"""
import sqlite3
import statistics
from collections import defaultdict

from tools.experiments.db import DB_PATH


def main():
    con = sqlite3.connect(DB_PATH)
    q = ("SELECT r.cell, m.match_adv, m.dealt, m.taken, m.outcome, m.duration FROM matches m JOIN runs r ON r.id=m.run_id "
         "JOIN experiments e ON e.id=r.experiment_id WHERE e.name='fixed_sweep'")
    by = defaultdict(list)
    for cell, adv, dealt, taken, outcome, dur in con.execute(q):
        by[cell.split("|")[0]].append((adv, dealt, taken, outcome, dur))
    print("plan               n   adv   in_band  no_combat  dealt  taken  win  loss  timeout  dur")
    for plan, rows in sorted(by.items()):
        n = len(rows)
        print(f"{plan:<17} {n:4d} {statistics.mean(r[0] for r in rows):.3f} "
              f"{sum(1 for r in rows if 0.4 <= r[0] <= 0.5) / n:.3f}   "
              f"{sum(1 for r in rows if r[1] + r[2] == 0) / n:.3f}     "
              f"{statistics.mean(r[1] for r in rows):5.0f} {statistics.mean(r[2] for r in rows):5.0f}  "
              f"{sum(r[3] == 'win' for r in rows) / n:.2f} {sum(r[3] == 'loss' for r in rows) / n:.2f}  "
              f"{sum(r[3] == 'timeout' for r in rows) / n:.2f}    {statistics.mean(r[4] for r in rows):.0f}")


if __name__ == "__main__":
    main()
