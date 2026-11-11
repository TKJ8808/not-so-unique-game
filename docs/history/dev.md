# Development Changelog

## [AI System Overhaul] - 2026-09-21

### Added
- **Formation System** (`bot_ai/formation_manager.py`): New centralized manager that calculates positional slots for squads (TRIANGLE, PINCER, CIRCLE, LINE, DISPERSED, CONVERGE, RETREATING_LINE, DEFENSIVE_CLUSTER, INTERCEPT).
- **Behavior-Reactive Tactics** (`rag_system/tactical_playbook.json`): Added 8 new rules (BV001-BV008) to counter specific player archetypes (e.g., KITE against aggressive players, PINCER against campers).
- **Behavior Interpreter** (`main.py`): Translates the 30D raw telemetry vector into human-readable English tags (e.g., "Player is HIGHLY AGGRESSIVE") so the Qwen LLM can actually understand player psychology.

### Changed
- **LLM Prompt Engineering** (`main.py`): Replaced the useless 5-word system prompt with a rigorous schema enforcing strict JSON output (`bot_orders`, `formation`, `commander_broadcast`).
- **Token Budget Expanded** (`main.py`): Increased `max_tokens` passed to the Qwen engine from 128 to 512, preventing truncated outputs.
- **Bot Intelligence Upgraded** (`bot.py`):
  - Bots now actively apply `BotTypeConfig` modifiers for speed, health, and accuracy upon spawn.
  - Bots now use `BotVisibility.can_see()` (FOV cones and occlusion) instead of global omnidirectional line-of-sight.
  - Bots now actively steer toward assigned `formation_target` coordinates if an active formation exists.
- **RAG Game State Enriched** (`main.py`): Replaced the placeholder 2-variable `game_state` dict with the complete 18+ variables referenced by the playbook (e.g., `bot_health_avg`, `ammo_low`, `player_aggressive`).

### Fixed
- **Qwen Engine Background Crash** (`llm_commander/qwen_engine.py`): Fixed a subtle argument-mapping error where `max_tokens` and `temperature` were passed positionally, triggering a fatal `TypeError` inside `llama_cpp` in the background thread. Switched to keyword arguments, unlocking the Qwen AI from its perpetual fallback state.
- **T003 Domination Bug** (`rag_system/tactical_db.py`): Fixed a critical regex bug where unrecognized variables were blindly replaced, corrupting logical strings (e.g. replacing 'True' with '999'). The regex has been entirely removed so `eval()` correctly throws a `NameError` for missing variables, properly evaluating conditions to `False`.
- **Dropped Fallback Orders** (`llm_commander/order_parser.py`): Fixed `keyword_fallback()` which previously created generic orders with no `bot_id`. This caused the main dispatch loop to drop them silently. Fallbacks are now broadcasted to all bot IDs.
- **Untrained RL Agent** (`bot.py`, `bot_ai/rl_agent.py`):
  - Fixed a key mismatch where the discretizer looked for `'distance'` instead of `'distance_to_player'`.
  - The Q-table is now actively updated (`rl_agent.update()`) dynamically after each action cycle.

---
*For in-depth technical breakdowns of these systems, see the `docs/ai_system/` directory.*
