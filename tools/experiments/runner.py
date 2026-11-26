# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-fe4151484ca8de4e6d23
"""Parallel experiment runner. Each task is one career (config x seed).

Results go to data/experiments.db (runs, matches, windows). Tasks already
stored for the same experiment/config/seed are skipped, so interrupted runs resume.
Progress is appended to data/experiments_progress.log.
"""
from __future__ import annotations

import json
import os
import time
from multiprocessing import Pool

from brain.reward import linear_band
from tools.experiments import db

_CACHE = {}
PROGRESS_LOG = os.path.join(db.ROOT, "data", "experiments_progress.log")


def _assets():
    if "stats" not in _CACHE:
        from brain.archetypes import ArchetypeModel
        from brain.features import FeatureStats
        _CACHE["stats"] = FeatureStats.load()
        _CACHE["arch"] = ArchetypeModel.load()
    return _CACHE["stats"], _CACHE["arch"]


def career_metrics(summaries: list, windows: list) -> dict:
    n_w = len(windows)
    non_idle = [w for w in windows if not w["idle"]]
    flows = [0.5 if w["idle"] else linear_band(w["advantage"]) for w in windows]
    half = n_w // 2
    ce = [w["counter_eff"] for w in windows if w["counter_eff"] is not None]
    mflows = [s["match_flow"] for s in summaries]
    mh = len(mflows) // 2
    return {
        # Primary metric: engagement-weighted flow of whole matches
        # (linear band on the match HP-race advantage x engagement; see sim/engine.py).
        "match_flow": sum(mflows) / len(mflows) if mflows else float("nan"),
        "match_band": sum(1 for s in summaries if s["match_in_band"]) / max(1, len(summaries)),
        "engagement": sum(s["engagement"] for s in summaries) / max(1, len(summaries)),
        "match_adv": sum(s["match_adv"] for s in summaries) / max(1, len(summaries)),
        "engaged_flow": (sum(linear_band(w["advantage"]) for w in non_idle) / len(non_idle)) if non_idle else float("nan"),
        "first_half_match_flow": sum(mflows[:mh]) / mh if mh else float("nan"),
        "second_half_match_flow": sum(mflows[mh:]) / (len(mflows) - mh) if len(mflows) - mh else float("nan"),
        "n_matches": len(summaries), "n_windows": n_w,
        "flow_score": sum(flows) / n_w if n_w else float("nan"),
        "band_attainment": (sum(1 for w in non_idle if w["in_band"]) / len(non_idle)) if non_idle else float("nan"),
        "idle_share": 1 - len(non_idle) / n_w if n_w else float("nan"),
        "win_rate": sum(1 for s in summaries if s["outcome"] == "win") / max(1, len(summaries)),
        "mean_reward": sum(w["reward"] for w in windows) / n_w if n_w else float("nan"),
        "counter_eff": sum(ce) / len(ce) if ce else float("nan"),
        "bot_stuck": sum(s["bot_stuck_frac"] for s in summaries) / max(1, len(summaries)),
        "mean_duration": sum(s["duration"] for s in summaries) / max(1, len(summaries)),
        "first_half_flow": sum(flows[:half]) / half if half else float("nan"),
        "second_half_flow": sum(flows[half:]) / (n_w - half) if n_w - half else float("nan"),
    }


def run_task(task: dict) -> dict:
    from sim.engine import run_career
    stats, arch = _assets()
    cfg, seed = task["config"], task["seed"]
    t0 = time.time()
    summaries, windows, _policy = run_career(cfg, seed, stats, arch)
    rows = []
    for i, w in enumerate(windows):
        rows.append({"match_id": w["match_id"], "session": w.get("session"), "level": w.get("level"),
                     "window": w["window"], "career_window": i, "plan": w["plan"],
                     "propensity": w["propensity"], "archetype_true": w.get("archetype_true"),
                     "archetype_pred": w["archetype_pred"], "skill": w.get("skill"),
                     "advantage": w["advantage"], "reward": w["reward"],
                     "flow_linear": 0.5 if w["idle"] else linear_band(w["advantage"]),
                     "idle": w["idle"], "in_band": w["in_band"], "counter_eff": w["counter_eff"], "x": w["x"]})
    return {"cell": task["cell"], "config": cfg, "seed": seed, "started": t0, "ended": time.time(),
            "metrics": career_metrics(summaries, windows), "matches": summaries, "windows": rows}


def _log(msg: str) -> None:
    os.makedirs(os.path.dirname(PROGRESS_LOG), exist_ok=True)
    with open(PROGRESS_LOG, "a", encoding="utf-8") as fh:
        fh.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}\n")
    print(msg, flush=True)


def run_experiment(name: str, stage: str, tasks: list[dict], workers: int = 16, description: str = "",
                   store_x_for=("random",), exp_id: int | None = None) -> int:
    con = db.connect()
    if exp_id is None:
        row = con.execute("SELECT id FROM experiments WHERE name=? AND stage=? ORDER BY id DESC LIMIT 1",
                          (name, stage)).fetchone()
        exp_id = row[0] if row else db.create_experiment(con, name, stage, description)
    done = {(h, s) for h, s in con.execute("SELECT config_hash, seed FROM runs WHERE experiment_id=?", (exp_id,))}
    todo = [t for t in tasks if (db.config_hash(t["config"]), t["seed"]) not in done]
    _log(f"[{name}/{stage}] experiment {exp_id}: {len(tasks)} careers, {len(tasks) - len(todo)} already stored, "
         f"{len(todo)} to run on {workers} workers")
    t0 = time.time()
    n_done = 0
    matches = 0
    with Pool(workers) as pool:
        for res in pool.imap_unordered(run_task, todo, chunksize=1):
            store_x = res["config"].get("policy") in store_x_for
            db.insert_run(con, exp_id, res, store_x=store_x)
            n_done += 1
            matches += res["metrics"]["n_matches"]
            if n_done % max(1, len(todo) // 20) == 0 or n_done == len(todo):
                el = time.time() - t0
                eta = el / n_done * (len(todo) - n_done)
                _log(f"[{name}/{stage}] {n_done}/{len(todo)} careers, {matches} matches, "
                     f"{matches / max(el, 1e-6):.1f} matches/s, elapsed {el / 60:.1f} min, ETA {eta / 60:.1f} min")
    con.close()
    return exp_id


def tasks_from_cells(cells: dict, seeds: list[int]) -> list[dict]:
    return [{"cell": name, "config": cfg, "seed": s} for name, cfg in cells.items() for s in seeds]


if __name__ == "__main__":
    import sys
    spec = json.loads(sys.argv[1])
    run_experiment(spec["name"], spec["stage"], tasks_from_cells(spec["cells"], spec["seeds"]))
