# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-a3e4750197db547376d7
"""Calibrate feature normalization and archetype prototypes from scripted agents.

    python -m sim.calibrate --matches-per-arch 120

1. Runs matches for every archetype across skills with a random plan policy.
2. Fits z-score stats for the v2 features -> brain/data/feature_stats_v2.json
3. Fits nearest-centroid prototypes (class means in z space, weighted by
   inverse pooled within-class variance) -> brain/data/archetype_prototypes.json
4. Evaluates labeling on held-out seeds (single window and session EMA) and
   writes docs/report/archetype_calibration.md
"""
from __future__ import annotations

import argparse
import json
import math
import os
import random
from collections import defaultdict
from multiprocessing import Pool

from brain.archetypes import ARCHETYPES, ArchetypeModel
from brain.features import CONTEXT_DIM, FEATURE_NAMES, FeatureStats
from brain.match_brain import BrainConfig, SessionState
from brain.plans import PLAN_NAMES
from brain.policy import make_policy
from sim.engine import run_match

REPORT_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "docs", "report")


def _session_job(args):
    arch, seed, skill = args
    pol = make_policy("random", PLAN_NAMES, CONTEXT_DIM, seed=seed)
    session = SessionState()
    rows = []
    rng = random.Random(seed)
    for lvl in (1, 2, 3):
        _, recs = run_match(rng.randrange(1, 2 ** 31 - 1), lvl, arch, skill, pol, FeatureStats.identity(),
                            ArchetypeModel(), BrainConfig(learn=False), session, match_id=f"cal{seed}_{lvl}")
        for r in recs:
            if r["t1"] - r["t0"] >= 10.0:
                rows.append({"arch": arch, "session": seed, "features": r["features"]})
    return rows


def collect(n_sessions: int, seed0: int, workers: int):
    rng = random.Random(seed0)
    jobs = [(a, seed0 + i * 31 + k, rng.uniform(0.2, 0.9)) for k, a in enumerate(ARCHETYPES) for i in range(n_sessions)]
    with Pool(workers) as pool:
        out = pool.map(_session_job, jobs)
    return [r for rows in out for r in rows]


def fit_prototypes(rows, stats: FeatureStats) -> ArchetypeModel:
    by = defaultdict(list)
    for r in rows:
        by[r["arch"]].append(stats.normalize(r["features"]))
    protos, within = {}, [0.0] * len(FEATURE_NAMES)
    n_total = 0
    for a in ARCHETYPES:
        zs = by[a]
        m = [sum(z[i] for z in zs) / len(zs) for i in range(len(FEATURE_NAMES))]
        protos[a] = [round(v, 4) for v in m]
        for z in zs:
            for i in range(len(FEATURE_NAMES)):
                within[i] += (z[i] - m[i]) ** 2
        n_total += len(zs)
    weights = [round(1.0 / max(0.05, w / max(1, n_total - len(ARCHETYPES))), 4) for w in within]
    return ArchetypeModel(protos, tau=4.0, source="calibrated", weights=weights)


def evaluate(rows, stats: FeatureStats, model: ArchetypeModel):
    single = defaultdict(lambda: defaultdict(int))
    ema = defaultdict(lambda: defaultdict(int))
    sessions = defaultdict(list)
    for r in rows:
        sessions[(r["arch"], r["session"])].append(r)
    for (arch, _), rs in sessions.items():
        z_ema = None
        for r in rs:
            z = stats.normalize(r["features"])
            single[arch][model.label(z)[0]] += 1
            z_ema = z if z_ema is None else [0.5 * a + 0.5 * b for a, b in zip(z, z_ema)]
            ema[arch][model.label(z_ema)[0]] += 1
    return single, ema


def _matrix_md(conf, title):
    lines = [f"**{title}** (rows: true archetype, columns: predicted label, values: share of windows)", "",
             "| true \\ pred | " + " | ".join(ARCHETYPES) + " | n |",
             "|---|" + "---|" * (len(ARCHETYPES) + 1)]
    accs = {}
    for a in ARCHETYPES:
        n = sum(conf[a].values())
        cells = [f"{conf[a][b] / n:.2f}" if n else "-" for b in ARCHETYPES]
        accs[a] = conf[a][a] / n if n else float("nan")
        lines.append(f"| {a} | " + " | ".join(cells) + f" | {n} |")
    return "\n".join(lines), accs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sessions-per-arch", type=int, default=40)
    ap.add_argument("--workers", type=int, default=16)
    a = ap.parse_args()

    train = collect(a.sessions_per_arch, 10_000, a.workers)
    test = collect(max(10, a.sessions_per_arch // 2), 90_000, a.workers)
    stats = FeatureStats.fit([r["features"] for r in train])
    stats.save(meta={"source": "sim calibration", "windows": len(train),
                     "sessions_per_arch": a.sessions_per_arch})
    model = fit_prototypes(train, stats)
    single, ema = evaluate(test, stats, model)
    model.save(meta={"train_windows": len(train), "test_windows": len(test)})

    os.makedirs(REPORT_DIR, exist_ok=True)
    m1, acc1 = _matrix_md(single, "Single window")
    m2, acc2 = _matrix_md(ema, "Session EMA (what the brain uses)")
    lines = ["# Archetype Calibration (simulated players)", "",
             "Generated by `python -m sim.calibrate`. Prototypes are class means of z-scored v2 features from",
             "scripted agents with random plans, weighted by inverse pooled within-class variance.",
             f"Train windows: {len(train)}; held-out test windows: {len(test)}.",
             "Target from the plan: each agent gets its own label in at least 80% of windows.", "",
             m1, "", m2, "",
             "| archetype | single-window accuracy | EMA accuracy | meets 80% (EMA) |",
             "|---|---|---|---|"]
    for ar in ARCHETYPES:
        lines.append(f"| {ar} | {acc1[ar]:.2f} | {acc2[ar]:.2f} | {'yes' if acc2[ar] >= 0.8 else 'no'} |")
    lines += ["", "## Feature means by archetype (raw units)", "",
              "| feature | " + " | ".join(ARCHETYPES) + " |", "|---|" + "---|" * len(ARCHETYPES)]
    for i, f in enumerate(FEATURE_NAMES):
        vals = []
        for ar in ARCHETYPES:
            xs = [r["features"][f] for r in train if r["arch"] == ar and not math.isnan(r["features"][f])]
            vals.append(f"{sum(xs) / len(xs):.3f}" if xs else "-")
        lines.append(f"| {f} | " + " | ".join(vals) + " |")
    with open(os.path.join(REPORT_DIR, "archetype_calibration.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    print(json.dumps({"train_windows": len(train), "test_windows": len(test),
                      "single_acc": {k: round(v, 3) for k, v in acc1.items()},
                      "ema_acc": {k: round(v, 3) for k, v in acc2.items()}}, indent=2))


if __name__ == "__main__":
    main()
