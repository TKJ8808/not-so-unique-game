# System Architecture

**Rewritten 2026-10-23.** The September version (kept in `docs/archive/SYSTEM_ARCHITECTURE_2026-09.md`) described the original game's layers; parts of it did not match the code (see the correction entry in `dev_diary.md`).

Adaptive Arena is a shooter whose enemy bots are commanded by an adaptive AI. A contextual bandit (LinUCB) reads how the player behaves and picks one of eight counter plans every decision window; a small local LLM (Qwen2.5-1.5B) writes per-bot orders inside that plan. The goal is close fights: the reward targets an HP-race advantage between 0.40 and 0.50.

## 0. The game today (added 2026-10-29)

The game is now **Elder Mind**, a Godot 4.7 client (`godot/`, see `godot/README.md`). It talks to
the same Python service; the Pygame clients below are superseded but still work.

```
 Elder Mind (Godot 4.7, godot/)
   Commander mode ── WS /v1/ws (protocol v1, role desktop) ──► brain server (/v1, sections 1-6)
   AI fighters    ── WS /local/fighter ──► server/local_fighters.py ──► the fighter's model
                                            (local GGUF via llama.cpp, a local server, or a cloud
                                             API with the player's key from the OS keyring)
   Menu           ── HTTP /local/* ──► server/local_api.py (AI list, keys, model catalog, "Test it")
   Multiplayer    ── WS :2567 ──► server/colyseus/index.js (Node, Colyseus 0.18: lobby + relay;
                                   the host's PC runs the match)
```

`/local/*` answers only loopback requests with the local key (`data/admin.key`), so it always runs
on the player's own PC. Hosting: `docs/deployment.md` section 0. Recorded player data:
`docs/data_collection.md`.

## 1. Components (brain server)

```
 Pygame desktop client (client/)                 Browser build (web/, pygbag)
   offline: brain in-process                       WebSocket v1 + consent token
   server: WebSocket v1 + client key or token      (+ the player's own model key)
   (+ the player's own model key)                            │
          └──────────────────────────────────────┬───────────┘
                                                 ▼
                        Brain server  server/app.py  (FastAPI + uvicorn, 127.0.0.1:8000)
                                                 │
            ┌────────────────────────────────────┼─────────────────────────────────────┐
            ▼                                    ▼                                     ▼
   MatchSession per match              Shared live policy                      LLM scheduler
   server/session.py                   server/policy_store.py                  brain/llm/scheduler.py
   frames, roster, orders,             LinUCB snapshots, freeze,               one GPU worker, latest-only,
   plausibility gate, storage,         rollback, influence caps                stale drop; the player's own
   the player's engine (memory only)                                           engine, else the server model
            │
            ▼
   MatchBrain  brain/match_brain.py  (same code in the simulator, the server and the offline client)
```

| Path | Role |
|---|---|
| `brain/features.py` | Features v2: 22 behaviour features with formulas (movement, aim, key timing, off-task keys, cover use), 6 battlefield values and a bias, 29 values in total; z-scoring; HP-race advantage |
| `brain/archetypes.py` | Six archetype labels (RUSHER, CAMPER, FLANKER, LONG_RANGE, PANICKER, METHODICAL) with calibrated prototypes. Explanation only: shown in HUDs and logs, never used to choose plans |
| `brain/plans.py` | Eight counter plans (AMBUSH_CHOKE, PINCER_PUSH, SUPPRESS_ADVANCE, COLLAPSE_RUSH, BAIT_AND_PUNISH, ZONE_DENIAL, SPREAD_HUNT, PRESSURE_RELIEF), each with roles, aim and fire parameters and a template order generator |
| `brain/reward.py` | Flow band: 1 inside 0.40–0.50 advantage, falling linearly to 0 at 0.4 outside (asymmetric and Gaussian variants were tested) |
| `brain/policy/linucb.py` | Disjoint LinUCB: designer priors and simulation pretraining as warm start, discount gamma 0.995, softmax selection (tau 0.1) over UCB scores (alpha 0.5), logged propensities, atomic save and load |
| `brain/policy/baselines.py` | Designer table, fixed plan, random, legacy (port of `meta_controller.py`), oracle (simulation only) |
| `brain/llm/` | Prompt, role-constrained action sets, per-request roster grammar, validator, llama.cpp engine (CUDA, `flash_attn=True`), scheduler |
| `brain/protocol.py`, `brain/coords.py` | Protocol v1 message models; client frames (Pygame: meters, Y up; other scales and Z-up frames are accepted) |
| `brain/rules.py` | Safe AST evaluator for playbook conditions |
| `server/` | App, sessions, security, storage, policy store, configuration, admin dashboard |
| `sim/` | Headless simulator on the game's own arena, player physics and weapons; scripted archetype players |
| `client/` | Pygame desktop client (superseded): real input, the OpenGL renderer, HUD with the commander panel. `ai_profiles`, `key_pilot`, `model_catalog` and `pilot` are also used by the server's `/local` routes |
| `godot/` | Elder Mind, the Godot game (section 0) |
| `server/colyseus/` | Multiplayer relay |
| `tools/experiments/` | Experiment program, runner, results DB, statistics, report |

## 2. One decision window

Default window: 20 s (`server/config.py::window_s`). For each match, every window:

1. **Collect.** The client sends `state` at 10 Hz and `events` (key categories, shots, hits, damage, pickups, kills) about 4 times per second.
2. **Features.** At the window's end MatchBrain computes the 22 behaviour features, z-scores them, and smooths them across windows (EMA, alpha 0.5).
3. **Reward.** The finished window's advantage gives the reward under the flow band; windows without combat get the idle reward 0.5.
4. **Update.** If the window passes the plausibility gate (input rates a human can produce) and the influence cap (per player per 24 h, and at most 25% of recent updates), the shared LinUCB policy is updated.
5. **Choose.** LinUCB scores the 8 plans for the 29-d context and samples one with softmax; the probability is logged.
6. **Orders.** The plan's template generator writes one order per bot every 2 s (move target, hold, engage range). Orders are de-duplicated and sent in the client's own frame.
7. **LLM.** If enabled, every 8 s the scheduler asks Qwen for per-bot orders inside the plan. The grammar forces one order per living bot with an action allowed for its role. Valid answers replace template orders for the rest of the window; late or invalid answers are dropped.

## 3. Learning

| Stage | What | Where |
|---|---|---|
| Designer priors | Prior means for each plan from the archetype prototypes | `brain/priors.py` |
| Simulation pretraining | 64 simulated careers (1,920 matches) | `sim/train.py` → `data/policies/policy_v001` |
| Online, server | Every plausible window from every client updates one shared policy; snapshot after every match (`data/policies/live/vNNNNN`, keep 20) | `server/policy_store.py` |
| Online, offline client | The desktop client's own copy | `data/policies/desktop/latest` |

Operations: freeze and unfreeze updates, roll back to any kept snapshot (`/admin`, local only), backups with `tools/backup.py`.

## 4. Interfaces

- **Protocol v1** (WebSocket `/v1/ws`): `hello` → `welcome`, `match_start` → `match_ack`, `state`, `events`, `order_result`, `bot_spawned` / `bot_removed`, `match_end` → `match_summary`; server messages `plan`, `orders`, `broadcast`, `error`. Full reference: `docs/protocol_v1.md`.
- **Players' model keys**: `hello.llm` carries the player's own cloud model and key; the server uses it for that session only (`docs/llm_providers.md`).
- **HTTP**: `POST /v1/consent`, `POST /v1/data/delete`, `GET /v1/health`; admin pages under `/admin` (loopback only).

## 5. Security and privacy

| Measure | Detail |
|---|---|
| Authentication | Browser: consent token (HMAC, 30 days) and an allowed Origin. Desktop and sim on trusted machines: client key (`data/client_api_key`) |
| Model API keys | Only the player's own, from `hello.llm`: fixed cloud presets only, kept in memory for the session, never stored or logged. The server never reads keys from environment variables or files |
| Local-only endpoints | `/admin/*` refuses anything that is not a direct loopback request, including tunnelled requests |
| Limits | 64 KB per message; 20 messages/s for web and desktop; 10 consents per IP per hour; 20 concurrent matches |
| Input safety | Pydantic validation of every message; parameterized SQL; no `eval` |
| Stored data | `data/brain.db`: random player IDs, hashed IPs and tokens, matches, windows (features, plan, reward), event batches. No names, raw keys or text |
| Deletion | `POST /v1/data/delete` removes a player's rows; updates already applied to the policy remain |
| Secrets | `data/secret.key`, `data/client_api_key`, `data/admin.key` (gitignored) |

## 6. Measured performance

| What | Result | Source |
|---|---|---|
| Simulation throughput | 45–55 matches/s (A*), about 21/s (BFS) on 16 workers | `docs/simulator.md` |
| LLM orders | Roster grammar 60/60 valid, p50 2.96 s, p95 4.47 s (benchmark under CPU load) | `docs/report/llm_bench.md` |
| Server under load | 6 real-time clients: 76/76 LLM answers valid, p50 2.0 s, p95 4.1 s, 0 errors | `docs/report/server_load_test.md` |
| Desktop client | 106 FPS at 1280x720 with the OpenGL renderer (RTX 4060 Laptop) | `data/client_smoke/offline.json` |
| Policy vs baselines | Beats the designer table everywhere; beats random only with A* movement | `docs/report/simulation_results.md` |

## 7. The original game

The September game now lives in `legacy/pygame_v1/`: `main.py` with `bot.py`, `meta_controller.py`, `player_model.py`, `vector_db.py`, `llm_commander/` and `networking/` (it also uses the root `rag_system/`, `settings.py`, `arena.py`, `player.py`, `bullet.py` and `weapons/`). It still runs (`python legacy/pygame_v1/main.py`) but is not connected to the brain server. Its strategy selector is the "legacy" baseline in the experiments (ported into `brain/policy/baselines.py`). Known gaps are listed in the `docs/history/dev_diary.md` correction entry.

## 8. Limitations

- All learning results come from scripted simulated players. Validation with people needs ethics approval and has not started.
- Bot movement changes difficulty more than plan choice does (`docs/simulator.md`).
- Within a 30-match career the policy's plan choices stay close to uniform.
