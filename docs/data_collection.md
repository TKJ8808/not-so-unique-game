# Player Data: What Is Recorded, the Gaps, and What a Neural Model Needs

Status 2026-10-29. Real-player data collection needs ethics approval and has not started. This
describes what the code records today and what training a neural model on player behaviour would
require.

The current learner is **not** a neural network: it is LinUCB (a linear contextual bandit,
`brain/policy/linucb.py`), pretrained on simulated players by `sim/train.py`. The feature
statistics (`brain/data/feature_stats_v2.json`) and archetype prototypes
(`brain/data/archetype_prototypes.json`) also come from simulated players (`sim/calibrate.py`).

## 1. What is recorded today

Only **Commander mode** (`godot/scripts/main.gd`) records the human. It sends protocol v1
(`docs/protocol_v1.md`) to the brain server through `godot/scripts/brain_link.gd`:

| Message | When | Contents |
|---|---|---|
| `match_start` | start of a match | `match_id`, `level`, `round_duration`, `player_max_hp`, `roster`, `cover_points` (≤ 4,000), `contested`, `world_bounds` |
| `state` | 10 Hz | player `pos`, `vel`, `yaw`, `pitch` (always 0), `hp`, `ammo`, `near_cover`; each bot's `id`, `pos`, `hp`, `alive`; pickups once a second |
| `events` | every 0.25 s | `key` (category: MOVE_F/B/L/R, JUMP, DASH, RELOAD, USE, FIRE, OTHER; key-down only, no raw keycodes), `shot`, `hit`/`damage_dealt` (`amount`, `target`), `damage_taken` (`amount`, `source`), `kill`, `death`, `pickup` (`ptype`). The client keeps at most the newest 400 between sends |
| `match_end` | end | `outcome` (win, loss, timeout, abort) |

The server (`server/session.py`, `brain/match_brain.py`) turns these into **20 s decision windows**
and stores them in SQLite, `data/brain.db` (`server/storage.py`):

| Table | Contents |
|---|---|
| `matches` | id, anon_id, role, start/end time, outcome, policy versions, level, client version |
| `windows` | per 20 s window: the 22 behaviour features (`brain/features.py`: move fraction, speed, heading change, strafe ratio, jump and dash rate, accuracy, fire rate, reaction time, APM, inter-key timing, burstiness, input entropy, off-task keys, engagement distance, approach rate, retreat after damage, cover use, stationary streak, pickup rate, mean HP), the 29-value context vector, the plan chosen and its probability, archetype label, advantage, reward, plausibility |
| `event_batches` | the raw event list of each window, gzipped JSON |
| `players`, `sessions` | random player IDs and consent versions (browser role only) |

As of 2026-10-29: 22 Godot matches, 116 windows, 12,883 events.

Other logs: `data/logs/ai_calls/*.jsonl` (the AI fighters' prompts and answers; the human appears
only as text inside the prompts), `data/logs/server.jsonl` (server log, no gameplay).

## 2. Gaps

- **Per-tick state is discarded.** The 10 Hz samples are used to compute the window's features and
  then dropped; nothing stores trajectories. `ammo` and height are dropped on arrival, and `pitch`
  is always sent as 0.
- **Actions are incomplete.** Only key-down categories are logged: no key releases (so no hold
  times), no mouse movement or aim, crouch/parry/scope fall into OTHER or are not sent, and shots
  carry no aim direction.
- **Arena modes record nothing** about the human (Duel, Free-for-all, Teams, LAN).
- **No player identity or consent in Godot.** The game connects as role `desktop` with the shared
  client key, so its rows have `anon_id = NULL`: they cannot be grouped per player or deleted per
  player. The consent flow exists only in the Pygame browser build (`client/consent.py`).
- **Match metadata is not stored:** map, seed, round length, roster and cover points stay in memory.
- **No export script** writes a training dataset (no CSV/Parquet/NPZ exporter; no torch or sklearn).

## 3. What a behaviour model would need

| Group | Fields |
|---|---|
| Match header | consented player ID, mode, map, seed, level, difficulty, round length, bot roster, game version, outcome |
| State, every tick (10–20 Hz) | player position (x, y, z), velocity, yaw, pitch, health, ammo, weapon, crouched, scoped, on ground, near cover; each enemy's position, health, alive, visible to the player, current order |
| Actions, every tick | held keys (W/A/S/D, jump, sprint/dash, crouch, fire, reload, scope, parry) and mouse movement (yaw/pitch delta) |
| Events | shots with aim direction and whether they hit, damage with source, kills, deaths, pickups |
| Labels | the window's reward and advantage, the match result |

Estimated size: about 50 KB compressed per 3-minute match.

## 4. To build (not started)

1. A per-tick recorder in the Godot game (or in `MatchSession._state`/`_events`) writing the fields
   above with a match header.
2. A consent screen and a stable random player ID in Godot (role `web`-style token instead of the
   shared client key).
3. Store the match header in `matches`.
4. `tools/export_dataset.py`: join recordings with `windows` and `event_batches` and write Parquet
   or NPZ.
