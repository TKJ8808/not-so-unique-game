# Changelog

Newest first. Older history: `docs/history/` (the development diary, the September changelog and
the checkpoint of the Pygame rebuild).

## 2026-11 — Key mode latency, docs

### Changed
- **Key mode aim lead** (`godot/scripts/fighter_ai.gd`): aim hints for a visible enemy point where
  it will be when the model's shot goes out (first-key time + 0.15 s, at most 0.8 s).
- **Key mode glide:** out of keys, an AI fighter keeps its last move for up to 1 s while there are
  2 m of room; it never shoots or turns on its own. Results report `glide_s`, `lead_s` and
  `total_p50_s`. Fixed a comment that said the playbook takes over (it never did in Godot).
- **Thinking off for cloud key mode** (`brain/llm/providers.py`): streamed requests send
  `reasoning_effort` (`none` → `minimal` → `low`, then dropped if refused). Local servers never
  get it; tactics and Commander requests are unchanged.
- **`--keys-v1`** (arena) turns the lead and glide off, for comparisons.

### Measured
- A/B, Qwen 1.5B vs the playbook, 6 seeds × 120 s: hit rate 2.6% → 4.2%, kills 0 → 2 (not
  significant with 6 seeds). Gemini 3.1 Flash-Lite with thinking off: no change (it does not think
  by default). One Gemini key: no HTTP 429 at 4 requests in flight; 5–22 s stalls at any rate.
  Key pooling across projects tested on paper and rejected (Google API Terms §2d). Full report:
  `docs/report/key_mode_latency.md`.

### Docs
- New: `docs/report/key_mode_latency.md`, `docs/data_collection.md`, this changelog.
- `docs/deployment.md` section 0: hosting the Godot game (servers, sizes, what to fix first).
- `godot/README.md`: Commander campaign, unified HUD, crouch, both maps, key mode, command line,
  test tools; removed outdated "not done" items (sound and the LAN party exist).
- `README.md`, `docs/SYSTEM_ARCHITECTURE.md`: Godot is the game; layout table; what is not in git.
- `docs/llm_game_agent_report_v2.md`: rows 13 (key mode) and risk 6 (rate limits) updated.

## 2026-10-29 — Repo layout and .gitignore

- **`legacy/pygame_v1/`:** the original September game (33 files nothing live imports: `main.py`,
  `run_wrapper.py`, `bot.py`, `bot_ai/`, `vector_engine/`, `llm_commander/`, `networking/`, and the
  rest), its output files and its docs. Still runs with `python legacy/pygame_v1/main.py`
  (`main.py` adds the repo root to `sys.path`). See `legacy/README.md`.
- **`docs/history/`:** `CHECKPOINT.md`, `dev.md`, `dev_diary.md`,
  `DEVELOPMENT_LOG_AND_BUG_REPORTS.md`. Links updated in the README, the architecture doc,
  `docs/future_work.md`, `tools/cluster_v2.py`, `tools/vector_store_audit.py`.
- Kept at the root on purpose: `arena.py`, `player.py`, `bullet.py`, `settings.py`, `weapons/`
  (the server imports them through `client/key_pilot.py` → `sim/game.py`), and `client/` (the
  server uses `ai_profiles`, `key_pilot`, `model_catalog` and `pilot`).
- **`.gitignore`:** the unused incinerator pack (77 MB), the duplicate AKM textures (80 MB;
  `gun.gd` loads `props/akm/source/akm/textures/`), the old city street pack (115 MB; only two
  preview tools open it, at run time), archives under `godot/assets`, and `legacy/pygame_v1/logs/`.
- Checked after the move: no live module imports `legacy/`; 115 Python tests pass; Godot compiles;
  the Commander test passes 13/13.

## 2026-10 — Crouch, Commander campaign, one HUD, Open hills detail

- **Crouch** (`godot/scripts/crouch_pose.gd`): a procedural `SkeletonModifier3D` bends hips, knees
  and ankles and keeps the feet planted, instead of squashing the body to 72% height (kept only for
  rigs without leg bones). Crouched fighters play walk clips at a slower rate; the camera lowers
  smoothly.
- **Commander campaign** (`godot/scripts/main.gd`): 10 levels (4 → 8 aliens, 80 → 170 health,
  tighter aim and faster fire per level). A win shows **Next level** (auto after 8 s); a loss or
  time-out shows **Play again**; level 10 shows "All 10 levels cleared" and never wraps to level 1.
  Progress is saved; the menu offers "Continue · level N of 10".
- **One HUD:** `hud.gd` now extends `arena_hud.gd`, so every mode and map share the same screen;
  Commander adds its card, callouts, level banner and campaign strip. The difference had come from
  the mode, not the map.
- **Open hills detail** (`godot/scripts/wilds_look.gd`, `godot/shaders/wilds_terrain.gdshader`,
  `wilds_grass.gdshader`): textured ground with grass, dirt trails and rock on slopes; crumbled
  mossy ruins with rubble; lumpy boulders; crate stacks from the Poly Haven crate model; pine and
  broadleaf trees; visual-only grass, bushes and pebbles; a 150-tree belt on the horizon. Poly Haven
  CC0 textures (`godot/assets/wilds/CREDITS.md`).
- **Brain:** the context value `level_norm` is clamped to 1 (`min(1, level / 3)`) now that there
  are 10 levels, so levels 1–3 keep the values the policy learned from.
- Checked: crouch renders (soldier and alien), round-report screenshots (Play again on a loss,
  Next level on a win), wilds renders from six places, bot matches on both maps (12 and 13 kills in
  60 s, no script errors), the city preview unchanged, 115 Python tests.

## 2026-10 — Commander exit, a solid city

- Commander mode can be paused (Esc: the world stops) and left (Back to menu).
- **City built from code** (`godot/scripts/city_builder.gd`): a closed downtown block whose every
  wall is solid and every visible surface has collision, replacing the street pack that had hollow
  spaces "like walking into a wall". The navigation mesh now carves boxes taller than the climb
  height (`world.gd::_box_obstructions`).

## 2026-10 — Godot port (Elder Mind)

- The game moved to Godot 4.7: menu, five modes, AI fighters through `/local/fighter`, Commander
  over protocol v1, multiplayer over Colyseus 0.18 (`server/colyseus/`), sounds, scope, pickups.
  See `godot/README.md`.
