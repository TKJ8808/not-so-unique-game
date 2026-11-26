# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-85b7b7b9b12a6ccf175c
"""SQLite results database (data/experiments.db). All writes use parameterized SQL."""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DB_PATH = os.path.join(ROOT, "data", "experiments.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS experiments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    stage TEXT NOT NULL,
    created REAL NOT NULL,
    code_version TEXT NOT NULL,
    description TEXT
);
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    experiment_id INTEGER NOT NULL REFERENCES experiments(id),
    cell TEXT NOT NULL,
    config_json TEXT NOT NULL,
    config_hash TEXT NOT NULL,
    seed INTEGER NOT NULL,
    started REAL, ended REAL,
    n_matches INTEGER, n_windows INTEGER,
    flow_score REAL, band_attainment REAL, idle_share REAL, win_rate REAL,
    mean_reward REAL, counter_eff REAL, bot_stuck REAL, mean_duration REAL,
    first_half_flow REAL, second_half_flow REAL,
    match_flow REAL, match_band REAL, engaged_flow REAL, match_adv REAL,
    first_half_match_flow REAL, second_half_match_flow REAL, engagement REAL,
    UNIQUE(experiment_id, config_hash, seed)
);
CREATE TABLE IF NOT EXISTS matches (
    run_id INTEGER NOT NULL REFERENCES runs(id),
    match_id TEXT NOT NULL,
    session INTEGER, level INTEGER, archetype TEXT, skill REAL, outcome TEXT,
    duration REAL, kills INTEGER, dealt REAL, taken REAL, shots INTEGER, hits INTEGER,
    bot_stuck_frac REAL, windows INTEGER, band_windows INTEGER, mean_reward REAL,
    plan_switches INTEGER, wall_s REAL, match_adv REAL, combat_volume REAL, match_flow REAL
);
CREATE TABLE IF NOT EXISTS windows (
    run_id INTEGER NOT NULL REFERENCES runs(id),
    match_id TEXT NOT NULL,
    session INTEGER, level INTEGER, window INTEGER, career_window INTEGER,
    plan TEXT, propensity REAL, archetype_true TEXT, archetype_pred TEXT, skill REAL,
    advantage REAL, reward REAL, flow_linear REAL, idle INTEGER, in_band INTEGER,
    counter_eff REAL, x_json TEXT
);
CREATE INDEX IF NOT EXISTS idx_runs_exp ON runs(experiment_id, cell);
CREATE INDEX IF NOT EXISTS idx_windows_run ON windows(run_id);
CREATE INDEX IF NOT EXISTS idx_matches_run ON matches(run_id);
"""


def connect(path: str = DB_PATH) -> sqlite3.Connection:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    con = sqlite3.connect(path)
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript(SCHEMA)
    return con


def code_version() -> str:
    """Hash of the simulator and brain sources (no git history is required)."""
    h = hashlib.sha1()
    for sub in ("brain", "sim", os.path.join("tools", "experiments")):
        base = os.path.join(ROOT, sub)
        for dirpath, _dirs, files in sorted(os.walk(base)):
            if "__pycache__" in dirpath:
                continue
            for f in sorted(files):
                if f.endswith(".py"):
                    with open(os.path.join(dirpath, f), "rb") as fh:
                        h.update(f.encode())
                        h.update(fh.read())
    for extra in ("arena.py", "player.py", "settings.py"):
        with open(os.path.join(ROOT, extra), "rb") as fh:
            h.update(fh.read())
    return h.hexdigest()[:12]


def config_hash(cfg: dict) -> str:
    return hashlib.sha1(json.dumps(cfg, sort_keys=True).encode()).hexdigest()[:12]


def create_experiment(con, name: str, stage: str, description: str = "") -> int:
    cur = con.execute("INSERT INTO experiments(name, stage, created, code_version, description) VALUES (?,?,?,?,?)",
                      (name, stage, time.time(), code_version(), description))
    con.commit()
    return cur.lastrowid


def insert_run(con, exp_id: int, result: dict, store_x: bool = False) -> int:
    m = result["metrics"]
    cur = con.execute(
        "INSERT OR REPLACE INTO runs(experiment_id, cell, config_json, config_hash, seed, started, ended, n_matches,"
        " n_windows, flow_score, band_attainment, idle_share, win_rate, mean_reward, counter_eff, bot_stuck,"
        " mean_duration, first_half_flow, second_half_flow, match_flow, match_band, engaged_flow, match_adv,"
        " first_half_match_flow, second_half_match_flow, engagement)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (exp_id, result["cell"], json.dumps(result["config"], sort_keys=True), config_hash(result["config"]),
         result["seed"], result["started"], result["ended"], m["n_matches"], m["n_windows"], m["flow_score"],
         m["band_attainment"], m["idle_share"], m["win_rate"], m["mean_reward"], m["counter_eff"],
         m["bot_stuck"], m["mean_duration"], m["first_half_flow"], m["second_half_flow"], m["match_flow"],
         m["match_band"], m["engaged_flow"], m["match_adv"], m["first_half_match_flow"],
         m["second_half_match_flow"], m["engagement"]))
    run_id = cur.lastrowid
    con.executemany(
        "INSERT INTO matches(run_id, match_id, session, level, archetype, skill, outcome, duration, kills,"
        " dealt, taken, shots, hits, bot_stuck_frac, windows, band_windows, mean_reward, plan_switches, wall_s,"
        " match_adv, combat_volume, match_flow) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        [(run_id, s["match_id"], s["session"], s["level"], s["archetype"], s["skill"], s["outcome"],
          s["duration"], s["kills"], s["dealt"], s["taken"], s["shots"], s["hits"], s["bot_stuck_frac"],
          s["windows"], s["band_windows"], s["mean_reward"], s["plan_switches"], s["wall_s"], s["match_adv"],
          s["combat_volume"], s["match_flow"])
         for s in result["matches"]])
    con.executemany(
        "INSERT INTO windows(run_id, match_id, session, level, window, career_window, plan, propensity,"
        " archetype_true, archetype_pred, skill, advantage, reward, flow_linear, idle, in_band, counter_eff,"
        " x_json) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        [(run_id, w["match_id"], w["session"], w["level"], w["window"], w["career_window"], w["plan"],
          w["propensity"], w["archetype_true"], w["archetype_pred"], w["skill"], w["advantage"], w["reward"],
          w["flow_linear"], int(w["idle"]), int(w["in_band"]), w["counter_eff"],
          json.dumps(w["x"]) if store_x else None)
         for w in result["windows"]])
    con.commit()
    return run_id
