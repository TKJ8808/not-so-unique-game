# Approach Pairing, Failure Analysis and AI Concept Map

**Project:** Adaptive Arena
**Version:** 0.1 (draft)
**Date:** October 2026
**Author:** [Your name]

> **Important note:** probabilities and interaction predictions here are subjective priors. The subset of approaches implemented in the simulator has now been run; measured results are in `docs/report/simulation_results.md` and replace the priors for those approaches (Section 10). Everything else is still untested.

---

## Table of Contents

1. Purpose and Scope
2. Approach Registry
3. Pairing Design and Cost
4. Family Interaction Matrix
5. Notable Pairs
6. Long-Shot Pairs
7. Incompatible Combinations
8. Failure Analysis (FMEA)
9. AI Concept Map
10. How Results Replace Priors
11. Open Decisions
- Appendix A: Covering-Array Sizing
- Appendix B: FMEA Scales
- Appendix C: Additional References

---

## 1. Purpose and Scope

1. Pair every candidate approach with every other approach, including low-probability ones, and test them efficiently.
2. Catalogue failures, alone and in combination, ranked by risk.
3. Map the AI concepts relevant to this project and its follow-up (an LLM that plays games).

The failure catalogue and concept map are built to be extended, not literally exhaustive. Interaction predictions are hypotheses.

---

## 2. Approach Registry

Levels within a factor are alternatives (pick one). Factors in different layers combine. 48 factors, 150 levels, about 10,900 cross-factor level pairs.

| Factor | Levels |
|---|---|
| A1 Global planner | straight line (baseline), BFS, A*, JPS, Theta*, flow field, potential field, HPA*, D* Lite, cloned from humans |
| A2 Path smoothing | none, string pulling, Catmull-Rom + acceleration limits |
| A3 Local steering | none, Reynolds, Social Force |
| A4 Bot-bot avoidance | none, RVO/ORCA |
| A5 Motion noise | Gaussian (pressure-modulated), Ornstein–Uhlenbeck, none |
| B1 Plan set | 8 templates, + wolf-pack encirclement, + randomized mixed strategy |
| B2 Per-bot decisions | rules, utility AI, GOAP, HTN |
| B3 Spatial reasoning | none, influence maps, route heatmap, both |
| B4 Search pattern | random, Lévy flight, systematic sweep |
| B5 Squad switching | commander broadcast, quorum vote |
| B6 Emergent behavior | none, predator confusion, selfish herd, boids cohesion |
| B7 Resource logic | fixed rules, marginal value theorem |
| C1 Policy | designer table, random, ε-greedy, UCB1, LinUCB, discounted LinUCB, LinTS, neural-linear, GP-UCB, PPO |
| C2 Modifier | none, change-point reset, hierarchical per-player, LLM prior, meta-learned warm start |
| C3 Learning source | online, + doubly-robust from logs |
| C4 Warm start | none, designer priors, simulation pretraining, both |
| D1 Band shape | linear, Gaussian, asymmetric |
| D2 Extra term | none, tension bonus, counter-effectiveness |
| D3 Granularity | window, round |
| E1 State detection | thresholds, HMM |
| E2 Change detection | none, BOCPD, CUSUM |
| E3 Context set | behavior, + battlefield, + outside signals, + next-action prediction |
| E4 Encoders | hand-built, pretrained biometric |
| E5 Risk feature | none, loss aversion |
| F1 Model size | 0.5B, 1.5B, 3B |
| F2 Quantization | Q4_K_M, Q5_K_M, Q8_0 |
| F3 Prompt length | short, long |
| F4 Few-shot | 0, 2 static, 4 static, 2 dynamic, 4 dynamic |
| F5 Output format | JSON, compact DSL |
| F6 Grammar decoding | off, on |
| F7 Temperature | 0, 0.3, 0.7 |
| F8 Cadence | 3 s, 5 s, 8 s |
| F9 RAG | off, on |
| F10 Reasoning field | off, on |
| F11 Mode | generator, scorer |
| F12 Fine-tune | none, template imitation, distillation, rejection sampling, DPO, GRPO |
| G1 Message format | JSON, msgpack, compact arrays |
| G2 Event batch interval | 100, 250, 500 ms |
| G3 WebSocket compression | off, per-message deflate |
| G4 SQLite writes | per message, batched |
| G5 LLM scheduler | FIFO, latest-only, staleness priority |
| G6 Concurrent LLM cap | 2, 4, 8 |
| H0 Adversary fraction | 0%, 5%, 10%, 20% |
| H1 Influence caps | off, on |
| H2 Reward clipping | off, on |
| H3 Plausibility scoring | off, on |
| H4 Bot detection | off, on |
| H5 Rate limits | lenient, strict |
| S1–S3 Scenario | archetype (6), skill (3 bands), map seed (random) |

---

## 3. Pairing Design and Cost

A **pairwise covering array** is a set of configurations in which every level of every factor appears with every level of every other factor at least once (all-pairs testing). The minimum number of rows is the product of the two largest level counts.

| Experiment | Configs | Volume |
|---|---|---|
| X1 Match simulation (10 × 10 → min 100) | ~110–160 | 10 seeds × 50-match careers ≈ 55k–80k matches |
| X1 at strength 3 (optional) | ~800–1,500 | ≈ 4–7.5 lakh matches |
| X2 LLM prompt bench (6 × 5 → 30) | ~40–60 | × 200 states ≈ 8–12k calls |
| X3 Backend load (3 × 3 → 9) | ~12–18 | 10-minute runs |
| X4 Security and poisoning (4 × 2 → 8) | ~10–14 | × 10 careers |
| X5 Bridge pairs across experiments (~10, 2 × 2) | ~40 cells | × 100 matches with the LLM ≈ 1.4 lakh calls |

**Screen, then confirm.** A surrogate model (gradient boosting with SHAP interaction values) flags pairs whose combined effect differs from the sum of their parts. Each flagged pair (expected 10–30) gets a 2 × 2 factorial with about 1,500 matches per cell, about 6,000 per pair, with Holm correction. Total program: roughly 1.5–3.5 lakh matches plus 1.5–2 lakh LLM calls.

**What was actually run.** The implemented subset (11 factors, 157,464 combinations) was covered by a 27-row pairwise array; see `docs/report/simulation_results.md`.

**Limitations.** Pairwise coverage is not statistical power; effects can be aliased; constraints exclude invalid combinations (Section 7).

---

## 4. Family Interaction Matrix

| Type | Meaning |
|---|---|
| Synergy | Better together than either alone |
| Redundant | Both solve the same problem |
| Conflict | One undoes the other |
| Confound | One distorts what the other measures |
| Enabler | One is required for the other to work |
| Weak | Little expected effect |

| Pair | Type | Mechanism | Combined risk |
|---|---|---|---|
| A × B | Enabler, confound | Flanks and ambushes need paths | Tactics graded on movement bugs |
| A × C | Confound | The bandit blames movement failures on plans | Avoids plans that need good pathing |
| A × D | Weak | Movement changes difficulty | Band shifts for non-tactical reasons |
| A × E | Reflexive confound | Bot behavior changes the player's features | Model reads its own effect as style |
| A × F | Enabler | A good planner absorbs LLM spatial errors | Unreachable targets leave bots idle |
| A × G | Weak | Movement runs on the client | Planner CPU lowers browser FPS |
| A × H | Weak | Unrelated | (none) |
| B × C | Core synergy | Plans are the arms; distinct plans make learning possible | Similar plans cannot be told apart |
| B × D | Enabler | Reward defines "good" tactics | PRESSURE_RELIEF only pays under flow reward |
| B × E | Synergy | Labels must match plan meaning | Mislabels give mismatched counters |
| B × F | Conflict risk | Two decision-makers per bot | Contradictory movement without hierarchy |
| B × G | Weak | Plans tolerate latency | (none) |
| B × H | Synergy | Randomized plans resist exploitation | Poisoning targets plan selection |
| C × D | Strong coupling | Reward scale and noise interact with α, λ, γ | Tune together |
| C × E | Strong coupling | Context quality drives LinUCB | High dimension slows learning |
| C × F | Confound, enabler | LLM variance adds reward noise; scorer mode enables an LLM prior | Order source confounds plan evaluation |
| C × G | Weak | Decision cadence vs freshness | Stale context at window edges |
| C × H | Trade-off | Defenses slow learning; attacks target learning | Strict caps starve learning |
| D × E | Circular confound | Success features and advantage share inputs | Circular signal |
| D × F | Reward hacking | Fine-tuning on reward | Orders that stall inside the band |
| D × G | Weak | Unrelated | (none) |
| D × H | Interaction | Clipping reshapes reward | Hides true effects |
| E × F | Synergy, risk | Archetype text guides the LLM | Wrong labels mislead; longer prompts |
| E × G | Enabler | Backend measures latency/FPS for context | Overhead |
| E × H | Synergy, privacy | Biometric encoders double as bot detectors | More privacy risk |
| F × G | Strong coupling | Scheduler and cap set freshness | Stale orders under load |
| F × H | Risk | Untrusted text in prompts; poisoned fine-tune data | Prompt injection, model poisoning |
| G × H | Conflict risk | Compression vs payload bombs; rate limits vs batching | Legitimate clients throttled |

---

## 5. Notable Pairs

Prior = probability the pair beats the better of its two parts alone.

### 5.1 Movement

| Pair | Type | Prior | What breaks when combined |
|---|---|---|---|
| A* × Reynolds | Synergy | 70% | Steering overshoots tight corners |
| A* × Catmull-Rom | Synergy | 60% | Splines cut corners into walls |
| Flow field × ORCA | Synergy | 50% | Oscillation at chokepoints |
| Catmull-Rom × ORCA | Conflict | 30% | Bots drift off the path |
| Potential field + A* fallback | Synergy | 40% | Mode-switch jitter |
| JPS × influence costs | Conflict | 5% | Weighted costs break JPS |
| Cloned movement × OU noise | Redundant | 20% | Double randomness |
| Social Force × ORCA | Redundant | 20% | Competing corrections |
| D* Lite × static maps | Wasted | 5% | Complexity, no gain |

### 5.2 Tactics

| Pair | Type | Prior | What breaks |
|---|---|---|---|
| Utility AI × influence maps | Synergy | 50% | Tuning burden |
| Wolf-pack × ORCA | Redundant, conflict | 30% | Encirclement never closes |
| Wolf-pack × LinUCB | Synergy | 35% | Fails on maze-like maps |
| Route heatmap × AMBUSH_CHOKE | Synergy | 35% | Stale heatmap |
| Route heatmap × BOCPD | Synergy | 30% | False resets |
| GOAP × LLM per-bot orders | Conflict | 15% | Contradictory actions |
| Mixed strategy × softmax | Redundant | 20% | Over-randomization |
| Marginal value theorem × ZONE_DENIAL | Synergy | 25% | Leaves zones too early |
| Quorum × bandit | Conflict | 10% | Mis-credited plans |

### 5.3 Learning and reward

| Pair | Type | Prior | What breaks |
|---|---|---|---|
| Discounted × BOCPD | Partly redundant | 45% | Over-forgetting |
| LinTS × LLM prior | Synergy | 30% | Miscalibrated prior |
| PPO × sim pretraining | Enabler | 20% | Sim-to-real gap widens |
| Neural-linear × next-action features | Risk | 20% | Overfitting |
| GP-UCB × thousands of windows | Conflict | 10% | Cubic cost |
| Doubly-robust × propensities | Enabler | 50% | Wrong propensities bias |
| Hierarchical × influence caps | Synergy | 45% | Sparse per-player data |
| Asymmetric × LinUCB | Synergy | 40% | Bots too passive |
| Tension × aim noise | Risk | 25% | Visible fake misses |
| Round-level × LinUCB | Conflict | 20% | Sparse reward |

### 5.4 Player modeling

| Pair | Type | Prior | What breaks |
|---|---|---|---|
| HMM × PRESSURE_RELIEF | Synergy | 35% | HMM lag |
| Biometric encoders × bot detection | Synergy | 40% | False positives |
| Next-action × aim lead | Synergy | 30% | Players adapt |
| Outside signals × hierarchical | Synergy | 25% | Needs real data; privacy |

### 5.5 LLM and backend

| Pair | Type | Prior | What breaks |
|---|---|---|---|
| DSL × grammar | Synergy | 60% | DSL can't express rare orders |
| Scorer × LLM prior | Enabler | 40% | N forward passes |
| Dynamic few-shot × RAG | Redundant | 30% | Prompt bloat |
| Reasoning field × 3 s cadence | Conflict | 20% | Misses cadence |
| 0.5B × template imitation | Synergy | 50% | Narrow behavior |
| Rejection sampling × reward | Risk | 35% | Learns reward hacks |
| Temperature 0.7 × no grammar | Conflict | 5% | Invalid outputs |
| 3B × cap 8 | Conflict | 10% | VRAM limit |
| Latest-only × 3 s cadence | Synergy | 60% | Drops intermediate responses |
| Compression × payload bombs | Conflict | 10% | Memory exhaustion |
| 100 ms batches × strict limits | Conflict | 15% | Throttled clients |

---

## 6. Long-Shot Pairs (≤15%)

| Pair | Prior | Why it might surprise | Cheapest test |
|---|---|---|---|
| Lévy search × predator confusion | 15% | Disorients campers | X1 coverage |
| Quorum (window-boundary) × discounted LinUCB | 10% | Faster local consensus | Boundary-only variant |
| Selfish herd × asymmetric reward | 15% | Natural anti-stomping | X1 |
| Loss aversion × asymmetric reward | 15% | Sharper flow target | X1 + real data |
| GP-UCB × per-player low data | 10% | Strong low-data personalization | Per-player careers |
| GRPO × frozen bandit | 10% | LLM discovers tactics | After bandit freeze |
| HPA* × larger maps | 15% | Pays off at scale | Large-map scenario |
| Cloned movement × confusion | 10% | Human-like motion hides the tactic | Real trajectories |
| Atari-HEAD gaze × confusion | 5% | Exploits blind spots | Gaze model later |
| Prospect theory × PRESSURE_RELIEF | 10% | Relief timed to loss aversion | X1 + real data |
| Social Force × wolf-pack | 10% | Smoother encirclement | X1 |
| OU noise × tension bonus | 10% | Natural-looking close fights | X1 |
| Neural-linear × outside signals | 10% | Nonlinear fatigue effects | Real data |
| RAG × dynamic few-shot × 0.5B | 5% | Small model rescued by context | Prompt bench |
| Flow field × route heatmap | 15% | Field biased toward player routes | X1 |

---

## 7. Incompatible Combinations (generator constraints)

| Combination | Reason |
|---|---|
| JPS × weighted influence costs | JPS assumes uniform cost |
| GP-UCB × thousands of windows | Cubic scaling |
| Mid-window quorum × per-window bandit | Breaks attribution |
| 3B × LLM cap 8 on 8 GB VRAM | Out of memory |
| Temperature 0.7 × no grammar | Invalid output |
| Compression × no size limit | Decompression bombs |
| Reasoning field × 3 s cadence | Latency |
| GOAP/HTN × LLM per-bot orders without hierarchy | Two planners |
| D* Lite × static maps | No benefit |
| Round-level reward × fast adaptation goal | Sparse reward |
| Outside signals × simulation-only validation | Not simulatable |
| Reward fine-tuning × no hacking checks | Learns exploits |

---

## 8. Failure Analysis (FMEA)

Severity (S), Occurrence (O) and Detection (D) on 1–10 scales (Appendix B). RPN = S × O × D. Action threshold: RPN ≥ 150 or S ≥ 9. Scores marked "(before fix)" describe defects found in the review.

### 8.1 Single-component failures

| ID | Component | Failure mode | Effect | Cause | S | O | D | RPN | Mitigation | Status |
|---|---|---|---|---|---|---|---|---|---|---|
| F01 | Browser renderer | < 30 FPS | Unplayable web build | Software renderer cost | 7 | 5 | 2 | 70 | Task 2 spike, face budget | Open |
| F02 | Rules | `eval` RCE (before fix) | Server compromise | Unescaped interpolation | 10 | 3 | 3 | 90 | AST whitelist evaluator | Open (S ≥ 9) |
| F03 | Learning | Data poisoning | Policy steered | Public data | 7 | 4 | 6 | 168 | Influence caps, plausibility | Open |
| F04 | Features | Constants/duplicates (before fix) | Meaningless context | v1 bugs | 7 | 7 | 5 | 245 | Features v2 | Fixed in brain/features.py |
| F05 | UE5 adapter | Axis/unit mismatch (before fix) | Orders do nothing | Y-up vs Z-up, cm | 6 | 8 | 4 | 192 | Coordinate adapter | Open |
| F06 | LLM | Backlog, stale orders | Orders late | Unbounded queue | 5 | 6 | 3 | 90 | Latest-only scheduler | Open |
| F07 | Data | Too few real players | Weak real evidence | Recruitment | 7 | 6 | 2 | 84 | Sim carries evidence | Open |
| F08 | Simulation | Sim-to-real gap | Wrong conclusions | Scripted agents | 6 | 7 | 6 | 252 | Real-data validation | Open |
| F09 | Reward | Reward hacking via idle windows | Bots avoid the player | Idle reward 0.5 | 6 | 6 | 5 | 180 | Match-level metric; idle-reward factor | Observed in sim v1; mitigated |
| F10 | Reward | Advantage biased by HP pools | Band unreachable | Damage-share formula | 7 | 9 | 4 | 252 | HP-race advantage | Found and fixed |
| F11 | Archetypes | Mislabel | Wrong counter | Overlapping styles | 5 | 5 | 5 | 125 | Labels explanation-only | Measured (calibration report) |
| F12 | GPU | VRAM OOM | LLM down | Model size, cap | 6 | 3 | 2 | 36 | Cap, 1.5B default | Open |
| F13 | Auth | Token leak | Impersonation | Logging | 8 | 2 | 5 | 80 | No secrets in logs | Open |
| F14 | Tunnel | Admin routes exposed | Takeover | Routing | 9 | 2 | 4 | 72 | Route only /v1/* | Open (S ≥ 9) |
| F15 | Storage | SQLite lock contention | Dropped writes | Concurrency | 4 | 4 | 3 | 48 | WAL, batching | Open |
| F16 | Policy | Snapshot corruption | Lost learning | Crash mid-write | 7 | 2 | 3 | 42 | Atomic os.replace | Implemented |
| F17 | Windows | Clock skew | Misaligned rewards | Client time | 4 | 3 | 5 | 60 | Server time | Open |
| F18 | Movement | Bot stuck | Plans fail | Straight-line steering | 5 | 6 | 3 | 90 | A* + string pull + steering | Measured in sim |
| F19 | Consent | Consent bypass | Ethics breach | Client bug | 8 | 2 | 4 | 64 | Server-side gating | Open |
| F20 | Simulator | CPU oversubscription | Runs stall | Multithreaded BLAS × workers | 4 | 8 | 3 | 96 | Pin BLAS to 1 thread | Found and fixed |
| F21 | Perception (agent) | In-game text as instructions | Agent hijacked | Prompt injection | 8 | 4 | 6 | 192 | Data delimiting, hierarchy | Future |
| F22 | Action (agent) | Stuck keys | Unsafe machine state | Crash | 8 | 3 | 3 | 72 | Watchdog, kill hotkey | Future |
| F23 | Providers | Silent model updates | Score drift | Same model name | 5 | 6 | 7 | 210 | Pin versions | Future |
| F24 | Cost | Runaway API spend | Budget loss | Loops, retries | 7 | 4 | 4 | 112 | Hard caps | Future |
| F25 | Benchmark | Harness dominates | Invalid ranking | Tools | 6 | 6 | 5 | 180 | Reference track | Future |

Further rows for every group in `llm_game_agent_report.md` Section 17 (perception, reasoning, memory, action, providers, cost, benchmark validity, hardware, security/legal/ethics, project) follow the same format and are carried there as failure/symptom/mitigation tables.

### 8.2 Combination failures

| ID | Combination | Failure | S | O | D | RPN | Mitigation |
|---|---|---|---|---|---|---|---|
| C01 | Movement bugs × bandit attribution | Good plans dropped | 6 | 6 | 6 | 216 | Fix movement first; stuck metric |
| C02 | Tension reward × aim noise | Fake misses | 5 | 4 | 6 | 120 | Cap noise; human review |
| C03 | Rejection fine-tune × reward | Learns hacks | 6 | 4 | 6 | 144 | Hacking checks |
| C04 | Compression × payload bombs | Memory exhaustion | 7 | 2 | 3 | 42 | Size limits |
| C05 | Mixed strategy × softmax | Over-randomization | 3 | 5 | 4 | 60 | One randomizer |
| C06 | Wolf-pack × ORCA | Encirclement fails | 4 | 4 | 4 | 64 | Tune spacing |
| C07 | Hierarchical × strict caps | Starved learning | 5 | 4 | 5 | 100 | Calibrate caps |
| C08 | Change-point × discount | Over-forgetting | 4 | 4 | 5 | 80 | Tune thresholds |
| C09 | Idle reward × relief/zone plans | Avoids combat | 6 | 6 | 5 | 180 | Match metric; lower idle reward |
| C10 | Damage-share advantage × narrow band | Band never reached | 7 | 9 | 4 | 252 | HP-race advantage |
| C11 | LLM orders × template fallback mix | Confounded evaluation | 5 | 5 | 5 | 125 | Log order_source |
| C12 | Archetype label × designer table | Wrong fixed counter | 5 | 5 | 4 | 100 | Learned policy |
| C13 | Battlefield-only context × LinUCB | Ignores the player | 5 | 4 | 4 | 80 | Context factor tested |
| C14 | Short windows × noisy reward | Unstable learning | 4 | 5 | 4 | 80 | Window factor tested |
| C15 | Sim pretraining × real players | Wrong warm start | 5 | 6 | 6 | 180 | Discounting, online updates |
| C16 | Influence caps × few players | Little learning | 5 | 5 | 3 | 75 | Cap per version |
| C17 | Compression × rate limits | Throttled clients | 4 | 3 | 4 | 48 | Measure G factors |
| C18 | RAG × dynamic few-shot | Prompt bloat | 4 | 5 | 3 | 60 | Choose one |
| C19 | Reasoning × short cadence | Missed cadence | 4 | 5 | 2 | 40 | Constraint |
| C20 | Poisoning × no plausibility check | Policy damage | 7 | 4 | 6 | 168 | Plausibility filter |

### 8.3 Top RPN items

| Rank | ID | RPN | Status |
|---|---|---|---|
| 1 | F08 Sim-to-real gap | 252 | Open; real-data validation |
| 2 | F10 / C10 Biased advantage | 252 | Fixed (HP-race) |
| 3 | F04 Feature bugs | 245 | Fixed (v2) |
| 4 | C01 Movement × attribution | 216 | Mitigated (A*) |
| 5 | F23 Silent model updates | 210 | Future |
| 6 | F05 UE5 axes/units | 192 | Open (Task 11) |
| 7 | F21 Prompt injection | 192 | Future |
| 8 | F09 / C09 Idle reward hacking | 180 | Mitigated (match metric) |
| 9 | F25 Harness dominance | 180 | Future |
| 10 | C15 Wrong warm start | 180 | Open |

---

## 9. AI Concept Map

Status: **Used** (in code now), **Planned** (capstone plan), **Future** (follow-up), **N/A**.

| Category | Concept | Where it applies | Status |
|---|---|---|---|
| Foundations | Supervised / unsupervised / self-supervised learning | Archetype calibration (supervised centroids) | Used |
| Foundations | Bias-variance, overfitting, regularization | LinUCB λ prior, archetype weights | Used |
| Foundations | Cross-validation / held-out evaluation | Disjoint calibration and evaluation seeds | Used |
| Foundations | Feature engineering, normalization | Features v2, z-scores | Used |
| Foundations | Embeddings, cosine/L2 similarity | v1 vector DB; future RAG | Planned |
| Foundations | PCA/UMAP, k-means/GMM/DBSCAN | Reproducible k-means for the report | Planned |
| Foundations | Anomaly detection | Telemetry plausibility | Planned |
| Deep learning | MLP, CNN, RNN/GRU/LSTM, transformers, attention | Next-action model, LLM | Future / Planned |
| Deep learning | Tokenization, positional encoding, mixture of experts | LLM internals | N/A |
| Deep learning | Quantization (GGUF, Q4_K_M), distillation, pruning | Local Qwen | Planned |
| LLM training | Pretraining, instruction tuning, RLHF, DPO, GRPO, LoRA/QLoRA | Fine-tuning experiments | Future |
| LLM inference | Context window, KV/prefix cache, prefill vs decode | Prompt layout, latency | Planned |
| LLM inference | Temperature, top-k/top-p/min-p, logit bias, logprobs | Decoding control | Planned |
| LLM inference | Constrained decoding, grammars, structured output, tool calling | JSON-schema orders | Planned |
| Prompting | Zero/few-shot, dynamic few-shot, chain of thought, self-consistency | Commander prompt | Planned / Future |
| Prompting | ReAct, Self-Ask, Tree of Thoughts, Reflexion | Reflection loop | Future |
| Retrieval | Dense, sparse/BM25, hybrid, RRF, reranking | Similar past windows | Planned |
| Agent systems | Planner-executor, multi-agent, routers/cascades | Game agent | Future |
| Serving | Speculative decoding, continuous batching, llama.cpp/vLLM | LLM worker | Planned / Future |
| LLM risks | Hallucination, prompt injection, jailbreaks, contamination | Validator, data delimiting | Planned |
| Evaluation | HELM, FLASK, LLM-as-judge | Benchmark | Future |
| Vision | Thresholds, contours, template matching, optical flow, OCR | Pixel mode | Future |
| Vision | YOLO, SORT/ByteTrack, SAM, VLMs, saliency/foveation | Pixel mode | Future |
| RL foundations | MDP, POMDP, reward shaping, credit assignment, exploration | Flow reward, windows | Used |
| Bandits | ε-greedy, UCB1 | Legacy baseline | Used |
| Bandits | LinUCB, discounted LinUCB, softmax selection | Core policy | Used |
| Bandits | Thompson sampling, GP-UCB, non-stationary bandits | Variants | Future |
| Deep RL | Q-learning, DQN, policy gradient, PPO, actor-critic, SAC | Per-bot RL, PPO variant | Future |
| Learning from data | Imitation, behavior cloning, DAgger, inverse RL, offline RL | Human data | Future |
| Off-policy evaluation | IPS, SNIPS, doubly robust | Report section 8 | Used (IPS/SNIPS) |
| Training regimes | Self-play, curriculum, sim-to-real, world models, options | Sim pretraining | Used (sim pretraining) |
| Search and planning | BFS, Dijkstra, A*, JPS, Theta*, HPA*, D* Lite | Movement | Used (BFS, A*) |
| Search and planning | Flow fields, potential fields, MCTS, minimax | Variants | Future |
| Game AI | GOAP, HTN, behavior trees, FSMs, utility AI, influence maps | Per-bot logic; UE5 BT | Used (FSM-like plans) / Future |
| Game AI | Steering, boids, RVO/ORCA, formations, squad tactics | Bots | Used (Reynolds, formations) |
| Game AI | Dynamic difficulty/flow, player modeling, procedural generation | Core system | Used |
| Game AI | Director AI, human-likeness, opponent modeling | Event Director, profiles | Planned / Future |
| Game theory | Nash equilibria, mixed strategies, exploitability, replicator dynamics | Softmax plan mixing | Used (implicitly) |
| Swarm | ACO, PSO | Route heatmap | Future |
| Time series | EMA, HMM, CUSUM, BOCPD, Kalman filter | Session EMA; change detection | Used (EMA) / Future |
| Stochastic processes | Ornstein–Uhlenbeck, Lévy flights | Motion noise, search | Future |
| Behavior | Keystroke dynamics, Shannon entropy | Features v2 | Used |
| Statistics | Hypothesis tests, CIs, power, Bonferroni/Holm | Report | Used |
| Design of experiments | Factorial, fractional factorial, covering arrays, Latin hypercube | Screening | Used (covering arrays) |
| Optimization | Bayesian optimization, Hyperband / successive halving | Staged search | Used (successive halving) |
| Statistics | A/B testing, bootstrap | Paired bootstrap | Used |
| Interpretability | SHAP, surrogate models | Interaction analysis | Future (additive deviation used now) |
| Systems / MLOps | FAISS flat/IVF/PQ/HNSW | Vector retrieval | Planned |
| Systems / MLOps | Model serving, batching, caching, observability | Server v2 | Planned |
| Systems / MLOps | Model/data versioning, reproducibility, CI | Code hash, seeds, policy versions | Used |
| Networking | WebSocket, QUIC/WebTransport, gRPC, serialization | Protocol v1 | Planned |
| Networking | Tick rate, client prediction, lag compensation, rollback netcode | Multiplayer | Future |
| Networking | DPDK, io_uring | Not the bottleneck | N/A |
| Networking | Backpressure, rate limiting, circuit breakers | Server | Planned |
| Security | AuthN/AuthZ, HMAC tokens, eval/SQL injection, fuzzing, DoS | Server v2 | Planned |
| Security | Data poisoning, adversarial examples, prompt injection | Integrity defenses | Planned |
| Safety / ethics | Privacy, consent, anti-cheat misuse, specification gaming, reward hacking | Consent flow; idle-reward finding | Used (reward hacking measured) / Planned |
| HCI / psychology | Flow theory, prospect theory, tilt, reaction time, Fitts's law, attention | Flow band, features | Used (flow, reaction time) |

---

## 10. How Results Replace Priors

`python -m tools.experiments.report` regenerates `docs/report/simulation_results.md` from `data/experiments.db`. For every approach that was run, the measured effect and its confidence interval replace the prior in this document. Two findings from the first run changed the design before the main program ran:

1. The original damage-share advantage made an even fight score about 0.75, so the 0.40–0.50 band was almost unreachable (about 1% of matches). It was replaced by an HP-race advantage (F10/C10).
2. With idle windows rewarded at 0.5, the best fixed plan was the one that avoided the player most (ZONE_DENIAL had 62% idle windows). The primary metric became match-level flow, which cannot be gamed by avoiding fights, and idle reward became a screening factor (F09/C09).

### 10.1 Measured results (program finished 2026-10-23, 226,080 simulated matches)

All numbers are match flow (primary metric, 0 to 1) against scripted simulated players, with 95% intervals over careers. Source: `docs/report/simulation_results.md`. Confirmation used 100 careers per cell (3,000 matches) on held-out seeds 300000+, with baselines matched on bot movement and decision window.

| Approach or pair (prior in this document) | Measured result | Verdict |
|---|---|---|
| Learned LinUCB vs designer counter table | +0.088 [A*, 20 s windows], +0.070 [BFS, 10 s], +0.052 [BFS, 20 s]; Holm p < 0.001 in all three | Confirmed |
| Learned LinUCB vs uniform random plan | +0.027 with A* (Holm p < 0.001); +0.015 and +0.011 with BFS (Holm p 0.30 and 0.37) | Confirmed only with A* movement |
| Learned LinUCB vs legacy `meta_controller` port | +0.026 with A* (p < 0.001); +0.019 with BFS/20 s (p 0.026); +0.014 with BFS/10 s (p 0.30) | Mostly confirmed |
| Tuned LinUCB finalists vs the default configuration (policy_v001 warm start, alpha 0.5, lambda 1, gamma 0.995, tau 0.1) | −0.005, −0.009, −0.008 (all n.s.). Round-2 leaders lost 0.001–0.003 on fresh seeds | No tuned setting beats the default; it stays deployed |
| Designer counter table (prior: designer knowledge is a good warm start) | Designer's counter matches the measured best fixed plan for 0 of 6 archetypes; the designer policy is the worst cell in every environment | Refuted |
| A* × Reynolds (prior 70% synergy) | Removes stuck bots (0.001 vs 0.239 for straight-line movement), but bots get weaker: player advantage about 0.54 vs 0.46 with BFS (LinUCB cells), match flow 0.668 vs 0.742 (all policies) | Path quality confirmed; difficulty effect unforeseen |
| Bot movement as a factor | Largest single effect: BFS 0.742 > A* 0.668 > straight 0.628 (all policies pooled). Mostly a difficulty shift: BFS bots already put the HP race inside the band | New finding |
| Asymmetric reward × LinUCB (prior 40% synergy) | LinUCB grid cells: asymmetric 0.768–0.770 vs linear 0.761–0.769 (BFS), 0.704–0.707 vs 0.701–0.704 (A*); intervals overlap | Not detected |
| Discounted LinUCB (gamma 0.995 vs 1.0) | 0.768–0.769 vs 0.761–0.770 (BFS); 0.701–0.704 vs 0.704–0.707 (A*) | No difference |
| Reading the player (context: full vs behavior vs battlefield) | The best finalist used battlefield context only (no player features): 0.760 vs 0.757 (behavior) vs 0.766 (full, default) at BFS/10 s. These cells also differ in other settings | No evidence that player features help in this simulator |
| Archetype labeling (session EMA) | Accuracy 0.870 (LONG_RANGE) to 0.997 (PANICKER) | Confirmed (target 0.80) |
| Counters per archetype (does the policy learn them?) | Plan-choice entropy 0.98–1.00 for learned policies (1.0 = uniform) vs 0.77 for the oracle; most-chosen share per archetype 0.15–0.23 | Not learned within a 30-match career |
| Decision window 10 s vs 20 s | LinUCB with BFS: +0.015 [+0.002, +0.029], raw p 0.027 (exploratory); A* at 10 s not tested | Weak evidence for 10 s with BFS |
| Headroom (oracle with true archetype and skill) | Oracle − LinUCB: 0.053 with A*, 0.004 with BFS/10 s | Large headroom only with A* |
| DSL × grammar (prior 60% synergy); temperature × no grammar (prior 5%) | Per-request roster grammar: 60/60 valid orders; generic JSON grammar 33/60; free decoding 29/60 (Qwen2.5-1.5B Q4, `docs/report/llm_bench.md`) | Confirmed |
| Latest-only × cadence (prior 60% synergy) | 6 real-time clients: 76/76 completed requests valid, 12 dropped as stale, p50 2.0 s, p95 4.1 s, 0 errors (`docs/report/server_load_test.md`) | Confirmed |

**What this means for the design.**

- The learned policy is better than the hand-written counter table everywhere, and better than random plan choice when the bots use A*-like movement (the closest match to UE5 NavMesh).
- With the game's BFS movement, plan choice matters little: random plan choice is only 0.020–0.025 below the oracle, so the learned policy cannot show much.
- Within a 30-match career the policy spreads its choices almost evenly over the 8 plans. Its gain over the designer comes from not committing to the designer's wrong counters, not from sharp per-archetype counters. Faster concentration (less exploration, a warm start fitted to the client's movement, or pooling across players on the server) is the main open item; see `docs/simulator.md`.
- None of this has been checked with human players yet.

---

## 11. Open Decisions

1. Which untested families to run after the capstone, in what order.
2. Whether to approve allpairspy or keep the in-repo greedy generator.
3. Ethics approval for real-data validation of the simulation findings.

---

## Appendix A: Covering-Array Sizing

For factors with level counts n1 ≥ n2 ≥ ..., any pairwise covering array needs at least n1 × n2 rows. Greedy AETG-style generators typically reach 1.1–1.6× that bound. `tools/experiments/covering.py` implements the greedy generator without new dependencies; for the implemented 11-factor subset (largest counts 6 and 4) it produced 29 rows against a bound of 24, covering all 584 level pairs (the full grid has 314,928 combinations). An earlier 10-factor version without the idle-reward factor needed 27 rows for 516 pairs.

## Appendix B: FMEA Scales

| Score | Severity | Occurrence | Detection |
|---|---|---|---|
| 1 | No effect | Practically never | Certain to be caught |
| 3 | Minor annoyance | Rare | Caught by tests |
| 5 | Degraded feature | Occasional | Caught in review or monitoring |
| 7 | Major feature broken | Frequent | Only caught by targeted analysis |
| 9 | Safety, security or data breach | Very frequent | Hard to detect |
| 10 | Catastrophic, legal | Almost certain | Undetectable before harm |

## Appendix C: Additional References

Verify citation details before formal submission.

- Kuhn, D. R., Kacker, R., Lei, Y. (2013). Introduction to Combinatorial Testing.
- Cohen, D. et al. (1997). The AETG System: An Approach to Testing Based on Combinatorial Design.
- IEC 60812 (2018). Failure modes and effects analysis (FMEA and FMECA).
- Lundberg, S., Lee, S.-I. (2017). A Unified Approach to Interpreting Model Predictions (SHAP).
- Li, L. et al. (2018). Hyperband. Jamieson, K., Talwalkar, A. (2016). Non-stochastic Best Arm Identification and Hyperparameter Optimization (successive halving).
- Holm, S. (1979). A Simple Sequentially Rejective Multiple Test Procedure.
- Amodei, D. et al. (2016). Concrete Problems in AI Safety (reward hacking).
