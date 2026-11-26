# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-ac3dd4aa45b9f0ddc22f
"""Run one simulated match and print a summary.

    python -m sim.run --seconds 180 --seed 1
    python -m sim.run --plan PINCER_PUSH --agent CAMPER --trace
"""
from __future__ import annotations

import argparse
import json

from brain.archetypes import ArchetypeModel
from brain.features import FeatureStats
from brain.match_brain import BrainConfig, SessionState
from brain.policy import make_policy
from brain.plans import PLAN_NAMES
from brain.features import CONTEXT_DIM
from sim.engine import build_policy, run_match


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--level", type=int, default=1)
    ap.add_argument("--agent", default="RUSHER")
    ap.add_argument("--skill", type=float, default=0.6)
    ap.add_argument("--movement", default="astar", choices=["straight", "bfs", "astar"])
    ap.add_argument("--plan", default=None, help="force one plan (fixed policy)")
    ap.add_argument("--policy", default="linucb")
    ap.add_argument("--seconds", type=float, default=180.0)
    ap.add_argument("--trace", action="store_true")
    args = ap.parse_args(argv)

    stats = FeatureStats.load()
    arch = ArchetypeModel.load()
    if args.plan:
        policy = make_policy(f"fixed:{args.plan}", PLAN_NAMES, CONTEXT_DIM)
    else:
        policy = build_policy({"policy": args.policy}, args.seed, arch)
    summary, records = run_match(args.seed, args.level, args.agent, args.skill, policy, stats, arch,
                                 BrainConfig(), SessionState(), movement=args.movement,
                                 match_id="demo", trace=args.trace)
    trace = summary.pop("trace", None)
    print(json.dumps(summary, indent=2))
    for r in records:
        print(f"window {r['window']:>2}  t={r['t0']:6.1f}-{r['t1']:6.1f}  plan={r['plan']:<17} "
              f"p={r['propensity']:.2f}  label={str(r['archetype_pred']):<11} adv={r['advantage']:.2f} "
              f"reward={r['reward']:.2f} idle={r['idle']}")
    if trace:
        for row in trace[:: max(1, len(trace) // 20)]:
            print(row)


if __name__ == "__main__":
    main()
