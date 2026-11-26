# Brain Server Protocol v1

**Server:** `server/app.py` (start with `startserver.bat` or `uvicorn server.app:app --host 127.0.0.1 --port 8000`)
**Message models:** `brain/protocol.py` (pydantic; anything not listed here is ignored)
**Session logic:** `server/session.py`
**Status:** implemented and covered by `tests/test_server.py`; examples below were captured from a real run with `python -m tools.protocol_examples`.

The protocol connects a game client (the Pygame desktop client, its browser build, or the headless simulator) to the shared brain. The client sends what it observes; the brain picks a counter plan every decision window (LinUCB) and sends per-bot orders. Bots always move and fight locally, so the network only affects how fresh the orders are, never how smoothly bots move.

---

## 1. Endpoints

| Endpoint | Who | Purpose |
|---|---|---|
| `WS /v1/ws` | web, desktop, sim | Protocol v1 (this document) |
| `POST /v1/consent` | web | `{"anon_id": "<uuid4>", "consent_version": "2026-10-v1"}` returns `{"token": "...", "expires_in_s": 2592000}` |
| `POST /v1/data/delete` | web | `{"token": "..."}` deletes that player's stored matches, windows and events |
| `GET /v1/health` | anyone | `{"ok": true, "protocol": 1}` |
| `GET /admin`, `/admin/status`, `/admin/logs`, `POST /admin/policy/{freeze,unfreeze,rollback}` | you | Local machine only, header `X-Admin-Key` (value in `data/admin.key`) |

Only `/v1/*` is meant to be reachable from the internet. Admin routes refuse any request that is not a direct loopback connection, including requests that carry proxy headers (Cloudflare adds them).

---

## 2. Connection lifecycle

1. Open `WS /v1/ws`.
2. Within 5 s send `hello`. The server replies `welcome` or `error` + close (code 1008).
3. Send `match_start`. The server replies `match_ack`, then on the next `state` the first `plan` and `orders`.
4. During the match: `state` at 10 Hz, `events` batches about every 250 ms, `order_result` when a move finishes or fails, `bot_spawned` / `bot_removed` when the roster changes.
5. Send `match_end`. The server closes the last window, updates the shared policy, saves a policy snapshot and replies `match_summary`.
6. You may send another `match_start` on the same connection.

**Resume.** If the socket drops mid-match, reconnect within 30 s and send `hello` with `"resume_session": "<session_id from welcome>"`. The reply is `welcome` with `"resumed": true` and the match continues. After 30 s the match is closed as `abort`.

---

## 3. Coordinates, units and time

Every position you send or receive is in **your own frame**, declared once in `hello.world`:

| Client | `units_per_meter` | `up_axis` | Ground plane |
|---|---|---|---|
| Pygame desktop / web build / simulator | 1.0 | `"y"` | x, z |

- **Brain frame:** meters, y up. Other frames are accepted too: `units_per_meter` scales every position, and `"up_axis": "z"` maps a Z-up client as `x = X/u`, `z = Y/u`, `y = Z/u`, converting back on output. Tactical distances (flank offsets, retreat distances) are defined in meters, so they come out at the right scale in any frame.
- **Yaw (degrees):**
  - Y-up clients: forward = (sin yaw, -cos yaw) on (x, z), the Pygame convention.
  - Z-up clients: send yaw with 0 = +X and 90 = +Y; the server adds 90 internally.
- **Velocity:** client units per second, same frame. If you send zero, the server estimates it from successive positions.
- **Order heights:** order targets keep the bot's own last reported height on the up axis, so navigation projection works as usual.
- **Time `t`:** seconds since match start on your clock, increasing within a match. The server only compares times inside one match.
- **IDs:** `bot_id` is any stable string up to 40 characters. Use the same ID for the whole match. Do not reuse an ID for a different bot, and do not fall back to array indexes.

---

## 4. Authentication and limits

| Role | Credential in `hello` | Extra checks |
|---|---|---|
| `web` | `token` from `POST /v1/consent` (HMAC, 30 days) | `Origin` header must be in `allowed_origins` (`data/server_config.json`) |
| `desktop` | `api_key` = contents of `data/client_api_key` | Optional `local_profile_id` requires a direct loopback connection and `local_profile_key` |
| `sim` | `api_key` = contents of `data/client_api_key` | none. Scripted simulated players (mock clients, `python -m client --autoplay`) |

`data/client_api_key` is one shared secret for trusted machines (it was called `data/ue5_api_key` before 2026-10-29; the server renames the old file). Never ship it in a build you give to players: public players use the consent token (`--role web` on the desktop).

The role is stored with every match (`data/brain.db`, table `matches`), so analyses can separate human play (`web`, `desktop`) from scripted play (`sim`).

| Limit | Value |
|---|---|
| Message size | 64 KB (larger: `error` `too_large`) |
| Message rate per connection | web and desktop 20/s (burst 40); sim 5000/s (above: `error` `rate_limited`) |
| Consent tokens per IP | 10 per hour (HTTP 429) |
| Concurrent matches | 20 (above: `error` `server_full`) |
| Matches using the server's own model at once | 4 (others get template orders; `match_ack.llm` is false). Matches with the player's own key (`hello.llm`) do not count |
| Invalid or rejected messages | connection closed after 50 |
| Events per batch / bots per state / cover points | 400 / 16 / 4,000 |

Origin is checked to stop other web pages from using a player's token. It is not authentication on its own; the token is.

---

## 5. Client to server messages

### hello

```json
{"type": "hello", "protocol": 1, "role": "web", "token": "<token from /v1/consent>",
 "client_version": "web-1", "world": {"units_per_meter": 1.0, "up_axis": "y"},
 "llm": {"preset": "openai", "model": "<model name>", "api_key": "<the player's own key>"}}
```

Desktop and sim clients send `"role": "desktop"` (or `"sim"`) and `"api_key": "<data/client_api_key>"` instead of `token`. Optional: `"resume_session": "<session_id>"`.

The local Godot game may send `"local_profile_id": "<profile id>"` and `"local_profile_key": "<data/admin.key>"` as an alternative to `llm`. The server resolves this profile from its local AI profile store, so provider credentials stay server-side. These fields are accepted only for `desktop` connections from loopback with a valid local profile key; they are not available to web clients or remote hosts. The local profile key is used only for this check and is not stored or logged.

**`llm` (optional): the player's own model.** The server commands this player's bots with that model, billed to the player's key:

| Field | Notes |
|---|---|
| `preset` | A fixed cloud provider: `openai`, `gemini`, `anthropic`, `groq`, `openrouter`, `together`, `deepseek`, `mistral`, `xai`. Local servers and custom URLs are refused, so the server never connects to an address a player chose |
| `model` | The model name as the provider lists it |
| `api_key` | Up to 400 characters. Kept in memory for this session only (dropped when the session closes, or 30 s after a disconnect); never stored, logged or sent anywhere except that provider |

Without `llm` or `local_profile_id`, the bots use the server's own model if the operator set one up (a local model, no key), else template orders. The server operator never supplies cloud API keys.

### match_start

| Field | Type | Notes |
|---|---|---|
| `match_id` | string, 1–64 | Your own ID |
| `level` | int 1–10 | Default 1 |
| `map_seed` | int, optional | For your records |
| `round_duration` | seconds, default 180 | Used for the time-of-match context |
| `player_max_hp` | number, default 100 | Advantage is an HP race, so this must be right |
| `roster` | list of `{bot_id, type, max_hp}`, 1–16 | `max_hp` must be the bot's real maximum health |
| `cover_points` | list of `[x, y, z]`, up to 4,000 | Spots next to walls or low cover. Used by AMBUSH, SUPPRESS, BAIT, ZONE and RELIEF plans |
| `contested` | list of `[x, y, z]`, up to 64 | Zones worth holding (ZONE_DENIAL) |
| `world_bounds` | `[[x, y, z], [x, y, z]]`, optional | Two opposite corners of the playable area. Default (0,0,0)–(800,0,600); clients with another map size should send it, or targets are only loosely clamped |

Example (Pygame frame, trimmed):

```json
{"type": "match_start", "match_id": "sim-4", "level": 1, "map_seed": 4, "round_duration": 45.0,
 "player_max_hp": 100,
 "roster": [{"bot_id": "0", "type": "BOT", "max_hp": 80}, {"bot_id": "1", "type": "BOT", "max_hp": 80}],
 "cover_points": [[403.125, 0.0, 182.333], [399.0, 0.0, 187.5]],
 "contested": [[190.625, 0.0, 287.5]],
 "world_bounds": [[0.0, 0.0, 0.0], [800.0, 0.0, 600.0]]}
```

### state (10 Hz)

| Field | Notes |
|---|---|
| `t` | Seconds since match start |
| `player.pos`, `player.vel` | `[x, y, z]` in your frame |
| `player.yaw`, `player.pitch` | Degrees (section 3) |
| `player.hp` | Current health |
| `player.ammo` | Optional |
| `player.near_cover` | true if the player is within 1.5 m of a wall or low cover (computed by the client) |
| `bots[]` | `{id, pos, hp, ammo?, state?, alive}` for every bot. Bots not reported for 5 s are dropped from the roster |
| `pickups[]` | Optional `{ptype, pos}`; omit when unchanged |

```json
{"type": "state", "t": 0.1,
 "player": {"pos": [499.068, 0.0, 456.609], "vel": [11.126, 0.0, 4.495], "yaw": 22.0,
            "pitch": 0.0, "hp": 100, "near_cover": false},
 "bots": [{"id": "0", "pos": [198.731, 0.0, 177.762], "hp": 80, "ammo": 20, "alive": true}],
 "pickups": [{"ptype": "ammo", "pos": [695.172, 0.0, 486.542]}]}
```

### events (batched, about every 250 ms)

`{"type": "events", "seq": <increasing int>, "items": [...]}`. Each item has `t` and `kind`:

| kind | Extra fields | Meaning |
|---|---|---|
| `key` | `cat` | One key or button press. `cat` is a category, never a raw keycode: `MOVE_F`, `MOVE_B`, `MOVE_L`, `MOVE_R`, `JUMP`, `DASH`, `FIRE`, `WEAPON`, `USE`, `RELOAD`, `OTHER` (any key not bound to a game action) |
| `shot` | | The player fired one projectile |
| `hit` | `amount`, `target` | A player projectile hit bot `target` |
| `damage_dealt` | `amount`, `target` | Health the player removed from bot `target` (send with `hit`, or alone for melee) |
| `damage_taken` | `amount`, `source` | Health the player lost; `source` = the bot that caused it |
| `pickup` | `ptype` | The player collected a pickup |
| `kill` | `target` | The player killed bot `target` |
| `death` | | The player died |

The behavior features (`brain/features.py`) come from these events and the state samples. Key timing (inter-key intervals, bursts, off-task keys), accuracy, reaction time after taking damage, engagement distance and retreat-after-damage all need the events; without them those features fall back to the population average.

### bot_spawned / bot_removed

```json
{"type": "bot_spawned", "bot": {"bot_id": "7", "type": "TANK", "max_hp": 120}}
{"type": "bot_removed", "bot_id": "7"}
```

### order_result

Report what happened to an order's move request:

```json
{"type": "order_result", "order_id": 12, "bot_id": "2", "status": "FAILED"}
```

| status | Server reaction |
|---|---|
| `SUCCESS` | Reached the target; nothing sent |
| `FAILED` / `BLOCKED` | New `orders` for that bot with an alternative target (rotated around the player, getting closer on each retry) |
| `ALREADY_AT_GOAL` | For hold orders, nothing. For other orders, a new order toward the player's current position |

### match_end

```json
{"type": "match_end", "outcome": "timeout", "t": 45.05}
```

`outcome`: `win` (player won), `loss` (player died), `timeout`, `abort`.

---

## 6. Server to client messages

### welcome

```json
{"type": "welcome", "session_id": "s3_1a2b3c4d", "protocol": 1, "policy_version": 15, "resumed": false,
 "llm": true, "llm_source": "player_key"}
```

| Field | Meaning |
|---|---|
| `llm` | A language model can command this session's bots |
| `llm_source` | `player_key` (`hello.llm`), `local_profile` (the guarded server-side profile), `server` (the server's own model), or `null` |
| `llm_error` | Only when a supplied model/profile was refused. The connection still works with the server's model or template orders |

A wrong key is not detected at connect time (that would cost the player a request). The provider then refuses each request and the bots keep their template orders.

### match_ack

```json
{"type": "match_ack", "match_id": "sim-4", "policy_version": 1, "llm": false}
```

`llm` is true when this match uses the player's own model, or got one of the server model's slots.

### plan (start of every decision window, 20 s by default)

```json
{"type": "plan", "window_id": 0, "plan_id": "ZONE_DENIAL",
 "strategy_vector": [0.4, 0.85, 0.4, 0.5, 0.3, 18.0], "formation": "DEFENSIVE_CLUSTER",
 "aim_noise": 0.03, "fire_mult": 1.0, "lead": 0.7,
 "archetype": {"label": null, "scores": null, "signals": []},
 "rationale": "Hold pickups and contested zones.", "propensity": 0.125,
 "roles": {"0": "DEFENDER", "1": "DEFENDER"}, "policy_version": 1,
 "blackboard": {"Strategy": "ZONE_DENIAL", "Roles": {"0": "DEFENDER", "1": "DEFENDER"}}}
```

| Field | Use on the client |
|---|---|
| `plan_id` | One of `AMBUSH_CHOKE`, `PINCER_PUSH`, `SUPPRESS_ADVANCE`, `COLLAPSE_RUSH`, `BAIT_AND_PUNISH`, `ZONE_DENIAL`, `SPREAD_HUNT`, `PRESSURE_RELIEF` |
| `aim_noise` | Standard deviation of bot aim error in radians (already scaled by the player's pressure) |
| `fire_mult` | Multiply the bots' fire rate by this |
| `lead` | Fraction (0–1) of the player's movement bots should lead when aiming |
| `strategy_vector` | Legacy 6 values `[aggression, accuracy_mod, dodge_freq, retreat_bias, flank_tend, rush_dist]` for older bot code |
| `archetype` | Explanation only (HUD, logs): label, scores, top signals. `null` until the first window has data |
| `roles` / `blackboard` | Suggested behavior-tree keys: `Strategy` (plan) and each bot's `Role` |
| `propensity` | The policy's probability of this plan (logged for off-policy evaluation) |

### orders (when a target changes by more than 1.5 m, the action changes, or every 6 s)

```json
{"type": "orders", "window_id": 0, "source": "template",
 "orders": [{"order_id": 1, "bot_id": "0", "action": "DEFEND", "role": "DEFENDER",
             "target_pos": [695.17, 0.0, 486.54], "hold": true, "engage_range_m": 45.0, "ttl_s": 6.0}]}
```

| Field | Meaning |
|---|---|
| `order_id` | Unique within the session; echo it in `order_result` |
| `action` | `ATTACK`, `FLANK`, `BAIT`, `HOLD_COVER`, `SUPPRESS`, `ADVANCE`, `DEFEND`, `SEARCH`, `RETREAT` |
| `target_pos` | Ground target in your frame (the up value is the bot's own last height) |
| `hold` | true: stay at the target once there and fight from it. false: the bot may leave the target to engage |
| `engage_range_m` | If the bot sees the player closer than this (meters), it may stop moving and fight. 0 (RETREAT) means keep moving |
| `ttl_s` | The order is current for this long; a refresh normally arrives before it expires |
| `source` | `template` (rule-generated from the plan) or `llm` (written by the LLM commander within the plan's allowed actions) |

### broadcast

```json
{"type": "broadcast", "text": "The player is stationary, we'll ambush them from all sides."}
```

Commander callout from the LLM (at most 100 characters, control sequences removed). Show it in the HUD or ignore it.

### match_summary

```json
{"type": "match_summary", "match_id": "sim-4", "windows": 3, "windows_used_for_update": 3, "policy_version": 2}
```

`windows_used_for_update` is lower than `windows` when windows were rejected by the plausibility check (impossible input rates, perfectly regular key timing, teleporting) or by the per-player influence cap.

### error

```json
{"type": "error", "code": "no_match", "message": "send match_start first"}
```

| code | When |
|---|---|
| `hello_required` | First message missing, late or invalid |
| `auth` | Bad or missing token / api_key |
| `origin` | Web client from an origin not in the allowlist |
| `world` | Invalid `world` frame |
| `no_match` | Match message before `match_start` |
| `server_full` | Too many concurrent matches |
| `too_large` | Message over 64 KB |
| `rate_limited` | Over the role's message rate |
| `invalid` | Message failed validation (the message text says which field) |

---

## 7. What each action means

| Action | Typical role | Expected bot behavior |
|---|---|---|
| `ATTACK` | ASSAULT, FLANKER (after reaching the flank) | Move to the player and fight |
| `FLANK` | FLANKER, PUNISHER | Move to the side point, then attack |
| `BAIT` | BAIT | Show yourself at the target, retreat if chased |
| `HOLD_COVER` | HOLDER | Stay at the cover point and fire when the player is in range |
| `SUPPRESS` | SUPPRESSOR | Hold a distant cover point and keep firing |
| `ADVANCE` | ADVANCER | Move cover to cover toward the player |
| `DEFEND` | DEFENDER | Hold a pickup or contested zone |
| `SEARCH` | HUNTER | Sweep around the player's last known position |
| `RETREAT` | REGROUP, BAIT | Move away from the player without stopping to fight |

---

## 8. The decision loop on the server (for reference)

- **Every 20 s window:**
  - compute the 22 behavior features from that window's events and states;
  - compute the player's advantage as an HP race (share of the bots' HP pool removed vs share of the player's HP removed);
  - reward the previous plan with the flow band (best when the advantage is 0.40–0.50);
  - update LinUCB unless the window was implausible, capped or the policy is frozen;
  - choose the next plan with softmax over the UCB scores.
- **Every 2 s:** the plan's template generator refreshes orders.
- **LLM (when this session has one):** every 8 s the commander receives the plan, the bots' roles and the battlefield, and asks the player's own model (or the server's). A per-request schema (a grammar for local models) forces one order per living bot with actions allowed for its role. Valid answers replace template orders for the rest of the window; anything late or invalid is dropped and templates continue.

---

## 9. Testing a client

```powershell
.\.venv\Scripts\python.exe -m uvicorn server.app:app --host 127.0.0.1 --port 8000
.\.venv\Scripts\python.exe -m tools.mock_client                     # role sim (data/client_api_key)
.\.venv\Scripts\python.exe -m tools.mock_client --role web          # browser path through /v1/consent
.\.venv\Scripts\python.exe -m tools.mock_client --llm openai:<model>  # with your own key (asked, hidden)
.\.venv\Scripts\python.exe -m tools.protocol_examples               # print real example messages
.\.venv\Scripts\python.exe -m tools.admin_status                    # server status (policy, LLM, storage)
```
