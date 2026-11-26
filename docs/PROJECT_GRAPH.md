# Elder Mind Codebase Graph

Compact index for AI assistants (`python -m tools.project_graph --focus <name> --depth 1 --budget 800`).

## Cross-Language IPC Bridges
- `godot/scripts/fighter_link.gd` + `arena.gd` <-> `server/local_fighters.py` (`WS /local/fighter`)
- `godot/scripts/brain_link.gd` <-> `server/app.py` (`WS /v1/ws`)
- `godot/scripts/session.gd` <-> `server/app.py` & `server/local_api.py` (`HTTP 127.0.0.1:8000`)
- `godot/scripts/lan.gd` <-> `server/colyseus/index.js` (`WS 2567`)

## Godot Gameplay, Menu & UI
- `godot/scripts/arena.gd` (1462L): Fighter matches: Duel, Free-for-all, T.. -> arena_hud.gd, artifact_system.gd, block_builder.gd +16
- `godot/scripts/arena_hud.gd` (635L): The fighter match's screen: time and s.. -> crosshair.gd, fighter_ai.gd, latency_graph.gd +2
- `godot/scripts/comms_hud.gd` (177L): Streams pre-baked TTS clips via speake.. -> sfx.gd, ui_style.gd
- `godot/scripts/hud.gd` (183L): Commander mode's screen. It is the fig.. -> arena_hud.gd
- `godot/scripts/intro.gd` (133L): The opening screen: ELDER MIND glitche.. -> sfx.gd, ui_style.gd
- `godot/scripts/lan.gd` (440L): Autoload "Lan": multiplayer fights ove.. | `signal:changed, signal:left` -> session.gd, index.js
- `godot/scripts/main.gd` (427L): Adaptive Arena 3D: one player against.. -> bot.gd, brain_link.gd, hud.gd +4
- `godot/scripts/menu.gd` (1742L): The main menu (the Godot version of cl.. -> lan.gd, session.gd, sfx.gd +1
- `godot/scripts/session.gd` (265L): Autoload "Session": what the menus cho.. | `signal:settings_changed, settings` -> app.py
- `godot/scripts/sfx.gd` (259L): Autoload "Sfx": every sound in the gam.. | `set_bus_level` -> session.gd
- `godot/scripts/ui_style.gd` (1059L): Elder Mind's look for menus and HUD: d.. | `font, box` -> character_visual.gd, gun.gd, neural_net.gd +2

## Godot 3D World, Visuals & AI
- `godot/scripts/artifact_system.gd` (198L): Spawns Surprise Artifacts (relics or b.. -> breakable.gd, session.gd, sfx.gd +1
- `godot/scripts/block_builder.gd` (459L): Compiles a validated BlockScript JSON.. -> breakable.gd, fighter.gd, fighter_ai.gd +1
- `godot/scripts/boss_controller.gd` (93L): Multi-phase Story Boss Controller (Pha.. | `setup` -> ui_style.gd
- `godot/scripts/bot.gd` (244L): An enemy bot. The brain server decides.. -> character_visual.gd, gun.gd, sfx.gd +2
- `godot/scripts/brain_link.gd` (234L): Connection to the Python brain server,..
- `godot/scripts/breakable.gd` (42L): A destructible prop (glass panel or wo.. | `signal:broken, setup, break_hit` -> sfx.gd, vfx.gd
- `godot/scripts/character_visual.gd` (343L): How a fighter or bot looks. With Mixam.. | `attach_gun, set_aim, setup` -> crouch_pose.gd, gun_mount.gd
- `godot/scripts/city_builder.gd` (1264L): The city map: a closed downtown block.. -> breakable.gd
- `godot/scripts/companion_ai.gd` (81L): Co-op companion controller for VEX-09.. | `attach_companion, ping_to`
- `godot/scripts/crosshair.gd` (49L): The aiming reticle: four short neon ti.. | `kick, hit`
- `godot/scripts/crouch_pose.gd` (79L): A crouch on top of whatever clip is pl.. | `setup, ready_to_crouch`
- `godot/scripts/cutscene_director.gd` (121L): Smooth non-blocking cinematic camera t.. | `setup, set_letterbox` -> ui_style.gd
- `godot/scripts/fighter.gd` (757L): One fighter in a Duel, Free-for-all, T.. -> character_visual.gd, gun.gd, lan.gd +5
- `godot/scripts/fighter_ai.gd` (1469L): An AI fighter's pilot: the Godot versi.. | `attach, set_team_id, apply_commander_order` -> app.py
- `godot/scripts/fighter_link.gd` (70L): The AI fighters' line to their models:.. -> app.py, local_fighters.py
- `godot/scripts/gun.gd` (200L): The rifle every fighter carries: the A.. | `set_hand_transform, use_pivot, build`
- `godot/scripts/gun_mount.gd` (109L): Puts the rifle in the character's hand.. | `setup, ready_to_hold`
- `godot/scripts/interactable.gd` (210L): Interactive adventure objects: Energy.. -> sfx.gd
- `godot/scripts/latency_graph.gd` (48L): A small bar graph of a model's recent.. | `speed_color, set_values`
- `godot/scripts/level_assembler.gd` (428L): Stitches connected 3D story rooms (Ent.. -> breakable.gd, pickup_visual.gd
- `godot/scripts/neural_net.gd` (78L): Menu background layer: points of light..
- `godot/scripts/pickup_visual.gd` (204L): How a pickup looks: a model from res:/..
- `godot/scripts/player.gd` (429L): The human player: third-person camera.. -> character_visual.gd, gun.gd, scope_overlay.gd +4
- `godot/scripts/quest_engine.gd` (227L): Sequential multi-step Quest Director r.. -> interactable.gd, sfx.gd, ui_style.gd
- `godot/scripts/rule_engine.gd` (277L): Lightweight 4 Hz WHEN -> IF -> DO rule.. -> sfx.gd
- `godot/scripts/scope_overlay.gd` (65L): What you see through the rifle's 4x sc.. | `set_amount`
- `godot/scripts/story_director.gd` (347L): Story Architect campaign state machine.. -> block_builder.gd, session.gd, sfx.gd +1
- `godot/scripts/tracer.gd` (63L): A bullet tracer: a glowing streak from.. | `spawn`
- `godot/scripts/vfx.gd` (78L): Lightweight one-shot 3D particle burst.. | `impact, elim, shatter`
- `godot/scripts/visual_director.gd` (124L): Manages biome atmospheres (sky, lighti.. | `apply_look, set_shader` -> cel_graphic.gdshader, crimson_overheat.gdshader, glitch_corrupt.gdshader +2
- `godot/scripts/wilds_look.gd` (432L): How the wilds map looks: textured grou.. -> wilds_grass.gdshader, wilds_terrain.gdshader
- `godot/scripts/world.gd` (684L): A small open world, generated from a s.. -> city_builder.gd, pickup_visual.gd, session.gd +1

## Server & LAN (server/)
- `server/__init__.py` (3L)
- `server/ai_log.py` (71L): A log of every request the Godot game'.. | `CallLog`
- `server/answer_base.py` (217L): Answer bases for the Godot game's "Hyb.. | `tag_of, clean_feats, Base` -> answer_cache.py
- `server/app.py` (452L): Adaptive Arena brain server v2 (FastAP.. | `ConsentIn, TokenIn, JsonFormatter` -> coords.py, engine.py, providers.py +11
- `server/colyseus/index.js` (151L): One "fight" room per party. The player..
- `server/config.py` (93L): Server configuration. Paths live under.. | `Settings, load_settings`
- `server/local_api.py` (208L): Local-only AI endpoints for the Godot.. -> __init__.py, ai_profiles.py, key_pilot.py +2
- `server/local_fighters.py` (361L): Local-only WebSocket for the Godot gam.. | `set_temp_fracture, fighter_ws` -> commander.py, __init__.py, ai_profiles.py +8
- `server/log_viewer.py` (321L): Neural Warfare — Live Log Viewer | `LogViewer, main`
- `server/policy_store.py` (139L): Shared live policy: versioned snapshot.. | `PolicyStore` -> archetypes.py, features.py, plans.py +2
- `server/security.py` (142L): Secrets, HMAC session tokens, API keys.. | `Secrets, valid_anon_id`
- `server/session.py` (607L): Per-match session: protocol messages i.. | `plausibility, History, Hub` -> archetypes.py, coords.py, features.py +5
- `server/storage.py` (138L): SQLite storage for the brain server (d.. | `Storage`
- `server/story_routes.py` (268L): FastAPI router for Elder Mind: Archite.. -> architect.py, benchmark.py, state.py +7

## RL Brain & LLMs (brain/)
- `brain/__init__.py` (14L): Shared decision logic used by the simu..
- `brain/archetypes.py` (90L): Player archetypes: explanation labels.. | `ArchetypeModel` -> features.py
- `brain/coords.py` (67L): Client <-> brain coordinate conversion. | `WorldFrame`
- `brain/features.py` (334L): Feature extractor v2. | `WindowAccumulator, compute_features`
- `brain/llm/__init__.py` (10L): LLM commander: turns the bandit's chos..
- `brain/llm/commander.py` (283L): Prompt building, output schema and val.. | `LLMOrder, LLMOutput, PromptContext` -> plans.py, rules.py
- `brain/llm/engine.py` (406L): LLM engines: llama.cpp (GPU when avail.. -> commander.py, providers.py, model_catalog.py
- `brain/llm/providers.py` (507L): Bring your own model: remote LLM engin.. | `ProviderError, is_third_party, portable_schema` -> engine.py, model_catalog.py
- `brain/llm/scheduler.py` (189L): LLM scheduler with per-match latest-on.. | `LLMRequest, LLMScheduler` -> commander.py
- `brain/match_brain.py` (270L): MatchBrain: per-match decision loop sh.. | `SessionState, BrainConfig` -> archetypes.py, features.py, plans.py +1
- `brain/plans.py` (285L): Eight counter plans and their template.. | `PlanSpec, flank_side, CoverIndex`
- `brain/policy/__init__.py` (25L) | `make_policy` -> baselines.py, linucb.py
- `brain/policy/baselines.py` (138L): Baseline policies for comparison with.. | `DesignerTablePolicy, FixedPlanPolicy, OracleTablePolicy` -> plans.py
- `brain/policy/linucb.py` (115L): Disjoint LinUCB with designer priors,.. | `LinUCBPolicy`
- `brain/priors.py` (32L): Designer priors for LinUCB: theta_prio.. | `designer_theta_prior` -> archetypes.py, features.py, plans.py
- `brain/protocol.py` (194L): Protocol v1 message models (pydantic)... | `World, LLMChoice`
- `brain/provenance.py` (36L): Ownership of Elder Mind: Tarun Kumar J.. -> app.py
- `brain/reward.py` (46L): Flow reward: keep the player's advanta.. | `linear_band, asymmetric_band, gaussian_band`
- `brain/rules.py` (118L): Safe evaluator for playbook conditions..
- `brain/story/__init__.py` (6L): Dynamic Story Architect package (Block..
- `brain/story/architect.py` (369L): Two-Pass Story Architect orchestrator.. -> blocks.py, state.py
- `brain/story/benchmark.py` (231L): 4-Axis Benchmark Scorecard & Cross-LLM.. -> state.py
- `brain/story/blocks.py` (778L): BlockScript schema, Pass-1 GBNF gramma..
- `brain/story/state.py` (450L): Campaign state persistence, 5 Hz JSONL.. | `ScheduledEvent` -> blocks.py
- `brain/story/voice.py` (112L): Pre-baked local voice synthesis (Piper.. | `synthesize_line, prebake_blueprint_audio`

## Shared Pilot, Cache & Profiles
- `client/ai_profiles.py` (398L): Which AI to play against: find local m.. | `AIProfile` -> providers.py, pilot.py, llm_connect.py
- `client/answer_cache.py` (536L): Per-model answer base (the user's cach.. -> key_pilot.py
- `client/key_pilot.py` (673L): Key pilot: a language model plays one.. | `aim_keys, aim_hint` -> pilot.py, fighters.py, game.py +1
- `client/model_catalog.py` (725L): The model catalog: language models a p.. -> engine.py, __init__.py, ai_profiles.py +1
- `client/pilot.py` (583L): LLM pilot: a language model plays one.. | `short_error, compass` -> commander.py, agents.py, fighters.py +1

## Other Modules (use `--focus <name>` for symbols & edges)
- **Shaders:** `cel_graphic.gdshader`, `crimson_overheat.gdshader`, `cyber_bg.gdshader`, `glitch_corrupt.gdshader`, `stylized_noir.gdshader`, `thermal_hunter.gdshader`, `vignette.gdshader`, `wilds_grass.gdshader`, `wilds_terrain.gdshader`
- **Simulator (`sim/`):** `__init__.py`, `agents.py`, `calibrate.py`, `engine.py`, `fighters.py`, `game.py`, `grid.py`, `inputs.py`, `run.py`, `sim_bot.py`, `sim_player.py`, `train.py`
- **Legacy Pygame UI (`client/`):** `__init__.py`, `__main__.py`, `app.py`, `arena_app.py`, `arena_hud.py`, `camera.py`, `chatter.py`, `consent.py`, `hud_panel.py`, `input_map.py`, `key_pilot_lab.py`, `lan_client.py`, `lan_host.py`, `lan_net.py`, `launcher.py`, `launcher_lan.py`, `links.py`, `local_brain.py`, `messages.py`, `metrics.py`, `models.py`, `scene_gl.py`, `scene_soft.py`, `transport.py`, `transport_js.py`, `ui.py`
- **CLI & Tools (`tools/`):** `__init__.py`, `admin_status.py`, `ai_duel.py`, `ai_log_summary.py`, `analyze_advantage.py`, `authorship.py`, `backup.py`, `balance_check.py`, `build_web.py`, `check_llm_providers.py`, `cluster_v2.py`, `duel_stats.py`, `fetch_polyhaven.py`, `gemini_latency_lab.py`, `gguf_compat_probe.py`, `gguf_peek.py`, `inspect_fixed.py`, `key_pilot_bench.py`, `key_protocol_bench.py`, `lan_smoke.py`, `llm_bench.py`, `llm_connect.py`, `llm_gpu_probe.py`, `llm_grammar_probe.py`, `make_sfx.py`, `menu_smoke.py`, `mock_client.py`, `openai_compat_local.py`, `profile_career.py`, `project_graph.py`, `protocol_examples.py`, `sim_client.py`, `stage_status.py`, `vector_store_audit.py`, `web_emulate.py`, `web_smoke.py`
