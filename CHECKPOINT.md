# Checkpoint: RL-Guided LLM Commander (Adaptive Arena)

**Saved:** 2026-10-24, 01:00 (updated 2026-10-29)
**Deadline:** 2026-10-30
**Tests:** 83 passed, 1 skipped (`.\.venv\Scripts\python.exe -m pytest -q tests -p no:warnings`)
**Simulated matches stored:** 226,080 (`data/experiments.db`, program complete)

This file records the state of the work and how to resume. The previous version (02:20 the same day) is superseded.

> **Update 2026-10-29: Unreal removed, players bring their own model keys, repo on GitHub.**
> - **Repository:** pushed to `github.com/nirmit7717/Capstone` (`main`). `.gitignore` keeps out `data/`, logs, databases, GGUF models, build outputs and every key file.
> - **Unreal Engine removed:** the `ElderRIng 5.8` project was deleted, along with the `ue5` role, the legacy `/ws` shim (`server/legacy.py`, `server/legacy_main.py`), `tools/mock_ue_client.py` and `docs/ue5_integration_guide.md`. The protocol still accepts other world frames (scale, Z up).
> - **Model API keys come only from players:**
>   - the server reads no keys from environment variables or files (`llm_api_key_env` and `data/llm_api_key` are gone);
>   - a player sends their cloud model and key in `hello.llm`; the server uses it for that session only, in memory (`docs/llm_providers.md`);
>   - the server's own model, for players without a key, must be local (GGUF or a local server);
>   - desktop keys live in Windows Credential Manager (`keyring` 25.7.0); `data/ai_keys.json` is migrated and deleted;
>   - desktop: `python -m client --mode server --ai <cloud profile id>`; browser: **K** on the consent screen (not yet tried in a real browser).
> - **Renamed:** `data/ue5_api_key` → `data/client_api_key` (the server renames the old file).

> **Update 2026-10-24, 19:30: report on how the AIs play.** `docs/ai_play_report.md` describes the LLM fighter (1 vs 1), the AI commander and API (cloud) models. The real prompts, schemas, answers and request bodies it quotes are saved in `data/report_examples/`.
> - **New measurements:**
>   - 32 Qwen2.5-1.5B duels against the playbook (26 paused, 6 in real time): 12–20, binomial p = 0.22.
>   - 743 of 744 answers usable; in real time the median answer took 0.93–1.53 s.
>   - The fighter through the OpenAI-compatible HTTP path: test 10/10, 6 duels 185/185.
> - **Findings:**
>   - The model never chose GRAB_PICKUP in 744 decisions.
>   - The same seeds gave the same winner in all 6 paused and real-time duels.
>   - Commander callouts get cut at 90 characters.
> - **Fixes:**
>   - The fighter's report said "ADVANCE for 102 s" at the start of a match (`client/pilot.py`).
>   - The Commander menu text now says 4 or 5 bots (`client/launcher.py`).
> - **New tool:** `python -m tools.duel_stats <files>` gives totals and a binomial test over `tools.ai_duel` results.
>
> **Update 2026-10-24, 03:00: LAN party.** Full description: `docs/lan_multiplayer.md`.
> - **What it does:** people on the same Wi-Fi play one match together, up to 8 fighters. Free-for-all or Blue vs Red, with AIs (any model on the host) on either side.
> - **Menu:** "LAN party": your name, Host a game, the games found on the network, Join by address. The host's lobby has the rules, the team buttons and "+ AI to Blue/Red". Guests can switch team.
> - **Code:** `client/lan_net.py`, `client/lan_host.py`, `client/lan_client.py`, `client/launcher_lan.py`; hooks in `client/arena_app.py`; `extra_step` in `sim/fighters.py`.
> - **How it works:**
>   - the host is authoritative; inputs and snapshots go both ways over UDP at 20 Hz;
>   - each player predicts their own movement and reconciles with the host; others are interpolated 100 ms behind;
>   - a step whose input is late is skipped, then caught up;
>   - the playbook takes over a dropped player.
> - **Measured on one PC** (`python -m tools.lan_smoke`, 127.0.0.1 only):
>   - clean run: kills seen by both players matched the host's, with 0 corrections;
>   - simulated bad Wi-Fi (5% loss, 25 ± 15 ms): the same, after two fixes (skip-and-catch-up instead of "stand still", and ignoring inputs from a finished life);
>   - free-for-all with a Qwen fighter: 10/10 answers, seen by both players.
> - **Not tried yet:** two real PCs on a real Wi-Fi, or the Windows firewall prompt (tests bind 127.0.0.1 only). Nothing from LAN matches is recorded.
> - **Report:** `docs/llm_game_agent_report_v2.md` updated with all of this work: the new measurements, completion (full vision about 41%, stage 1 about 95%) and a dated list of everything built (section 17.4).
>
> **Update 2026-10-24, 01:00: play against any AI; new modes, graphics and text.** Full description: `docs/arena_modes.md`.
> - **Main menu** (`python -m client`, `client/launcher.py`). Modes: Duel 1 vs 1, Commander, Free-for-all, Teams (2 vs 2, 3 vs 3) and Watch AI vs AI (2–6 AIs). Each slot takes any AI:
>   - the built-in playbook;
>   - GGUF files (`models/`, LM Studio, GPT4All, Jan, the Hugging Face cache, or added by path);
>   - local servers (Ollama, LM Studio, llama.cpp, vLLM);
>   - cloud models with your key (9 providers, or any OpenAI-compatible URL), with "List models" and "Test it".
> - **AI fighters** (`sim/fighters.py`, `client/pilot.py`, `client/arena_app.py`, `client/arena_hud.py`). Every fighter has the player's body. A model calls one of 7 tactics every 2.5 s, plus a reason and a line to say; scripted control carries it out. The HUD shows:
>   - AI cards with each model's tactic, reason and answer time;
>   - name tags, speech bubbles, a kill feed and a chat log;
>   - an end table.
> - **Measured:**
>   - Qwen2.5-1.5B pilot against the playbook: 3–3 over 6 duels, 119/119 usable answers, median about 0.9 s;
>   - playbook duels: 12 of 12 decided in 43–109 s, after fixes for point-blank aim, low cover, blind spots beside platforms, empty guns and dithering;
>   - the menu's commander match received LLM orders.
> - **Less repetitive commander:**
>   - the LLM sees its last 5 broadcasts and a rotating tone;
>   - near-repeats are dropped (`server/session.py`, `brain/llm/commander.py`);
>   - without an LLM, line banks without repeats speak instead (`client/chatter.py`, browser included).
> - **Graphics:**
>   - shared soldier and robot models in both renderers (`client/models.py`);
>   - shadows, shield bubbles and muzzle flashes;
>   - in the software renderer: sky and floor gradients, lit and outlined faces, a fading grid, octahedron pickups and a 3D first-person rifle.
>   - Browser: 18–19 ms per frame. Text uses the bundled DejaVu fonts.
> - **Running:** the main brain server, restarted on the new code. It loads live policy v5 (see section 6, item 2). Browser bundle rebuilt (`ws://127.0.0.1:8000/v1/ws`).

> **Update 2026-10-23, 20:45: any model can command the bots.**
> - **Code:** `brain/llm/providers.py` adds any OpenAI-compatible API, with presets for OpenAI, Gemini, Groq, OpenRouter, Together, DeepSeek, Mistral, xAI, Ollama, LM Studio, the llama.cpp server and vLLM, plus a native Anthropic adapter.
> - **Command:** `tools/llm_connect.py` tests a model on real game states and saves it (`--save`).
> - **Measured:** 20/20 valid answers through the OpenAI-compatible path with a real model, 10/10 in a live match, and 12/12 for the local GGUF model through the new `chat()` path.
> - **Not measured:** cloud providers (no key was available). `python -m tools.check_llm_providers` checks the adapters offline (20/20).
> - **Privacy:** web players never reach a third-party model unless `llm_allow_third_party_for_web` is set.
> - **Docs:** the guide is `docs/llm_providers.md`; the vision report is `docs/llm_game_agent_report_v2.md`.
>
> **Update 2026-10-23, 22:55: browser build works; live policy reset.**
> - **Browser build tested end to end in headless Chrome:** consent, server connection, a full match and pause. It runs at about 55–60 FPS at 1024x576.
> - **The freeze:** `pygame.event.set_grab(True)` without a user gesture froze the page. In the browser, pointer lock is now requested on the first click.
> - **Other fixes:**
>   - CORS for the public endpoints, with a test;
>   - the top-level `import pygame` in `web/main.py`;
>   - open the page as `http://127.0.0.1:8666`, not localhost;
>   - the browser build sends at most 600 cover points.
> - **Tools:** `tools/web_smoke.py` (headless Chrome) and `tools/web_emulate.py` (the browser code path on the desktop). Details are in `docs/deployment.md`.
> - **Live policy:** reset to `policy_v001`. The test-trained v17 is in `data/policies/archive/live_20261023_test_runs/`, after a backup in `data/backups/20261023_225430/`. To undo, stop the server and move it back to `data/policies/live/`.
> - **Final browser bundle:** `.dist/web_src/build/web/`, built for `ws://127.0.0.1:8000/v1/ws`. Serve it with `python -m tools.build_web --server-url ws://127.0.0.1:8000/v1/ws --serve`.
> - **Running:** only the main brain server (port 8000, local Qwen on the GPU). Tests: 73 passed, 1 skipped.

---

## 1. How to resume (copy-paste this to Kiro)

```
Continue the Adaptive Arena capstone work. Read CHECKPOINT.md in the repo root first and follow
section 7 "Next steps". Keep the same rules: pin and announce installs; ask me before tunnels,
publishing, real-player data collection, deleting or resetting data, or git commits.
```

---

## 2. What is running

| Process | Command | Notes |
|---|---|---|
| Brain server | `.\.venv\Scripts\python.exe -m uvicorn server.app:app --host 127.0.0.1 --port 8000` | LLM on the GPU (`llm_enabled: true`). Restart it after code changes. Health: `http://127.0.0.1:8000/v1/health` |

Nothing else needs to run. The experiment program is finished.

---

## 3. What exists (by area)

| Area | Where | State |
|---|---|---|
| Research documents (Task 0) | `docs/llm_game_agent_report.md`, `docs/experiment_program.md`, `docs/approach_pairing_and_failure_report.md` | Done. `experiment_program.md` was rewritten on 2026-10-23 as a short factual design; the earlier long draft was never saved |
| Headless simulator | `sim/` | Done; fast exact BFS (`GridIndex.bfs_path`, test-verified) |
| Shared brain | `brain/` | Done: features v2, archetypes, 8 plans, reward, LinUCB, MatchBrain, LLM commander, protocol, coordinate frames, safe rule evaluator |
| Brain server v2 | `server/` | Done: protocol v1, consent, roles `web`/`desktop`/`sim`, players' own model keys (`hello.llm`), limits, storage, live policy store, admin |
| LLM on GPU | `brain/llm/`, `requirements-gpu.txt` | Done: CUDA llama-cpp-python 0.2.77, `flash_attn=True` required, roster grammar 60/60 valid |
| Experiment program | `tools/experiments/` | Done; report `docs/report/simulation_results.md` (with the Gate 2 verdict) |
| Desktop client (Task 12) | `client/`, `python -m client` | Done: real input, OpenGL scene (Renderer3D) or software renderer, HUD with commander panel, offline brain (policy saved in `data/policies/desktop/`) or server mode with local fallback, consent path. Smoke tests in `data/client_smoke/` |
| Main menu and AI fighters | `client/launcher.py`, `client/arena_app.py`, `client/pilot.py`, `sim/fighters.py`, `docs/arena_modes.md` | Done: 5 modes, any AI per slot (files, local servers, cloud keys), in-menu model test. Smoke test: `python -m tools.menu_smoke` (screens in `data/menu_smoke/`) |
| LAN party | `client/lan_*.py`, `client/launcher_lan.py`, `docs/lan_multiplayer.md` | Done on one PC: host, discovery, lobby, teams with AIs, prediction and catch-up. Smoke test: `python -m tools.lan_smoke` (results in `data/lan_smoke*/`). Real two-PC test still to do |
| Browser build (Tasks 2, 13, 14) | `web/main.py`, `client/scene_soft.py`, `client/transport_js.py`, `tools/build_web.py` | Packaged with pygbag 0.9.3 (`.dist/web_src/build/web/`). Tested end to end in headless Chrome (consent, connection, match, pause; about 55–60 FPS). Hand test in real browsers still recommended (`docs/deployment.md` section 3) |
| Operations | `tools/backup.py`, `/admin`, rotating logs | Done |
| Documentation fixes (Task 16) | see below | Done |

Documentation written or corrected on 2026-10-23:

- `README.md`: new, with setup and run instructions.
- `docs/SYSTEM_ARCHITECTURE.md`: rewritten (old version in `docs/archive/`).
- `docs/RAG_PIPELINE_DOCS.md`: corrected; there is no TF-IDF, BM25 or Bonferroni (old version in `docs/archive/`).
- `dev_diary.md`:
  - a correction entry listing 12 claims the code does not support;
  - a rebuild entry;
  - new architecture, file and algorithm indexes (the old ones kept as "superseded").
- `VECTOR_DB_ANALYSIS.md`: retraction notice. Supporting reports are `docs/report/clustering_v2.md` and `docs/report/vector_store_audit.md`.
- Status notes at the top of every `docs/ai_system/*.md` file.
- An implementation-status table in `NEURAL_WARFARE_GAME_DESIGN.md`.
- `docs/simulator.md`: a results section.
- `docs/approach_pairing_and_failure_report.md`: section 10.1 with the measured results.
- `docs/future_work.md`: new, with the simulation-vs-real-players table (to fill in) and links to the Task 0 documents.
- `docs/deployment.md`: new.

**Installs (all in `.venv`, pinned):**
- `pytest==8.3.3` and `matplotlib==3.9.2`.
- CUDA `llama-cpp-python==0.2.77` (cu121), `nvidia-cuda-runtime-cu12==12.1.105` and `nvidia-cublas-cu12==12.1.3.1`. The CPU build is backed up in `data/backup/llama_cpp_cpu_0.2.77`.
- `PyOpenGL==3.1.10`.
- `pygbag==0.9.3`.

---

## 4. Task status (approved plan, Tasks 0–16)

| Task | Status | Remaining |
|---|---|---|
| 0 Documents | Done | |
| 1 Repo foundation | Done | On GitHub since 2026-10-29; pygame stays 2.5.2 on the desktop (pygbag uses pygame-ce in the browser) |
| 2 Browser spike | Done on paper | ZenGL not attempted (needs a browser to test); software renderer chosen (`docs/deployment.md` section 1) |
| 3 Headless GameSim | Done | |
| 4 Protocol v1 + features v2 | Done | |
| 5 Archetypes + agents | Done | |
| 6 Counter plans | Done | |
| 7 LinUCB + reward + MatchBrain | Done | |
| 8 Experiments (Gate 2) | Done | Passed vs the designer table everywhere; vs random only with A* (section 5) |
| 9 Server v2 | Done | |
| 10 LLM on GPU | Done | |
| 11 UE5 contract | Removed 2026-10-29 | The project is Pygame only |
| 12 Desktop client | Done | |
| 13 Browser renderer | Done | About 55–60 FPS in headless Chrome at 1024x576 |
| 14 Browser build + consent | Done (headless Chrome) | Hand test in target browsers; publishing needs approval |
| 15 Online-learning ops | Done | Live policy reset to `policy_v001` on 2026-10-23 (test-trained policy archived) |
| 16 Report + doc correction | Done | Fill the real-player rows in `docs/future_work.md` after data collection |

---

## 5. Results (simulation, scripted players)

Full tables are in `docs/report/simulation_results.md`. The confirmation stage ran 100 careers per cell on held-out seeds, against baselines matched on movement and decision window.

| Default LinUCB (`policy_v001`, alpha 0.5, lambda 1, gamma 0.995, tau 0.1) | vs designer | vs random | vs legacy | vs oracle |
|---|---|---|---|---|
| A* movement, 20 s windows | +0.088, pass | +0.027, pass | +0.026, pass | −0.053 |
| BFS movement, 10 s windows | +0.070, pass | +0.015, n.s. | +0.014, n.s. | −0.004 |
| BFS movement, 20 s windows | +0.052, pass | +0.011, n.s. | +0.019, pass | −0.014 |

- No tuned configuration beat the default, so the default stays deployed and `policy_v001` does not need retraining.
- Bot movement is the largest factor. It mostly shifts difficulty.
- Learned plan choices are close to uniform (entropy 0.98–1.00, against 0.77 for the oracle). The policy does not yet learn sharp per-archetype counters.
- The designer's counter table matched the measured best plan for 0 of 6 archetypes.
- Archetype labeling accuracy was 0.87–1.00 (session EMA).
- LLM:
  - the roster grammar gave 60/60 valid orders (generic grammar 33/60, free text 29/60);
  - in the 6-client load test answers took 2.0 s median and 4.1 s at the 95th percentile, with 0 errors.
- Desktop client:
  - 106 FPS with OpenGL and 117 FPS with the software renderer at 1280x720;
  - the server-mode match received LLM orders.

---

## 6. Waiting for the owner's decision (not done on purpose)

1. **Git commits: done** on 2026-10-29. The repository is on GitHub without the Unreal project.
2. **Live policy reset: done** on 2026-10-23 at 22:54. The test-trained v17 is in `data/policies/archive/live_20261023_test_runs/`.
   - After the reset, 3 desktop test matches (23:05–23:08) made the live policy v5: `policy_v001` plus 9 updates (`n_updates` 9826 → 9835).
   - Before real players, move `data/policies/live/` to the archive again, so the server restarts from `policy_v001`.
   - Not done yet: it waits for the owner's go-ahead.
3. **Cleanup.** `data/gpu_test/` (the isolated CUDA test install) is no longer needed.
4. **Tunnel and publishing.** See `docs/deployment.md` section 4.
5. **Real-player data collection.** Needs ethics approval; checklist in `docs/deployment.md` section 5.

---

## 7. Next steps

1. **Browser build: done in headless Chrome.** Still worth a hand test in the browsers players will use (`docs/deployment.md` section 3), especially mouse look after the first click.
2. **After the decisions in section 6:**
   - open the tunnel and publish the build;
   - collect data (after ethics approval).
   - Git: the owner chose no git actions for now.
3. **Next feature stages** (`docs/llm_game_agent_report_v2.md` section 18): the LLM plays as the player (state API), then benchmark v0, then vision.
   - The AI fighters are a first version of "the LLM plays as the player": a model controls a body identical to the player's through a state report.
   - Still open: test a cloud model with a real key, play the fighter modes by hand, and run more `tools.ai_duel` matches per model to compare models.
   - LAN party: play once on two real PCs on the same Wi-Fi (allow Python in the firewall prompt on the host), and check discovery and the feel of your own movement.
4. **With real data:**
   - `python -m tools.cluster_v2 --source brain`;
   - fill `docs/future_work.md` section 1;
   - compare the learned policy with random plan choice by match, using the logged propensities.
5. **Optional improvements** (`docs/future_work.md` section 2): faster policy concentration (lower alpha and tau), a warm start trained with the client's movement mode, and A* at 10 s windows.

---

## 8. Handy commands

```powershell
# tests
.\.venv\Scripts\python.exe -m pytest -q tests -p no:warnings

# server, dashboard (key: data\admin.key), status
.\.venv\Scripts\python.exe -m uvicorn server.app:app --host 127.0.0.1 --port 8000
.\.venv\Scripts\python.exe -m tools.admin_status

# desktop client: menu, commander mode, fighter modes
.\.venv\Scripts\python.exe -m client
.\.venv\Scripts\python.exe -m client --mode offline
.\.venv\Scripts\python.exe -m client --mode server
.\.venv\Scripts\python.exe -m client --renderer soft --mode offline
.\.venv\Scripts\python.exe -m client --autoplay RUSHER --matches 1 --report data\client_smoke\run.json
.\.venv\Scripts\python.exe -m client.arena_app --ai gguf:qwen2.5-1.5b-instruct-q4_k_m.gguf
.\.venv\Scripts\python.exe -m tools.ai_duel --ai gguf:qwen2.5-1.5b-instruct-q4_k_m.gguf --ai none --pace pause --matches 6
.\.venv\Scripts\python.exe -m tools.menu_smoke

# LAN party: host / join from the command line, and the one-PC test
.\.venv\Scripts\python.exe -m client.lan_host --name Ana --mode teams --ai none
.\.venv\Scripts\python.exe -m client.lan_client --join 192.168.1.20 --name Ben
.\.venv\Scripts\python.exe -m tools.lan_smoke --netsim "loss=0.05,delay=25,jitter=15"

# browser build
.\.venv\Scripts\python.exe -m tools.build_web --server-url ws://127.0.0.1:8000/v1/ws --serve   # http://localhost:8666

# simulator, experiments, report
.\.venv\Scripts\python.exe -m sim.run --seed 1 --agent RUSHER
.\.venv\Scripts\python.exe -m tools.experiments.report

# mock clients, LLM benchmark, backup
.\.venv\Scripts\python.exe -m tools.mock_client --agent CAMPER
.\.venv\Scripts\python.exe -m tools.llm_bench
.\.venv\Scripts\python.exe -m tools.backup
```
