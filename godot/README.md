# Elder Mind (Godot 4.7)

The game opens on the "ELDER MIND" title (`scenes/intro.tscn`; the window's boot image is the
same title, `assets/ui/splash.png`, so the engine logo never shows), then the menu. It runs full
screen; F11 or Alt+Enter switches to a window and back (remembered). Fonts: Cinzel and Cinzel
Decorative (SIL Open Font License, `assets/fonts/OFL_Cinzel.txt`).

## Commander mode: a 10-level campaign

An AI commander (the brain server) directs a squad of aliens against you (`scripts/main.gd`).

| Level | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 |
|---|---|---|---|---|---|---|---|---|---|---|
| Aliens (`squad_size`) | 4 | 5 | 5 | 6 | 6 | 7 | 7 | 8 | 8 | 8 |
| Alien health (`squad_hp`) | 80 | 90 | 100 | 110 | 120 | 130 | 140 | 150 | 160 | 170 |

- Aim noise scales from 1.3× (level 1) to 0.65× (level 10), and fire rate from 0.8× to 1.25×,
  on top of the plan the commander picks.
- **Win:** the round report says **Next level** and moves on after 8 s (`NEXT_MATCH_S`).
- **Loss or time-out:** it says **Play again** and waits.
- **Level 10 won:** "All 10 levels cleared" with Play again; it never wraps back to level 1.
- The highest level reached is saved (`user://prefs.json`, key `commander`); the menu's "Start at"
  row offers Level 1 or "Continue · level N of 10". `--autoplay` and `--no-save` runs never save.
- Esc pauses (the world stops) with Resume and Back to menu.
- Checked by `tools/test_commander_exit.gd` (13 checks: pause, Play again after a loss, Next level
  after a win, no wrap after level 10, Back to menu).

## One screen for every mode

Commander mode's HUD (`scripts/hud.gd`) extends the fighter matches' HUD (`scripts/arena_hud.gd`),
so vitals, ammo, clock, crosshair, chat and menus look the same on every map and in every mode.
Commander adds the commander's card (its plan and its read of your play style), its callouts in
the chat, the link status, the level banner and the campaign strip on the round report. (The
earlier difference between the two maps came from the mode, not the map.)

## Crouch

C (hold) crouches every fighter and bot. The Mixamo set has no crouch clip, so `scripts/crouch_pose.gd`
(a `SkeletonModifier3D`, the skeleton's first modifier) bends the hips, knees and ankles on top of
whatever clip plays and lowers the hips by exactly what the planted foot rose, so the feet stay on
the ground. Idle becomes a crouch, walking becomes a crouch walk (walk clips at a slower rate),
crouched speed is 3 m/s and the collision height 1.1 m. The camera lowers smoothly (2.8 m/s).
Rigs without leg bones fall back to a vertical squash. `tools/preview_crouch.gd` renders the
soldier and the alien standing, crouched and crouch-walking.

## Multiplayer fight (Colyseus)

"Multiplayer fight" in the menu: one player hosts, the others join; AI fighters can be added and
run on the host's PC with its AI models. Built on Colyseus 0.18: the official Godot SDK
(`addons/colyseus`, GDExtension 0.18.9, Windows binaries) and a small server,
`server/colyseus/index.js` (a `fight` room: lobby, teams, rules, start/end, and a relay for the
match messages; `GET /fights` lists open fights).

- **Host a fight:** the game starts the server itself (`node server/colyseus/index.js`, port 2567)
  and creates the room. Once, before the first time: `npm install` in `server/colyseus`.
- **Join:** fights on the same network show up by themselves (UDP probe on port 47811); or type
  the host PC's address (or any Colyseus server URL) and press "Look".
- **In the match:** the host's PC runs the fight (hits, kills, respawns, pickups, AIs) and sends
  snapshots 20 times a second; every other PC moves its own player itself and sends its position,
  aim and shots 30 times a second. Other players appear as the operator character.
- Checked on one PC with two game instances: host + joining player + one AI, 42 s; the host and
  the joining PC ended with the same score (host 4, joiner 0 kills / 2 deaths, AI 0 / 2).
- Firewalls: allow TCP 2567 (and UDP 47811 for finding fights) on the host PC.

## Latency and the AI call log

- Every AI card shows its model's speed live: the last, median and slowest answer (for "Presses
  every key": the time to the first key), coloured green under 1 s, yellow under 3 s, red above,
  and a bar graph of the last 24 answers. Times are measured in the game, so they include the
  trip to the AI service (and to the provider for a cloud model). The results table has a
  "Latency (median)" column; the AI list in the menu shows each model's speed from its last test.
- Every request and answer goes to `data/logs/ai_calls/<time>.jsonl` (one file per match, the
  newest 50 kept, on this PC only): the fixed prompt once, then per call the text sent, the raw
  answer, what the game made of it, the time to the first key and to the whole answer, and token
  counts. `python tools/ai_log_summary.py` summarises the newest one.
- Measured: requests do not grow during a match (each is the same fixed prompt plus a ~60-token
  situation; ~1,900 prompt tokens in key mode, the same in the first and last third of a
  90-second match), and a local model's speed stays the same (Qwen 2.5 1.5B: first key 0.11 s,
  whole answer 0.40 s, start to end). Slow cloud answers come from the provider limiting how often
  a key may ask (Gemini's free tier: three quick answers, then ~11 s each).
- Cloud models are therefore paced: an answer much slower than the model's best doubles the wait
  between requests (up to 6 s); fast answers shorten it again. The card says when a model is
  paced. Gemini 3.1 Flash-Lite in key mode: 1 answer in 75 s unpaced, 18 answers in 90 s (3-4 s
  each) paced.

## AIs without a working model do not play

An AI fighter with a model joins only once its model has loaded; if it cannot load, it does not
join at all (a note says why), and if nobody is left to fight the match does not start. The
built-in playbook plays only when you choose "Built-in playbook" for a slot. A model fighter never
falls back to it: before its first call it stands still, a tactics model keeps its last call while
it thinks, and a key-pressing model keeps its last move for up to 1 s, then waits for its next keys.

## Maps and animation

Choose in the menu ("Map") or with `--map city|wilds`.

- **City streets** (default) is a closed downtown block built from code (`scripts/city_builder.gd`):
  an avenue and two cross streets, a plaza with the Elder Mind monument, six blocks of buildings each
  cut by an alley, a container yard, a back street, and a ring of tall buildings as the map's edge.
  Every wall is solid and every surface you see has matching collision. Surfaces use CC0 Poly Haven
  textures and props (`assets/city`, `tools/fetch_polyhaven.py`). About 1.5 s to build, 1,031 spawn
  spots, 215 cover points. The old street pack (`assets/props/city_street`) is no longer used and
  is not in git.
- **Open hills** is generated from a seed (`scripts/world.gd`, 220 × 220 m, fights inside a 70 m
  circle). Its look is in `scripts/wilds_look.gd` (visuals only; `world.gd` keeps collision, cover
  and navigation):
  - textured ground (`shaders/wilds_terrain.gdshader`): grass at two scales with macro noise,
    rocky dirt on trails and worn patches, rock on slopes;
  - dirt trails from the centre to each ruin and between neighbouring ruins, worn patches at the
    centre and at every ruin;
  - ruins of mossy stone with crumbled tops, pillar stubs and rubble; lumpy boulders (collision
    0.9× the drawn size); wooden crate stacks; pine and broadleaf trees (only trunks collide);
  - visual-only grass (`shaders/wilds_grass.gdshader`, wind sway, fades with distance, 12 m chunks),
    bushes and pebbles as MultiMeshes, skipped in headless runs;
  - a belt of 150 trees outside the play area so the horizon is a forest edge.
  About 1.0 s to build, 122 cover points, 2,423 navigation polygons. `tools/preview_wilds.gd`
  renders it from six places.
- Movement clips from the shooter pack and the loose Mixamo files: walk, rifle run, run and walk
  backwards, strafe left/right, firing, death, jump forward, grenade throw (in
  `assets/characters/soldier/anims/`). The body picks them from the direction it moves. Clips
  are loaded and converted once per game and shared by every fighter.

# Adaptive Arena 3D (Godot 4.7): the original notes

A 3D client for the same brain server the Pygame game uses. You fight a squad of bots in a small
open world; the brain server (`server/app.py`) reads how you play, picks a counter plan every
decision window (LinUCB) and sends every bot its orders over protocol v1 (`docs/protocol_v1.md`).
Nothing in the Python brain changed for this: the Godot client is one more protocol v1 client.

## Run

```powershell
powershell -ExecutionPolicy Bypass -File godot\play.ps1            # starts the brain server if needed, then the game
powershell -ExecutionPolicy Bypass -File godot\play.ps1 -Offline   # no server: bots attack on their own
```

The Godot editor is in `.tools\godot\` (4.7.2 stable, checksum verified, not in git). To edit,
open `Godot_v4.7.2-stable_win64.exe` and import `godot/project.godot`.

Controls: WASD move, mouse aim, left click shoot, right mouse (hold) 4x scope, Space jump,
Shift sprint, C crouch (hold), K parry, R reload, V first/third person, Esc releases the mouse
(click to capture it again), Enter starts the next match on the round-end screen.

Every fighter and bot carries the AKM from `assets/props/akm` (`scripts/gun.gd`) with a 4x scope
on its rail; shots and tracers leave its muzzle, with recoil and a muzzle flash. The FBX does
not link its textures, so `gun.gd` builds the materials from the texture files by name. Holding
the right mouse button moves the camera to the eye, zooms 70° to 17.5° and shows the scope view
(`scripts/scope_overlay.gd`: duplex reticle, mil marks, lit centre dot); you walk at 3.5 m/s,
the mouse turns 4x slower, and the scope comes down while reloading.

Pickups use the models in `assets/props` (`scripts/pickup_visual.gd`), each with a glow in its
colour: the syringe is the med kit (+40 health), the green drum is ammo (+30), and the power-ups
are the blue nitro tank (shield: no damage for 5 s, a blue bubble), the red jerry can (speed:
1.5x for 6 s) and the orange nitro tank (triple shot: three rounds per shot for 6 s). Fighter
matches have two med kits, one ammo drum and one power-up that changes kind every time it comes
back (15 s), as in the Pygame game; Commander mode keeps two med kits and two ammo drums.
`tools/preview_pickups.gd` renders them all next to a soldier.

## What is in it

| File | Contents |
|---|---|
| `scripts/world.gd` | Both maps: the wilds from a seed (220 x 220 m terrain, ruins in a ring, rocks, crates, trees, tree line) or the city (`city_builder.gd`); pickups, sky, sun and fog, navigation mesh, spawn spots. Cover points and contested zones for the brain |
| `scripts/city_builder.gd` | The city map built from code |
| `scripts/wilds_look.gd`, `shaders/wilds_*.gdshader` | How the wilds look (ground, trails, ruins, trees, grass, scatter) |
| `scripts/crouch_pose.gd` | The procedural crouch |
| `scripts/sfx.gd` | Every sound (`assets/audio`, made by `tools/make_sfx.py` plus Kenney CC0) |
| `scripts/player.gd` | Third-person player controller, hitscan rifle, reload, crouch, parry, telemetry (key categories, shots, hits, damage, pickups) |
| `scripts/bot.gd` | A bot: follows the brain's orders on the navigation mesh, fights inside the engage range with the plan's aim noise and fire rate, reports `order_result` |
| `scripts/brain_link.gd` | Protocol v1 over a WebSocket: hello, match_start, 10 Hz state, batched events, order_result, match_end; reconnect and session resume |
| `scripts/character_visual.gd` | Mixamo characters and animations, or box soldiers when there are none |
| `scripts/hud.gd` | Commander mode's screen: `arena_hud.gd` plus the commander's card, callouts, link status, level banner, campaign strip |
| `scripts/main.gd` | Commander mode: the 10-level campaign, the game loop, saved progress, command-line options |
| `assets/characters/README.md` | How to add Mixamo characters |
| `tools/check.ps1` | Compile every script inside the game (prints `COMPILE_OK`) |
| `tools/run.ps1` | Run the game with arguments and a time limit; prints script errors and `AA_ARENA` / `AA_SUMMARY` |
| `tools/test_commander_exit.gd` | Commander pause, exit and level progression (13 checks, `COMMANDER_EXIT_OK`) |
| `tools/preview_city.gd`, `preview_wilds.gd`, `preview_crouch.gd`, `city_probe.gd` | Renders of the maps and the crouch; a top-down map of the city's walkable ground |
| `tools/make_test_character.gd`, `tools/test_visual.gd` | A generated rigged test character and a loader test |

The world is in meters with Y up, which is the brain's own frame, so positions go to the server
as they are (`{"units_per_meter": 1, "up_axis": "y"}`). Yaw is converted (Godot faces -Z and
turns counter-clockwise; the brain's forward is (sin yaw, -cos yaw)).

## Command line (after `--`)

| Option | Meaning |
|---|---|
| `--brain-url ws://host:port/v1/ws` | Brain server (default `ws://127.0.0.1:8000/v1/ws`) |
| `--offline` | No server |
| `--api-key-file PATH` | The server's client key (default `data/client_api_key`) |
| `--llm-preset P --llm-model M --llm-key K` | Your own cloud model commands the bots (`hello.llm`) |
| `--level N`, `--seed N`, `--round-s S` | Start level (1–10), world seed, round length |
| `--map city\|wilds` | The map |
| `--autoplay` | A scripted player (tests; progress is not saved) |
| `--no-save` | Do not save Commander progress |
| `--seconds S` | Quit after S seconds and print a JSON summary (`AA_SUMMARY ...`) |
| `--screenshot PATH --screenshot-at S` | Save one frame (not with `--headless`) |
| `--debug` | Print positions and bot state every 5 s |

## Checked

- **Scripts:** all parse in Godot 4.7.2 (`tools/check.ps1`).
- **Offline, headless, scripted player:** 5 matches in 90 s (10–18 s each), wins at every level.
- **Against the live brain server:** 4 matches in 75 s (2 wins, 2 losses), 4 plans, 27 order
  messages, and 4 match summaries back, with policy versions rising.
- **Rendering:** a windowed run showed the world, the HUD and the plan from the server.
- **Mixamo loader:** tested with a generated rigged character and a separate animation file,
  the way Mixamo files come. The model loaded, the animation track resolved to the skeleton,
  and run played. **Not yet tried with real Mixamo downloads.**

## Fighter matches (Duel, Free-for-all, Teams, AI vs AI)

The menu (`scenes/menu.tscn`) picks the mode, an AI for every slot and the rules, then opens
`scenes/arena.tscn`. Every fighter has the same body (`scripts/fighter.gd`): humans and AIs move,
aim and shoot under the same rules. The human is the soldier; AI fighters are aliens.

| File | Contents |
|---|---|
| `scripts/arena.gd` | Teams, kills, 3 s respawns away from enemies, pickups, first-to-N or time limit, pause, results, command line |
| `scripts/fighter.gd` | The shared body: rifle, reload, crouch, parry, name tag and speech bubble; camera for the human |
| `scripts/fighter_ai.gd` | The pilot (Godot version of `client/pilot.py`): sight, hearing and radar, the seven tactics on the navigation mesh, human-like aim for the chosen skill, the rules fallback, and the same situation report |
| `scripts/fighter_link.gd` | WebSocket to the local AI service (`/local/fighter`, `server/local_fighters.py`), which asks each fighter's model with the Pygame prompts |
| `scripts/arena_hud.gd` | Score and time, kill feed, a card per AI (tactic, reason, model or playbook, latency, errors), chat, pause menu, results table |

Test a match without the menu (after `--`): `--mode duel|ffa|teams|watch --ais none,<profile id>,...
--kills N --round-s S --skill 0.6 --split --map city|wilds --control tactics|keys --keys-v1 --offline
--autoplay --seconds S --screenshot PATH --screenshot-at S --pause-at S`. It prints
`AA_ARENA {...}` at the end.

Checked: offline duel, 3 vs 3 and six-AI watch matches headless (kills, respawns, all seven
tactics used); duel, free-for-all and AI-vs-AI with the local Qwen 2.5 1.5B and 3B models
(no failed answers, about 1.0–2.3 s each, the model chose 83–100% of the
tactics, lines said in bubbles and chat); results screen and pause menu in windowed runs.

## Not done yet

- Commander mode does not yet use the AI chosen in the menu (it uses the brain server's model, or
  `--llm-preset/--llm-model/--llm-key`).
- No export presets (no packaged build); see `docs/deployment.md` section 0.
- No consent screen or per-player data recording in Godot (`docs/data_collection.md`).
- No weapon switching.

## AIs that press every key

With "How AIs with a model play: Presses every key" in the menu (or `--control keys`), a model
plays like `client/key_pilot.py`: it gets a short situation ("enemy Rex: aim R R M (+23) 14m,
visible, hp 60") and answers with up to six presses from its own keyboard (U D forward/back,
L R turn 10°, N M turn 2°, Q E strafe, J jump, X dash, C crouch, K parry, S shoot, W wait; "U+S"
together). The service streams the answer and every key is pressed the moment the model writes
it; the next request goes out before the keys run out, and taking damage asks again at once.
There is no scripted aim, movement or tactic while its keys drive; the gun reloads itself and
follows the ground up and down (there is no look-up key). Two things cover the model's delay
(off with `--keys-v1`, to compare):

- **Aim lead:** a visible enemy's aim hint points where it will be when the answer's shot goes
  out (both fighters moved forward by the measured first-key time + 0.15 s, at most 0.8 s).
- **Glide:** out of keys, the fighter keeps its last move for up to 1 s while there are 2 m of
  room, so it stays a moving target. It never shoots or turns on its own; no playbook takes over.

Cloud models are asked not to think in key mode (`reasoning_effort`, with fallbacks;
`brain/llm/providers.py`). The card shows the AI's keyboard with the keys it holds lit up, the
keys it pressed lately, how fast the first key comes and how much of the time the model drove;
the results table has the same share. `--debug-keys` prints every request and answer.

Checked with the local Qwen 2.5 1.5B and 3B (headless, 20–45 s): first key about 0.1 s, the
model drove 97–99.8% of the time; 1.5B against 3B, both pressing keys, ran 49 and 63 requests.
A/B of the aim lead and glide (Qwen 1.5B vs the playbook, 6 seeds × 120 s): hit rate 2.6% → 4.2%,
kills 0 → 2; details and the other latency ideas tested in `docs/report/key_mode_latency.md`.
