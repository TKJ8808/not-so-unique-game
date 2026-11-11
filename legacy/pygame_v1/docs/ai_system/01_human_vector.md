# 01 — Human Behavior Vector (30D Embedding)

> **Status (2026-10-23):** describes the original game's `player_model.py`. The brain does not use this vector; it uses features v2 (`brain/features.py`, 22 behaviour features with formulas). An audit of the 5,142 stored vectors found that 11 of the 30 dimensions carry no or almost no information (duplicates, a complement, near-constants): `docs/report/vector_store_audit.md`.

## Overview

The **PlayerModel** (`player_model.py`) computes a 30-dimensional floating-point vector every frame that captures the player's real-time behavioral fingerprint. This vector is the foundation of the entire AI pipeline — it feeds the VectorDB, the RAG retriever, and ultimately the Qwen LLM Commander.

Each dimension is normalized to **[0.0, 1.0]** and smoothed using a dual-layer **Exponential Moving Average (EMA)**:
- **Short-term EMA** (α=0.15): Reacts to the last ~7 frames
- **Long-term EMA** (α=0.02): Smooths over ~50 frames
- **Final embedding** = 0.7 × short_term + 0.3 × long_term

---

## Source File

**Path:** `c:\Users\jaint\Desktop\game\player_model.py`

**Key Methods:**
| Method | Returns | Used By |
|---|---|---|
| `update(...)` | void | `main.py` (every frame) |
| `get_30d_vector()` | `List[float]` (30 elements) | `vector_db.evaluate_change_and_commit()` |
| `get_vector()` | Same as `get_30d_vector()` | `rag_retriever.retrieve()` |
| `get_embedding()` | `Dict[str, float]` with aliases | `meta_controller`, `arena.adapt_layout()` |

---

## Dimension-by-Dimension Breakdown

### Movement Features (Dimensions 0–3)

| Dim | Name | Formula | What It Measures |
|---|---|---|---|
| 0 | `movement_speed_mean` | `mean(speed_buffer) / 300.0` | Average movement speed over last 60 frames. High = fast player. |
| 1 | `movement_speed_std` | `std(speed_buffer) / 100.0` | Speed consistency. High = erratic start-stop movement. |
| 2 | `acceleration_mean` | `current_speed / 250.0` if moving, else 0 | Instantaneous acceleration proxy. |
| 3 | `direction_change_rate` | `movement_variance / 1.5` | How often player changes direction. High = dodging/evasive. |

**Tactical Interpretation:**
- Dim 0 HIGH + Dim 3 HIGH = Player is dodging and rushing (aggressive evasion)
- Dim 0 LOW + Dim 3 LOW = Player is camping or stationary
- Dim 1 HIGH = Player alternates between sprinting and stopping (tactical pauses)

### Aim Features (Dimensions 4–7)

| Dim | Name | Formula | What It Measures |
|---|---|---|---|
| 4 | `aim_accuracy` | `telemetry.accuracy` (shots_hit / shots_fired) | Overall hit rate. |
| 5 | `aim_error_std` | `std(mouse_delta_magnitude) / 50.0` | Mouse jitter / aim stability. High = shaky aim. |
| 6 | `shots_per_second` | `1.0` if shooting this frame, else `0.0` | Binary firing indicator. |
| 7 | `hit_ratio` | ⚠️ **DUPLICATE of dim 4** | Same as `aim_accuracy`. Wasted dimension. |

**Tactical Interpretation:**
- Dim 4 HIGH + Dim 5 LOW = Skilled precise aimer (dangerous)
- Dim 4 LOW + Dim 5 HIGH = Spray-and-pray style
- Dim 6 = 1.0 only when actively firing; smoothed by EMA into continuous value

**Flaw:** Dim 7 is an exact copy of dim 4. Should be replaced with `headshot_ratio` or `burst_length`.

### Reaction Features (Dimensions 8–9)

| Dim | Name | Formula | What It Measures |
|---|---|---|---|
| 8 | `reaction_time_mean` | `mean(reaction_buffer) / 1000.0` | Average response time to threats (ms). |
| 9 | `reaction_time_std` | `std(reaction_buffer) / 500.0` | Reaction consistency. Low = robot-like precision. |

**Tactical Interpretation:**
- Dim 8 LOW + Dim 9 LOW = Very fast, very consistent reactions (high skill or possible bot)
- Dim 8 HIGH + Dim 9 HIGH = Slow and inconsistent (new or distracted player)
- Dim 8 LOW + Dim 9 HIGH = Bursts of fast reactions with lapses (fatiguing player)

### Input Features (Dimensions 10–16)

| Dim | Name | Formula | What It Measures |
|---|---|---|---|
| 10 | `key_press_rate` | `APM / 400.0` | Actions per minute normalized. |
| 11 | `key_hold_duration` | ⚠️ **HARDCODED 0.2** | Always 0.2. Wasted dimension. |
| 12 | `inter_key_interval` | `avg_iki / 1000.0` | Time between keystrokes. |
| 13 | `input_burstiness` | `telemetry.burstiness` | How clustered inputs are. High = panic clicking. |
| 14 | `input_entropy` | `telemetry.action_entropy` | Randomness of action sequences. High = unpredictable. |
| 15 | `random_input_rate` | `telemetry.random_input_rate` | Fraction of inputs that seem random. |
| 16 | `non_task_input_rate` | `telemetry.non_task_input_rate` | Inputs not related to gameplay. Stress/frustration proxy. |

**Tactical Interpretation:**
- Dim 10 HIGH + Dim 13 HIGH = Panic mode (player is stressed, overwhelmed)
- Dim 14 HIGH = Unpredictable player (harder for bots to anticipate)
- Dim 16 HIGH = Player is distracted or frustrated (pressing wrong keys)

**Flaw:** Dim 11 is hardcoded to 0.2 — never actually measures key hold duration.

### Behavioral Features (Dimensions 17–24)

| Dim | Name | Formula | What It Measures |
|---|---|---|---|
| 17 | `movement_entropy` | ⚠️ **DUPLICATE of dim 3** | Same as `direction_change_rate`. |
| 18 | `action_sequence_entropy` | ⚠️ **DUPLICATE of dim 14** | Same as `input_entropy`. |
| 19 | `dodge_frequency` | `movement_variance / 1.2` | How often player performs evasive maneuvers. |
| 20 | `retreat_frequency` | `(1 - health_ratio) * dist_norm` | Tendency to retreat when wounded. |
| 21 | `cover_usage` | `1.0 - dist_norm` | How close player stays to bots (inverse of distance). |
| 22 | `exploration_rate` | `speed_mean / 200.0` | How much of the map the player covers. |
| 23 | `risk_score` | `(1 - health_ratio) * is_moving` | Fighting while wounded = high risk. |
| 24 | `aggression_score` | `0.4*APM + 0.4*shooting + 0.2*closeness` | Composite aggression metric. |

**Tactical Interpretation:**
- Dim 24 HIGH + Dim 20 LOW = Pure aggressor (never retreats, always fights)
- Dim 20 HIGH + Dim 21 HIGH = Defensive player (retreats to cover when hurt)
- Dim 23 HIGH = Risk-taker (fights even with low HP)
- Dim 19 HIGH + Dim 0 HIGH = Evasive rusher (hard to hit, keeps advancing)

**Flaws:** Dims 17 and 18 are exact duplicates.

### Strategic Features (Dimensions 25–29)

| Dim | Name | Formula | What It Measures |
|---|---|---|---|
| 25 | `objective_focus` | `0.8` if shooting, `0.4` if not | ⚠️ Binary, low resolution. |
| 26 | `resource_conservation` | `1.0 - shooting` | ⚠️ Inverse of dim 6 (redundant). |
| 27 | `recent_success_rate` | `kills / (kills + deaths)` | Win/loss ratio this round. |
| 28 | `recent_failure_rate` | `deaths / (kills + deaths)` | Complement of dim 27. |
| 29 | `behavioral_change_rate` | ⚠️ **HARDCODED 0.1**, overwritten by VectorDB | Rate of behavioral shift. |

**Tactical Interpretation:**
- Dim 27 HIGH = Player is dominating (bots need to adapt harder)
- Dim 28 HIGH = Player is struggling (bots could ease off for engagement)
- Dim 29 is computed by VectorDB's L2 drift detector, not PlayerModel

---

## How the Vector Flows Through the System

```
                    PlayerModel.update() (every frame)
                              │
                    ┌─────────▼──────────┐
                    │  30D float vector   │
                    └────────┬────┬───────┘
                             │    │
              ┌──────────────▼┐   │
              │ VectorDB       │   │
              │ L2 drift check │   │
              │ FAISS indexing │   │
              │ Disk persist   │   │
              └───────────────┘   │
                                  │
                    ┌─────────────▼──────────────┐
                    │ RAG Retriever (every 5s)    │
                    │ FAISS cosine KNN on vector  │
                    │ + TacticalDB condition eval │
                    └─────────────┬──────────────┘
                                  │
                    ┌─────────────▼──────────────┐
                    │ Context Builder              │
                    │ Embeds raw vector in prompt  │
                    │ as "human_behavior_vector"   │
                    └─────────────┬──────────────┘
                                  │
                    ┌─────────────▼──────────────┐
                    │ Qwen LLM                     │
                    │ Receives raw floats          │
                    │ (cannot interpret them)       │
                    └──────────────────────────────┘
```

---

## Flaw Summary

| # | Flaw | Dimension(s) | Impact |
|---|---|---|---|
| 1 | `hit_ratio` is exact duplicate of `aim_accuracy` | 4, 7 | Wasted dimension |
| 2 | `movement_entropy` is duplicate of `direction_change_rate` | 3, 17 | Wasted dimension |
| 3 | `action_sequence_entropy` is duplicate of `input_entropy` | 14, 18 | Wasted dimension |
| 4 | `key_hold_duration` hardcoded to 0.2 | 11 | Zero signal |
| 5 | `objective_focus` is binary (0.4 or 0.8 only) | 25 | No gradient |
| 6 | `resource_conservation` = 1 - `shots_per_second` | 26 | Redundant |
| 7 | Raw floats sent to Qwen — model can't interpret them | all | LLM useless |

---

*Next: [02_vector_db_faiss.md](02_vector_db_faiss.md) — How vectors are stored, indexed, and searched*
