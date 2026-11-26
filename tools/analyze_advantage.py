# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-7d7b5515546f6e72d7f9
"""Diagnose how the player's advantage is distributed (both definitions).

    python -m tools.analyze_advantage          # quick fresh sample with fixed plans
"""
import collections
import random
from multiprocessing import Pool

from brain.archetypes import ARCHETYPES, ArchetypeModel
from brain.features import CONTEXT_DIM, FeatureStats
from brain.match_brain import BrainConfig, SessionState
from brain.plans import PLAN_NAMES
from brain.policy import make_policy
from sim.engine import run_match


def hist(vals):
    h = collections.Counter(min(9, int(v * 10)) for v in vals)
    return [round(h[i] / max(1, len(vals)), 3) for i in range(10)]


def _job(args):
    plan, arch, seed = args
    pol = make_policy(f"fixed:{plan}", PLAN_NAMES, CONTEXT_DIM)
    skill = random.Random(seed).uniform(0.2, 0.9)
    _, recs = run_match(seed, 2, arch, skill, pol, FeatureStats.load(), ArchetypeModel.load(),
                        BrainConfig(learn=False), SessionState())
    return plan, [(r["advantage"], r["damage_share"], r["idle"]) for r in recs]


def main():
    jobs = [(p, a, 7000 + s) for p in PLAN_NAMES for a in ARCHETYPES for s in range(4)]
    with Pool(16) as pool:
        res = pool.map(_job, jobs)
    allw = [w for _, ws in res for w in ws]
    combat = [w for w in allw if not w[2]]
    print("windows:", len(allw), "idle share:", round(1 - len(combat) / len(allw), 3))
    print("HP-race advantage deciles:", hist([w[0] for w in combat]),
          "in band:", round(sum(1 for w in combat if 0.4 <= w[0] <= 0.5) / len(combat), 3))
    print("damage-share deciles:     ", hist([w[1] for w in combat]),
          "in band:", round(sum(1 for w in combat if 0.4 <= w[1] <= 0.5) / len(combat), 3))
    by = collections.defaultdict(list)
    for plan, ws in res:
        by[plan] += [w[0] for w in ws if not w[2]]
    for p in PLAN_NAMES:
        v = by[p]
        print(f"  {p:<17} mean HP-race adv {sum(v) / len(v):.3f}  in band {sum(1 for a in v if 0.4 <= a <= 0.5) / len(v):.3f}")


if __name__ == "__main__":
    main()
