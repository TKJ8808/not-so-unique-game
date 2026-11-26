# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-f9d423d4d31c0b63c134
"""The experiment program: every stage, with disjoint seed ranges.

    python -m tools.experiments.program fixed      # fixed plan x archetype x skill sweep -> oracle table
    python -m tools.experiments.program screen     # pairwise covering array over all implemented factors
    python -m tools.experiments.program grid24     # policy x reward x movement grid from the plan
    python -m tools.experiments.program halving    # successive halving from the screening ranking
    python -m tools.experiments.program confirm    # finalists vs baselines, large samples
    python -m tools.experiments.program all        # everything in order

Seeds: training 500000+ (sim.train); fixed 1_000_000+; screen 1+; grid 100_000+;
halving 200_000+ / 250_000+; confirm 300_000+. Within a stage every cell uses the
same seeds (common random numbers), so comparisons are paired.
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3

from brain.archetypes import ARCHETYPES
from brain.plans import PLAN_NAMES
from tools.experiments import db
from tools.experiments.covering import check_pairwise, pairwise
from tools.experiments.runner import run_experiment, tasks_from_cells

PRETRAINED = os.path.join(db.ROOT, "data", "policies", "policy_v001")
ORACLE_PATH = os.path.join(db.ROOT, "data", "oracle_table.json")
SKILL_BANDS = {"low": (0.2, 0.43), "mid": (0.43, 0.67), "high": (0.67, 0.9)}
BASE = {"sessions": 10, "levels": 3, "movement": "astar", "reward": "linear", "window_s": 20.0,
        "context": "full", "ema_alpha": 0.5, "idle_reward": 0.5}
PRIMARY = "match_flow"  # selection metric for every stage (see docs/report/simulation_results.md)
LINUCB_DEFAULT = {"policy": "linucb", "warm_start": "both", "pretrained_path": PRETRAINED,
                  "alpha": 0.5, "lam": 1.0, "gamma": 0.995, "tau": 0.1}

SCREEN_FACTORS = {
    "policy_variant": ["designer", "random", "legacy", "linucb_none", "linucb_priors", "linucb_sim"],
    "alpha": [0.1, 0.5, 1.0, 2.0],
    "gamma": [1.0, 0.995, 0.99],
    "tau": [0.05, 0.1, 0.25],
    "lam": [0.5, 1.0, 5.0],
    "reward": ["linear", "asymmetric", "gaussian"],
    "movement": ["straight", "bfs", "astar"],
    "window_s": [10.0, 20.0, 30.0],
    "context": ["full", "behavior", "battlefield"],
    "ema_alpha": [0.3, 0.5, 1.0],
    "idle_reward": [0.5, 0.25],
}


def variant_config(row: dict) -> dict:
    cfg = dict(BASE)
    pv = row["policy_variant"]
    if pv.startswith("linucb"):
        warm = pv.split("_", 1)[1]
        cfg.update({"policy": "linucb", "warm_start": {"none": "none", "priors": "priors", "sim": "both"}[warm],
                    "alpha": row["alpha"], "gamma": row["gamma"], "tau": row["tau"], "lam": row["lam"]})
        if warm == "sim":
            cfg["pretrained_path"] = PRETRAINED
    else:
        cfg["policy"] = pv
    for k in ("reward", "movement", "window_s", "context", "ema_alpha", "idle_reward"):
        cfg[k] = row[k]
    return cfg


def cell_name(row: dict) -> str:
    pv = row["policy_variant"]
    parts = [pv]
    if pv.startswith("linucb"):
        parts += [f"a{row['alpha']}", f"g{row['gamma']}", f"t{row['tau']}", f"l{row['lam']}"]
    parts += [row["reward"], row["movement"], f"w{int(row['window_s'])}", row["context"], f"e{row['ema_alpha']}",
              f"i{row['idle_reward']}"]
    return "|".join(str(p) for p in parts)


def load_oracle() -> dict:
    with open(ORACLE_PATH, "r", encoding="utf-8") as fh:
        return json.load(fh)["table"]


def baseline_cells(include_oracle: bool = True, movement: str = "astar", window_s: float = 20.0) -> dict:
    """Reference policies under a given environment (bot movement and decision window).

    Movement changes how strong the bots are, so a policy must be compared with baselines
    that use the same movement and window (cells named BASE:<policy>@<movement>/w<window>).
    The default environment keeps the plain BASE:<policy> names.
    """
    env = dict(BASE, movement=movement, window_s=window_s)
    suffix = "" if (movement == "astar" and window_s == 20.0) else f"@{movement}/w{int(window_s)}"
    cells = {
        f"BASE:designer{suffix}": dict(env, policy="designer"),
        f"BASE:random{suffix}": dict(env, policy="random"),
        f"BASE:legacy{suffix}": dict(env, policy="legacy"),
        f"BASE:linucb_default{suffix}": dict(env, **LINUCB_DEFAULT),
    }
    if include_oracle and os.path.exists(ORACLE_PATH):
        cells[f"BASE:oracle{suffix}"] = dict(env, policy="oracle", oracle_table=load_oracle())
    return cells


def matched_baselines(finalists: dict) -> dict:
    cells = baseline_cells()
    for cfg in finalists.values():
        cells.update(baseline_cells(movement=cfg.get("movement", "astar"), window_s=cfg.get("window_s", 20.0)))
    return cells


# ---------------------------------------------------------------------- stages
def stage_fixed(workers: int, seeds: int = 8):
    cells = {}
    for plan in PLAN_NAMES:
        for arch in ARCHETYPES:
            for band, (lo, hi) in SKILL_BANDS.items():
                cells[f"{plan}|{arch}|{band}"] = dict(BASE, policy=f"fixed:{plan}", population=[arch],
                                                      skill_lo=lo, skill_hi=hi, sessions=5, learn=False)
    run_experiment("fixed_sweep", "fixed", tasks_from_cells(cells, [1_000_000 + i for i in range(seeds)]),
                   workers, "Each fixed plan vs each archetype and skill band; defines the oracle table.")
    build_oracle()


def build_oracle():
    con = db.connect()
    rows = con.execute(f"SELECT r.cell, AVG(r.{PRIMARY}) FROM runs r JOIN experiments e ON e.id=r.experiment_id "
                       "WHERE e.name='fixed_sweep' GROUP BY r.cell").fetchall()
    best = {}
    by_arch = {}
    for cell, flow in rows:
        plan, arch, band = cell.split("|")
        key = f"{arch}|{band}"
        if key not in best or flow > best[key][1]:
            best[key] = (plan, flow)
        by_arch.setdefault(arch, {}).setdefault(plan, []).append(flow)
    table = {k: v[0] for k, v in best.items()}
    for arch, plans in by_arch.items():
        table[arch] = max(plans, key=lambda p: sum(plans[p]) / len(plans[p]))
    with open(ORACLE_PATH, "w", encoding="utf-8") as fh:
        json.dump({"table": table, "flow": {k: v[1] for k, v in best.items()}}, fh, indent=2)
    print("oracle table:", json.dumps(table, indent=2))


def stage_screen(workers: int, seeds: int = 60):
    rows = pairwise(SCREEN_FACTORS, seed=7)
    assert check_pairwise(rows, SCREEN_FACTORS)
    cells = {cell_name(r): variant_config(r) for r in rows}
    cells.update(baseline_cells())
    os.makedirs(os.path.join(db.ROOT, "data"), exist_ok=True)
    with open(os.path.join(db.ROOT, "data", "screen_design.json"), "w", encoding="utf-8") as fh:
        json.dump({"factors": SCREEN_FACTORS, "rows": rows, "n_rows": len(rows)}, fh, indent=2)
    print(f"covering array: {len(rows)} configurations cover every pair of {len(SCREEN_FACTORS)} factors")
    run_experiment("screen", "screen", tasks_from_cells(cells, list(range(1, seeds + 1))), workers,
                   f"Pairwise covering array ({len(rows)} rows) plus baseline reference cells.")


def stage_grid24(workers: int, seeds: int = 40):
    policies = {
        "designer": {"policy": "designer"},
        "legacy_eps_greedy": {"policy": "legacy"},
        "linucb_g1": dict(LINUCB_DEFAULT, gamma=1.0),
        "linucb_g0.995": dict(LINUCB_DEFAULT, gamma=0.995),
    }
    cells = {}
    for pn, pc in policies.items():
        for rw in ("linear", "asymmetric"):
            for mv in ("straight", "bfs", "astar"):
                cells[f"{pn}|{rw}|{mv}"] = dict(BASE, **pc, reward=rw, movement=mv)
    run_experiment("grid24", "grid24", tasks_from_cells(cells, [100_000 + i for i in range(seeds)]), workers,
                   "Approved Task 8 grid: policy x reward x movement.")


def _ranking(con, name: str, stage: str):
    q = (f"SELECT r.cell, r.config_json, AVG(r.{PRIMARY}), COUNT(*) FROM runs r JOIN experiments e "
         f"ON e.id=r.experiment_id WHERE e.name=? AND e.stage=? GROUP BY r.cell ORDER BY AVG(r.{PRIMARY}) DESC")
    return con.execute(q, (name, stage)).fetchall()


def stage_halving(workers: int, keep_first: int = 8, seeds_r1: int = 60, keep_second: int = 4, seeds_r2: int = 120):
    con = db.connect()
    ranked = [r for r in _ranking(con, "screen", "screen") if not r[0].startswith("BASE:")]
    if not ranked:
        raise SystemExit("run the screen stage first")
    round1 = {c: json.loads(cfg) for c, cfg, _f, _n in ranked[:keep_first]}
    round1.update(matched_baselines(round1))
    run_experiment("halving", "round1", tasks_from_cells(round1, [200_000 + i for i in range(seeds_r1)]), workers,
                   f"Successive halving round 1: top {keep_first} screening configs + movement-matched baselines.")
    r1 = [r for r in _ranking(con, "halving", "round1") if not r[0].startswith("BASE:")]
    round2 = {c: json.loads(cfg) for c, cfg, _f, _n in r1[:keep_second]}
    # Round 2 only ranks the candidates (baselines are measured in round 1 and again, matched, in
    # the confirmation stage), so it runs the candidate cells only. Changed mid-run on 2026-10-23
    # to save ~2.5 h of BFS-heavy baseline careers; see docs/report/simulation_results.md.
    run_experiment("halving", "round2", tasks_from_cells(round2, [250_000 + i for i in range(seeds_r2)]), workers,
                   f"Successive halving round 2: top {keep_second} candidates only.")


def stage_confirm(workers: int, finalists: int = 3, seeds: int = 100):
    con = db.connect()
    r2 = [r for r in _ranking(con, "halving", "round2") if not r[0].startswith("BASE:")]
    if not r2:
        raise SystemExit("run the halving stage first")
    cells = {f"FINAL{i + 1}:{c}": json.loads(cfg) for i, (c, cfg, _f, _n) in enumerate(r2[:finalists])}
    cells.update(matched_baselines(cells))
    run_experiment("confirm", "confirm", tasks_from_cells(cells, [300_000 + i for i in range(seeds)]), workers,
                   f"Confirmation: top {finalists} from halving vs baselines, {seeds} careers each.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=["fixed", "oracle", "screen", "grid24", "halving", "confirm", "all", "staged"])
    ap.add_argument("--workers", type=int, default=16)
    a = ap.parse_args()
    if a.stage in ("fixed", "all"):
        stage_fixed(a.workers)
    if a.stage == "oracle":
        build_oracle()
    if a.stage in ("screen", "all"):
        stage_screen(a.workers)
    if a.stage in ("grid24", "all", "staged"):
        stage_grid24(a.workers)
    if a.stage in ("halving", "all", "staged"):
        stage_halving(a.workers)
    if a.stage in ("confirm", "all", "staged"):
        stage_confirm(a.workers)
    if a.stage in ("all", "staged", "screen"):
        from tools.experiments import report
        report.main()


if __name__ == "__main__":
    main()
