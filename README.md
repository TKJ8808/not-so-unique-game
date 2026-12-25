# Adaptive Arena: RL-Guided LLM Commander

**Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved. Original work of Tarun Kumar Jain** (see [AUTHORS.md](AUTHORS.md)).

A capstone project: an arena shooter whose enemy bots are commanded by an adaptive AI. A contextual bandit (LinUCB) reads how the player behaves and picks one of eight counter plans every decision window. A small local LLM (Qwen2.5-1.5B) writes orders for each bot inside that plan. The reward aims for close fights (an HP-race advantage between 0.40 and 0.50).

The developer-ready target for the adaptive campaign, story systems, AI roles, and implementation stages is in [docs/ELDER_MIND_LIVING_STORY_DESIGN.md](docs/ELDER_MIND_LIVING_STORY_DESIGN.md).

The desktop game also lets you **play against any AI**: a model file on this PC, a local server such as Ollama or LM Studio, or a cloud model with your own API key. Modes: Duel 1 vs 1, Commander, Free-for-all, Teams, and Watch AI vs AI (`docs/arena_modes.md`). **LAN party** puts people on the same Wi-Fi in one match, free-for-all or Blue vs Red, with AIs on either side (`docs/lan_multiplayer.md`).

One game and one brain:

- **Elder Mind** (`godot/`, Godot 4.7): the game. Five modes (Duel, Commander with a 10-level campaign, Free-for-all, Teams, AI vs AI), two maps (City streets, Open hills), online and LAN fights over Colyseus. See `godot/README.md`.
- **AI service / brain server** (`server/`): the Commander's brain (one server, many clients, one shared learning policy) and, on each player's PC, the `/local` routes that run the AI fighters' models.
- **Pygame game** (`client/`, `web/`): the earlier desktop client and browser build, superseded by Godot. The sections below that use `python -m client` describe it.

Run the Godot game: `powershell -ExecutionPolicy Bypass -File godot\play.ps1` (starts the brain server if needed; `-Offline` for none). The Godot editor goes in `.tools\godot\` (not in git).

**Model API keys are always the player's own.** The desktop menu keeps them in the system credential store; on the brain server each player sends their key with their connection, and it is used for that session only. Nothing reads keys from environment variables or server files (`docs/llm_providers.md`).

## Setup (Windows, Python 3.11)

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
# optional, for the LLM on an NVIDIA GPU (stop the server first):
.\.venv\Scripts\python.exe -m pip install --force-reinstall --no-deps --only-binary=:all: -r requirements-gpu.txt
```

The LLM model file goes in `models/` (`qwen2.5-1.5b-instruct-q4_k_m.gguf`). Without it, or with `"llm_enabled": false` in `data/server_config.json`, the server uses template orders only.

## Run

```powershell
# brain server (keys and logs are created in data/ on first start)
.\.venv\Scripts\python.exe -m uvicorn server.app:app --host 127.0.0.1 --port 8000
#   dashboard: http://127.0.0.1:8000/admin   (admin key: data\admin.key)

# desktop client
.\.venv\Scripts\python.exe -m client                         # main menu: every mode, pick any AI
.\.venv\Scripts\python.exe -m client --mode offline          # commander mode straight away, brain in this process
.\.venv\Scripts\python.exe -m client --mode server           # bots commanded by the brain server
.\.venv\Scripts\python.exe -m client --mode server --ai cloud:openai:<model>   # ...with your own model and key
.\.venv\Scripts\python.exe -m client --mode server --role web    # consent screen, like the browser build
.\.venv\Scripts\python.exe -m client --autoplay RUSHER --matches 1   # a scripted player, for testing
.\.venv\Scripts\python.exe -m client.arena_app --ai none     # a duel from the command line (see docs/arena_modes.md)
.\.venv\Scripts\python.exe -m tools.ai_duel --list           # AIs found on this PC; headless AI vs AI matches

# simulated clients against the server
.\.venv\Scripts\python.exe -m tools.mock_client --agent CAMPER
.\.venv\Scripts\python.exe -m tools.mock_client --llm openai:<model>    # with your own key (asked, hidden)

# tests
.\.venv\Scripts\python.exe -m pytest -q tests -p no:warnings
```

Desktop controls: WASD move, mouse aim, left button fire, Space jump, Shift dash, 1–7 weapons, V first or third person, TAB commander panel, F3 commander view, ESC pause.

## Play against any AI (main menu)

`python -m client` opens the menu. Pick a mode, then the AI for each slot:

- **Built-in playbook:** no language model.
- **Model files (GGUF):** from `models/`, LM Studio, GPT4All, Jan or the Hugging Face cache, or added by path. They run inside the game.
- **Local servers:** Ollama, LM Studio, the llama.cpp server or vLLM, while they run.
- **Cloud models:** add your API key in "AI models" (saved in Windows Credential Manager, not in a file). "List models" shows what the key can use.

On the setup screen, "How AIs with a model play: Presses every key" lets the model play the fighter itself on its own keyboard (↑ ↓ ← → turns, Space jump, C crouch, K parry, S shoot), with each key pressed as soon as the model streams it (`client/key_pilot.py`, `docs/arena_modes.md` section 3a). Every fighter, you included, can crouch (C) and parry (K).

"Test it" checks any AI on real game situations before a match. AI fighters have exactly your body and weapons. The model calls a tactic every 2.5 s and says a line, and scripted control carries the tactic out. Measured numbers and details: `docs/arena_modes.md`.

## LAN party (same Wi-Fi)

In the menu, open **LAN party**:

1. One person presses **Host a game** and adds AIs to Blue or Red (or free-for-all).
2. Everyone else clicks the game in the list, or joins by the address the host's lobby shows.
3. The host presses **Start match**.

The host's PC runs the match and every AI. The others' fighters react at once (prediction), and everyone else moves smoothly (interpolation). The first time you host, Windows asks to let Python use the network: allow it on private networks. Nothing from a LAN match is recorded. Details, network requirements and measurements are in `docs/lan_multiplayer.md`. The test on one PC (`python -m tools.lan_smoke`) uses 127.0.0.1 only.

## Models for the bots' commander on the brain server

The menu's Commander mode runs the brain in the game with the AI you pick. On the brain server:

- **Players bring their own cloud model:** the desktop client sends it with `--ai <profile>`, the browser build asks for it with **K** on the consent screen. The server uses the key for that player's session only.
- **The server's own model** (for players without a key) must run without a key: the local GGUF model or a local server.

```powershell
.\.venv\Scripts\python.exe -m tools.llm_connect --list                                        # presets
.\.venv\Scripts\python.exe -m tools.llm_connect --preset openai --model <model-name> --ask-key   # test a cloud model (not saved)
.\.venv\Scripts\python.exe -m tools.llm_connect --preset ollama --model <model-name> --save     # server model: local server
.\.venv\Scripts\python.exe -m tools.llm_connect --local --save                                # server model: local GGUF
```

The command tests the model on real game states before saving (cloud models are only tested, never saved). Restart the brain server after saving. Supported: the local GGUF model, any OpenAI-compatible API (OpenAI, Gemini, Groq, OpenRouter, Together, DeepSeek, Mistral, xAI, Ollama, LM Studio, llama.cpp server, vLLM), and Anthropic. Details, privacy rules and costs: `docs/llm_providers.md`.

## Simulator and experiments

```powershell
.\.venv\Scripts\python.exe -m sim.run --seed 1 --agent RUSHER          # one headless match with the decision log
powershell -ExecutionPolicy Bypass -File tools\experiments\run_program.ps1   # the whole program (hours)
.\.venv\Scripts\python.exe -m tools.experiments.report                 # regenerate docs/report/simulation_results.md
```

## Results so far (simulation, scripted players)

226,080 simulated matches (`docs/report/simulation_results.md`):

- The learned policy beat the designer's counter table in every setting (+0.05 to +0.09 match flow, Holm p < 0.001).
- It beat random plan choice only with A* bot movement; with the game's BFS movement the difference was not significant.
- Its plan choices stayed close to uniform, so it does not yet learn sharp counters per player type.
- The LLM wrote valid orders for 60 of 60 test states with the roster grammar; under 6 real-time clients the median answer took 2.0 s.

None of this has been tested with human players yet (`docs/future_work.md`).

## Layout

| Path | Contents |
|---|---|
| `godot/` | **The game (Elder Mind, Godot 4.7)**: scenes, scripts, shaders, assets, Godot test and preview tools (`godot/README.md`) |
| `server/` | AI service (FastAPI): protocol v1 `/v1/*`, the game's local `/local/*` routes, consent, security, storage, live policy, admin |
| `server/colyseus/` | Multiplayer relay (Node, Colyseus 0.18) for online and LAN fights |
| `brain/` | Shared brain: features, archetypes, plans, reward, LinUCB, MatchBrain, LLM commander, protocol |
| `rag_system/` | Tactical playbook the server loads for the commander |
| `sim/` | Headless simulator, scripted players, calibration and LinUCB pretraining (`sim/train.py`) |
| `arena.py`, `player.py`, `bullet.py`, `settings.py`, `weapons/` | Game rules shared by the simulator, the AI pilots and the Pygame client (imported by the server) |
| `client/` | The Pygame desktop client (superseded by Godot). `ai_profiles`, `key_pilot`, `model_catalog` and `pilot` are still used by the server |
| `web/`, `renderer_3d.py` | Pygame browser build and OpenGL renderer (superseded) |
| `tools/` | Experiment program, mock clients, benchmarks, backup, audits |
| `tests/` | Automated tests |
| `docs/` | Architecture, protocol, simulator, reports, research documents; `docs/history/` holds the diary, changelog and checkpoint |
| `legacy/pygame_v1/` | The original September game and its docs (not used by anything above; still runs with `python legacy/pygame_v1/main.py`) |

## Documentation

| Document | Contents |
|---|---|
| `docs/SYSTEM_ARCHITECTURE.md` | How the parts fit together |
| `docs/protocol_v1.md` | Every message between clients and the server |
| `docs/arena_modes.md` | The menu, the five modes, where AIs come from, how an AI fighter works, measured results |
| `docs/ai_play_report.md` | How the AIs play: the LLM fighter in a 1 vs 1 duel, the AI commander, cloud (API) models; real prompts, answers and request bodies; 32 measured duels |
| `docs/lan_multiplayer.md` | LAN party: hosting, joining, teams with AIs, how the networking works, measurements |
| `docs/llm_providers.md` | Plugging in any model: presets, keys, privacy, costs |
| `docs/llm_game_agent_report_v2.md` | The "LLM plays any game" vision: approaches, probabilities, status |
| `docs/simulator.md` | Simulator, metrics and the measured results |
| `docs/experiment_program.md` | The experiment design |
| `docs/report/` | Generated reports: simulation results, LLM benchmark, load test, clustering, audits |
| `docs/deployment.md` | Hosting Elder Mind (section 0: servers needed, what to fix first); the Pygame browser build |
| `docs/data_collection.md` | What player data is recorded, the gaps, and what a neural model would need |
| `docs/report/key_mode_latency.md` | Key mode latency ideas tested: aim lead, glide, thinking off, key pooling, packed keys; A/B results |
| `docs/CHANGELOG.md` | What changed recently (Godot game, campaign, maps, key mode, repo layout) |
| `godot/README.md` | The Godot game: modes, campaign, maps, multiplayer, key mode, command line, tools |
| `docs/future_work.md` | Open questions, simulation vs real players, the research documents |
| `docs/history/CHECKPOINT.md` | Status and how to resume work (as of the pygame rebuild) |
| `docs/history/dev_diary.md` | Development history, including the 2026-10-23 correction entry |

## Data and privacy

`data/` holds secrets, databases, policies and logs and is not in version control. Real-player data collection needs ethics approval and has not started. The consent text is in `client/consent.py`; players can delete their stored data (`POST /v1/data/delete`). What is recorded and what is missing: `docs/data_collection.md`.

## Not in git

Besides `data/`, `.venv/` and the Godot editor in `.tools/`, these large or unused files stay local (`.gitignore`): the Mixamo characters (`godot/assets/characters/*/`, licence), raw downloads (`godot/assets/_downloads/`, archives), the unused incinerator and old city street packs, a duplicate copy of the AKM textures, `server/colyseus/node_modules/` (run `npm install`), and the legacy game's logs.
"# Capstone"

<!-- crafted-by: Tarun Kumar Jain | @TKJ8808 -->
