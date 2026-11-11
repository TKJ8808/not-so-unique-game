# Legacy code

Nothing outside this folder imports anything inside it. The live game (`godot/`), the AI service
(`server/`), the simulator (`sim/`), `tests/` and `tools/` were checked with an import scan (October 2026).

## pygame_v1/

The original September 2026 "Neural Warfare" pygame game:

- `main.py`, `run_wrapper.py`
- `bot.py`, `bot_ai/`, `ai_persona.py`, `meta_controller.py`
- `player_model.py`, `player_profile.py`, `telemetry.py`, `contribution.py`
- `vector_db.py`, `vector_engine/`, `llm_commander/`, `networking/`
- `hud.py`, `particles.py`, `leaderboard.py`, `event_director.py`, `commander_trace.py`

Also here:

- `docs/`: the design document, the retracted vector-DB analysis, and the v1 AI-system docs.
- The game's own output files: `logs/`, `vector_store.json`, `leaderboard.json` and `traceback.txt`.

The game still runs with `python legacy/pygame_v1/main.py`. `main.py` adds the repo root to
`sys.path`, so it can import the root modules it shares with the simulator: `settings`, `arena`,
`player`, `bullet`, `weapons` and `renderer_3d`. Its strategy selector lives on as the "legacy"
baseline in `brain/policy/baselines.py`.
