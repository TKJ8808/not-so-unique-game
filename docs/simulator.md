# Headless Simulator and Experiment Harness

## What it is

`sim/` runs Adaptive Arena matches without a window or OpenGL. It reuses the game's own code:

| Game code reused | Used for |
|---|---|
| `arena.py` (`Arena`) | Procedural layout, spawn search, rotating powerup, the original BFS |
| `player.py` (`Player`) | Physics, collisions with walls and logs, jump, dash, buffs, damage |
| `weapons/weapon_registry.py` | Plasma Rifle, Railgun, Cybernetic Fists (the player's default loadout) |
| `settings.py` | All speeds, damage, fire rates, sight range, world size |

New pieces:

| File | Role |
|---|---|
| `sim/grid.py` | Grid index over the arena: fast collision, line of sight, A* + string pulling, cover points |
| `sim/sim_player.py` | `Player` driven by a `PlayerInput` instead of pygame |
| `sim/sim_bot.py` | Plan-executing bot with three movement modes (straight / BFS / A* + Reynolds) |
| `sim/game.py` | `GameSim`: 20 Hz deterministic match loop, bullets, pickups, protocol-style events |
| `sim/agents.py` | Six scripted archetype players with skill and keystroke-timing profiles |
| `sim/engine.py` | Match, session and career runners connected to `brain.MatchBrain` |
| `sim/calibrate.py` | Fits feature normalization and archetype prototypes from simulated players |
| `sim/train.py` | Pretrains LinUCB (`data/policies/policy_v001`) |
| `brain/` | Features v2, archetypes, counter plans, reward, LinUCB and baselines, MatchBrain |
| `tools/experiments/` | Covering arrays, parallel runner, SQLite results, statistics, report generator |

## Fixes vs the original game (documented simulator choices)

- Bots use the corrected FOV convention implicitly (line of sight + sight range, no mirrored cone).
- Ammo pickups refill the active weapons' reserves (the game added to an unused counter).
- Shots use each weapon's bullet speed and set `fire_timer`.
- Bots get a reserve of 60 rounds and a 2 s reload (original bots never regained ammo).
- The per-bot Q-learning agent is not used (documented as future work).

## Commands

```powershell
.\.venv\Scripts\python.exe -m sim.run --seed 1 --agent RUSHER            # one match + per-window log
.\.venv\Scripts\python.exe -m sim.run --plan PINCER_PUSH --agent CAMPER --trace
.\.venv\Scripts\python.exe -m sim.calibrate --sessions-per-arch 40      # feature stats + archetype prototypes
.\.venv\Scripts\python.exe -m sim.train --careers 64                    # policy_v001
.\.venv\Scripts\python.exe -m tools.experiments.program fixed           # one stage
powershell -File tools\experiments\run_program.ps1                      # everything + report
.\.venv\Scripts\python.exe -m tools.experiments.report                  # regenerate the report
.\.venv\Scripts\python.exe -m pytest -q tests
```

## Where results are recorded

| Location | Contents |
|---|---|
| `data/experiments.db` | Every career (`runs`), match (`matches`) and decision window (`windows`) with config, seed and code version |
| `data/experiments_progress.log` | Timestamped progress and throughput for every stage |
| `data/run_program.log` | Console output of the full program |
| `data/oracle_table.json` | Best fixed plan per archetype and skill band, measured |
| `data/screen_design.json` | The covering array used for screening |
| `data/policies/` | Pretrained policy snapshots |
| `brain/data/feature_stats_v2.json`, `brain/data/archetype_prototypes.json` | Calibration outputs |
| `docs/report/simulation_results.md`, `docs/report/figures/` | Generated report |
| `docs/report/archetype_calibration.md` | Labeling accuracy |
| `data/experiments_v1_damage_share.db`, `data/experiments_v2_hp_race_no_engagement.db` | Earlier runs kept for the record (see below) |

## Metric history (why there are three databases)

1. **v1, damage share.** `advantage = dealt / (dealt + taken)` (+25 per kill). An even fight scores about 0.75 because the bots' combined HP pool is about 4x the player's, so the 0.40–0.50 band was reached in about 1% of matches. Replaced.
2. **v2, HP race without engagement.** `a = (dealt / bot pool) / (dealt / bot pool + taken / player HP)`. With idle windows rewarded 0.5, the best plan was the one that avoided the player (ZONE_DENIAL: 28% of matches with no combat, 59% timeouts). Replaced as the primary metric.
3. **v3, current.** Match flow = engagement x band(HP-race match advantage), engagement = min(1, combat volume / 0.5). Idle-window reward became a screening factor.

Speed: about 45–55 simulated matches per second on 16 worker processes (20 logical cores) for A* cells, about 21 per second for BFS cells. Pin BLAS to one thread per process (done automatically by `brain/__init__.py` and `sim/__init__.py`); without it the runs stall.

BFS movement uses `sim/grid.py::GridIndex.bfs_path`, a faster implementation of the game's BFS (about 1.65x). `tests/test_sim.py::test_fast_bfs_matches_game_bfs_exactly` checks that it returns exactly the same paths as the game's code, so the experimental condition did not change.

## Results (program finished 2026-10-23 15:39)

Full tables and figures: `docs/report/simulation_results.md`. Totals: 8,112 careers, 226,080 matches, 1,620,220 decision windows.

**Stages that ran.**

| Stage | What | Careers | Matches |
|---|---|---|---|
| fixed | 8 plans x 6 archetypes x 3 skill bands, plan fixed for the whole match | 1,152 | 17,280 |
| screen | 29-row pairwise covering array over 11 factors (all 584 level pairs; full grid 314,928) + 5 baselines | 2,040 | 61,200 |
| grid24 | policy x reward x movement grid from the plan | 960 | 28,800 |
| halving round 1 | top screening rows + baselines matched on movement and window | 1,680 | 50,400 |
| halving round 2 | top 4 candidates only, 120 careers each | 480 | 14,400 |
| confirm | 3 finalists + matched baselines, 100 careers each, held-out seeds 300000+ | 1,800 | 54,000 |

**Gate 2 (does a learned policy beat the references on held-out seeds?).** Paired over seeds, Holm-corrected:

| Learned policy (default LinUCB) | vs designer | vs random | vs legacy | vs oracle |
|---|---|---|---|---|
| A* movement, 20 s windows | +0.088, pass | +0.027, pass | +0.026, pass | −0.053 |
| BFS movement, 10 s windows | +0.070, pass | +0.015, n.s. | +0.014, n.s. | −0.004 (n.s.) |
| BFS movement, 20 s windows | +0.052, pass | +0.011, n.s. | +0.019, pass | −0.014 |

- **Passed against the designer table everywhere.** Passed against random and legacy plan choice only with A* movement.
- **No tuned configuration beat the default** (policy_v001 warm start, alpha 0.5, lambda 1, gamma 0.995, tau 0.1). The three finalists scored 0.005–0.009 below it (not significant). The deployed configuration therefore stays as it is, and policy_v001 does not need retraining.
- **Movement is the largest factor.** It mostly shifts difficulty: with BFS the bots already keep the HP race near the band, so plan choice matters little (random is 0.020–0.025 below the oracle). With A*, plan choice matters (oracle − random = 0.080).
- **The policy does not concentrate on counters within a career.** The learned policies chose plans with normalized entropy 0.98–1.00 (1.0 = uniform); the oracle's entropy is 0.77.
- **Shorter windows help a little with BFS:** +0.015 [+0.002, +0.029] for LinUCB at 10 s vs 20 s (exploratory, raw p 0.027). The server keeps 20 s by default because 10 s was not tested with A*. Set `"window_s": 10` in `data/server_config.json` if every client uses BFS movement.

**Open items from the results.**

1. Make the policy concentrate faster: lower exploration (alpha, tau), a warm start trained with the client's movement mode, or pooling updates across players on the server (already the case online).
2. Repeat the confirmation with A* at 10 s windows before changing the server default.
3. Validate with human players (needs ethics approval). Scripted agents differ by construction, so real effects are likely smaller.
