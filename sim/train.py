# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-89e31f17317f661e8c12
"""Simulation pretraining for LinUCB -> data/policies/policy_v001.{npz,json}

    python -m sim.train --careers 64 --workers 16

Each worker runs training careers (seeds disjoint from evaluation seeds) with
LinUCB starting from designer priors and gamma = 1, so its sufficient
statistics are additive. Worker statistics are merged:
    A = lambda I + sum_k (A_k - lambda I),  b = lambda theta_prior + sum_k (b_k - lambda theta_prior)
"""
from __future__ import annotations

import argparse
import os
from multiprocessing import Pool

import numpy as np

from brain.archetypes import ArchetypeModel
from brain.features import CONTEXT_DIM, FeatureStats
from brain.plans import PLAN_NAMES
from brain.policy.linucb import LinUCBPolicy
from brain.priors import designer_theta_prior
from sim.engine import run_career

POLICY_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "policies")
TRAIN_SEED_BASE = 500_000


def _train_job(args):
    seed, cfg = args
    stats, arch = FeatureStats.load(), ArchetypeModel.load()
    prior = designer_theta_prior(arch)
    pol = LinUCBPolicy(PLAN_NAMES, CONTEXT_DIM, theta_prior=prior, gamma=1.0, alpha=cfg["alpha"],
                       lam=cfg["lam"], tau=cfg["tau"], seed=seed)
    summaries, windows, pol = run_career(cfg, seed, stats, arch, policy=pol)
    return pol.A, pol.b, pol.n_updates, len(summaries), len(windows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--careers", type=int, default=64)
    ap.add_argument("--sessions", type=int, default=10)
    ap.add_argument("--workers", type=int, default=16)
    ap.add_argument("--reward", default="linear")
    ap.add_argument("--movement", default="astar")
    ap.add_argument("--name", default="policy_v001")
    a = ap.parse_args()
    cfg = {"policy": "linucb", "alpha": 0.5, "lam": 1.0, "tau": 0.1, "gamma": 1.0, "sessions": a.sessions,
           "reward": a.reward, "movement": a.movement}
    jobs = [(TRAIN_SEED_BASE + i, cfg) for i in range(a.careers)]
    with Pool(a.workers) as pool:
        res = pool.map(_train_job, jobs)
    arch = ArchetypeModel.load()
    prior = designer_theta_prior(arch)
    lam = cfg["lam"]
    base_A = np.stack([lam * np.eye(CONTEXT_DIM) for _ in PLAN_NAMES])
    base_b = lam * prior
    A = base_A + sum(r[0] - base_A for r in res)
    b = base_b + sum(r[1] - base_b for r in res)
    pol = LinUCBPolicy(PLAN_NAMES, CONTEXT_DIM, theta_prior=prior, gamma=0.995, alpha=0.5, lam=lam, tau=0.1)
    pol.A, pol.b = A, b
    pol.n_updates = int(sum(r[2] for r in res))
    pol.version = 1
    path = os.path.join(POLICY_DIR, a.name)
    pol.save(path, meta={"careers": a.careers, "matches": int(sum(r[3] for r in res)),
                         "windows": int(sum(r[4] for r in res)), "train_seed_base": TRAIN_SEED_BASE,
                         "reward": a.reward, "movement": a.movement, "warm_start": "designer priors"})
    print(f"saved {path} with {pol.n_updates} updates from {sum(r[3] for r in res)} matches")


if __name__ == "__main__":
    main()
