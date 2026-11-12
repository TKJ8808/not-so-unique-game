# LLM Game Agent: Detailed Report v2

**Approaches with probabilities, what happens if we build it, and how much is done**

**Project:** Adaptive Arena (capstone), and the larger goal of an LLM that can play any game
**Date:** 2026-10-23, updated 2026-10-24
**Relation to v1:** `docs/llm_game_agent_report.md` (2026-10-22) is the original feasibility study, written before anything was built. This v2 keeps its conclusions where they still hold, replaces guesses with numbers measured since then, adds approaches down to about 1% probability, and adds a completion assessment (section 17).

> **Update 2026-10-24.** Built since the first version of this report:
> - **Main menu with any AI:**
>   - model files found on this PC (including LM Studio, GPT4All, Jan and Hugging Face folders);
>   - local servers (Ollama, LM Studio, llama.cpp, vLLM);
>   - cloud models with your key, or any OpenAI-compatible URL;
>   - a Test button for every  AI.
> - **The LLM plays as a fighter with the player's exact body** (first version of stage 3). Modes: Duel 1 vs 1, Commander, Free-for-all, Teams, Watch AI vs AI.
> - **LAN party:** people on the same Wi-Fi play together, with AIs on either side.
> - **The browser freeze is fixed.**
> - **Better graphics and text,** and a commander that repeats itself less.
> - **A separate report on how the AIs play** (`docs/ai_play_report.md`): the fighter, the commander and API models, with real prompts and answers and 32 measured duels.
>
> The new measurements are in section 17.3 and Appendix A, and a dated list of everything built is in section 17.4. Overall completion rose from about 35% to about 41% of the full vision (section 17.2). Details are in `docs/arena_modes.md` and `docs/lan_multiplayer.md`.

---

## Contents

0. How to read the probabilities
1. Executive summary
2. The idea, decomposed
3. Target architecture
4. Perception: seeing the game
5. World memory: the dynamic vector database of the game
6. Attention: deciding what to focus on
7. Goals, planning and decisions
8. Actions: from decisions to key presses, like a human
9. Prompting, parsing and decoding control
10. Learning: from novice to expert
11. Any model, any computer, low-cost phones
12. Networking and DPDK
13. Scale: one million API calls
14. The benchmark: are LLMs logically smart at games?
15. What happens if we build it
16. Failure analysis
17. How much has been completed
18. Roadmap from here
19. Long shots (5% and below)
20. Open decisions
- Appendix A: Numbers measured in this project
- Appendix B: Glossary
- Appendix C: References

---

## 0. How to read the probabilities

- **P (probability of success)** is the chance that an approach reaches its stated target in *this* project's context, with the effort stated, if we try it. It is a subjective prior, not a measurement, unless the row says "measured".
- **Measured** rows use numbers from this repository (Appendix A). Where a measurement exists it replaces the prior.
- **Long shots** (5% and below, down to about 1%) are listed on purpose. A 1% idea with a cheap test can still be worth one experiment.
- Probabilities in different rows are **not exclusive** and do not add up to 100%.
- "Live loop" means while the game is running in real time; "slow loop" means between rounds, during pauses, or in the background.

---

## 1. Executive summary

**What you described** is an agent that sees a game like a human (vision), keeps a moving picture of the whole game in memory (a dynamic vector database of the player, the world, objects and progress), decides what matters right now (attention), chooses goals, and presses keys in the right order at the right time. It should improve from novice to expert, run with any local model or any API key, even on a ₹20–25k Android phone, and be fair enough to become a benchmark that tells us whether new LLMs are logically good at games.

**The verdict in one paragraph.** Most of this is buildable, in stages, if the LLM is never asked to press keys frame by frame. Humans do not consciously decide each key either. Fast reflexes (aiming, dodging, timing a parry) must run in a small, fast controller. The LLM works above it: it reads a compressed summary of the situation, sets the goal, picks or writes short behaviours, and reflects between rounds. With that split, "LLM vs human in our own game" is very likely to work (about 85%). "LLM plays any unseen game from pixels at human level" is a research problem that large labs have not solved (about 1–5% for this project). The benchmark is the most original and most useful part.

**Where the project stands (2026-10-24).**
- **Stage 1,** an LLM-guided commander controlling the bots in our game, is about 95% done and measured.
- **Any model** (local or API key) works for every role. It is chosen in the game's menu, and every AI can be tested before a match.
- **The LLM plays as the player:** a first version runs. A model controls a fighter with exactly the player's body by choosing one of 7 tactics every 2.5 s, and scripted control executes the tactic with human-like aim and timing. People can fight such AIs:
  - alone: Duel, Free-for-all, Teams;
  - watch them fight each other;
  - play with friends on the same network: LAN party, free-for-all or Blue vs Red with AIs on either side.
- **The full vision** is about 41% done when components are weighted by importance (35% on 2026-10-23), and about 17–20% done when weighted by the remaining effort (section 17).
- **Still missing:** perception from pixels, phones and other games are untouched. The benchmark has a harness (`tools/ai_duel.py`) but no tracks, skill scenarios or leaderboard yet.

**Top recommendations.**

1. **Turn the AI-vs-AI harness into benchmark v0.** It already plays any model against any other with real-time or paused pacing (`tools/ai_duel.py`). Add tracks, skill scenarios, paired seeds, Holm-corrected comparisons and replays. About 2–3 weeks; P ≈ 70%.
2. **Finish stage 3: free-form macro actions.** Today the model picks one of 7 named tactics. Next: a macro schema with timed key steps, and a version of each track with and without the scripted execution layer, so the benchmark measures the model and not our controller. About 1–2 weeks; P ≈ 70%.
3. **Measure cloud models** with real keys. The adapters are built, but no key was available. About 1 day; P ≈ 90%.
4. **Add vision only after that**, starting with our own game, where the simulator can generate perfectly labelled training images for free. P ≈ 60–70%.
5. **Do not use DPDK** (P ≈ 1%). The bottleneck is model inference (seconds), not network packets (microseconds). The LAN mode measured about 14 KB/s per player.

---

## 2. The idea, decomposed

Every element of the proposal, what it means technically, the verdict, the probability, and the status today.

| # | Your idea | What it means technically | Verdict | P | Status today |
|---|---|---|---|---|---|
| 1 | An LLM that can play any game | General agent: observe, remember, decide, act, for games it has never seen | Long-term research direction | 1–5% (human level, unseen games, pixels) | Not started (0%) |
| 2 | Start with this game, where the model controls the bots | LLM as the opponents' commander, with a learning policy choosing tactics | Feasible, done | measured: 60/60 valid orders; 0 errors under load | **Done** (stage 1) |
| 3 | DPDK | Kernel-bypass packet processing for very fast networking | Wrong tool for this problem | ≈1% | Not used (correct) |
| 4 | One million API calls | Large-scale play and evaluation; throughput, cost and rate limits | Feasible as engineering | 85% (infrastructure), cost is the limit | Harness ran 226,080 simulated matches; 0 bulk LLM calls |
| 5 | Vision + LLM, OpenCV recognising objects in real time | Fast classical CV and a small detector at 30–60 Hz; a vision-language model (VLM) only occasionally | Feasible with the split | 60–70% (our game); 15–25% (arbitrary games) | Not started |
| 6 | Runs on a ₹20–25k Android phone | On-device detector; small LLM only for slow decisions; cloud or PC for heavy models | Detector yes, real-time VLM no | 70% (detector), 35–45% (playable agent), ≈1% (real-time VLM on phone) | Not started |
| 7 | Play against any local AI or any AI with an API key | Provider-agnostic gateway; capability registry; calibration match | Very feasible | 90% | **Done** (about 92%): any role (commander, fighter, teammate) takes any AI from the menu. Model files are found in 5 folders, local servers are detected, and cloud keys can be added with "List models". "Test it" checks both roles. Cloud models not measured (no key) |
| 8 | The AI gets an overview of the current situation | A compact state summary built every decision | Feasible | 90% (state API), 50% (pixels) | **Done** for bots (tactical view in every prompt) and for fighters: a situation report every 2.5 s with time, score, health, ammo, cover, enemies (seen, last known, unknown), pickups, damage in the last 5 s, and the fighter's own recent lines |
| 9 | Updated from the player's vector DB | Player model: behaviour features, archetype, history retrieval | Feasible | measured: labels 0.87–1.00 accurate (simulated players) | **Done** (features v2, history retrieval) |
| 10 | A second, dynamic vector DB of the whole game so far | World memory: entities, spatial map, event log, episodes, facts, skills, goals, with decay | Feasible; the hard part is choosing what to keep | 70% (our game), 30% (any game) | Partial: current battlefield only |
| 11 | Decide what to keep, ignore or use, and what a human would learn | Attention and memory management: salience, surprise, goal relevance, forgetting | Feasible with simple scores; learned attention is research | 60% (rules), 25% (learned) | Minimal |
| 12 | Think fast like a human, many things in parallel, focus on the main goal | Three-speed architecture: reflex (60 Hz), tactics (2–10 Hz), strategy (LLM, 0.1–1 Hz), reflection | The right structure | 80% | **Done for bots and for AI fighters.** Bots: bandit per window, LLM every 8 s, templates every 2 s. Fighters: LLM tactic every 2.5 s on a worker thread, scripted control at 20 Hz, rules when the model is silent |
| 13 | Decide which keys to press, in which sequence, when to attack, shoot, parry, dodge | Macro actions compiled into timed key events, plus a reflex controller | Feasible if the LLM outputs macros, not keys per frame | 80% (macros), ≈1% (LLM per-frame keys at human speed) | **Partial:** the LLM picks 7 named tactics; scripted agents press the keys with human-like timing. Fighter fire control: close-range aim, no shooting into cover, gun switching. **Key mode (2026-10/11):** the model writes up to 6 timed presses per answer, streamed key by key; aim hints lead for the model's delay and the fighter keeps its last move between answers. Measured: local Qwen 1.5B first key 0.17 s but 4.2% hit rate against the playbook's ~45% (`docs/report/key_mode_latency.md`). No free-form macros yet |
| 14 | Noob to pro | Skill library, reflection, curriculum, imitation and RL for the fast layers | Feasible in part | 50% (clear improvement over 20 rounds) | Bandit learns online (bots); LLM does not learn yet |
| 15 | Explore objects and resources | Exploration policy, curiosity bonus, frontier search | Feasible | 70% | Bots use cover, pickups and zones. AI fighters explore the battle zone, hear enemies within 15 m, get a rough radar ping every 6 s, and seek ammo when their guns are empty |
| 16 | Dynamic few-shot prompting where the output is key combinations | Retrieve past situations and the macros that worked; insert them as examples | Feasible; costs prompt-cache efficiency | 55% (measurable gain) | Partial: retrieves similar past windows and outcomes; prompts list the model's own recent lines so it does not repeat them |
| 17 | Pydantic parsers | Typed validation of model output | Feasible | measured | **Done** (protocol models, order validator) |
| 18 | Routers | Choose model and path by urgency, novelty, uncertainty, cost | Feasible | 75% | Partial: scheduler (latest-only, cap, stale drop); fighters back off a failing model (2.5 s up to 15 s) and fall back to rules; no model cascade |
| 19 | Self-ask AI with agents | Question decomposition and multi-agent planning | Slow loop only | 10% (live loop), 60% (slow loop) | Not started |
| 20 | HELM benchmark | Holistic, multi-metric reporting across scenarios | Use its reporting style | 80% (adapting the method) | Partial: multi-metric reports with paired statistics |
| 21 | FLASK benchmark | Fine-grained skill-by-skill scoring | Use its skill decomposition | 70% | Not started |
| 22 | Change logits, softmax and temperature with the situation | Situation-dependent decoding; logit masks; entropy-triggered escalation | Partly; provider dependent | 30–45% (measurable gain from adaptive temperature alone) | Partial: grammar masks invalid tokens; policy softmax has a temperature |
| 23 | Chain-of-thought prompting | Explicit reasoning | Keep off the live path; use for planning and reflection | 60% (slow loop), 10% (live loop) | Not used (by design) |
| 24 | Output-fixing parsers | Repair invalid output | Constrained decoding first, repair as a fallback | measured: grammar 60/60; one repair attempt in code | **Done** |
| 25 | Anybody can play our game against any LLM | Public build plus a model gateway | Feasible | 75% | **Done on the desktop:** the menu, any model, five modes. Browser build fixed (commander mode with server or local bots). Not published (needs approval) |
| 26 | A new benchmark for new LLMs | Tracks, scenarios, metrics, leaderboard, replays | Strong, original | 70% (credible v1); 5–15% (adopted by others) | Partial: statistics and harness reusable. `tools/ai_duel.py` plays any model against any other, with real-time or paused pacing |
| 27 | Similar to AGI | General-purpose embodied agent | Frame as generalist-agent research, not AGI | below 1% (AGI) | (none) |
| 28 | Several people and several AIs in one match (added 2026-10-24) | Authoritative host, inputs and snapshots over the local network, client prediction | Feasible on a LAN | measured on one PC | **Done:** LAN party, free-for-all or Blue vs Red, up to 8 fighters. Tested with three programs on one PC, including simulated bad Wi-Fi; two real PCs not tried yet |

---

## 3. Target architecture

### 3.1 Layers (three speeds plus reflection)

```mermaid
flowchart TB
  G[Game] -->|state API, text, or frames| OBS[Observation adapter]
  OBS --> P0[Perception<br/>state parser / OpenCV / detector + tracker<br/>30-60 Hz]
  OBS --> P1[VLM scene notes<br/>0.2-1 Hz, optional]
  P0 --> WM[World memory<br/>entities, map, events, episodes, facts, skills, player model, goals]
  P1 --> WM
  WM --> ATT[Attention<br/>salience, surprise, goal relevance, budget]
  ATT --> RT{Router<br/>urgency, novelty, uncertainty, cost}
  RT -->|routine| L0[L0 reflex controller<br/>60 Hz, no LLM<br/>aim, dodge, parry timing]
  RT -->|tactical| L1[L1 small model or policy<br/>2-10 Hz<br/>macro selection]
  RT -->|strategic| L2[L2 LLM<br/>0.1-1 Hz<br/>goals, behaviours, code-as-policy]
  L2 --> L1
  L1 --> L0
  L0 --> ACT[Action compiler<br/>macros to timed key and mouse events<br/>humanisation, safety limits]
  ACT --> G
  WM --> L3[L3 reflection, between rounds<br/>large or reasoning model<br/>lessons, skills, prompt examples]
  L3 --> WM
```

| Layer | Rate | Decides | Who decides | Example |
|---|---|---|---|---|
| L0 reflex | 30–60 Hz | Aim correction, dodge, strafe, parry timing, reload when safe | Hand-written controller or a tiny learned policy | "Bullet incoming from the left: strafe right for 0.2 s" |
| L1 tactical | 2–10 Hz | Which macro to run next | Small model, bandit or policy network | "Peek corner, burst fire 3 times, fall back to cover" |
| L2 strategic | 0.1–1 Hz | Goal, plan, behaviour program | LLM | "Enemy camps the ridge: flank through the east corridor, use smoke first" |
| L3 reflective | Per round | Lessons, new skills, prompt examples, parameter changes | Large or reasoning model, offline | "Rushing failed 4 times against snipers; prefer cover-to-cover moves" |

**This project already uses the same split for the bots.** LinUCB chooses the plan once per 20 s window (L2-like). Templates refresh orders every 2 s, and the LLM writes orders every 8 s (L1/L2). Bots steer and shoot every 50 ms (L0).

**And, since 2026-10-24, for the LLM as a player.** An AI fighter's model chooses a tactic every 2.5 s, sooner when it takes damage (L2). The scripted agent for that tactic moves, aims and shoots every 50 ms (L0/L1). Simple rules choose the tactic before the first answer and whenever the model has been silent for 8 s.

### 3.2 Latency budget

| Step | Typical time | Source |
|---|---|---|
| Screen capture (DXGI or Windows Graphics Capture) | 1–8 ms | estimate |
| Classical OpenCV on 720p | 1–10 ms | estimate |
| YOLO-nano class detector on a laptop GPU | 3–15 ms | estimate |
| Same detector on a ₹20–25k phone (NPU or GPU) | 15–50 ms | estimate |
| Local 1.5B LLM, grammar-constrained orders, under load | median 2.0–3.0 s, 95th percentile 4.1–4.5 s | **measured** (Appendix A) |
| Local 1.5B LLM load time (GPU) | 0.8 s | **measured** |
| Cloud small-model round trip | 0.3–1.5 s | estimate |
| Reasoning model | 5–60 s | estimate |
| Human visual reaction | 0.15–0.25 s | literature |
| Network overhead removed by DPDK | microseconds | literature |

**Rules that follow from this table:**
- Anything that must happen within 250 ms (dodge, aim, parry) cannot wait for an LLM.
- The LLM must plan ahead: it sets goals and contingencies, and the fast layers execute them.
- Every LLM answer has an age. Late answers are dropped (this project's scheduler already does that: 12 stale answers were dropped in the load test).

### 3.3 Interfaces

| Interface | Purpose | In this project |
|---|---|---|
| Observation schema (pydantic) | Entities, player state, map, events, time | `brain/protocol.py` (state, events) |
| Action schema (pydantic) | Macros with keys, durations and conditions | Orders schema for bots (`brain/llm/commander.py`); tactic schema for fighters (`client/pilot.py`: tactic, reason, line); free-form macros not yet |
| Model gateway | Same call for local models, cloud APIs and phones | `brain/llm/providers.py` (llama.cpp, any OpenAI-compatible API, Anthropic) and `client/ai_profiles.py` (finding models, keys, shared engines, tests); no phones |
| Replay log | Reproduce and score every match | `data/brain.db` (windows, events) and `data/experiments.db` |

---

## 4. Perception: seeing the game

### 4.1 Observation modes (these also become benchmark tracks)

| Mode | What the agent gets | Latency | Works on unseen games? | P (useful in our game) | P (useful on arbitrary games) |
|---|---|---|---|---|---|
| M0 State API | Entities, positions, health directly from the game | ~0 | No (game must expose it) | 95% | 10% (few games expose state) |
| M1 Text or ASCII map | M0 rendered as text, for text-only LLMs | ~0 | No | 90% | 5% |
| M2 Classical OpenCV | Colour thresholds, template matching, contours, optical flow, HUD OCR | 1–10 ms | Partly (per-game tuning) | 75% | 30% |
| M3 Detector + tracker | YOLO-nano class detector with ByteTrack or SORT | 5–30 ms | Needs per-game labels | 70% | 25% |
| M4 Vision-language model (VLM) notes | Scene description at 0.2–1 Hz | 1–5 s | Approximately | 60% (semantics only) | 40% (semantics only) |
| M5 Pixels to keys, end to end | VPT-style learned policy | fast at inference | Per-game data | 15% | 3% |

### 4.2 Perception approaches, one by one

| Approach | What it does | P | Cost / risk | Notes |
|---|---|---|---|---|
| Read the state API (our game) | Exact positions and health | 95% | none | Already how the bots' brain works |
| HUD reading with OCR (health, ammo, timer) | Small text regions | 75% | Fonts and scaling vary | Tesseract or a tiny CNN on fixed crops |
| Bar reading by colour fraction | Health and ammo bars | 85% | Breaks with themes | Cheapest useful vision |
| Template matching (icons, crosshair state) | Known sprites | 70% | Rotation and scale | OpenCV `matchTemplate` |
| Motion detection / optical flow | What moved, incoming projectiles | 60% | Camera motion confuses it | Compensate for the player's own turn |
| YOLO-nano detector trained on game renders | Enemies, pickups, doors, projectiles | 70% (our game), 25% (other games) | Labelling effort | **Our simulator can generate perfectly labelled images for free** (positions are known) |
| Auto-labelling from the simulator (domain randomisation) | Unlimited labelled data | 75% | Sim-to-render gap | Render with varied lighting, fog, resolution |
| Multi-object tracking (ByteTrack, SORT) | Stable IDs and velocities | 75% | ID switches in crowds | Needed for "where did that enemy go" memory |
| Segmentation (walls, floor, cover) | Walkable space, cover | 45% | Heavier model | Useful for navigation from pixels |
| Monocular depth estimation | Distances | 35% | Slow on phones | Most games give depth cues anyway |
| Minimap parsing | Global layout cheaply | 65% (if the game has one) | Per game | Often the best map source |
| Audio cues (footsteps, gunfire direction) | Off-screen threats | 30% | Stereo processing | Humans rely on this a lot |
| VLM every 1–5 s (scene notes) | "A locked door, a red key on the table" | 60% | Latency, cost | Feeds world memory facts, never reflexes |
| VLM every frame | Full understanding per frame | ≈1% (real time) | Far too slow | Listed as a long shot |
| Set-of-marks prompting (numbered boxes on the image) | Lets a VLM refer to objects precisely | 55% | Extra rendering | Good bridge between detector and VLM |
| Foveated crops (send only the region of interest to the VLM) | Cuts VLM cost 5–20× | 55% | Needs attention first | Mirrors human eye movement |
| Self-supervised object discovery | No labels needed | 10% | Research | |
| Event cameras or game-engine hooks for other games | Very fast input | 2% | Hardware or anti-cheat issues | Long shot |
| Reading game memory of other games | Exact state for any game | 5% (technical), legal risk high | Anti-cheat, terms of service | **Do not do** for online games |

### 4.3 Recommended perception path

1. Keep M0 (state API) for our game, and use it to train and grade everything else.
2. Render frames from the simulator with labels → train a YOLO-nano detector for our game → M3 track.
3. Add M4 notes at 0.2–1 Hz for semantic facts.
4. Only then try a second, simple game, to measure transfer.

---

## 5. World memory: the dynamic vector database of the game

You asked for a second memory, besides the player's vector: one that stores the whole game so far, decides what to keep or ignore, and supports human-like learning. This is the design.

### 5.1 Memory stores

| Store | Holds | Updated | Read by | Size control |
|---|---|---|---|---|
| Entity table | Every seen object: type, position, velocity, health, last seen, confidence | Every perception tick | All layers | Confidence decays when unseen; drop below a threshold |
| Spatial map | Occupancy grid, cover, choke points, explored cells, danger heat | Every tick | L0, L1 | Fixed grid; danger decays over time |
| Event log | Time-stamped events: shots, hits, kills, pickups, deaths, door opened | On events | L1, L2 | Ring buffer; older events summarised |
| Episodic memory (vectors) | Situation embeddings with the action taken and the outcome | Every decision window | L2 (retrieval), L3 | Keep diverse and high-value episodes; merge near-duplicates |
| Semantic facts | Learned rules: "red barrels explode", "boss is weak after the slam" | L3 reflection, VLM notes | L2 | Confidence and evidence count per fact |
| Skill library | Macros and behaviour programs that worked, with success rates | L3 | L1, L2 | Retire low-success skills |
| Player model | Behaviour features, archetype, preferences, weaknesses | Every window | L2 | Exponential moving average (already built) |
| Goal stack | Current goal, sub-goals, why, progress | L2 | All | Small, explicit |

### 5.2 Example schema (pydantic)

```python
from pydantic import BaseModel, Field

class EntityMemory(BaseModel):
    id: str
    kind: str                      # "enemy", "pickup", "door", "projectile"
    pos: tuple[float, float, float]
    vel: tuple[float, float, float] = (0.0, 0.0, 0.0)
    hp: float | None = None
    last_seen_t: float
    confidence: float = Field(ge=0, le=1)   # decays while unseen

class Episode(BaseModel):
    t: float
    situation: list[float]         # context vector (like the 29-d vector the bandit uses)
    goal: str
    action: str                    # macro or plan that was used
    outcome: float                 # reward, e.g. flow band or win/loss
    note: str | None = None        # one-line lesson from reflection

class Fact(BaseModel):
    text: str                      # "the boss is vulnerable for 2 s after the ground slam"
    evidence: int = 1
    confidence: float = 0.5
```

### 5.3 What to keep, ignore or use: memory scoring

Retrieval score for a memory item, as in Generative Agents (Park et al., 2023) plus surprise:

```
score = w_rel * similarity(item, now) + w_rec * recency(item) + w_imp * importance(item) + w_sur * surprise(item)
```

- **Similarity:** cosine similarity between context vectors (the brain server already does this for past windows).
- **Recency:** exponential decay with a half-life per store (seconds for projectiles, minutes for map facts).
- **Importance:** large reward changes, deaths, new object types, goal completions.
- **Surprise:** prediction error, meaning the outcome differed from what the memory predicted.

Items below a threshold are summarised ("killed 3 grunts near the east door") and then dropped. This is the "withhold" behaviour you described.

### 5.4 Memory approaches with probabilities

| Approach | P | Notes |
|---|---|---|
| Entity table + spatial grid + event log (structured, not vectors) | 85% | The core; vectors are not needed for exact state |
| Episodic vector memory with cosine + reciprocal rank fusion (RRF) | measured: built for windows, effect not measured | `server/session.py::History` |
| FAISS or HNSW index for episodes | 80% (when above about 100k items) | Below that, a plain numpy scan is fast enough |
| Generative-Agents scoring (relevance, recency, importance) | 60% | Simple and explainable |
| Surprise-weighted retention | 45% | Needs a predictor |
| Hierarchical summaries (MemGPT-style paging) | 50% (slow loop) | Keeps prompts short over long games |
| Knowledge graph or scene graph of objects and relations | 35% | Helps puzzles and quests more than shooters |
| Learned world model (DreamerV3-style) for planning by imagination | 5% | Research-heavy, per game |
| Shared memory across games (transfer of facts and skills) | 10% | The step towards generality |
| Neural fields or 3D reconstruction of the level | ≈1% | Long shot |

---

## 6. Attention: deciding what to focus on

A human sees thousands of things but attends to a few. The agent needs an explicit attention budget: what goes into the LLM prompt, which objects the fast layers track closely, and where to look next.

| Approach | What it does | P | Notes |
|---|---|---|---|
| Threat-first rules (distance, line of sight, damage potential) | Always include the top threats | 85% | Cheap and robust |
| Goal relevance (objects tied to the current goal) | Include the key, the door, the objective | 75% | Needs the goal stack |
| Novelty and surprise | Include new object types and unexpected events | 60% | |
| Fixed token budget per prompt section | Stable latency | 90% | The commander already caps doctrine (3 rules) and history (4 items) |
| Bandit over context sections (reuse LinUCB) | Learn which sections help the outcome | 35% | Neat reuse of the existing policy code |
| Learned salience model | Predict which items the expert would attend to | 20% | Needs labels from experts or outcomes |
| Active perception (decide where to look) | Turn the camera to check a flank | 40% | Humans do this constantly |
| Information-gain exploration | Visit places that reduce uncertainty | 35% | |
| Attention via the LLM itself ("list the 3 things that matter") | Slow-loop self-selection | 30% | Costs a call; fine at 0.2 Hz |
| Full-context prompting (everything in) | No selection | 10% | Slow, expensive, worse focus |

---

## 7. Goals, planning and decisions

| Approach | Loop | P | Notes |
|---|---|---|---|
| Plan selection by a contextual bandit (LinUCB) | Window (20 s) | **measured:** beats the designer table everywhere (+0.05 to +0.09 match flow); beats random only with A* movement | Built for the bots |
| Goal stack with explicit sub-goals | L2 | 80% | Makes behaviour explainable |
| LLM writes behaviour trees or programs (code-as-policy) in a whitelisted DSL | L2 | 55–65% | The best bridge from a slow LLM to fast play; never `exec` or `eval` |
| Hierarchical options (macro library chosen by a policy) | L1 | 70% | |
| Utility AI (scored actions) | L1 | 70% | Simple, tunable |
| Hierarchical task networks (HTN) | L2 | 40% | Good for quests, heavy to author |
| Monte Carlo tree search with LLM priors | L1/L2, paused or turn-based modes | 35% (real time), 60% (pause mode) | Needs a fast simulator; ours exists |
| LLM as a scorer of candidate plans (rank, do not generate) | L2 | 50% | Cheaper and more reliable than generation |
| ReAct loop (think, act, observe) | Slow loop | 50% | Live loop too slow |
| Self-ask decomposition | Slow loop | 60% slow, 10% live | |
| Self-consistency voting over several samples | Slow loop | 40% | Multiplies cost |
| Tree of thoughts | Pause mode | 25% | Too slow live (about 1%) |
| Multi-agent debate (planner, critic, executor) | Between rounds | 30% | Useful for reflection, not for play |
| Opponent modelling (archetype, style shifts) | Window | **measured:** labels 0.87–1.00 accurate on scripted players | Built |
| Theory of mind ("the player thinks we will rush") | L2 | 15% | Interesting for the benchmark |
| Deliberate deception (feints, baits) | L2 | 20% | BAIT_AND_PUNISH exists as a plan |

---

## 8. Actions: from decisions to key presses, like a human

### 8.1 Why the LLM must not press keys frame by frame

At 60 frames per second a human-level player makes several input changes per second with 150–250 ms reaction time. An LLM call takes 0.3–5 s. An LLM that chooses every key would act on a situation that ended seconds ago (P ≈ 1% of working at human speed). The fix is to output **macros**: short programs of timed keys with conditions, executed by the fast layers.

### 8.2 Macro schema

```python
from typing import Literal
from pydantic import BaseModel, Field

Key = Literal["W", "A", "S", "D", "SPACE", "SHIFT", "MOUSE1", "MOUSE2", "R", "E", "1", "2", "3"]

class KeyStep(BaseModel):
    keys: list[Key]                         # keys held together, e.g. ["W", "SHIFT"]
    hold_ms: int = Field(ge=0, le=3000)
    aim: Literal["none", "nearest_enemy", "target", "lead_target"] = "none"
    until: str | None = None                # condition in the safe DSL, e.g. "enemy_visible or hp < 30"

class MacroAction(BaseModel):
    name: str                               # "peek_and_burst", "dodge_roll_left", "parry_window"
    steps: list[KeyStep] = Field(max_length=12)
    abort_if: str | None = None             # "hp < 25"
    priority: int = 0
```

The schema is turned into a grammar for constrained decoding, exactly as this project already does for bot orders (60/60 valid in the benchmark).

### 8.3 Human-like timing (noob to pro)

| Mechanism | Purpose | P |
|---|---|---|
| Reaction delay per skill level (e.g. 350 ms novice, 180 ms pro) | Fairness against humans | 90% |
| Aim noise and lead error per skill level | Fairness; the bots already have `aim_noise` and `lead` per plan | 90% |
| Key-timing profiles (inter-key intervals, bursts, mistakes) | Human-like input; the simulated agents already have them | 80% |
| Action rate limits (actions per minute caps) | Prevents superhuman spam | 90% |
| Learned timing from human replays | Natural feel | 40% |

### 8.4 Action approaches with probabilities

| Approach | P | Notes |
|---|---|---|
| Macro actions compiled to timed key events | 80% | The core |
| Reflex controller: aim smoothing, dodge on projectile, parry window | 75% | Hand-written first, learned later |
| Macro library learned from play (skill library) | 50% | Voyager-style |
| Behaviour programs in a safe DSL (conditions, loops) | 55–65% | |
| Small learned policy (PPO) for L0/L1 in our game | 45% | The simulator makes training cheap |
| Behaviour cloning from human replays | 40% | Needs consented data |
| LLM chooses keys directly every frame | ≈1% (human speed) | Long shot |
| OS-level input injection (SendInput on Windows, uinput on Linux, adb on Android) for other games | 70% technically | Anti-cheat and terms-of-service risk in online games: offline or single-player games only |

### 8.5 What was built: the AI fighter (2026-10-24)

This is the first version of "the LLM plays as the player" (stage 3), in our game, through the state API. Files: `client/pilot.py`, `sim/fighters.py`, `client/arena_app.py`; guide in `docs/arena_modes.md`.

| Part | How it works |
|---|---|
| Same body as the player | Every fighter, AI or person, is the player's own `SimPlayer`: same speed, health, weapons and hitbox |
| Decision (L2) | Every 2.5 s, or sooner after damage, the model gets a short situation report. It answers in JSON with one of 7 tactics (rush, flank, hold cover, snipe, advance, fall back, go for a pickup), a reason and one line to say. Local GGUF models are held to the format by a grammar; remote models get a JSON schema |
| Execution (L0/L1) | The scripted agent for that tactic (`sim/agents.py`) moves and shoots with skill-based aim error, reaction time and turn speed. The game never waits for the model (worker thread, latest request only) |
| Fighter-only control rules | Inside 10 m the fighter aims with an error of a few tens of centimetres around the body, where the agents' 3-degree trigger never fired. It never fires into low cover it can see over (it jumps or steps around), switches guns when one is empty, takes the melee weapon when both are, and goes for ammo |
| Perception limits | Enemies are seen only with line of sight. They are heard within 15 m, and a rough radar ping every 6 s gives their positions (±6 m), so fights happen. A person's name tags on enemies show only in line of sight |
| Failures | A model that keeps failing is asked less often, down to every 15 s, and the AI card on screen shows the error. Rules decide in the meantime |
| Lines | The model sees its last 5 lines and is told not to repeat them; a line nearly the same as a recent one is not shown |

**Measured:**
- **Qwen2.5-1.5B vs the playbook**, 32 duels (26 paused while the model thinks, 6 in real time): Qwen won 12 and the playbook 20 (two-sided binomial p = 0.22). 743 of 744 answers were usable. The median answer took 0.78–1.1 s paused and 0.93–1.53 s in real time. Details: `docs/ai_play_report.md`.
- **Two copies of the same model on one GPU:** both duels were decided (5–3, 5–4), with 102 of 102 answers usable.
- **How the 12–20 result reads:** at this model size, the model's choice of tactic does not beat simple rules yet, and execution dominates the outcome. That is exactly why the benchmark needs tracks with and without the execution layer (section 14.5).

---

## 9. Prompting, parsing and decoding control

### 9.1 Dynamic few-shot prompting (examples chosen by the situation)

The output is not prose but an action (macro, plan or order set). Few-shot examples are therefore **(situation summary → action that worked)** pairs taken from episodic memory.

| Variant | P (measurable gain over zero-shot) | Notes |
|---|---|---|
| Retrieve the k most similar past situations with good outcomes | 55% | The brain server already retrieves similar past windows with their rewards (`SIMILAR PAST SITUATIONS` block) |
| Include one failure example ("this did not work") | 35% | Helps avoid repeats; can confuse small models |
| Diversity-aware selection (maximal marginal relevance) | 40% | Avoids five copies of the same example |
| Examples from stronger models or experts (distillation by prompt) | 50% | Cheap knowledge transfer to small models |
| Fixed hand-written examples | 30% | Baseline |
| No examples, grammar only | **measured:** 60/60 valid orders with the roster grammar | Validity is solved; quality of choices is the open question |

**Cost:** changing examples breaks prompt caching. Keep a stable prefix (system prompt, rules) and put examples at the end.

### 9.2 Structured output, parsers and repair

| Step | Approach | P / measured |
|---|---|---|
| 1 | Constrained decoding: grammar from the JSON schema, per request (only living bots, only allowed actions) | **measured:** 60/60 valid (generic JSON grammar 33/60, free text 29/60) |
| 2 | Pydantic validation plus game-rule checks (roster, roles, ranges) | **built** (`brain/llm/commander.py::validate_output`) |
| 3 | Output-fixing parser: one repair request with the validation error | **built**; worth it about 30% of the time when there is time left |
| 4 | Fallback to the last valid plan or template orders | **built**; bots never freeze |
| (alt) | Provider-native structured outputs (cloud JSON schema modes) | 85% where supported |
| (alt) | Regex extraction from free text | 40%; brittle |

### 9.3 Routers

| Router | Decides | P |
|---|---|---|
| Latest-only queue with stale drop | Which request is still worth answering | **built, measured:** 12 stale answers dropped, 0 errors |
| Capacity cap (LLM-active matches) | Who gets the GPU | **built** (`llm_max_active` = 4) |
| Urgency router (reflex vs tactical vs strategic) | Which layer handles an event | 80% |
| Model cascade (small model first, escalate to a large one when uncertain) | Cost vs quality | 60% |
| Entropy- or log-probability-triggered escalation | When the small model is unsure | 45% |
| Learned router (RouteLLM-style) | Best model per query | 35% |
| Cost-budget router (per match, per player) | Keeps the one-million-call budget | 85% |

### 9.4 Self-ask, agents and chain of thought

| Approach | Where | P | Why |
|---|---|---|---|
| Chain of thought in the live loop | L2 | 10% | Adds seconds of tokens |
| Chain of thought in pause mode or between rounds | L3 | 60% | Time is available |
| "Think ahead" contingency plans (if X then macro Y) | L2 during quiet moments | 55% | Turns slow thinking into fast execution |
| Self-ask (break the problem into sub-questions) | L3 | 60% | |
| Multi-agent roles (scout, planner, critic) | L3 | 30% | Mostly a cost multiplier |
| Reflexion (written lessons after each round) | L3 | 55% | Cheap, proven idea |
| Reasoning models (long hidden thinking) | Pause mode only | 50% (pause), ≈1% (real time) | |

### 9.5 Changing temperature, softmax and logits with the situation

| Approach | P | Notes |
|---|---|---|
| Grammar masks (invalid tokens get zero probability) | **built** | The strongest logit control there is |
| Softmax temperature in the policy (not the LLM) | **built** (tau 0.1 in LinUCB plan choice) | Lower tau = more exploitation; the measured near-uniform choices suggest lowering it |
| Temperature by situation: low when in danger or executing, higher when exploring or planning | 30–45% | Provider dependent; many reasoning models fix temperature |
| Logit bias towards safe actions when health is low | 35% | Only some APIs expose `logit_bias`; local models give full control |
| Log-probabilities over a small action set as a policy (LLM as a scorer) | 50% | One forward pass scores every option |
| Entropy of the action distribution as an uncertainty signal | 45% | Triggers escalation or exploration |
| Top-p / min-p tuning per layer | 25% | Small effect |
| Speculative decoding for speed | 50% (speed-up), no quality change | Local only |
| Learned decoding controller (RL over sampling parameters) | 5% | Long shot |

---

## 10. Learning: from novice to expert

| Mechanism | What improves | Data needed | P (clear improvement within 20 rounds) | Status |
|---|---|---|---|---|
| Contextual bandit over plans (online) | Plan choice per opponent type | Rewards per window | **measured:** beats the designer table; does not concentrate within 30 matches | Built (bots) |
| In-context learning from episodic memory | LLM choices | Own episodes | 45% | Partial (history retrieval) |
| Reflexion: written lessons after each round | LLM strategy | Own episodes | 50% | Not started |
| Skill library (Voyager-style): save macros that worked, reuse | Execution | Own episodes | 50% | Not started |
| Curriculum (easy maps and bots first) | Speed of learning | Level design | 60% | Levels 1–3 exist |
| Behaviour cloning from human replays | L0/L1 feel and timing | Consented replays | 40% | Not started (needs ethics approval) |
| RL fine-tuning of a small policy (PPO, GRPO) in the simulator | L0/L1 skill | Simulated matches (cheap) | 45% | Simulator ready |
| Preference optimisation (DPO) of a small LLM on good vs bad decisions | L2 choices | Ranked episodes | 25% | Not started |
| Distillation: a big model's decisions train a small one | Speed and cost | Big-model logs | 45% | Not started |
| Self-play (agent vs agent) | Robustness | Compute | 35% | Not started |
| Population-based training | Diversity of styles | Lots of compute | 15% | Not started |
| Meta-learning across games ("learning to learn") | Generality | Many games | 3% | Long shot |

**Measured warning from this project:** the bandit's plan choices stayed close to uniform (entropy 0.98–1.00) within a 30-match career. Learning signals in games are noisy; any "novice to expert" claim must be measured with paired seeds and enough matches, as was done here.

---

## 11. Any model, any computer, low-cost phones

### 11.1 Bring your own model (local or API key)

| Component | Design | P | Effort / status (2026-10-24) |
|---|---|---|---|
| OpenAI-compatible client (one adapter covers many providers and local servers: Ollama, LM Studio, llama.cpp server, vLLM, OpenRouter, Groq and others) | base URL + model name + key | 90% | **built** (`brain/llm/providers.py`); measured 20/20 valid with a real model behind it |
| Native adapters for providers with their own APIs | Small adapters | 85% | **built** for Anthropic; not measured (no key) |
| Capability registry | Per model: JSON schema support, vision, logprobs, logit bias, temperature, context length, latency class | 85% | Partial: the structured-output ladder finds what each server accepts (strict schema, schema, JSON mode, prompt only) and drops refused parameters |
| Calibration match on first connect | Measures latency and validity, picks the mode (grammar, JSON mode, repair) | 75% | **built:** "Test it" in the menu (fighter and commander roles) and `tools/llm_connect.py` |
| Local GGUF models through llama.cpp | Any GGUF file can replace Qwen | **built** | Found automatically in `models/`, LM Studio, GPT4All, Jan and the Hugging Face cache, or added by path |
| Local model servers | Ollama, LM Studio, llama.cpp server, vLLM | 90% | **built:** detected while running, model lists read from the server |
| In-game picker | Choose the AI per slot, add a cloud key, list the models the key can use | 85% | **built** (`client/launcher.py`, `client/ai_profiles.py`) |
| Key storage | Local file or OS keychain; never logged; never sent to our server unless the server makes the call | 90% | **built:** `data/ai_keys.json` on the player's PC, shown masked, sent only to that provider; the brain server keeps its own key separately |
| Browser models (WebGPU, e.g. WebLLM) | Small models inside the browser | 40% | 3–5 days; not started |

**Key-handling rule:** if the player pastes a key into a public web page, the key must be used directly from the player's browser or machine, not stored on our server. Server-side keys belong to the server owner only.

### 11.2 What a ₹20–25k Android phone can do (Snapdragon 7-series or Dimensity 7000-series, 6–8 GB RAM)

| Workload | Feasible? | Approximate speed | P |
|---|---|---|---|
| Classical OpenCV at 480p | Yes | 5–20 ms per frame | 90% |
| YOLO-nano via NCNN or TFLite on GPU or NPU | Yes | 15–50 ms per frame | 75% |
| 0.5–1B LLM, 4-bit | Yes, slowly | about 8–20 tokens/s; prompt processing is the bottleneck | 60% (slow loop only) |
| 1.5B LLM (the size used here) | Marginal | memory pressure, heat | 35% |
| 3B+ LLM | Mostly no | | 10% |
| VLM every frame | No | | ≈1% |
| Sustained 30-minute sessions | Thermal throttling | | 50% |

### 11.3 Deployment patterns

| Pattern | Description | P |
|---|---|---|
| Phone as the client, PC or cloud as the brain | Phone renders and senses; LLM runs elsewhere | 80% |
| Hybrid: detector and reflexes on the phone, LLM in the cloud | Best balance | 65% |
| Fully on-device | Small LLM, slow loop only | 35% |
| Browser build (pygbag), brain on a server | Packaged and tested end to end in headless Chrome; the freeze was fixed on 2026-10-23 (pointer lock only after a click) | **works**: about 54 FPS with the new renderer |
| Several PCs on one network (LAN party) | One PC hosts the match and every AI; the others send inputs and draw snapshots | **works on one PC** (three programs, simulated bad Wi-Fi); two real PCs not tried yet |

---

## 12. Networking and DPDK

**What DPDK is:** a library for kernel-bypass packet processing at 10–100+ Gbps on supported server network cards, with hugepages and dedicated CPU cores, in practice on Linux. It does not run on Android.

**Why it does not help here:** DPDK saves microseconds per packet. This agent's time goes to perception (milliseconds) and model inference (hundreds of milliseconds to seconds). The measured median LLM answer is 2.0 s. Removing 20 µs of network time changes nothing a player can notice. Even a benchmark farm running thousands of matches is limited by GPU inference, not by packets.

| Approach | P (measurable end-to-end gain) | Use when |
|---|---|---|
| DPDK | ≈1% | Never for this project |
| Shared memory or zero-copy frame transfer on one machine | 70% | Screen capture to perception |
| WebSocket with small JSON messages | **built** (protocol v1) | Clients to brain server |
| Binary encoding (MessagePack, Protobuf) | 30% | Only if messages grow large |
| QUIC or gRPC streams | 25% | Many remote clients |
| Continuous batching on the inference server (vLLM, llama.cpp server) | 80% | One million calls |
| Compression of state messages | 10% | Bandwidth-limited phones only |
| UDP snapshots with client prediction (LAN party) | **built, measured** | Players on the same network |

### 12.1 What the LAN mode measured (2026-10-24)

The LAN party (`docs/lan_multiplayer.md`) is the first real-time networking in the project where players' PCs talk to each other:
- **Host and players:** an authoritative host runs the match and every AI. Players send inputs 20 times a second; each packet repeats the last 5 steps.
- **Snapshots:** the host answers each step with a compressed JSON snapshot.
- **Your own fighter** is predicted with the same deterministic movement code and corrected by replaying unconfirmed steps. Others are drawn 100 ms in the past.

| Run (three programs on one PC) | Corrections of a player's own movement | Kills seen = host's |
|---|---|---|
| Clean | 0 | yes |
| Simulated bad Wi-Fi: 5% loss, 25 ± 15 ms delay each way | 0 after two fixes (it was 12–14, up to 2.2 m) | yes |
| Free-for-all with a Qwen fighter on the host | 0 | yes |

- **Traffic:** about 0.7 KB per snapshot, about 14 KB/s per player.
- **DPDK:** this confirms the point above. The network costs microseconds and kilobytes; the LLM's 1–2 s per decision is the only slow part.
- **The two fixes** came from game logic, not the network. When a step's input was late, the host had replaced it with "stand still". Now it skips the step and catches up, so host and player apply the same steps in the same order. Inputs sent for a life that had already ended are now ignored.

---

## 13. Scale: one million API calls

### 13.1 How many calls a match needs

| Design | Calls per 3-minute match | Matches per 1M calls |
|---|---|---|
| Commander every 8 s (this project) | about 22 | about 45,000 |
| AI fighter, tactic every 2.5 s (this project, measured: 17–27 calls per duel of 46–67 s) | about 72 per AI fighter | about 14,000 one-AI duels |
| LLM player, strategic layer at 0.5 Hz | about 90 | about 11,000 |
| LLM player, tactical layer at 2 Hz | about 360 | about 2,800 |
| LLM pressing keys at 10 Hz (not recommended) | about 1,800 | about 550 |

The hierarchical design cuts calls per match by 10–300×. That is the main lever.

### 13.2 Token arithmetic (provider prices change; multiply by your provider's current rates)

One million calls of 1,500 input and 80 output tokens each = **1.5 billion input tokens and 80 million output tokens**. With a stable cached prefix (system prompt and rules, about 1,000 tokens), only about 500 tokens per call are new, which many providers bill at a lower cached rate.

### 13.3 Local GPU arithmetic (measured basis)

- Measured: one RTX 4060 Laptop worker answers with a median of 2.0–3.0 s per grammar-constrained call with a 1.5B model, about 0.3–0.5 calls/s.
- One million calls on that single worker: about 23–35 days.
- With a continuous-batching server running many requests in parallel, throughput typically rises 10–50×. That would bring it down to roughly 1–4 days on the same GPU. This is an estimate to be measured.

### 13.4 Engineering patterns

| Pattern | P | Status |
|---|---|---|
| Resumable runs keyed by configuration and seed | **built** | 226,080 simulated matches with resume |
| Parallel workers with throughput logs | **built** | 16 workers, progress log |
| Paired seeds across models (same maps, same opponents) | **built** | Common random numbers in every stage |
| Retries with backoff, idempotent request IDs | 90% | Partly (reconnects) |
| Rate-limit aware scheduler per provider | 85% | Not started |
| Budget caps (per run, per model, per day) | 90% | Not started |
| Response caching for identical prompts | 30% | Game states rarely repeat exactly |
| Batch APIs (asynchronous, cheaper) for pause-mode tracks | 60% | Not started |
| Stop rules (successive halving, early stopping when CIs separate) | **built** | Halving stage in the program |

---

## 14. The benchmark: are LLMs logically smart at games?

### 14.1 Why this game is a good base

- **Procedural maps:** a new arena for every seed, so models cannot memorise levels (contamination resistance).
- **Deterministic simulator:** the same seed replays exactly, so models can be compared on identical matches.
- **Scripted opponents with known styles and skill levels:** six archetypes, skill 0.2–0.9, usable as calibrated baselines.
- **A statistics pipeline that already works:** paired bootstrap intervals, Holm correction, generated reports.
- **A real-time and a pause mode are both possible**, because the game loop is ours.

### 14.2 Tracks

**Built so far (2026-10-24).** `tools/ai_duel.py` plays any set of AIs against each other in the fighter arena:
- **Rosters:** duel, free-for-all or teams.
- **AIs:** model files, local servers, cloud models or the playbook.
- **Pacing:** `--pace pause` stops the clock while a model thinks (close to T1), `--pace realtime` plays at game speed (T3), and `--pace fast` never waits.
- **Output:** kills, deaths, damage, time spent in each tactic, and answers usable out of answers given, with latency, saved as JSON in `data/ai_duels/`.

Missing for v0: paired seeds across models in one command, the skill scenarios below, replays, and the HELM-style matrix.

| Track | Observation | Time | What it isolates |
|---|---|---|---|
| T1 Reasoning | State API as text | Paused at each decision | Pure strategy and logic, no speed pressure |
| T2 Tactical | State API | Slowed to 0.25× | Planning under mild time pressure |
| T3 Embodied | State API | Real time | Speed + strategy with the provided reflex layer |
| T4 Visual | Rendered frames | Paused | Perception + reasoning |
| T5 Visual real time | Rendered frames | Real time | Full agent |
| T6 Commander | Bot commander role (this project's role) | Real time | Team tactics against a human-like player |
| T7 Learning | Any of the above, 20 rounds | | Improvement per round (learning efficiency) |

### 14.3 Scenario suite (FLASK-style skill decomposition)

FLASK (Ye et al., 2023) scores models skill by skill instead of with one number. The game version:

| Skill | Scenario | Metric |
|---|---|---|
| Perception | Count and locate enemies and pickups (T4/T5) | Detection F1, localisation error |
| Spatial reasoning | Reach a target through a maze of walls | Path length ratio vs optimal (BFS/A*) |
| Tactical reasoning | Win a 1 vs 3 fight using cover | Win rate, damage ratio |
| Resource management | Ammo and health scarcity | Survival time, waste |
| Opponent modelling | Opponent switches style mid-match | Time to adapt, reward recovery |
| Long-horizon memory | A key seen at minute 1 opens a door at minute 4 | Success, steps |
| Rule following | Only legal actions allowed | Invalid-action rate (target below 1%) |
| Deception robustness | Bait-and-punish opponents | Losses to baits |
| Instruction following | "Win without using the rifle" | Constraint violations |
| Efficiency | Same tasks | Latency, tokens, cost per win |
| Learning | 20 rounds vs the same opponent | Slope of reward per round |
| Calibration | Model predicts its win chance before each round | Brier score |

### 14.4 Reporting (HELM-style)

HELM (Liang et al., 2022) reports many metrics across many scenarios with standardised conditions. The game version publishes a **model × scenario × metric matrix**: win rate, match flow (closeness), invalid-action rate, latency, tokens, cost per win, robustness to map seeds, variance across seeds, and learning slope. Every number comes with a 95% interval, paired comparisons and Holm correction (as in `docs/report/simulation_results.md`). Raw replays are released so anyone can rescore.

### 14.5 Fairness rules

| Rule | Why |
|---|---|
| Same reflex layer for every model in T3/T5 (or none at all, as a separate track) | Otherwise the benchmark measures our aimbot, not the model. **Seen on 2026-10-24:** Qwen2.5-1.5B won 12 and the rule-based playbook 20 of 32 duels using the same execution layer (not a significant difference), so the layer, not the model, decided most of the outcome |
| Fixed compute and time budgets per decision | Comparability between fast and slow models |
| Human reaction and aim limits for any layer that acts in real time | Fair comparison with people |
| Same seeds, maps and opponents for all models | Paired statistics |
| Hidden test seeds, rotated per release | Prevents overfitting to the benchmark |
| Report cost and latency next to skill | A model that wins slowly and expensively is not the same as one that wins cheaply |

### 14.6 Probabilities for the benchmark

| Goal | P |
|---|---|
| A working v0 on our game (T1–T3, T6, T7) | 70% |
| Clear separation between model families (CIs do not overlap for at least half the skills) | 55% |
| Rankings that agree with general reasoning benchmarks for T1 but differ for T3 (speed matters) | 45% |
| Visual tracks (T4/T5) working | 45% |
| A paper or report others cite | 15% |
| External teams submit models | 5–15% |
| Becomes a standard benchmark | 1–3% |

---

## 15. What happens if we build it

### 15.1 Outcome scenarios

| Scenario | P | What it looks like |
|---|---|---|
| A. Full success on our game | 45% | Anyone can pick a model (local or API key) and play against bots it commands, or watch it play as the player; benchmark v1 with T1–T3, T6, T7 and a public leaderboard |
| B. Partial success | 35% | LLM player works in pause and slowed modes; real-time play depends on the reflex layer; benchmark runs internally |
| C. Engineering success, weak findings | 15% | Everything runs, but differences between models are within noise, or dominated by latency |
| D. Stalls | 5% | Cost, rate limits or perception problems stop the visual tracks |
| E. Generalises to several unseen games from pixels at near-human level | 1–5% | Would be a significant research result |
| F. "AGI-like" general agent | below 1% | |

### 15.2 What changes for users

- **Players** can play against an AI commander, or against AI fighters, built on any model they like, including free local models. This works today on the desktop, alone or with friends on the same network.
- **Model builders** get a cheap, contamination-resistant test of game reasoning, speed and learning, with cost reported next to skill.
- **Researchers** get paired, reproducible comparisons and replays.
- **This project** becomes a platform instead of a single game.

### 15.3 What can go wrong (see section 16)

Cost and rate limits, latency, unfair advantages from the reflex layer, perception brittleness, privacy when game data goes to third-party APIs, and the benchmark being gamed.

---

## 16. Failure analysis

| # | Failure | Effect | Probability it happens | Severity | Mitigation | Status |
|---|---|---|---|---|---|---|
| 1 | LLM too slow for real time | Acts on old situations | 90% without the split | High | Three-speed design; stale drop | **Built** for bots (stale drop) and fighters (worker thread, rules after 8 s of silence) |
| 2 | Invalid or illegal outputs | Bots or player freeze | 50% without grammar | High | Grammar + validator + fallback | **Built; 60/60 valid** orders; fighters 743/744 usable tactics |
| 3 | Reflex layer does all the work | Benchmark measures the controller | 60% | High | Separate tracks with and without reflexes; fixed limits | **Seen:** Qwen and the rules were level within noise (12–20 in 32 duels) with the same execution layer. Separate tracks planned |
| 4 | Superhuman aim or reaction | Unfair against humans | 70% without limits | High | Reaction delay, aim noise, rate caps | Bots have aim noise and lead. Fighters have skill-based reaction time, turn speed and aim error (0.13–0.23 m to the side at close range), and see enemies only in line of sight |
| 5 | Cost explosion at scale | Budget gone | 40% | High | Hierarchy, caching, budget caps, local models | Planned |
| 6 | Provider rate limits | Runs stall | 60% | Medium | Per-provider scheduler, backoff, batch APIs | Partial: fighters back off a failing model (up to every 15 s); cloud key mode is paced (up to 6 s between requests); no per-provider scheduler. Measured on one Gemini free key: no HTTP 429 even at 4 requests in flight, but 5–22 s stalls at any rate; pooling keys across projects was rejected (Google API Terms §2d; `docs/report/key_mode_latency.md` §5) |
| 7 | Perception errors (false or missed detections) | Wrong decisions | 50% (visual tracks) | High | Tracker smoothing, confidence, state-API grading | Planned |
| 8 | Memory bloat / irrelevant retrieval | Slow, confused prompts | 40% | Medium | Scoring, decay, summaries, token budget | Budget built |
| 9 | Noisy learning signal | No measurable improvement | 50% | Medium | Paired seeds, enough matches, simpler rewards | **Seen:** near-uniform plan choice |
| 10 | Reward hacking | Agent finds degenerate strategies | 40% | High | Engagement term, audits of idle share | **Seen and fixed** (metric v2 → v3) |
| 11 | Sim-to-real gap | Results do not hold with humans | 50% | High | Real-player validation (needs ethics approval) | Open |
| 12 | Prompt injection through game text (signs, chat) | Model follows hostile text | 20% | High | Treat game text as data; strict schemas | Schemas built |
| 13 | API keys leaked | Financial loss | 10% | High | Local storage only; never log | **Built:** keys stay in `data/ai_keys.json` on the player's PC, shown masked, sent only to their provider, never logged |
| 14 | Privacy: player data sent to third parties | Consent violation | 30% | High | Consent text per provider; anonymisation | Consent screen built. The menu says which provider receives match summaries when a cloud model is chosen. Web players never reach a third-party model by default. LAN matches record nothing |
| 15 | Anti-cheat or terms-of-service violations in other games | Bans, legal risk | 70% for online games | High | Only our game and offline single-player games | Policy |
| 16 | Benchmark contamination | Inflated scores | 30% | Medium | Procedural maps, hidden seeds | Maps are procedural |
| 17 | Benchmark gaming (tuning to the test) | Misleading rankings | 30% | Medium | Rotating hidden seeds, rules | Planned |
| 18 | Variance hides real differences | Inconclusive results | 40% | Medium | Paired seeds, power analysis, many careers | **Built** (statistics) |
| 19 | Phone thermals and memory | Slowdowns, crashes | 50% | Medium | Hybrid deployment, small models | Planned |
| 20 | Browser runtime limits (WebAssembly speed, pointer lock) | Unplayable web build | 40% | Medium | Software renderer, profiling | **Seen and fixed:** pointer lock without a user gesture froze the page; now requested on the first click. About 54 FPS with the new renderer |
| 21 | GPU driver or runtime issues | LLM produces garbage | 20% | High | Probes and known-good settings | **Seen and fixed** (`flash_attn=True`) |
| 22 | Over-engineering (agents everywhere) | Slow and costly | 40% | Medium | Agents only in slow loops | Policy |
| 23 | Evaluation not reproducible | No trust | 20% | High | Seeds, code-version hashes, stored configs | **Built** |
| 24 | Model updates change behaviour silently | Leaderboard drift | 50% (cloud models) | Medium | Record model version and date per run | Planned |
| 25 | Scope creep | Nothing finished | 50% | High | Staged roadmap with gates | This document |
| 26 | Repetitive AI text | Players notice loops; the AI feels scripted | 60% | Low | Show the model its recent lines; drop near-repeats; rotate tones; line banks without repeats when there is no model | **Seen and fixed** (commander and fighters) |
| 27 | Degenerate fights (no kills in a whole match) | Unplayable duels; misleading benchmark numbers | 30% | High | Fighter-only fire control; line of sight that ignores the fighter's own cell; ammo seeking; steadier rules | **Seen and fixed:** 2 of 6 playbook duels ended 0–0 (shooting into a log, blind beside a platform, empty guns); then 12 of 12 decided |
| 28 | Network desync between host and players (LAN) | Your own fighter jumps back | 40% on Wi-Fi | Medium | Deterministic movement, prediction with replay, skip-and-catch-up for late inputs, life tags on inputs | **Seen and fixed:** 12–14 corrections (up to 2.2 m) on simulated bad Wi-Fi, then 0 |

---

## 17. How much has been completed

### 17.1 Component by component

"Done" percentages are judgements against the full vision in section 2, backed by the evidence column. The 2026-10-23 value is shown in brackets where it changed.

| # | Component | Weight | Done | Evidence (files, measurements) | What is missing |
|---|---|---|---|---|---|
| 1 | Stage 1: our game with an LLM-guided commander for the bots | 15 | **95%** (90%) | `brain/`, `server/`, `client/`; Qwen2.5-1.5B on GPU; LinUCB policy; 226,080 simulated matches; desktop client 106–117 FPS; server-mode matches with LLM orders. Since then: browser freeze fixed; the menu's Commander mode runs the brain inside the game with any AI (LLM orders measured); the commander repeats itself less | Validation with real players; LLM vs template orders not compared in play |
| 2 | Player model (the player's vector DB) | 6 | 70% | 22 measured features (`brain/features.py`); archetype labels 0.87–1.00 accurate on scripted players; session smoothing; retrieval of similar past windows; reproducible clustering (`docs/report/clustering_v2.md`) | Real-player validation; long-term profiles across sessions |
| 3 | World memory (the dynamic DB of the whole game) | 7 | 25% (20%) | Tactical view (positions, cover index, pickups, contested zones) in every bot decision; per-plan memory; episode history with plan and reward. AI fighters remember where enemies were seen, heard or pinged, and their own recent lines and damage | Entity memory with decay, event summaries, facts, skill library, goal stack |
| 4 | Attention and focus | 5 | 15% (10%) | Fixed prompt budget (3 doctrine rules, 4 similar situations), similarity ranking. Fighter reports keep the 3 nearest enemies, the 3 nearest pickups and the last 5 s of damage | Salience and surprise scoring, active perception |
| 5 | Goals, planning, decisions | 6 | 40% (30%) | 8 counter plans with roles; bandit chooses per window; LLM writes orders within the plan. Player side: the LLM chooses among 7 tactics with a reason; rules with hysteresis cover silent models | Goal stack, code-as-policy, search |
| 6 | Actions: keys, macros, reflexes | 7 | 35% (10%) | `sim/inputs.py` input abstraction; bots execute orders; scripted players with human-like key timing. An LLM now controls a body identical to the player's through 7 macro-level tactics. Fighter fire control: close-range aim, clear-shot check, gun and melee switching, ammo seeking | Free-form macro schema and compiler, learned reflexes, OS input injection for other games |
| 7 | Prompting, parsing, decoding | 7 | 55% (50%) | Per-request roster grammar (60/60 valid), pydantic validation, one repair attempt, fallback, retrieval of similar situations, safe doctrine selection, policy softmax temperature. Since then: tactic schema with JSON extraction (743/744 usable), recent-lines prompting, tone rotation, near-repeat filter | Few-shot examples of actions, adaptive temperature and logit bias, log-probability scoring |
| 8 | Agents, routers, self-ask, reflection | 5 | 15% (10%) | Scheduler: latest-only queue, stale drop (12 in the load test), cap of LLM-active matches. Since then: one worker per fighter, engines shared between fighters, backoff on failing models | Model cascade, self-ask, reflection, skill learning |
| 9 | Perception from pixels (OpenCV, detector, VLM) | 10 | 0% | (none) | Everything; the simulator can generate labelled frames |
| 10 | Any model: local or API key | 6 | 92% (80%) | `brain/llm/providers.py` (any OpenAI-compatible API, native Anthropic, structured-output ladder, web-privacy guard) and `tools/llm_connect.py`. Since then: the in-game picker for every role (`client/ai_profiles.py`, `client/launcher.py`): model files found in 5 folders or added by path, local servers detected, cloud keys with "List models", any OpenAI-compatible URL, "Test it" for both roles | Cloud providers not measured (no key available); bring-your-own-key in the browser; cost budget caps |
| 11 | Devices and access: browser, LAN, phone | 5 | 30% (15%) | Browser build fixed and tested end to end (about 54 FPS with the new renderer). LAN party: several PCs on one network, up to 8 fighters, measured on one PC including simulated bad Wi-Fi | Two-PC LAN test; publishing (needs approval); nothing on phones |
| 12 | Scale and evaluation harness ("one million calls") | 5 | 35% (30%) | Parallel, resumable runner; 1,620,220 decision windows logged; paired seeds; successive halving. Since then: `tools/ai_duel.py` (any AIs against each other, three pacing modes), `tools/menu_smoke.py`, `tools/lan_smoke.py` | Bulk LLM calls, rate-limit scheduler, budget caps |
| 13 | Benchmark (HELM/FLASK style) | 8 | 22% (15%) | Statistics pipeline (bootstrap, Holm, IPS/SNIPS), generated reports, LLM validity and latency benchmark, procedural maps, calibrated scripted opponents. Since then: an LLM-player harness (`tools/ai_duel.py`) and first results (Qwen vs playbook 12–20 in 32 duels; Qwen vs itself) | Tracks with and without the execution layer, skill scenarios, paired seeds per command, leaderboard, replay release |
| 14 | Generalisation to other games | 8 | 2% | Architecture and schemas on paper | Adapters, second and third games, transfer |

### 17.2 Overall

| Measure | Result |
|---|---|
| **Stage 1** (this game, an LLM-guided commander controls the bots and adapts to the player) | **about 95%** (85–90% on 2026-10-23) |
| **Stage 3, first version** (the LLM plays as the player through the state API) | **about 60%**: tactic-level control, human-like execution, five modes and LAN; free-form macros and the benchmark tracks still missing |
| **Full vision, weighted by component importance** (weights above) | **about 41%** (14.25 + 4.2 + 1.75 + 0.75 + 2.4 + 2.45 + 3.85 + 0.75 + 0 + 5.52 + 1.5 + 1.75 + 1.76 + 0.16 = 41.1). It was 31% before the model gateway and 34.5% on 2026-10-23 |
| **Full vision, weighted by remaining effort** | **about 17–20%**. Roughly 10–12 person-weeks of work done against an estimated 48 person-weeks still to go, most of it perception, generalisation, phones and the benchmark |

### 17.3 What the work so far proved (measured)

- A grammar built for each request makes a 1.5B local model produce valid commands every time in the benchmark (60/60), where free text failed half the time (29/60).
- The latest-only scheduler keeps a real-time game safe from slow answers: 0 errors with 6 simultaneous clients, stale answers dropped.
- Learning beats hand-written counters (+0.05 to +0.09 match flow against the designer table), but it does not yet learn sharp counters per player type. Bot movement mattered more than tactics.
- Metrics can be gamed: the first two reward definitions were exploited (an even fight scored 0.75; avoiding the player scored well) and had to be replaced. Any LLM benchmark built on this game needs the same care.
- The measurement pipeline (paired seeds, Holm correction, resumable runs) is ready to evaluate LLMs.

Added on 2026-10-24:

- **A 1.5B local model can play as a fighter** at the tactic level. 743 of 744 answers were usable in 32 duels against the playbook, and 102 of 102 when two copies shared one GPU. The median answer took about 0.9 s (up to 1.5 s in real time). It won 12 and lost 20 against simple rules that use the same execution layer (binomial p = 0.22), and it never chose to go for a pickup. Picking the tactic is not where a small model wins; execution decides most of the outcome. A fair benchmark must therefore score models with and without that layer.
- **Bugs in the game logic appear only when outcomes are measured.** 2 of 6 playbook duels ended 0–0: fighters fired into logs they could see over, stood blind beside platforms, or ran out of ammo with no plan. After the fixes, 12 of 12 duels were decided in 43–109 s.
- **Deterministic movement makes networked play exact.** With prediction, replay and a host that never invents inputs, players' own movement needed 0 corrections. That held on simulated bad Wi-Fi (5% loss, 25 ± 15 ms) and in a free-for-all with an LLM fighter. The two failures found on the way were in game logic, not in the network.
- **One engine serves several AIs.** The thread-safe local engine let two Qwen fighters, or a fighter and the commander test, share one model in GPU memory without errors.

### 17.4 What was built, in order

A dated list of the work in this repository (all on this laptop; nothing published, no git commits by request).

| Date | Work | Where | Evidence |
|---|---|---|---|
| 2026-10-22 | Analysis of the existing project; v1 feasibility report on "an LLM that plays any game" | `docs/llm_game_agent_report.md` | (document) |
| 2026-10-22 | Plan with 16 tasks: LinUCB commander, flow-band reward, both clients, local Qwen, experiment program | `docs/experiment_program.md`, `docs/approach_pairing_and_failure_report.md` | (documents) |
| 2026-10-22–23 | Headless simulator with scripted players of 6 archetypes and human-like key timing | `sim/` | Exact BFS check in `tests/test_sim.py` |
| 2026-10-22–23 | Shared brain: 22 behaviour features, archetypes, 8 counter plans, flow-band reward, LinUCB, MatchBrain, safe rule evaluator | `brain/` | 73 tests pass |
| 2026-10-23 | Brain server v2: protocol v1, consent and tokens, roles, limits, storage, live policy store, admin page, legacy UE5 shim | `server/` | Load test 6 clients, 0 errors |
| 2026-10-23 | LLM commander on the GPU: roster grammar, validation, repair, scheduler with stale drop | `brain/llm/` | 60/60 valid orders |
| 2026-10-23 | Experiment program: 226,080 simulated matches, Gate 2 report | `tools/experiments/`, `docs/report/simulation_results.md` | Holm-corrected comparisons |
| 2026-10-23 | Desktop client (OpenGL and software renderers, commander panel) and browser build (pygbag) | `client/`, `web/`, `tools/build_web.py` | 106–117 FPS desktop |
| 2026-10-23 | Documentation corrected: 12 unsupported claims in the diary, architecture and RAG docs, vector-DB retraction | `dev_diary.md`, `docs/` | (documents) |
| 2026-10-23 | Model gateway: any OpenAI-compatible API, Anthropic, local GGUF; test-and-save command | `brain/llm/providers.py`, `tools/llm_connect.py`, `docs/llm_providers.md` | 20/20 valid via the OpenAI-compatible path |
| 2026-10-23 | Browser freeze found and fixed (pointer lock only after a click); headless-Chrome test tool | `client/app.py`, `tools/web_smoke.py` | Consent, connection, match, pause work |
| 2026-10-23 | This report, v2 | `docs/llm_game_agent_report_v2.md` | (document) |
| 2026-10-24 | Bundled fonts and readable text everywhere (HUD, consent, menus) | `client/ui.py`, `client/hud_panel.py`, `client/assets/fonts/` | Screenshots in `data/menu_smoke/` |
| 2026-10-24 | Main menu with any AI per slot: file, local server or cloud key, "List models", "Test it" | `client/launcher.py`, `client/ai_profiles.py` | Fighter 3/3 (0.9 s), commander 3/3 (1.3 s) |
| 2026-10-24 | AI fighters with the player's body, LLM pilot, five modes (Duel, Commander, Free-for-all, Teams, Watch AI vs AI) | `sim/fighters.py`, `client/pilot.py`, `client/arena_app.py`, `client/arena_hud.py`, `docs/arena_modes.md` | 743/744 usable answers in 32 duels; 12/12 playbook duels decided |
| 2026-10-24 | Commander mode inside the game with any AI (brain server logic in-process) | `client/local_brain.py` | LLM orders measured from the menu |
| 2026-10-24 | Graphics: shared soldier and robot models, shadows, shield bubbles, muzzle flashes, new software renderer (sky and floor gradients, lit and outlined faces, 3D rifle) | `client/models.py`, `client/scene_soft.py`, `client/scene_gl.py` | Browser 18–19 ms per frame; desktop 100–116 FPS |
| 2026-10-24 | Less repetitive commander: recent broadcasts and tone in the prompt, near-repeat filter, line banks without a model | `brain/llm/commander.py`, `server/session.py`, `client/chatter.py` | Screenshots; tests pass |
| 2026-10-24 | Headless AI-vs-AI tool and menu smoke test | `tools/ai_duel.py`, `tools/menu_smoke.py` | Results in `data/ai_duels/` |
| 2026-10-24 | LAN party: host, discovery, lobby with teams and AIs, prediction and catch-up, bad-Wi-Fi simulator, smoke test | `client/lan_*.py`, `client/launcher_lan.py`, `tools/lan_smoke.py`, `docs/lan_multiplayer.md` | 0 corrections and matching kills in 3 runs |
| 2026-10-24 | Report on how the AIs play (fighter, commander, API models) with real prompts, answers and request bodies; 32 measured duels; the fighter over HTTP; duel statistics tool | `docs/ai_play_report.md`, `data/report_examples/`, `tools/duel_stats.py` | 743/744 usable answers; 12–20 against the playbook |

---

## 18. Roadmap from here

| Stage | Goal | Main tasks | Effort | P | Gate to pass |
|---|---|---|---|---|---|
| 1.5 | Finish stage 1 | Browser freeze: **fixed** (2026-10-23). Still to do: compare LLM orders with template orders in real-time mock matches (LLM on vs off, paired seeds) | 1–2 days left | 85% | LLM-vs-template difference with an interval |
| 2 | **Model gateway**: **done** (2026-10-23), extended to every role and the in-game picker on 2026-10-24 | OpenAI-compatible client, Anthropic adapter, presets, test-and-save command, key storage, web-privacy guard; menu picker, model discovery, "Test it" | done | measured (local); cloud needs a key | Same match ran with the local engine and the OpenAI-compatible engine |
| 3 | **LLM plays as the player** (state API): **first version done** 2026-10-24 | Done: situation report, tactic schema and grammar, human-limited execution, worker loop with real-time and paused pacing, playbook baselines, five modes. Left: free-form macro schema with timed key steps; a version without the scripted execution layer | 1 week left | 75% | LLM player beats a low-skill scripted player in pause mode with a 95% interval above 50% (not yet run with enough matches) |
| 3b | **People together: LAN party**: **done** 2026-10-24 (one-PC tests) | Host, discovery, lobby, Blue vs Red with AIs, prediction and catch-up | done; a two-PC test left | measured on one PC | Two real PCs on a real Wi-Fi play a full match |
| 4 | **Benchmark v0** (recommended next) | Build on `tools/ai_duel.py`: tracks T1–T3, T6, T7; with and without the execution layer; skill scenarios; paired seeds per command; HELM-style matrix; replays; hidden seeds | 2–3 weeks | 70% | Two model families separated on at least half the skills |
| 5 | Vision track on our game | Render frames from the simulator with labels; train a YOLO-nano detector; tracker; frame-based tracks T4–T5 | 3–6 weeks | 60–70% | Detection F1 above 0.9 on held-out maps; T4 works end to end |
| 6 | World memory and attention | Entity memory with decay, facts, skill library, goal stack, salience scoring; reflection between rounds | 2–3 weeks | 60% | Long-horizon scenario success improves over the memoryless agent |
| 7 | Phone | Hybrid: detector and reflexes on the phone, LLM on PC or cloud; then a fully on-device slow loop | 4–8 weeks | 40–50% | 30 minutes of play without throttling below 20 FPS |
| 8 | Other games | Two or three simple open-source games with adapters; measure transfer | 2–3 months | 35% | Same agent code plays a second game above a random baseline |
| 9 | Unseen games from pixels | General screen agent | research | 1–5% (human level) | |

**Order recommended:** 1.5 → 2 → 3 → 4. Stages 2, 3b and most of 3 are done, so "anyone can play our game against any LLM" works now on the desktop. Benchmark v0 is what turns it into "and we can measure LLMs". Then 5 → 6, and only then 7 → 8.

---

## 19. Long shots (5% and below)

Every idea here is unlikely to work at the stated target. Each has a cheap test, so none has to be argued about in the abstract.

| Idea | P | Why it is unlikely | Cheapest test |
|---|---|---|---|
| DPDK for the agent's networking | ≈1% | Packets cost microseconds; inference costs seconds | Measure the network share of one decision (expected below 0.1%) |
| LLM chooses keys every frame at human speed | ≈1% | Seconds per call vs 50 ms frames | Pause-mode run: count how often the chosen key is still right 2 s later |
| VLM on every frame in real time | ≈1% | 1–5 s per call | Time one VLM call per frame on the laptop GPU |
| Real-time VLM on a ₹20–25k phone | below 1% | Memory, compute, heat | Run the smallest VLM on the phone once |
| "AGI-like" general agent from this project | below 1% | Unsolved research problem | (none) |
| 3B+ LLM at tactical rates (2–10 Hz) on the phone | 1–2% | Token speed | Benchmark tokens per second on the device |
| Neural-field or 3D reconstruction of levels for planning | ≈1% | Heavy, slow, per level | Reconstruct one arena offline |
| Diffusion "game world model" to imagine any game for planning | ≈1% | Very expensive to train | Literature check only |
| A multi-provider "war council" voting in real time | 2% | Latency adds up | Two models, pause mode, measure the gain |
| LLM log-probabilities as a direct continuous aim signal | 2% | Tokens are a poor control channel | Score 8 aim directions by log-probability in pause mode |
| Automatic rule learning from gameplay videos | 2–3% | Noisy, no actions in videos | Ask a VLM for rules from 10 recorded matches; check them |
| Event cameras or engine hooks for other games | 2% | Hardware, anti-cheat | (none) |
| End-to-end pixels-to-keys model (VPT-lite) reaching human level | 3% | Needs huge data | Train on simulator frames for a single task |
| Meta-learning across games | 3% | Needs many games | Two games, measure learning speed on the second |
| LLM writes and trains its own object detector from a few frames | 3–5% | Long tool chains break | Give an agent 20 labelled frames and a training script |
| Learned decoding controller (RL over temperature and sampling) | 5% | Small effect, noisy reward | Two fixed temperatures vs adaptive, paired seeds |
| Learned world model (Dreamer-style) for our game | 5% | Training effort | Train on 10k simulated matches; test prediction error |
| Player biometrics (heart rate, camera) to adapt difficulty | 1–2% | Ethics, privacy, hardware | Not without a separate ethics approval |
| The benchmark becomes a standard | 1–3% | Adoption is social, not technical | Publish v0 with replays; see if anyone runs it |

---

## 20. Open decisions

1. **Next stage:** benchmark v0 on the AI-vs-AI harness (recommended), free-form macros for the LLM player, or vision first. The gateway and the first LLM player are done.
2. **Providers to measure first:** which cloud keys to test (the adapters exist; nothing cloud-side is measured yet).
3. **Fairness rules for real-time tracks:** reaction delay and aim limits for any layer that acts. The fighters use the scripted agents' limits today; the benchmark needs them fixed and published.
4. **Ethics approval** before any comparison with human players or data collection. The fighter modes and the LAN party record nothing, so playing them needs no approval.
5. **Budget** for cloud calls (per run and per month), or local models only.
6. **Publishing the benchmark:** licence, which replays and seeds to release, how to keep hidden test seeds.
7. **A two-PC LAN test:** it needs two PCs on the same Wi-Fi. Python must be allowed through the firewall on the host.

---

## Appendix A: Numbers measured in this project

| What | Number | Source |
|---|---|---|
| Simulated matches / careers / decision windows | 226,080 / 8,112 / 1,620,220 | `docs/report/simulation_results.md` |
| Learned policy vs designer table (match flow) | +0.088 (A*), +0.070 (BFS, 10 s), +0.052 (BFS, 20 s); Holm p < 0.001 | same |
| Learned policy vs random | +0.027 with A* (significant); +0.011 to +0.015 with BFS (not significant) | same |
| Plan-choice entropy | 0.98–1.00 learned, 0.77 oracle | same |
| Designer counters matching measured best | 0 of 6 archetypes | same |
| Archetype labeling accuracy (scripted players) | 0.870–0.997 | same |
| LLM valid orders | roster grammar 60/60; generic grammar 33/60; free text 29/60 | `docs/report/llm_bench.md` |
| LLM latency (benchmark, CPU under load) | median 2.96 s, 95th percentile 4.47 s; 21 tokens/s with grammar | same |
| LLM under 6 real-time clients | 93 requests, 76 completed and valid, 10 replaced, 12 stale, 2 refused by the cap; median 2.0 s, 95th percentile 4.06 s; LLM orders in 39% of windows; 0 errors | `docs/report/server_load_test.md` |
| Model load time (GPU) | 0.8 s | server log |
| Simulator speed | 45–55 matches/s (A*), about 21/s (BFS), 16 workers | `docs/simulator.md` |
| Desktop client | 106 FPS (OpenGL), 117 FPS (software renderer), 1280x720 | `data/client_smoke/` |
| Browser build | starts in about 8 s in headless Chrome; consent, connection, match and pause work (freeze fixed 2026-10-23); 55–60 FPS with the first renderer, 18–19 ms per frame (about 54 FPS) with the new one, 1024x576 | `data/web_smoke/`, `data/web_smoke_v3/` |
| Legacy 30-d vectors | 11 of 30 dimensions carry no or almost no information | `docs/report/vector_store_audit.md` |
| Menu test of Qwen2.5-1.5B (2026-10-24) | as a fighter 3/3 usable answers, 0.9 s each; as a commander 3/3 valid, 1.3 s each | `data/menu_smoke/` |
| Qwen2.5-1.5B fighter vs playbook, 32 duels (26 paused while thinking, 6 in real time) | Qwen 12, playbook 20 (binomial p = 0.22); 743/744 answers usable; median 0.78–1.1 s paused, 0.93–1.53 s in real time | `data/ai_duels/`, `docs/ai_play_report.md` |
| The fighter through the OpenAI-compatible HTTP path (same Qwen on 127.0.0.1) | test 10/10 (median 0.87 s); 6 duels, 185/185 usable | `data/report_examples/`, `data/ai_duels/` |
| Qwen2.5-1.5B vs itself (one shared engine), 2 duels | decided 5–3 and 5–4 in about 66 s; 102/102 usable | `data/ai_duels/` |
| Playbook vs playbook duels, first to 5 | 12 of 12 decided in 43–109 s after the fighter fixes (before: 2 of 6 ended 0–0) | `data/ai_duels/` |
| Commander mode from the menu with Qwen (brain inside the game) | order sources "llm" and "template": LLM orders reached the bots | `data/menu_smoke/` |
| Fighter arena frame rate, 1280x720 | software renderer 116 FPS (4 fighters); OpenGL 100–116 FPS | smoke runs, `docs/arena_modes.md` section 5 |
| Software renderer cost (desktop profile) | 2.6 ms per frame (3.6 ms before the floor-grid and screen-edge optimisations) | profiling run, 2026-10-24 |
| LAN party, three programs on one PC | kills seen by both players = host's record in 3 of 3 runs; 0 corrections of own movement (clean, simulated 5% loss with 25 ± 15 ms, free-for-all with a Qwen fighter); before the fixes 12–14 corrections, up to 2.2 m | `data/lan_smoke*/` |
| LAN traffic | about 0.7 KB per snapshot; about 14 KB/s per player | `data/lan_smoke/` |

## Appendix B: Glossary

| Term | Meaning |
|---|---|
| LLM | Large language model |
| VLM | Vision-language model: an LLM that also reads images |
| LinUCB | A contextual bandit: picks the option with the best upper confidence bound given the situation |
| Macro action | A short program of timed key presses with conditions |
| Reflex layer | Fast controller (no LLM) that aims, dodges and times actions |
| Constrained decoding / grammar | Decoding that can only produce text matching a schema |
| Match flow | This project's closeness metric: engagement × band on the HP-race advantage |
| Paired seeds | Comparing two systems on exactly the same generated matches |
| Holm correction | A method that keeps false positives under control when many comparisons are made |
| HELM | Holistic, multi-metric evaluation of language models (Stanford CRFM) |
| FLASK | Fine-grained evaluation of language models by skill set |
| DPDK | Data Plane Development Kit: kernel-bypass packet processing |
| RRF | Reciprocal rank fusion: merges rankings by summing 1 / (60 + rank) |
| AI fighter / pilot | An AI that plays with the player's exact body; a model picks its tactic every 2.5 s and scripted control executes it (`client/pilot.py`) |
| Playbook | The built-in rules that play without any language model |
| Prediction and reconciliation | In the LAN mode, a player's PC moves its own fighter at once, then corrects it to the host's position and replays the steps the host has not used yet |
| Snapshot interpolation | Drawing other fighters slightly in the past, between two received snapshots, so they move smoothly |

## Appendix C: References

Verify citation details before formal submission.

- Liang et al., 2022. Holistic Evaluation of Language Models (HELM).
- Ye et al., 2023. FLASK: Fine-grained Language Model Evaluation based on Alignment Skill Sets.
- Press et al., 2022. Measuring and Narrowing the Compositionality Gap in Language Models (self-ask).
- Yao et al., 2022. ReAct: Synergizing Reasoning and Acting in Language Models.
- Yao et al., 2023. Tree of Thoughts.
- Wang et al., 2022. Self-Consistency Improves Chain of Thought Reasoning.
- Shinn et al., 2023. Reflexion: Language Agents with Verbal Reinforcement Learning.
- Wang et al., 2023. Voyager: An Open-Ended Embodied Agent with Large Language Models.
- Park et al., 2023. Generative Agents: Interactive Simulacra of Human Behavior.
- Packer et al., 2023. MemGPT: Towards LLMs as Operating Systems.
- Liang et al., 2022. Code as Policies.
- Baker et al., 2022. Video PreTraining (VPT).
- Hafner et al., 2023. DreamerV3.
- Ong et al., 2024. RouteLLM.
- Google DeepMind, 2024. SIMA: a generalist agent for 3D virtual environments.
- Tan et al., 2024. Cradle: general computer control for games and software.
- Paglieri et al., 2024. BALROG: benchmarking agentic LLM and VLM reasoning on games.
- Zhang et al., 2021. ByteTrack: multi-object tracking.
- Li et al., 2010. A contextual-bandit approach to personalized news article recommendation (LinUCB).
- Bernier, 2001. Latency Compensating Methods in Client/Server In-game Protocol Design and Optimization (Valve); the prediction and interpolation approach used by the LAN mode.
- This project: `docs/llm_game_agent_report.md` (v1), `docs/approach_pairing_and_failure_report.md`, `docs/experiment_program.md`, `docs/report/simulation_results.md`, `docs/arena_modes.md`, `docs/lan_multiplayer.md`, `docs/llm_providers.md`.
