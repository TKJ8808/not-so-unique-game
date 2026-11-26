# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-c3889497583c77746a86
"""Quick balance check: each fixed plan vs each archetype, a few seeds each.

    python -m tools.balance_check --seeds 3
"""
from __future__ import annotations

import argparse
import statistics
from multiprocessing import Pool

from brain.archetypes import ARCHETYPES, ArchetypeModel
from brain.features import CONTEXT_DIM, FeatureStats
from brain.match_brain import BrainConfig, SessionState
from brain.plans import PLAN_NAMES
from brain.policy import make_policy
from sim.engine import run_match


def _job(args):
    plan, arch, seed, skill, movement = args
    pol = make_policy(f"fixed:{plan}", PLAN_NAMES, CONTEXT_DIM)
    summ, recs = run_match(seed, 2, arch, skill, pol, FeatureStats.load(), ArchetypeModel.load(),
                           BrainConfig(), SessionState(), movement=movement)
    non_idle = [r for r in recs if not r["idle"]]
    advs = [r["advantage"] for r in non_idle]
    return plan, arch, summ["outcome"], summ["duration"], advs, summ["bot_stuck_frac"], summ["wall_s"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=3)
    ap.add_argument("--skill", type=float, default=0.55)
    ap.add_argument("--movement", default="astar")
    ap.add_argument("--workers", type=int, default=16)
    a = ap.parse_args()
    jobs = [(p, ar, 1000 + s, a.skill, a.movement) for p in PLAN_NAMES for ar in ARCHETYPES for s in range(a.seeds)]
    with Pool(a.workers) as pool:
        res = pool.map(_job, jobs)
    print(f"{'plan':<17} " + " ".join(f"{ar[:9]:>14}" for ar in ARCHETYPES))
    for p in PLAN_NAMES:
        cells = []
        for ar in ARCHETYPES:
            rows = [r for r in res if r[0] == p and r[1] == ar]
            wins = sum(1 for r in rows if r[2] == "win") / len(rows)
            advs = [v for r in rows for v in r[4]]
            adv = statistics.mean(advs) if advs else float("nan")
            cells.append(f"w{wins:.2f} a{adv:.2f}")
        print(f"{p:<17} " + " ".join(f"{c:>14}" for c in cells))
    print("mean wall s/match:", statistics.mean(r[6] for r in res),
          " mean duration:", statistics.mean(r[3] for r in res),
          " stuck:", statistics.mean(r[5] for r in res))


if __name__ == "__main__":
    main()
