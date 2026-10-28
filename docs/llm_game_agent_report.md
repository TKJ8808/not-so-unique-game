# LLM Game-Playing Agent: Feasibility and Design Report

**Project:** Adaptive Arena (follow-up to the capstone)
**Version:** 0.1 (draft)
**Date:** October 2026
**Author:** [Your name]
**Status:** Draft for review

> **Important note:** every probability in this document is a subjective prior (an engineering estimate made before any data exists). No experiments have been run yet.

---

## Table of Contents

1. Executive Summary
2. Scope and Method
3. The Proposal, Decomposed
4. Prior Work
5. Core Architecture
6. Perception
7. World Memory
8. Decision Making
9. Action Interface
10. Prompting and Decoding Control
11. Learning: From Novice to Expert
12. Deployment: Any Computer, Any Model, Low-Cost Phones
13. Networking and DPDK
14. Scale: One Million API Calls
15. Benchmark Design
16. Approach Catalogue with Probability Estimates
17. Failure Analysis
18. Outcome Scenarios
19. Speculative Ideas
20. Relationship to the Capstone and Roadmap
21. Open Decisions
- Appendix A: Assumptions
- Appendix B: Glossary
- Appendix C: References

---

## 1. Executive Summary

The proposal is an AI agent, driven by a large language model (LLM), that:
- plays games against humans,
- perceives the game in real time,
- keeps a dynamic memory of the game and the player,
- decides what to focus on, and
- outputs keyboard and mouse actions.

It should run on almost any computer, including a ₹20–25k Android phone, use any local or API-based model, and double as a benchmark of how well LLMs play games.

**Findings:**
- **Buildable in stages.** Adaptive Arena is a strong starting point because we own the engine. We can expose game state directly, pause or slow time, generate maps procedurally, and replay matches deterministically.
- **A general agent is a research problem.** An agent that plays *any* game from pixels at human level and speed is unsolved, even at large research labs. It is the long-term direction, not a near-term deliverable.
- **The architecture is three-speed.** A fast reflex layer works without the LLM. A tactical layer chooses short actions. A slow LLM layer sets goals and writes behaviors. An LLM should never decide individual key presses frame by frame.
- **DPDK does not apply.** The bottleneck is model inference (hundreds of milliseconds to seconds), not network packet processing (microseconds).
- **"One million API calls" is mostly a cost and rate-limit problem.** Hierarchical design cuts calls per match by 10–300×.
- **The benchmark is the most original contribution.** Separate tracks for reasoning (pause mode), embodied speed (real time) and learning efficiency (improvement across episodes) would set it apart from existing game benchmarks.
- **Do it after the capstone.** The October 30 capstone plan already builds most of the foundation: headless simulation, input abstraction, telemetry protocol, LLM gateway, deterministic replays and human play data.

---

## 2. Scope and Method

**In scope:** architecture, perception, memory, decision making, action interfaces, prompting and decoding, learning, deployment targets, networking, scale and cost, benchmark design, failure modes, outcome scenarios and a roadmap.

**Probability estimates.** Every probability is a subjective engineering estimate, not a measurement. Each one assumes the conditions in Appendix A.

**Numbers.** Latency, throughput and cost figures are order-of-magnitude planning estimates. API prices change often; recompute from current provider price sheets before committing a budget.

**Grounded vs speculative.** Sections 3–18 are grounded recommendations. Section 19 collects speculative ideas.

---

## 3. The Proposal, Decomposed

| Proposed element | Technical meaning | Assessment |
|---|---|---|
| LLM controls the bots | An LLM commander issues orders every few seconds; bots execute locally | In the capstone; correct first step |
| LLM plays as a player | An external model controls the player avatar through an API | Very feasible in our own game |
| LLM plays any game | Screen capture, perception, decisions, OS-level input injection | Research-grade; real-time play and perception are the obstacles |
| Real-time vision (OpenCV) | Classical CV, a fast detector, occasional vision-language model (VLM) calls | Feasible; a VLM alone is too slow for real time |
| Runs on a ₹20–25k phone | On-device detector plus a small LLM | Detector yes; small LLM only for slow decisions; real-time VLM no |
| Any local model or API key | Provider-agnostic gateway (OpenAI-compatible API plus adapters) | Very feasible; capability differences are the main difficulty |
| Dynamic vector database of the game | World memory: entities, spatial map, event log, facts, skills, goals | Correct instinct; a vector database alone is the wrong structure for most of it |
| Deciding what to focus on | Salience and surprise-based attention plus a goal stack | Core design element; feasible |
| Output as key combinations | Macro-actions compiled into timed keyboard and mouse events | Feasible if the LLM outputs macros, not raw per-frame keys |
| Dynamic few-shot prompting | Retrieve examples by situation similarity | Feasible; costs prompt-cache efficiency |
| Pydantic parsers, routers, self-ask agents | Structured output, model cascades, question decomposition | Pydantic and routers yes; self-ask only in slow loops |
| Adapting logits, softmax and temperature | Situation-dependent decoding; logit masks; logprobs as a policy | Partly; provider dependent; best with local models |
| Chain of thought, output-fixing parsers | Explicit reasoning plus output repair | Reasoning off the critical path; constrained decoding beats repair |
| One million API calls | Large-scale evaluation and throughput engineering | Feasible; cost and rate limits dominate |
| DPDK | Kernel-bypass packet processing | Not useful for this problem (Section 13) |
| HELM and FLASK, new benchmark | Multi-metric, skill-decomposed evaluation of LLM game play | Strong, original angle if done rigorously |
| Comparison to AGI | General-purpose embodied agents | Best framed as generalist-agent research |

---

## 4. Prior Work

| System | Observes | Acts via | Result | Lesson |
|---|---|---|---|---|
| OpenAI VPT (2022) | Minecraft pixels | Keyboard and mouse | Learned from about 70k hours of video labeled by an inverse-dynamics model; reached diamond tools after RL fine-tuning | Pixels-to-keys works with very large data, not prompting |
| Voyager (2023) | Minecraft state via a code API | GPT-4 writes JavaScript skills | Open-ended exploration with a growing skill library | Code-as-policy, skill library, curriculum; no pixels |
| DeepMind SIMA (2024) | Pixels plus a language instruction | Keyboard and mouse | Followed short instructions across many 3D games, below human level | Generalist agents are possible but shallow |
| Cradle, BAAI (2024) | Screenshots | Keyboard and mouse via GPT-4o | Completed parts of Red Dead Redemption 2 | Works for slow tasks with a heavy harness |
| Claude and Gemini Plays Pokémon (2025) | Screenshots plus harness tools | Button presses, turn-based | Gemini completed Pokémon Blue with a custom harness | The harness and memory did much of the work; turn-based play helps |
| BALROG (2024) | Text and/or images | Text actions | Models often did worse with images than text; NetHack barely progressed | Vision remains a reasoning bottleneck |
| VideoGameBench (2025) | Real-time screenshots of 1990s games | Keys | Frontier VLMs completed only a tiny fraction | Real-time play from pixels is very hard for LLMs |
| 2K BotPrize (2008–2012) | Unreal Tournament 2004 state | Bot API | In 2012 two bots were rated more human than the humans | Human-like play is a separate, more achievable goal |
| OpenAI Five, AlphaStar (2018–2019) | Game API | Actions | Beat professional players | Superhuman play came from RL at very large compute |
| GameNGen, DIAMOND, Genie (2024–2025) | (none) | (none) | Neural models that simulate games interactively | World models could let agents practice in imagination |

**Cross-cutting lessons:**
1. The harness (tools, memory, action abstraction) matters as much as the model.
2. Structured state beats pixels for current LLMs.
3. A loop that calls the LLM every step cannot keep up with real time.
4. Strong play has so far come from reinforcement learning; LLMs add planning, generality and explanation.

---

## 5. Core Architecture

### 5.1 Three speeds plus reflection

```mermaid
flowchart TB
  G[Game] -->|state API or frames| O[Observation adapter]
  O --> CV[OpenCV + detector + tracker<br/>30-60 Hz]
  O --> VLM[VLM scene description<br/>0.2-1 Hz, optional]
  CV --> WM[World memory<br/>entities, spatial grid, event log, facts, skills, player model, goals]
  VLM --> WM
  WM --> ATT[Attention<br/>salience + surprise, top-k into prompt]
  ATT --> RT{Router<br/>urgency, novelty, uncertainty}
  RT -->|routine| REF[L0 reflex controller<br/>60 Hz, no LLM]
  RT -->|tactical| SM[L1 small model or policy net<br/>2-10 Hz]
  RT -->|novel or strategic| LLM[L2 LLM planner<br/>0.1-1 Hz: goals, behavior trees, macros]
  LLM --> POL[Active policy / behavior tree with TTL]
  SM --> POL
  POL --> REF
  REF --> ACT[Action compiler<br/>timed key + mouse events]
  ACT --> G
  G -.episode end.-> REFL[L3 reflection<br/>lessons, skills, few-shot bank]
  REFL --> WM
```

| Layer | Rate | Decision maker | Examples |
|---|---|---|---|
| L0 Reflex | 30–60 Hz | Rules, PID aim, small policy network | Track a target, dodge, parry inside a timing window, follow a path |
| L1 Tactical | 2–10 Hz | Small local model, bandit or learned policy | Choose a macro: peek, strafe, retreat to cover, burst-fire |
| L2 Strategic | 0.1–1 Hz plus event-triggered | LLM or VLM | Set goals, write or adjust a behavior tree, adapt to the player |
| L3 Reflective | Between rounds | LLM (may be large or slow) | Summarize what worked, store lessons, add skills, curate examples |

### 5.2 Latency budget

Approximate figures for a desktop with an RTX 4060-class GPU.

| Stage | Typical latency |
|---|---|
| Screen capture (DXGI / Windows Graphics Capture) | 1–8 ms |
| Classical OpenCV operations at 720p | 1–10 ms |
| YOLO-nano class detection on GPU | 3–15 ms |
| Local 1.5B LLM, 300-token prompt, 40-token output | 0.2–0.8 s |
| Cloud small-model round trip | 0.3–1.5 s |
| Cloud VLM with a screenshot | 1–5 s |
| Reasoning model | 5–60 s |
| Human visual reaction time | 0.15–0.25 s |
| Kernel networking overhead (what DPDK removes) | Microseconds |

**Design rules:**
- The reflex layer must work without the LLM.
- The LLM hands down policies that persist (behavior trees or macros with a time-to-live), not single actions.

---

## 6. Perception

### 6.1 Observation modes (also benchmark tracks)

| Mode | Method | Latency | Any game | Recommended use |
|---|---|---|---|---|
| M0 State API | The game sends entities, positions and health directly | ~0 | No | Our game first; separates reasoning from perception |
| M1 Text or ASCII map | State rendered as text for text-only LLMs | ~0 | No | Low-cost text models can play |
| M2 Classical OpenCV | Thresholds, template matching, contours, optical flow, HUD OCR | 1–10 ms | Partly | Health and ammo bars, crosshair state |
| M3 Detector and tracker | YOLO-nano with ByteTrack or SORT | 5–30 ms | Per-game training | Main real-time perception |
| M4 VLM | Scene description at low rate | 1–5 s | Approximately | Semantics: object identity, objectives |
| M5 End-to-end pixels to keys | VPT-style learned policy | Fast at inference | Per-game data | Research |

### 6.2 Key techniques

- **Free labels from our engine.** The game knows where every bot, pickup and obstacle is, so every frame can be labeled automatically. Domain randomization (fog, darkness, color shifts) adds robustness. Success for our game: 70–80%. Transfer to other games without retraining: low.
- **Foveated processing.** High resolution around the crosshair and salient objects, low resolution in the periphery. Expected compute saving: roughly 3–10×.
- **Surprise-driven attention.** Predict tracked objects' next positions; escalate to slower models only when prediction error spikes.
- **Environmental effects as robustness tests.** Fog, darkness and lightning become perception stressors with a robustness score each.

---

## 7. World Memory

A player behavior vector alone is not enough. The agent also needs a model of the world, its goals and what it has learned. A vector database is good at similarity search but poor at spatial and temporal questions, so each memory type uses a suitable structure.

| Memory type | Structure | Typical query | Update frequency |
|---|---|---|---|
| Working memory | Small dictionary: current goal, active plan, top-k entities | Read every decision | Every tick |
| Entity registry | Table keyed by ID: class, position, velocity, last seen, confidence, notes | By ID, class, distance | Every perception frame |
| Spatial memory | Occupancy and explored grid, cover, chokepoints, resource spawns | Pathfinding, nearest-X | Continuously |
| Episodic event log | Time-indexed events | Time windows, counts | On events |
| Semantic facts | Vector index of short facts | Similarity | Reflection, discoveries |
| Procedural skills | Verified macros and behavior trees with success statistics | By goal or situation | After successful use |
| Opponent model | Player-profiling vector and archetype (capstone work) | Direct | Every decision window |
| Goal stack | Prioritized goals, interruptible by threats | Top of stack | On events or replanning |

```python
from pydantic import BaseModel

class Entity(BaseModel):
    id: str
    cls: str                                  # "enemy", "health_pack", "log", ...
    pos: tuple[float, float, float]
    vel: tuple[float, float, float] = (0.0, 0.0, 0.0)
    last_seen_t: float
    confidence: float                         # decays while not observed
    salience: float                           # see formula below
    notes: list[str] = []                     # learned facts, e.g. "explodes when shot"
```

**Attention.** `salience = w1·threat + w2·goal_relevance + w3·surprise + w4·recency − w5·staleness`. Only the top-k entities, recent events and relevant facts enter the prompt.

**Learning like a human.** After each round a reflection pass writes lessons (for example "Bot type FLANKER circles left after the first hit; pre-aim left"). Each lesson records provenance and a confidence that rises when confirmed and decays when contradicted.

---

## 8. Decision Making

**Goal selection:** a goal stack with interrupts (subsumption style). The LLM proposes candidate goals and a utility function scores them on threat, resources and objective progress. Exploration gets a novelty bonus.

| Condition | Route |
|---|---|
| Known situation, low threat | Reflex layer only, no model call |
| Routine tactical choice | Small local model or bandit |
| Novel object, repeated failure, high uncertainty | Larger LLM |
| Between rounds | Large or reasoning model for reflection |

Uncertainty can come from action log-probabilities: a high-entropy distribution triggers escalation (learned routers: RouteLLM, 2024).

**Self-ask and multi-agent designs** are too slow for the live loop (about 10%) but suit reflection and pre-round planning (about 60%).

**Chain-of-thought reasoning** stays off the critical path. During quiet moments the LLM pre-computes contingency plans that the reflex layer executes instantly.

**Code-as-policy and LLM-written behavior trees** are the most effective bridge between a slow LLM and fast play. The program runs at 60 Hz until conditions change and must be interpreted through a whitelisted DSL, never `exec` or `eval` (55–65%).

---

## 9. Action Interface

| Action space | Description | Suitability for LLMs |
|---|---|---|
| Raw keys per tick | Which keys are held each frame | Poor |
| Timed key sequences | "W for 300 ms, then Shift+W for 150 ms" | Medium |
| Macro-actions | `move_to(id)`, `strafe(left, 250 ms)`, `aim_at(id)`, `fire_burst(3)`, `dodge`, `parry` | Good |
| Behavior tree or code policy | Conditional program executed by the controller | Best for real time |
| Goal only | "Get the health pack" | Good for strategy; needs a capable controller |

The LLM outputs macros or behavior trees, and an action compiler turns them into timed events. Frame-precise actions such as parry are triggered by the reflex layer.

```python
from typing import Literal
from pydantic import BaseModel, Field

class MacroAction(BaseModel):
    kind: Literal["move_to", "strafe", "aim_at", "fire_burst", "dodge", "parry", "use_item", "hold"]
    target_id: str | None = None
    direction: Literal["left", "right", "back", "forward"] | None = None
    duration_ms: int = Field(default=250, ge=50, le=2000)

class AgentDecision(BaseModel):
    goal: str = Field(max_length=80)
    plan: list[MacroAction] = Field(min_length=1, max_length=5)
    ttl_ms: int = Field(default=1500, ge=200, le=5000)
    confidence: float = Field(ge=0.0, le=1.0)
```

**Output handling order:**
1. Constrained decoding (llama.cpp grammars, JSON schema, provider structured outputs). At least 99% valid output is about 90% likely.
2. Pydantic validation plus game-rule checks.
3. An output-fixing parser, only if time remains (worth it about 30% of the time).
4. Fallback to the last valid plan or the reflex default.

---

## 10. Prompting and Decoding Control

### 10.1 Dynamic few-shot prompting

- Examples are retrieved by situation similarity from a bank of strong human play and successful agent episodes, weighted by outcome.
- Prompt layout for caching: static prefix (rules, schema, manual), then semi-static (skills, lessons), then dynamic content at the end.
- Estimated success at beating static examples: 50–60%.

### 10.2 Situation-dependent decoding

| Situation | Temperature | Other settings | Rationale |
|---|---|---|---|
| Active combat | 0.0–0.2 | Grammar, short max_tokens | Consistency, speed |
| Exploration | 0.5–0.8 | (none) | Diversity |
| Stuck (same failure three times) | +0.3 | Swap examples, escalate model | Break loops |
| High action entropy | (unchanged) | Route to a larger model | Uncertainty |
| Benchmark runs | Fixed per track | (none) | Comparability |

Many reasoning models fix temperature; `logit_bias` and `logprobs` exist only on some APIs; local models give full control. Probability that adaptive temperature alone gives a measurable gain: 30–45%.

### 10.3 LLM as a scorer

Enumerate N valid actions, compute each one's log-likelihood, apply your own softmax and temperature, and sample. The result is a probability distribution that can serve as a prior for a contextual bandit such as the capstone's LinUCB (40–50%).

---

## 11. Learning: From Novice to Expert

| Mechanism | Description | Prior |
|---|---|---|
| Reflection memory (Reflexion-style) | Lessons from each round shape the next | 40–55% within 10 rounds |
| Skill library (Voyager-style) | Verified macros reused and refined | 50–60% |
| Bandit parameter tuning | Timing offsets, aim lead, engagement distance | 55–65% |
| Imitation learning from human play | Clone strong human behavior | 45–55% |
| Distillation (DAgger-style) | LLM decisions train a small 60 Hz policy | 45–60% |
| RL in a headless simulator | PPO on a small policy network | 50–60% |
| Self-play, LLM vs LLM | Two commanders compete | 60–70% |

**Proposed metric: learning efficiency**, meaning how much a model improves over N episodes when given memory.

---

## 12. Deployment: Any Computer, Any Model, Low-Cost Phones

### 12.1 Bring your own model

- OpenAI-compatible chat API as the common interface (Ollama, LM Studio, llama.cpp server, vLLM).
- Adapters for Anthropic and Gemini.
- Capability registry per model: vision, JSON schema, logit bias, logprobs, temperature, context length, latency class.
- A calibration match on first connect selects a mode automatically.

### 12.2 API key handling

A small local "agent bridge" holds keys and talks to the game over localhost. The game server never stores user keys.

### 12.3 Phone capabilities (₹20–25k class, Snapdragon 7-series or Dimensity 7000-series, 6–8 GB RAM)

| Workload | Feasible | Approximate speed |
|---|---|---|
| Classical OpenCV at 480p | Yes | 5–20 ms |
| YOLO-nano via NCNN or TFLite GPU/NPU | Yes | ~15–50 ms per frame |
| 0.5–1B LLM, 4-bit | Yes, slowly | ~8–20 tokens/s generation; prefill is the bottleneck |
| 2–3B LLM | Marginal | RAM pressure, heat |
| Small VLM | Marginal | Seconds per image |
| Real-time VLM control | No | (none) |
| Sustained full load | Throttles after minutes | Thermal limits |

### 12.4 Phone deployment patterns

| Pattern | Description | Estimated success |
|---|---|---|
| Phone as the brain | PC streams compact state; phone runs detector, memory and a small LLM at 0.1–0.3 Hz | 40–55% for our game |
| Phone reflexes, PC/cloud strategy | Split across devices | Most practical |
| Phone camera plus Bluetooth HID | No PC install | Demo 20–30%; robust play 3–5% |

### 12.5 Browser

WebGPU runtimes (WebLLM class) can run small models client-side, at the cost of a download of roughly 400 MB or more.

---

## 13. Networking and DPDK

DPDK (Data Plane Development Kit) bypasses the kernel to process packets at 10–100+ Gbps. It requires Linux in practice, supported server NICs, hugepages and dedicated cores, and does not run on Android.

It saves microseconds per packet, while the agent's budget is dominated by perception (milliseconds) and inference (hundreds of milliseconds to seconds). Even a benchmark farm would be limited by GPU inference.

**Use instead:** shared memory or zero-copy frame transfer on one machine, WebSocket or QUIC/gRPC for state, continuous batching on the inference server.

Probability that DPDK gives a measurable end-to-end gain: about 1%.

---

## 14. Scale: One Million API Calls

### 14.1 Calls per three-minute match

| Architecture | LLM call rate | Calls per match | Matches per 1M calls |
|---|---|---|---|
| Per frame (60 Hz) | 60/s | 10,800 | ~93 |
| Per tick (10 Hz) | 10/s | 1,800 | ~555 |
| Tactical (2 Hz) | 2/s | 360 | ~2,800 |
| Strategic every 5 s (capstone) | 0.2/s | 36 | ~27,800 |
| Event-driven replanning | 0.05–0.2/s | 9–36 | ~28,000–110,000 |

### 14.2 Illustrative cost of one million calls (1,500 input / 80 output tokens per call)

| Tier ($ per 1M input / output) | Raw cost | With caching + batch API (offline only) |
|---|---|---|
| Budget (~$0.10 / $0.40) | ~$180 | ~$60–100 |
| Mid (~$0.40 / $1.60) | ~$730 | ~$250–400 |
| Frontier (~$3 / $15) | ~$5,700 | ~$2,000–3,000 |
| One screenshot per call | Roughly +65% input cost | |
| Local 1.5B on an RTX 4060 | $0 API; roughly 1–4 days of GPU time | |

### 14.3 Engineering patterns

- Asynchronous clients with per-provider token buckets.
- Jittered exponential backoff, circuit breakers, idempotency keys.
- Per-match latest-only coalescing and stale-request dropping.
- Prefix caching and a situation-hash semantic cache.
- Hard budget caps per run and per key, and a kill switch.
- Per-decision cost and latency metering, with tracing.
- Local continuous batching (llama.cpp parallel slots on Windows; vLLM or SGLang on Linux or WSL2).

If "one million" means concurrent players, that is a different architecture and out of scope.

---

## 15. Benchmark Design

### 15.1 Why Adaptive Arena is a suitable base

Owned engine with pausable time and a state API; procedural maps that resist memorization; deterministic simulation for replay verification; calibrated scripted opponents; human opponents through the web build.

### 15.2 Design

| Element | Design |
|---|---|
| Tracks | Observation mode (state API, text, detector, pixels) × time mode (pause, 0.25× slow, real time) |
| Scenario suite | Perception, navigation, combat, resources, adapting to a style-switching opponent, long-horizon memory, deception robustness, learning efficiency |
| HELM-style reporting | Model × scenario × metric matrix: win rate, score, latency, cost per win, invalid-action rate, robustness, variance; raw replays released |
| FLASK-style decomposition | Scenarios tagged with skills; per-skill scores and difficulty tiers |
| Ratings | Elo or TrueSkill against a scripted ladder plus blind human matches |
| Integrity | Ranked leaderboard only from official runs; self-reported runs unverified (replays prove the outcome, not which model acted); hidden rotating seeds |
| Statistics | Many episodes per cell, confidence intervals, fixed decoding per track, pinned model versions |
| Harness fairness | Reference-harness track and open-harness track |

### 15.3 What it measures

Reasoning (pause mode), embodied speed (real time) and learning efficiency (improvement with experience). These are three distinct, publishable axes.

---

## 16. Approach Catalogue with Probability Estimates

| # | Approach | Success criterion | Horizon | Prior | Main failure reason |
|---|---|---|---|---|---|
| 1 | Hierarchical LLM commander for bots (capstone) | Working, measurable adaptation | Oct 30, 2026 | 75–85% | Schedule, browser renderer |
| 2 | External LLM controls the player via state API, pause mode | Plays full rounds sensibly | +3 months | ~85% | Engineering effort |
| 3 | Same, real time, beats the average human | Win rate above 50% | +3–6 months | 35–50% | Latency |
| 4 | LLM per tick, no reflex layer, real time | Beats the average human | Any | ~5% | Latency |
| 5 | Text or ASCII observation mode | Text-only models can play | +3 months | ~85% | Spatial reasoning |
| 6 | Auto-labeled detector for our game | High-precision detection | +3 months | 70–80% | Effects, occlusion |
| 7 | VLM-only perception, real time, competitive | Matches state-API mode | +6 months | 10–15% | Latency, hallucination |
| 8 | World memory | Measurable win-rate gain | +3 months | 60–70% | Stale or poisoned memory |
| 9 | Salience and surprise attention | ≥50% fewer tokens, equal win rate | +3 months | 55–65% | Missing a critical object |
| 10 | Dynamic few-shot | Beats static examples | +3 months | 50–60% | Poor retrieval |
| 11 | Constrained decoding on local models | ≥99% valid actions | +1 month | ~90% | Grammar edge cases |
| 12 | Output-fixing parser in the live loop | Worth its latency | (none) | ~30% | Latency |
| 13 | Router or model cascade | ≥5× cheaper, equal win rate | +6 months | 50–60% | Misrouting |
| 14 | Self-ask multi-agent in the live loop | Improves play | (none) | ~10% | Too slow |
| 15 | Self-ask multi-agent in reflection | Better lessons | +6 months | ~60% | Generic advice |
| 16 | Adaptive temperature and logit control | Measurable gain | +6 months | 30–45% | Small, noisy effects |
| 17 | LLM-as-scorer prior with a bandit | Beats either alone | +6 months | 40–50% | Calibration |
| 18 | LLM-written behavior trees | Competent in real time | +6 months | 55–65% | DSL expressiveness |
| 19 | Distill the LLM into a 60 Hz policy | Runs on a phone with most skill | +6 months | 45–60% | Distribution shift |
| 20 | Reflection novice-to-expert curve | Clear improvement in 10 rounds | +6 months | 40–55% | Lessons don't transfer |
| 21 | Phone: detector plus strategic small LLM | Playable match | +6 months | 40–55% | Prefill latency, heat |
| 22 | Phone: real-time VLM play | Competitive | 12 months | 2–5% | Compute |
| 23 | Phone camera plus Bluetooth HID | Robust play | 12 months | 3–5% (demo 20–30%) | Camera noise, HID support |
| 24 | Bring-your-own-model gateway | Most models work | +3 months | 85–90% | Provider quirks |
| 25 | Benchmark accepted at a workshop | Peer-reviewed | 12 months | 15–30% | Rigor, novelty framing |
| 26 | Benchmark adopted externally | Submissions or citations | 12 months | 5–15% | Visibility, cost |
| 27 | Open-source or emulated games via adapters | Basic objectives | 12 months | 25–40% | Per-game effort |
| 28 | Arbitrary commercial games from pixels | Human-level competence | 12 months | Below 1% | Open research problem |
| 29 | DPDK end-to-end gain | Measurable | (none) | ~1% | Wrong bottleneck |
| 30 | One-million-call campaign | Completed with logs | When funded | ~85% | Budget, rate limits |
| 31 | World model for imagined practice | Useful training | 12 months | 3–8% | Compute, fidelity |
| 32 | Human-likeness (BotPrize-style) | Judges cannot tell agent from human | +6 months | 30–40% | Subtle tells |
| 33 | AGI-like generality | Not measurable | (none) | ~0% as stated | Better framed as generalist-agent research |

---

## 17. Failure Analysis

### 17.1 Latency and real time

| Failure | Symptom | Mitigation |
|---|---|---|
| Model slower than the game | Acts on stale state | Three-speed design, plan TTLs, staleness checks, pause and slow tracks |
| Request backlog | Orders arrive seconds late | Latest-only coalescing, drop stale requests |
| Latency jitter | Inconsistent behavior | Timeouts with default behaviors |
| Reasoning model timeouts | No action | Reasoning models only in reflection |

### 17.2 Perception

| Failure | Symptom | Mitigation |
|---|---|---|
| Missed small or occluded objects | Threats ignored | Foveation, tracker memory, auto-labeled training |
| VLM hallucination | Chases objects that aren't there | Cross-check with detector and memory; two-frame confirmation |
| UI, resolution or color changes | Classical CV breaks | Per-game calibration, resolution normalization |
| Fog, darkness, motion blur | Detection collapses | Train with effects; score robustness per effect |
| Domain shift between games | No transfer | Per-game adapters |
| In-game text read as instructions | Model obeys a sign or chat line | Treat observations as data, delimit them, enforce instruction hierarchy, test with the Data Corruptor |

### 17.3 Reasoning and planning

| Failure | Symptom | Mitigation |
|---|---|---|
| Goal thrashing | Indecisive movement | Hysteresis, goal TTLs, switching costs |
| Spatial errors | Walks into walls | LLM picks entity IDs; controller handles geometry |
| Loops | Same failed action repeated | Loop detection, temperature bump, example swap, escalation |
| Long-horizon forgetting | Re-explores known areas | Persistent spatial memory |
| Specification gaming | Exploits bugs | Log as a finding, patch, flag in results |

### 17.4 Memory

| Failure | Symptom | Mitigation |
|---|---|---|
| Memory bloat | Prompt size and latency grow | Salience top-k, token budgets, consolidation |
| Stale or poisoned beliefs | Wrong assumptions persist | Confidence decay, provenance, verification |
| Wrong few-shot retrieval | Misleading behavior | Similarity thresholds, outcome weighting |
| Vector DB for spatial or temporal queries | Poor answers | Right structure per query (Section 7) |

### 17.5 Action and control

| Failure | Symptom | Mitigation |
|---|---|---|
| Invalid output | No action | Constrained decoding plus a default action |
| Frame-precise timing | Missed parry windows | Reflex triggers |
| Input injection blocked | No effect | Own-game API; document unsupported games |
| Window focus lost | Keys go elsewhere | Focus checks |
| Stuck keys or runaway input | Unsafe machine state | Watchdog that releases all keys; global kill hotkey |
| Mouse sensitivity or acceleration | Inaccurate aim | Calibration routine |

### 17.6 Models and providers

| Failure | Symptom | Mitigation |
|---|---|---|
| Missing capabilities | Features silently ignored | Capability registry, per-track rules |
| Refusals over violent content | Won't "shoot" | Neutral game framing; report refusal rate |
| Silent model updates | Scores drift | Pin versions and dates |
| Rate limits and outages | Aborted matches | Backoff, circuit breakers, resumable matches |
| Slow local model | Poor experience | Calibration selects pause or slow mode |

### 17.7 Scale and cost

| Failure | Symptom | Mitigation |
|---|---|---|
| Cost overruns | Unexpected bills | Hard caps, metering, image downscaling, caching |
| Cache misses from dynamic prefixes | Higher latency and cost | Prompt layout from Section 10.1 |
| Launch load spikes | Overload | Admission control and queues |

### 17.8 Benchmark validity

| Failure | Symptom | Mitigation |
|---|---|---|
| Harness dominates results | Measures the harness | Reference and open harness tracks |
| Seed variance | Unstable rankings | Many episodes, confidence intervals |
| Overfitting to known maps | Inflated scores | Procedural maps, hidden rotating seeds |
| Unfair human vs AI comparison | Misleading claims | Action-rate caps, reaction-delay tracks |
| Unverifiable self-reported runs | Leaderboard fraud | Official runs only for ranking |
| Single-game scope | Overclaiming | Scenario suite, scoped claims |

### 17.9 Hardware and phones

| Failure | Symptom | Mitigation |
|---|---|---|
| Thermal throttling | Frame rate drops | Duty cycling, smaller models |
| App killed by the OS | Crashes | Foreground service, smaller models |
| NPU delegate unsupported | Falls back to CPU | Device test matrix |
| Wi-Fi latency spikes | Stale frames | Local processing, timestamps |
| Bluetooth HID disabled | No input | PC companion app fallback |

### 17.10 Security, legal and ethics

| Failure | Symptom | Mitigation |
|---|---|---|
| Use as a cheating bot in online multiplayer | Bans, harm to other players | Restrict to our own game, single-player and permitted games; build no anti-cheat evasion |
| Screen capture leaks personal information | Privacy incidents | Capture only the game window; redact locally |
| API key leakage | Stolen keys | Local bridge; never log keys |
| Collecting human behavioral data | Consent and ethics issues | Consent flow; university ethics approval |
| Game license terms on automation | Legal risk | Own game and open-source games first |

### 17.11 Project

| Failure | Symptom | Mitigation |
|---|---|---|
| Scope expansion before October 30 | Capstone missed | Keep capstone scope fixed |
| Heavy agent frameworks | Overhead, opaque latency | Small custom harness on Pydantic |

---

## 18. Outcome Scenarios

**Best case:** a public arena where anyone plays against any LLM, an honest leaderboard across pause, slow and real-time tracks, a human-vs-LLM dataset, and a workshop paper quantifying the real-time gap.

**Likely case:** a strong demonstration in our own game with the state API and pause/slow modes. Models differ clearly in pause mode and all are weak with real-time pixels. The main finding ("the harness matters; real time is hard") is publishable with rigorous methodology.

**Worst case:** months spent on vision, phone and infrastructure while the agent still loses to scripted bots; API costs accumulate; no external adoption.

**Side effects:** human play data gains value as imitation data; maintenance never ends because models change; real misuse potential as a botting framework makes scoping essential.

---

## 19. Speculative Ideas

| # | Idea | Prior |
|---|---|---|
| 1 | Blind LLM arena: humans play an anonymous model and rate it | Build ~50%; adoption uncertain |
| 2 | Prompt injection as a game mechanic via the Data Corruptor | ~60% |
| 3 | Human-likeness track using player profiles | ~35% |
| 4 | Coach mode: the stack explains what it would do | ~50% |
| 5 | Self-programming bot that rewrites its behavior tree between rounds | 45–55% |
| 6 | Surprise-only prompting | 40–50% |
| 7 | Situation-hash semantic cache | ~50% |
| 8 | Speculative action decoding (small drafts, large verifies) | 25–35% |
| 9 | Crowd-sourced few-shot bank from top human plays | ~40% |
| 10 | Commander vs commander self-play | 60–70% |
| 11 | Audio perception (footstep direction) | ~30% |
| 12 | Shared-control accessibility | 30–40% |
| 13 | Cross-game skill transfer via abstract skill names | 5–10% |
| 14 | Imagined practice in a learned world model | 3–8% |
| 15 | Federated on-device learning of reflex policies | 1–3% |
| 16 | Camera-on-monitor robotic player with Bluetooth HID | 3–5% robust |

---

## 20. Relationship to the Capstone and Roadmap

### 20.1 Capstone tasks that build this foundation

| Capstone task | Contribution |
|---|---|
| Headless GameSim and `PlayerInput` | Agent action interface and headless evaluation |
| Deterministic simulation | Replay verification |
| Protocol v1 and EventRecorder | Observation API and decision logs |
| MatchBrain and LinUCB | Bandit for LLM-as-scorer priors and routing |
| Server, validator, scheduler, GPU LLM | Bring-your-own-model gateway patterns |
| Coordinate adapters | Multi-engine adapter pattern |
| Browser renderer | Pixel observation mode with free labels |
| Web build and consent | Human opponents and baseline data |

### 20.2 Deferred stretch task

Task 17 (player-agent harness seed: `agent` protocol role, pause mode, 3 models × 20 seeds) was deferred to after the capstone.

### 20.3 Post-capstone stages

| Stage | Timing | Scope | Prior |
|---|---|---|---|
| 1 | Nov–Dec 2026 | Player-agent harness, three-speed architecture, world memory v1, model gateway, pause/slow/real-time tracks | ~70% |
| 2 | Jan–Feb 2027 | Vision mode, attention, reflection, skill library, phone prototype | ~50% |
| 3 | Mar–Apr 2027 | Public benchmark beta | ~40% |
| 4 | Mid 2027 | Open-source game and emulator adapters | 25–35% |
| 5 | Ongoing | Arbitrary commercial games (single-player, permitted titles) | Below 5% robust |

---

## 21. Open Decisions

1. Whether Task 17 is revived after the capstone.
2. University ethics approval for human behavioral data.
3. API budget and provider list for official benchmark runs.
4. Which open-source games or emulators to target.
5. A public name for the benchmark.

---

## Appendix A: Assumptions

- 1–2 developers with AI assistance.
- RTX 4060 (8 GB VRAM), 16 GB RAM, always-on Windows PC.
- Target phone: ₹20–25k Android, Snapdragon 7-series or Dimensity 7000-series class, 6–8 GB RAM.
- Modest API budget (hundreds of US dollars).
- Horizons measured from October 2026. All numbers are planning estimates.

## Appendix B: Glossary

| Term | Meaning |
|---|---|
| Behavior tree | Hierarchical structure of conditions and actions for agents |
| Constrained decoding | Restricting generation to outputs matching a grammar or schema |
| DAgger | Dataset Aggregation; imitation learning with iterative teacher correction |
| DPDK | Data Plane Development Kit; kernel-bypass packet processing |
| Elo / TrueSkill | Skill rating systems from match outcomes |
| HID | Human Interface Device (keyboards, mice) |
| IPS / SNIPS | Inverse propensity scoring and its self-normalized variant |
| KV / prefix cache | Stored attention state that skips reprocessing an unchanged prompt prefix |
| LinUCB | Contextual bandit with rewards linear in context features |
| Prefill | The phase where a model processes the input prompt |
| TTL | Time-to-live |
| VLM | Vision-language model |

## Appendix C: References

Verify citation details before formal submission.

- Baker, B. et al. (2022). Video PreTraining (VPT).
- Wang, G. et al. (2023). Voyager: An Open-Ended Embodied Agent with Large Language Models.
- SIMA Team, Google DeepMind (2024). Scaling Instructable Agents Across Many Simulated Worlds.
- BAAI (2024). Cradle: general computer control with foundation models.
- Paglieri, D. et al. (2024). BALROG.
- VideoGameBench (2025).
- Anthropic (2025). Claude Plays Pokémon; independent developer (2025). Gemini Plays Pokémon.
- 2K Australia (2008–2012). BotPrize.
- OpenAI (2019). Dota 2 with Large Scale Deep Reinforcement Learning.
- Vinyals, O. et al. (2019). AlphaStar.
- Valevski, D. et al. (2024). GameNGen. Alonso, E. et al. (2024). DIAMOND. Bruce, J. et al. (2024). Genie.
- Liang, P. et al. (2022). HELM. Ye, S. et al. (2023). FLASK.
- Li, L. et al. (2010). LinUCB. Russac, Y. et al. (2019). Weighted Linear Bandits for Non-Stationary Environments.
- Shinn, N. et al. (2023). Reflexion. Press, O. et al. (2022). Self-Ask.
- Ong, I. et al. (2024). RouteLLM. Ross, S. et al. (2011). DAgger.
- Cormack, G. et al. (2009). Reciprocal Rank Fusion. Zhang, Y. et al. (2022). ByteTrack.
- Brooks, R. (1986). Subsumption architecture.
