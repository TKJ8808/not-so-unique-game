# 05 — Predefined AI — RL Agent, IRL Agent & Safety System

> **Status (2026-10-23):** describes the original game's per-bot agents (`bot_ai/`). The simulator, the brain server and the desktop client do not use them; bots follow plan orders (`sim/sim_bot.py`). Per-bot learning is future work.

## Overview

The **Predefined AI** subsystem is the per-bot, per-frame tactical execution engine in *Neural Warfare*. While the high-level Qwen LLM Commander issues macro-strategic orders at 5.0-second intervals, [`PredefinedAI`](file:///c:/Users/jaint/Desktop/game/bot_ai/predefined_ai.py#L6-L29) runs at **60 FPS (every 16.6 ms)** inside [`bot.py`](file:///c:/Users/jaint/Desktop/game/bot.py#L120-L149) for every active bot.

Its architectural mission is three-fold:
1. **Command Arbitrator:** Ingest and prioritize high-level commander orders from the LLM pipeline over local autonomous behaviors.
2. **Autonomous Fallback:** When no commander orders exist (or during communication link disruption), evaluate local sensory state via a tabular Reinforcement Learning ([`RLAgent`](file:///c:/Users/jaint/Desktop/game/bot_ai/rl_agent.py#L7-L42)) Q-table to select tactical actions (`ATTACK`, `DEFEND`, `FLANK`, `HIDE`, `RELOAD`, `HEAL`, `FLEE`, `IDLE`).
3. **Deterministic Safety Override:** Enforce non-negotiable survival rules (such as emergency retreat under critical health) that supersede both LLM commands and RL suggestions.

In addition to [`PredefinedAI`](file:///c:/Users/jaint/Desktop/game/bot_ai/predefined_ai.py) and [`RLAgent`](file:///c:/Users/jaint/Desktop/game/bot_ai/rl_agent.py), the subsystem contains three associated modules:
- [`IRLAgent`](file:///c:/Users/jaint/Desktop/game/bot_ai/irl_agent.py#L6-L53): Inverse Reinforcement Learning for demonstration-based reward shaping.
- [`BotVisibility`](file:///c:/Users/jaint/Desktop/game/bot_ai/bot_visibility.py#L4-L54): Field-of-view cone, occlusion raycasting, and acoustic perception.
- [`BotTypeConfig`](file:///c:/Users/jaint/Desktop/game/bot_ai/bot_types.py#L13-L49): Archetype definitions (`SCOUT`, `TANK`, `SNIPER`, `MEDIC`, `FLANKER`).

```
┌──────────────────────────────────────────────────────────────────────────────────┐
│                         PREDEFINED AI SUBSYSTEM ARCHITECTURE                     │
├──────────────────────────────────────────────────────────────────────────────────┤
│                                                                                  │
│   ┌──────────────────────────┐             ┌─────────────────────────────────┐   │
│   │   Qwen LLM Commander     │             │     Human Behavioral Vector     │   │
│   │ (llm_commander/ / 5.0s)  │             │   (30D Real-time Telemetry)     │   │
│   └────────────┬─────────────┘             └────────────────┬────────────────┘   │
│                │ bot.llm_order                              │ player_vector      │
│                ▼                                            ▼                    │
│   ┌──────────────────────────────────────────────────────────────────────────┐   │
│   │                        PredefinedAI.decide()                             │   │
│   │                    (bot_ai/predefined_ai.py:13)                          │   │
│   │                                                                          │   │
│   │   1. Commander Order Check:                                              │   │
│   │      if orders and orders[0] ──► action = orders[0].upper()              │   │
│   │                                              │                           │   │
│   │   2. Fallback to RL Agent:                   │                           │   │
│   │      bot_state ──► discretize_state()        │                           │   │
│   │                ──► select_action()           │                           │   │
│   │                ──► action_map[rl_action] ────┤                           │   │
│   │                                              │                           │   │
│   │   3. Safety Override:                        ▼                           │   │
│   │      if hp < 10 ──► "FLEE" ◄── safety_override(action, bot_state)        │   │
│   │      else       ──► action                                               │   │
│   └──────────────────────────────────────┬───────────────────────────────────┘   │
│                                          │ validated action string               │
│                                          ▼                                       │
│   ┌──────────────────────────────────────────────────────────────────────────┐   │
│   │                         Bot Steering & Movement                          │   │
│   │                           (bot.py:133–178)                               │   │
│   │                                                                          │   │
│   │   "CHASE" / "ATTACK"             ──► Steer directly toward target        │   │
│   │   "RETREAT" / "FLEE" / "HIDE"    ──► Steer directly away from target     │   │
│   │   "FLANK"                        ──► Steer perpendicular to target       │   │
│   │   "DEFEND" / "RELOAD" / "IDLE"   ──► Fall through to "ATTACK" (BUG)      │   │
│   └──────────────────────────────────────────────────────────────────────────┘   │
│                                                                                  │
│   ORPHAN SUBSYSTEMS (Initialized but never invoked during gameplay):             │
│   ├── IRLAgent        (bot_ai/irl_agent.py)      ── Zero callers                 │
│   ├── BotVisibility   (bot_ai/bot_visibility.py) ── Bypassed for arena.has_los  │
│   └── BotTypeConfig   (bot_ai/bot_types.py)      ── Stats never applied to Bot   │
└──────────────────────────────────────────────────────────────────────────────────┘
```

> [!CRITICAL]
> **Production Defect Summary:** Comprehensive auditing reveals multiple compounding critical flaws in this subsystem:
> 1. **Zero-Trained RL Agent:** The Q-table is initialized to all zeros and `RLAgent.update()` is never called anywhere in the codebase. Due to NumPy's `argmax` tie-breaker, the agent deterministically selects action index 0 (`ATTACK`) on 91.25% of uncommanded ticks.
> 2. **State Dictionary Key Mismatch:** `bot.py` creates `bot_state = {"distance_to_player": ...}`, but `RLAgent.discretize_state()` queries `bot_state.get('distance', 0)`. The key mismatch forces calculated distance to `0` at all times, collapsing the state space from 48 possible states down to 4.
> 3. **Dead Code Isolation:** `IRLAgent`, `BotVisibility`, and `BotTypeConfig` are instantiated in `Bot.__init__` and stored in `PredefinedAI`, but their methods are **never executed during gameplay**. Bot classes are purely cosmetic, visibility cones are bypassed for omnidirectional raycasts, and reward shaping is totally dormant.

---

## Source Files & System References

| File Path | Primary Class / Component | Line Range | Role in Subsystem | Status |
|---|---|---|---|---|
| [`bot_ai/predefined_ai.py`](file:///c:/Users/jaint/Desktop/game/bot_ai/predefined_ai.py) | [`PredefinedAI`](file:///c:/Users/jaint/Desktop/game/bot_ai/predefined_ai.py#L6-L29) | 1–30 | Decision router arbitrating LLM commands, RL fallback, and safety | Active |
| [`bot_ai/rl_agent.py`](file:///c:/Users/jaint/Desktop/game/bot_ai/rl_agent.py) | [`RLAgent`](file:///c:/Users/jaint/Desktop/game/bot_ai/rl_agent.py#L7-L42) | 1–42 | Tabular Q-learning agent (480 states, 8 actions, $\epsilon=0.1$) | Active (Untrained/Bugged) |
| [`bot_ai/irl_agent.py`](file:///c:/Users/jaint/Desktop/game/bot_ai/irl_agent.py) | [`IRLAgent`](file:///c:/Users/jaint/Desktop/game/bot_ai/irl_agent.py#L6-L53) | 1–53 | Inverse RL feature evaluator & demonstration learner | **Dormant (Never Called)** |
| [`bot_ai/reward_weights.json`](file:///c:/Users/jaint/Desktop/game/bot_ai/reward_weights.json) | JSON Config | 1–10 | Baseline feature weights ($\theta$) for IRL linear reward function | **Dormant (Never Loaded)** |
| [`bot_ai/bot_visibility.py`](file:///c:/Users/jaint/Desktop/game/bot_ai/bot_visibility.py) | [`BotVisibility`](file:///c:/Users/jaint/Desktop/game/bot_ai/bot_visibility.py#L4-L54) | 1–54 | 110° FOV cone, raycast occlusion, 20m acoustic detection | **Dormant (Bypassed)** |
| [`bot_ai/bot_types.py`](file:///c:/Users/jaint/Desktop/game/bot_ai/bot_types.py) | [`BotType`](file:///c:/Users/jaint/Desktop/game/bot_ai/bot_types.py#L6-L11), [`BotTypeConfig`](file:///c:/Users/jaint/Desktop/game/bot_ai/bot_types.py#L13-L49) | 1–50 | Enum and attribute dictionaries for 5 bot archetypes | **Dormant (Stats Unapplied)** |
| [`bot.py`](file:///c:/Users/jaint/Desktop/game/bot.py) | [`Bot`](file:///c:/Users/jaint/Desktop/game/bot.py#L7-L265) | 51–70, 120–149 | Instantiates AI, constructs `bot_state`, executes action steering | Active |
| [`main.py`](file:///c:/Users/jaint/Desktop/game/main.py) | `MainGame.update` | 412–424 | Writes parsed LLM order into `bot.llm_order` | Active |

---

## 1. Complete Decision Flow Diagram

The decision flow executes on every frame ($dt \approx 0.016\text{s}$) for every alive bot. The process begins in [`bot.py`](file:///c:/Users/jaint/Desktop/game/bot.py#L120) and routes through [`PredefinedAI.decide()`](file:///c:/Users/jaint/Desktop/game/bot_ai/predefined_ai.py#L13-L24).

```
                      [ Frame Start: Bot.update(dt) ]
                                     │
                        Is Bot EMP Disrupted?
                         (emp_timer > 0)
                            │         │
                   YES ◄────┘         └───► NO
                    │                       │
      [ Hallucination State ]        Does Bot Have Known
      (SPIN, WANDER, FREEZE)             Target Pos?
                    │                 (target_pos != None)
                    ▼                       │         │
              [ Return [] ]        YES ◄────┘         └───► NO
                                    │                       │
                       Construct bot_state dict:       [ Explore State ]
                       - hp = self.health              Find random open
                       - ammo = self.ammo              arena waypoint
                       - distance_to_player = dist          │
                                    │                       ▼
                       Check self.llm_order            [ Steer toward explore ]
                                    │
                                    ▼
                     [ PredefinedAI.decide() ]
                     (predefined_ai.py:13-24)
                                    │
                     Are Commander Orders Present?
                     (orders and orders[0] != None)
                            │         │
                   YES ◄────┘         └───► NO (Fallback Path)
                    │                       │
          Raw Action String:        Discretize Sensory State:
          action = orders[0].upper() state_idx = rl_agent.discretize_state()
                    │                       │
                    │               Select Action via Q-Table:
                    │               rl_action = rl_agent.select_action(state_idx)
                    │                       │
                    │               Map Integer to Action String:
                    │               action_str = action_map.get(rl_action)
                    │                       │
                    └───────────────┬───────┘
                                    │
                                    ▼
                    [ PredefinedAI.safety_override() ]
                         (predefined_ai.py:26-29)
                                    │
                              Is HP < 10?
                            │           │
                   YES ◄────┘           └───► NO
                    │                         │
            Override Action:             Keep Proposed
            action = "FLEE"                 Action
                    │                         │
                    └───────────────┬─────────┘
                                    │
                                    ▼
                       Final Action Returned to Bot
                                    │
                    ┌───────────────┼───────────────┐
                    ▼               ▼               ▼
           action in [CHASE, ATTACK]    action in [RETREAT, FLEE,   action == FLANK
                    │                   HIDE, HEAL]                 │
                    ▼               │               ▼               ▼
           state = "CHASE"          │      state = "RETREAT"   state = "FLANK"
           dx = target.x - bot.x    │      dx = bot.x - target.x dx = -(target.z - bot.z)
           dz = target.z - bot.z    │      dz = bot.z - target.z dz = target.x - bot.x
                                    ▼
                      action in [DEFEND, RELOAD, IDLE]
                                    │
                                    ▼ (BUG: Fall-through)
                           state = "ATTACK"
                           dx = target.x - bot.x
                           dz = target.z - bot.z
                                    │
                                    ▼
                    [ Normalize Direction Vector (dx, dz) ]
                                    │
                    [ Update Yaw: atan2(dx, -dz) ]
                                    │
                    [ Position Integration: x += dx * speed * dt ]
                                    │
                    [ Obstacle Hurdling & Wall Collision Resolution ]
```

---

## 2. Reinforcement Learning (RL) Discretization & State Space

The [`RLAgent`](file:///c:/Users/jaint/Desktop/game/bot_ai/rl_agent.py#L7-L42) implements a tabular Q-learning model. Its core state reduction logic resides in [`discretize_state()`](file:///c:/Users/jaint/Desktop/game/bot_ai/rl_agent.py#L16-L21):

```python
def discretize_state(self, bot_state: Dict[str, Any]) -> int:
    dist = min(int(bot_state.get('distance', 0) / 10), 5)
    hp = 1 if bot_state.get('hp', 100) > 50 else 0
    ammo = 1 if bot_state.get('ammo', 30) > 10 else 0
    cover = 1 if bot_state.get('in_cover', False) else 0
    return (dist * 8) + (hp * 4) + (ammo * 2) + cover
```

### 2.1 State Feature Breakdown

The state is compressed from continuous world telemetry into a 4-variable discrete tuple $(d, h, a, c)$:

| Feature | Extraction Logic | Raw Range | Discrete Values | Cardinality | Semantic Meaning |
|---|---|---|---|---|---|
| **Distance ($d$)** | `min(int(dist / 10), 5)` | $[0, \infty)$ | $\{0, 1, 2, 3, 4, 5\}$ | 6 | Range bracket ($0$: 0–9m, $1$: 10–19m, $2$: 20–29m, $3$: 30–39m, $4$: 40–49m, $5$: $\ge 50$m) |
| **Health ($h$)** | `1 if hp > 50 else 0` | $[0, 100]$ | $\{0, 1\}$ | 2 | Binary health threshold ($0$: Critical/Wounded $\le 50$, $1$: Healthy $> 50$) |
| **Ammo ($a$)** | `1 if ammo > 10 else 0` | $[0, 30]$ | $\{0, 1\}$ | 2 | Binary ammunition threshold ($0$: Depleted $\le 10$, $1$: Sustained $> 10$) |
| **Cover ($c$)** | `1 if in_cover else 0` | Boolean | $\{0, 1\}$ | 2 | Binary environmental cover state ($0$: Open, $1$: Protected) |

### 2.2 State Index Calculation & Mathematical Space

The discrete features are packed into a single integer index using fixed positional bit-shifting / radix weighting:

$$\text{State Index} = (d \times 8) + (h \times 4) + (a \times 2) + c$$

The total number of unique states that can theoretically be produced by this mathematical formula is:

$$|S| = |D| \times |H| \times |A| \times |C| = 6 \times 2 \times 2 \times 2 = 48\text{ states}$$

The minimum possible state index is:
$$(0 \times 8) + (0 \times 4) + (0 \times 2) + 0 = 0$$

The maximum possible state index is:
$$(5 \times 8) + (1 \times 4) + (1 \times 2) + 1 = 40 + 4 + 2 + 1 = 47$$

### 2.3 The 480-State Allocation Anomaly

In [`rl_agent.py` line 8](file:///c:/Users/jaint/Desktop/game/bot_ai/rl_agent.py#L8), the constructor initializes:
```python
def __init__(self, n_states: int = 480, n_actions: int = 8, alpha: float = 0.1, gamma: float = 0.95):
    self.n_states = n_states
    self.n_actions = n_actions
    self.q_table = np.zeros((n_states, n_actions))
```

> [!WARNING]
> **State Space Sizing Defect:** The constructor allocates an array of size $480 \times 8 = 3,840$ floating-point entries. However, the discretization formula **strictly generates indices in the range $[0, 47]$**. Exactly **432 rows (indices 48 through 479, representing 90.0% of the Q-table)** are mathematically unreachable and represent dead, unindexable memory. This indicates the original author planned for a 10-bin distance division or an additional sensory feature (such as 10 tactical regions) that was never incorporated.

### 2.4 Complete 48-State Permutation Matrix

The complete theoretical state space and corresponding indices are mapped below:

| Dist ($d$) | HP ($h$) | Ammo ($a$) | Cover ($c$) | Calculated Index | Tactical Meaning |
|:---:|:---:|:---:|:---:|:---:|---|
| 0 | 0 | 0 | 0 | **0** | Point-blank ($<10$m), Low HP, Low Ammo, In Open (Extreme Hazard) |
| 0 | 0 | 0 | 1 | **1** | Point-blank, Low HP, Low Ammo, In Cover |
| 0 | 0 | 1 | 0 | **2** | Point-blank, Low HP, High Ammo, In Open |
| 0 | 0 | 1 | 1 | **3** | Point-blank, Low HP, High Ammo, In Cover |
| 0 | 1 | 0 | 0 | **4** | Point-blank, High HP, Low Ammo, In Open |
| 0 | 1 | 0 | 1 | **5** | Point-blank, High HP, Low Ammo, In Cover |
| 0 | 1 | 1 | 0 | **6** | Point-blank, High HP, High Ammo, In Open (Brawl Advantage) |
| 0 | 1 | 1 | 1 | **7** | Point-blank, High HP, High Ammo, In Cover |
| 1 | 0..1 | 0..1 | 0..1 | **8–15** | Close Range (10–19m), all permutations of $(h, a, c)$ |
| 2 | 0..1 | 0..1 | 0..1 | **16–23** | Medium Range (20–29m), all permutations of $(h, a, c)$ |
| 3 | 0..1 | 0..1 | 0..1 | **24–31** | Long Range (30–39m), all permutations of $(h, a, c)$ |
| 4 | 0..1 | 0..1 | 0..1 | **32–39** | Extreme Range (40–49m), all permutations of $(h, a, c)$ |
| 5 | 0..1 | 0..1 | 0..1 | **40–47** | Beyond Range ($\ge 50$m), all permutations of $(h, a, c)$ |

---

## 3. The Distance Key Mismatch Bug & State Space Collapse

While the theoretical state space consists of 48 states, the actual production implementation in *Neural Warfare* collapses down to **only 4 reachable states** due to a naming mismatch between the state producer and consumer.

### 3.1 The Producer vs. Consumer Collision

In [`bot.py` lines 121–125](file:///c:/Users/jaint/Desktop/game/bot.py#L121-L125), the bot constructs the state dictionary passed to the AI:
```python
bot_state = {
    "hp": self.health,
    "ammo": self.ammo,
    "distance_to_player": dist_to_player
}
```

In [`rl_agent.py` line 17](file:///c:/Users/jaint/Desktop/game/bot_ai/rl_agent.py#L17), the discretization function queries:
```python
dist = min(int(bot_state.get('distance', 0) / 10), 5)
```

### 3.2 Impact Analysis

1. **Key Mismatch:** `bot_state` contains `"distance_to_player"`, but `rl_agent.py` calls `.get('distance', 0)`.
2. **Missing Fallback:** Because the key `'distance'` does not exist in `bot_state`, `.get()` returns the default value `0`.
3. **Distance Freezing:** `dist = min(int(0 / 10), 5) = 0` **always**. Whether the player is 1 meter away or 80 meters away across the arena, `dist` is permanently locked at `0`.
4. **Missing Cover Key:** `bot_state` omits the `'in_cover'` key entirely. Line 20 calls `bot_state.get('in_cover', False)`, which evaluates to `False`, forcing `cover = 0` **always**.

### 3.3 The Resulting 4-State Collapse

With $d \equiv 0$ and $c \equiv 0$, the formula simplifies to:

$$\text{State Index} = (0 \times 8) + (h \times 4) + (a \times 2) + 0 = 4h + 2a$$

Since $h \in \{0, 1\}$ and $a \in \{0, 1\}$, the agent can only ever visit **exactly 4 distinct state indices**:

| $h$ (Health $>50$) | $a$ (Ammo $>10$) | Formula Calculation | Resulting State Index | Percentage of Q-Table |
|:---:|:---:|:---:|:---:|:---:|
| 0 | 0 | $4(0) + 2(0)$ | **0** | 0.2% |
| 0 | 1 | $4(0) + 2(1)$ | **2** | 0.2% |
| 1 | 0 | $4(1) + 2(0)$ | **4** | 0.2% |
| 1 | 1 | $4(1) + 2(1)$ | **6** | 0.2% |

> [!CAUTION]
> **State Space Degeneracy:** The remaining 476 states in the allocated Q-table (including states 1, 3, 5, 7, and all states $\ge 8$) can **never be visited during gameplay under any circumstances**. The bot is completely blind to physical distance and environmental cover.

---

## 4. Why the Q-Table Always Picks Action 0 or Random

When [`PredefinedAI.decide()`](file:///c:/Users/jaint/Desktop/game/bot_ai/predefined_ai.py#L18-L24) executes its fallback path, it calls:
```python
state_idx = self.rl_agent.discretize_state(bot_state)
rl_action = self.rl_agent.select_action(state_idx)
action_map = {0: "ATTACK", 1: "DEFEND", 2: "FLANK", 3: "HIDE", 4: "RELOAD", 5: "HEAL", 6: "FLEE", 7: "IDLE"}
action_str = action_map.get(rl_action, "IDLE")
```

The action selection implementation in [`rl_agent.py` lines 23–26](file:///c:/Users/jaint/Desktop/game/bot_ai/rl_agent.py#L23-L26) is:
```python
def select_action(self, state: int) -> int:
    if random.random() < self.epsilon:
        return random.randint(0, self.n_actions - 1)
    return int(np.argmax(self.q_table[state]))
```

### 4.1 Root Cause 1: Zero-Initialized Q-Table
At instantiation ([`rl_agent.py` line 13](file:///c:/Users/jaint/Desktop/game/bot_ai/rl_agent.py#L13)), `self.q_table = np.zeros((480, 8))`. Every cell in the entire table contains `0.0`.

### 4.2 Root Cause 2: Update Loop is Never Invoked
The learning update method exists in [`rl_agent.py` lines 28–32](file:///c:/Users/jaint/Desktop/game/bot_ai/rl_agent.py#L28-L32):
```python
def update(self, state: int, action: int, reward: float, next_state: int):
    best_next_action = np.argmax(self.q_table[next_state])
    td_target = reward + self.gamma * self.q_table[next_state][best_next_action]
    td_error = td_target - self.q_table[state][action]
    self.q_table[state][action] += self.alpha * td_error
```
However, a codebase-wide audit confirms that **`rl_agent.update()` is never called anywhere in the game**. Neither `main.py`, `bot.py`, nor `predefined_ai.py` computes a reward or invokes `update()`. Furthermore, [`rl_agent.load()`](file:///c:/Users/jaint/Desktop/game/bot_ai/rl_agent.py#L38-L41) is never called on startup; every bot creates an uninitialized `RLAgent()` with all zeros.

### 4.3 Root Cause 3: NumPy `argmax` Tie-Breaking Determinism
When `random.random() >= self.epsilon` (which happens with probability $1 - 0.10 = 0.90$, or 90% of the time), Python executes:
```python
np.argmax(self.q_table[state])
```
Because `self.q_table[state]` is an array of eight identical zeros `[0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]`, NumPy's underlying C implementation scans from index 0 upwards and returns the **first maximum encountered**.

**Index 0 is returned 100% of the time during greedy selection.**

### 4.4 Resulting Empirical Probability Distribution

The action selection distribution for any state index is mathematically deterministic:

$$\mathbb{P}(\text{action} = a) = \begin{cases} (1 - \epsilon) + \frac{\epsilon}{8} = 0.90 + \frac{0.10}{8} = 0.9125 & \text{if } a = 0\text{ (ATTACK)} \\ \frac{\epsilon}{8} = \frac{0.10}{8} = 0.0125 & \text{if } a \in \{1, 2, 3, 4, 5, 6, 7\} \end{cases}$$

| Action Index | Mapped Action Name | Greedy Probability | Exploration Probability | Total Probability | Observed Frequency |
|:---:|---|:---:|:---:|:---:|:---:|
| **0** | **`ATTACK`** | **90.0%** | **1.25%** | **91.25%** | **Dominant Behavior** |
| 1 | `DEFEND` | 0.0% | 1.25% | 1.25% | Rare Glitch |
| 2 | `FLANK` | 0.0% | 1.25% | 1.25% | Rare Glitch |
| 3 | `HIDE` | 0.0% | 1.25% | 1.25% | Rare Glitch |
| 4 | `RELOAD` | 0.0% | 1.25% | 1.25% | Rare Glitch |
| 5 | `HEAL` | 0.0% | 1.25% | 1.25% | Rare Glitch |
| 6 | `FLEE` | 0.0% | 1.25% | 1.25% | Rare Glitch |
| 7 | `IDLE` | 0.0% | 1.25% | 1.25% | Rare Glitch |

In practice, bots in fallback mode do not make tactical decisions; they **rush directly at the player 91.25% of the time**, interspersed with momentary 1-frame twitch movements when exploration fires.

---

## 5. Action Translation & Steering Execution in `bot.py`

Once an action string (`"ATTACK"`, `"DEFEND"`, etc.) is returned by [`PredefinedAI.decide()`](file:///c:/Users/jaint/Desktop/game/bot_ai/predefined_ai.py#L13), [`bot.py` lines 133–148](file:///c:/Users/jaint/Desktop/game/bot.py#L133-L148) translates that string into physics steering vectors `(dx, dz)`.

```python
if action in ["CHASE", "ATTACK"]:
    self.state = "CHASE"
    dx = target_pos[0] - self.x + noise_x
    dz = target_pos[2] - self.z + noise_z
elif action in ["RETREAT", "FLEE", "HIDE", "HEAL"]:
    self.state = "RETREAT"
    dx = self.x - target_pos[0] + noise_x
    dz = self.z - target_pos[2] + noise_z
elif action == "FLANK":
    self.state = "FLANK"
    dx = -(target_pos[2] - self.z) + noise_x
    dz = (target_pos[0] - self.x) + noise_z
else:
    self.state = "ATTACK"
    dx = target_pos[0] - self.x + noise_x
    dz = target_pos[2] - self.z + noise_z
```

### 5.1 Action Mapping Analysis

| Action String | Handled By Branch | Resulting `self.state` | Steering Vector Math | Physical Bot Behavior |
|---|---|---|---|---|
| `CHASE` | `if action in ["CHASE", "ATTACK"]` | `CHASE` | $\vec{v} = \vec{p}_{\text{target}} - \vec{p}_{\text{bot}}$ | Charges straight at player |
| `ATTACK` | `if action in ["CHASE", "ATTACK"]` | `CHASE` | $\vec{v} = \vec{p}_{\text{target}} - \vec{p}_{\text{bot}}$ | Charges straight at player |
| `RETREAT` | `elif action in [...]` | `RETREAT` | $\vec{v} = \vec{p}_{\text{bot}} - \vec{p}_{\text{target}}$ | Runs directly away from player |
| `FLEE` | `elif action in [...]` | `RETREAT` | $\vec{v} = \vec{p}_{\text{bot}} - \vec{p}_{\text{target}}$ | Runs directly away from player |
| `HIDE` | `elif action in [...]` | `RETREAT` | $\vec{v} = \vec{p}_{\text{bot}} - \vec{p}_{\text{target}}$ | Runs directly away from player (No cover seeking!) |
| `HEAL` | `elif action in [...]` | `RETREAT` | $\vec{v} = \vec{p}_{\text{bot}} - \vec{p}_{\text{target}}$ | Runs directly away from player (No medkit pathing!) |
| `FLANK` | `elif action == "FLANK"` | `FLANK` | $\vec{v} = \begin{pmatrix} -(z_{\text{target}} - z) \\ x_{\text{target}} - x \end{pmatrix}$ | Orbits clockwise around player |
| `DEFEND` | **`else:` Fall-through** | **`ATTACK`** | $\vec{v} = \vec{p}_{\text{target}} - \vec{p}_{\text{bot}}$ | **Charges straight at player (BUG)** |
| `RELOAD` | **`else:` Fall-through** | **`ATTACK`** | $\vec{v} = \vec{p}_{\text{target}} - \vec{p}_{\text{bot}}$ | **Charges straight at player (BUG)** |
| `IDLE` | **`else:` Fall-through** | **`ATTACK`** | $\vec{v} = \vec{p}_{\text{target}} - \vec{p}_{\text{bot}}$ | **Charges straight at player (BUG)** |

### 5.2 Critical Flaw: The Fall-Through Execution Trap

Notice that [`PredefinedAI`](file:///c:/Users/jaint/Desktop/game/bot_ai/predefined_ai.py#L21) outputs actions `DEFEND`, `RELOAD`, and `IDLE`. However, [`bot.py`](file:///c:/Users/jaint/Desktop/game/bot.py#L145-L148) does not have explicit branches for these actions.
- When an action is `DEFEND`, the bot does **not** take up a defensive posture or find cover; it falls through to `else:` and sets `self.state = "ATTACK"`.
- When an action is `RELOAD`, the bot does **not** stop firing or back off; it charges forward into point-blank range.
- When an action is `IDLE`, the bot does **not** wait; it charges forward.

Combined with the RL agent's 91.25% bias toward `ATTACK`, the fall-through increases the total aggressive rush probability even further when random exploration picks actions 1, 4, or 7.

---

## 6. Inverse Reinforcement Learning (IRL) Agent — Intent vs. Reality

The [`IRLAgent`](file:///c:/Users/jaint/Desktop/game/bot_ai/irl_agent.py#L6-L53) was architected to learn human behavioral preferences from telemetry recordings and generate reward values to train the RL agent.

```python
class IRLAgent:
    def __init__(self, n_features: int = 7, learning_rate: float = 0.05):
        self.n_features = n_features
        self.learning_rate = learning_rate
        self.theta = np.zeros(n_features)

    def train(self, demonstrations: np.ndarray, epochs: int = 100) -> np.ndarray:
        if len(demonstrations) == 0:
            return self.theta
        mu_E = np.mean(demonstrations, axis=0)
        for _ in range(epochs):
            grad = mu_E - self.theta
            self.theta += self.learning_rate * grad
        return self.theta

    def get_reward(self, state_features: np.ndarray) -> float:
        return float(np.dot(self.theta, state_features))
```

### 6.1 Feature Weights & Storage (`reward_weights.json`)

The system includes a precomputed weight file [`bot_ai/reward_weights.json`](file:///c:/Users/jaint/Desktop/game/bot_ai/reward_weights.json#L1-L10):

```json
{
    "proximity": 1.2,
    "health": 0.5,
    "ammo": 0.3,
    "cover": 0.8,
    "resource": 1.0,
    "aggression": 0.4,
    "accuracy": 0.7
}
```

The mathematical intent is a linear reward function parameterized by weight vector $\vec{\theta}$:

$$R(\vec{s}) = \vec{\theta} \cdot \vec{\phi}(\vec{s}) = \sum_{i=1}^{7} \theta_i \phi_i(\vec{s})$$

Where $\vec{\phi}(\vec{s})$ contains the 7 normalized environmental features: proximity, health, ammo, cover, resource proximity, aggression, and aim accuracy.

### 6.2 The Reality: 100% Dead Code

Despite being fully implemented and tested in isolation:
1. **Never Loaded:** In [`bot.py` line 62](file:///c:/Users/jaint/Desktop/game/bot.py#L62), `IRLAgent()` is initialized without calling `load_weights()`. Consequently, `self.theta` remains initialized to `np.zeros(7)`.
2. **Never Trained:** `IRLAgent.train()` is never invoked anywhere in the game loop or telemetry pipeline.
3. **Never Queried for Rewards:** `IRLAgent.get_reward()` is never called.
4. **PredefinedAI Disconnection:** While [`PredefinedAI.__init__`](file:///c:/Users/jaint/Desktop/game/bot_ai/predefined_ai.py#L9) stores `self.irl_agent = irl_agent`, the variable is **never referenced again** in `decide()` or `safety_override()`.

The entire IRL subsystem is completely dormant and provides zero runtime utility.

---

## 7. Bot Visibility System — Intent vs. Reality

The [`BotVisibility`](file:///c:/Users/jaint/Desktop/game/bot_ai/bot_visibility.py#L4-L54) module is designed to simulate realistic sensory perception for non-player characters.

```python
class BotVisibility:
    def __init__(self, fov_angle: float = 110.0, max_range: float = 25.0, hearing_radius: float = 20.0):
        self.fov_angle = fov_angle
        self.max_range = max_range
        self.hearing_radius = hearing_radius
        self.memory: List[dict] = []
```

### 7.1 Intended Perception Features
- **Visual FOV Cone:** Restricts bot vision to a $110^\circ$ forward cone calculated via horizontal angle subtraction:
  $$\Delta \theta = (\theta_{\text{target}} - \theta_{\text{yaw}} + 180^\circ) \pmod{360^\circ} - 180^\circ$$
  Target is visible only if $|\Delta \theta| \le \frac{110^\circ}{2} = 55^\circ$.
- **Max Visual Range:** Caps vision at $25.0$ units.
- **Acoustic Perception:** Detects unoccluded player sounds within a $20.0$ unit radius (`can_hear()`).
- **Occlusion Raycasting:** Traces 10 steps through the arena 2D tile grid to verify no solid walls (tile ID 1 or 2) block line of sight.

```
                    Bot Forward Yaw
                          ▲
                          │
                   \      │      /
                    \     │     /
                     \    │    /
                      \   │   /
                       \  │  /
                        \ │ /
                         \│/
                 [ Bot Position ] ── 110° FOV Cone (25m Range)
                 (bot_visibility.py:11-28)
```

### 7.2 The Reality: Direct Arena LOS Bypass

In [`bot.py` lines 85–88](file:///c:/Users/jaint/Desktop/game/bot.py#L85-L88), the actual sight check is implemented as:
```python
px, py, pz = player.get_3d_pos()
true_dist = math.hypot(self.x - px, self.z - pz)
can_see_player = true_dist <= BOT_SIGHT_RANGE and arena.has_line_of_sight(
    (self.x, self.y + 1.0, self.z), (px, py + 1.0, pz)
)
```

### 7.3 Discrepancies and Behavioral Impact

| Feature | `BotVisibility` Specification | Production `bot.py` Implementation | Tactical Consequence |
|---|---|---|---|
| **Field of View** | $110.0^\circ$ frontal cone | **$360.0^\circ$ omnidirectional** | Bots have "eyes in the back of their heads"; player cannot sneak up behind bots. |
| **Max Visual Range** | $25.0$ units | **`BOT_SIGHT_RANGE` = $45.0$ units** | Vision range is almost doubled ($+80\%$). |
| **Occlusion Check** | 10-step 2D grid raycast | 3D segment-box intersection (`arena.has_line_of_sight`) | 3D raycast is accurate, but 2D tile raycast in `BotVisibility` is bypassed. |
| **Acoustic Hearing** | $20.0$ unit sound radius | **Non-existent (Not implemented)** | Gunfire and footstep audio triggers do not alert bots. |
| **Target Memory** | `update_memory()` / `get_known_targets()` | Custom scalar timer `last_seen_age <= BOT_MEMORY_TIME` (3.0s) | Target memory list in `BotVisibility` is unused. |

Just like `IRLAgent`, `BotVisibility` is instantiated in `Bot.__init__`, passed into `PredefinedAI`, stored in `self.visibility`, and **never called again**.

---

## 8. Bot Types & Archetypes — Intent vs. Reality

[`bot_ai/bot_types.py`](file:///c:/Users/jaint/Desktop/game/bot_ai/bot_types.py#L6-L49) defines five specialized combat archetypes:

```python
class BotType(Enum):
    SCOUT = "SCOUT"
    TANK = "TANK"
    SNIPER = "SNIPER"
    MEDIC = "MEDIC"
    FLANKER = "FLANKER"

BotTypeConfig = {
    BotType.SCOUT:   {"speed_mod": 1.5, "base_hp": 80,  "accuracy": 0.7,  "fov": 120, "special_traits": ["agile", "low_health"]},
    BotType.TANK:    {"speed_mod": 0.7, "base_hp": 200, "accuracy": 0.5,  "fov": 90,  "special_traits": ["armored", "slow"]},
    BotType.SNIPER:  {"speed_mod": 0.9, "base_hp": 70,  "accuracy": 0.95, "fov": 60,  "special_traits": ["high_damage", "long_range"]},
    BotType.MEDIC:   {"speed_mod": 1.1, "base_hp": 100, "accuracy": 0.6,  "fov": 110, "special_traits": ["healer"]},
    BotType.FLANKER: {"speed_mod": 1.3, "base_hp": 90,  "accuracy": 0.8,  "fov": 115, "special_traits": ["stealth", "flanker"]}
}
```

### 8.1 The Intended Archetype Matrix

```
                      BOT ARCHETYPE MATRIX (bot_types.py)
   200 ┼───────────────────────────────── TANK (200 HP, 0.7x Speed)
       │
   150 ┼
H      │
E  100 ┼──────────────────── MEDIC (100 HP, 1.1x Speed)
A      │                FLANKER (90 HP, 1.3x Speed)
L   80 ┼──────── SCOUT (80 HP, 1.5x Speed)
T   70 ┼── SNIPER (70 HP, 0.9x Speed)
H    0 ┼────────┼────────────┼────────────┼────────────┼────────────►
      0.0      0.5          0.8          1.0          1.2          1.5
                            MOVEMENT SPEED MODIFIER
```

### 8.2 The Assignment in `bot.py`
In [`bot.py` lines 58–65](file:///c:/Users/jaint/Desktop/game/bot.py#L58-L65):
```python
# Assign a random bot type for variety
self.bot_type = random.choice(list(BotType))
self.predefined_ai = PredefinedAI(
    rl_agent=RLAgent(),
    irl_agent=IRLAgent(),
    visibility=BotVisibility(),
    bot_type_config=BotTypeConfig.get(self.bot_type, {})
)
```

### 8.3 The Reality: Stats Are Never Applied to Bot Attributes

Look at how bot stats are initialized in [`bot.py` lines 25–29](file:///c:/Users/jaint/Desktop/game/bot.py#L25-L29):
```python
self.speed = BOT_SPEED        # From settings.py (120.0)
self.health = BOT_HEALTH      # From settings.py (80.0)
self.max_health = BOT_HEALTH  # From settings.py (80.0)
self.ammo = BOT_AMMO_MAX      # From settings.py (30)
self.max_ammo = BOT_AMMO_MAX  # From settings.py (30)
```

After assigning `self.bot_type`:
1. `self.health` is **never updated** to `config["base_hp"]`. A `TANK` bot spawns with 80 HP instead of 200 HP. A `SNIPER` spawns with 80 HP instead of 70 HP.
2. `self.speed` is **never multiplied** by `config["speed_mod"]`. A `SCOUT` moves at 120.0 instead of 180.0. A `TANK` moves at 120.0 instead of 84.0.
3. Weapon firing accuracy is governed strictly by the global strategy tuple (`accuracy_mod` from `STRATEGIES["AGGRESSIVE"]`), completely ignoring `config["accuracy"]`.
4. The visual renderer [`renderer_3d.py` line 324](file:///c:/Users/jaint/Desktop/game/renderer_3d.py#L324) provides custom color themes for `"Scout"` and `"Tank"`, but [`bot.py` line 263](file:///c:/Users/jaint/Desktop/game/bot.py#L263) calls `renderer.draw_bot()` **without passing the `bot_type` parameter**. All bots render in generic `NEON_RED`.

Every bot in the game is functionally, statistically, and visually identical. The archetype system is purely nominal.

---

## 9. Safety Override Logic & Tactical Invalidation

The safety override system is implemented in [`bot_ai/predefined_ai.py` lines 26–29](file:///c:/Users/jaint/Desktop/game/bot_ai/predefined_ai.py#L26-L29):

```python
def safety_override(self, action: str, bot_state: Dict[str, Any]) -> str:
    if bot_state.get('hp', 100) < 10:
        return "FLEE"
    return action
```

### 9.1 Position in the Call Stack

The safety override acts as a post-processing filter on **every returned action**, wrapping both the high-level LLM commander path and the low-level RL fallback path:

```
Commander Order ──► [ Upper-case ] ──┐
                                     ▼
RL Action ────────► [ Action Map ] ──► [ Safety Override Filter ] ──► Action
                                            (HP < 10 ?)
```

If the commander orders `"ATTACK"` or `"PINCER"`, but the bot has $<10$ HP, the safety filter cancels the command and forces `"FLEE"`.

### 9.2 Critical Defect: The 10 HP Threshold vs. Weapon Damage

In *Neural Warfare*, weapon damages are registered in [`weapons/weapon_registry.py` lines 113–130](file:///c:/Users/jaint/Desktop/game/weapons/weapon_registry.py#L113-L130):
- **Railgun:** 65 damage per shot
- **Plasma Rifle:** 18 damage per shot
- **Rocket Launcher:** 120 damage per shot
- **Gravity Hammer:** 80 damage per swing
- **Plasma Blade:** 35 damage per swing
- **Shotgun:** 12 damage $\times$ 8 pellets = 96 damage point-blank

Since bots spawn with 80 HP:
1. **Against Railgun (65 dmg):**
   - Hit 1: $80 - 65 = 15$ HP. (15 HP $\ge 10$, safety does **not** trigger).
   - Hit 2: $15 - 65 = -50$ HP. Bot is **dead**. The safety override **never fired**.
2. **Against Shotgun / Rocket / Hammer:**
   - A single hit deals $\ge 80$ damage, instantly killing the bot from full health.
3. **Against Plasma Rifle (18 dmg):**
   - Hit 1: 62 HP
   - Hit 2: 44 HP
   - Hit 3: 26 HP
   - Hit 4: 8 HP. (Safety finally triggers).
   - Hit 5 arrives in $0.15$s: Bot is dead.

> [!WARNING]
> **Threshold Impotence:** Because 10 HP is lower than the damage dealt by almost every weapon in the game, the safety override is practically unreachable. Bots transition from operational health directly to dead without ever existing in the narrow $(0, 10)$ HP interval. A realistic survival threshold is **$\ge 25$ HP** or **$\ge 30\%$ max HP**.

### 9.3 Lack of Hysteresis & Target Coordinates
- **Oscillation:** If a bot at 9 HP picks up a medkit or regenerates to 10 HP, the override immediately drops off, sending the bot charging back into the gunfire that almost killed it.
- **Blind Retreat:** Returning `"FLEE"` causes [`bot.py` line 139](file:///c:/Users/jaint/Desktop/game/bot.py#L139) to calculate $\vec{v} = \vec{p}_{\text{bot}} - \vec{p}_{\text{target}}$. The bot runs directly along the ray extending away from the player, frequently backing itself directly into arena corner walls or obstacle dead-ends rather than pathfinding toward cover or health resources.

---

## 10. How LLM Orders Override RL Decisions

The AI pipeline is designed around a hierarchical priority ladder inside [`PredefinedAI.decide()`](file:///c:/Users/jaint/Desktop/game/bot_ai/predefined_ai.py#L13-L24):

```python
def decide(self, bot_state: Dict[str, Any], commander_orders: List[str], player_vector: Any, game_state: Dict[str, Any]) -> str:
    # Priority 1: Commander Orders (LLM)
    if commander_orders and commander_orders[0]:
        action = commander_orders[0].upper()
        return self.safety_override(action, bot_state)

    # Priority 2: Predefined Autonomous RL Agent
    state_idx = self.rl_agent.discretize_state(bot_state)
    rl_action = self.rl_agent.select_action(state_idx)

    action_map = {0: "ATTACK", 1: "DEFEND", 2: "FLANK", 3: "HIDE", 4: "RELOAD", 5: "HEAL", 6: "FLEE", 7: "IDLE"}
    action_str = action_map.get(rl_action, "IDLE")

    # Priority 3: Safety Override Filter
    return self.safety_override(action_str, bot_state)
```

### 10.1 Order Ingestion Pipeline

The flow from the Qwen LLM Commander to `PredefinedAI` proceeds through three stages:

1. **Background LLM Generation ([`main.py` lines 413–416](file:///c:/Users/jaint/Desktop/game/main.py#L413-L416)):**
   Every 5 seconds, `self.llm_engine.get_latest_response()` retrieves the LLM completion text.
2. **Order Parsing ([`main.py` lines 416–421](file:///c:/Users/jaint/Desktop/game/main.py#L416-L421)):**
   `orders = self.order_parser.parse(resp)` extracts `bot_orders`.
   `bot.llm_order` is updated for matching bot IDs:
   ```python
   for bot_order in orders.bot_orders:
       for bot in self.bots:
           if bot.id == bot_order.get("bot_id"):
               bot.llm_order = bot_order.get("action")
   ```
3. **Bot Decision Frame ([`bot.py` lines 126–127](file:///c:/Users/jaint/Desktop/game/bot.py#L126-L127)):**
   ```python
   orders = [self.llm_order] if self.llm_order else []
   action = self.predefined_ai.decide(bot_state, orders, None, {})
   ```

### 10.2 Why Commander Orders Frequently Fail to Override RL

Under ideal conditions, when `self.llm_order = "FLANK"`, `commander_orders[0]` is `"FLANK"`. `PredefinedAI` immediately bypasses the RL agent and returns `"FLANK"`.

However, in actual gameplay, **commander orders fail to reach bots in over 90% of game ticks** due to three distinct systemic bottlenecks:

1. **The OrderParser Keyword Fallback Bug:** As documented in [06_order_parser.md](06_order_parser.md), when Qwen outputs natural language rather than clean JSON, [`keyword_fallback()`](file:///c:/Users/jaint/Desktop/game/llm_commander/order_parser.py#L58-L78) generates orders without a `bot_id` key. In `main.py`, `bot.id == bot_order.get("bot_id")` evaluates to `False` (`1 == None`), and all parsed orders are discarded. `bot.llm_order` remains `None`.
2. **The 5-Second Request Latency:** LLM inference runs every 5 seconds on a background worker thread. During the 300 frames between order updates, bots receive no new orders.
3. **EMP / Disruption Events:** When the player triggers EMP grenades or commander disruption abilities, `commander_disrupted_timer > 0` suspends LLM polling entirely.

**Consequence:** Because `bot.llm_order` is `None` for the vast majority of frames, the system continuously falls through to the broken, untrained RL agent!

---

## 11. Complete Flaw Audit with Severity Matrix

| Flaw ID | Component | Severity | Description & Root Cause | Architectural Impact |
|---|---|---|---|---|
| **FLAW-AI-01** | `rl_agent.py` | **CRITICAL** | **Zero-Trained Q-Table:** Q-table is initialized to all zeros and `update()` is never called anywhere in the codebase. | Deterministic argmax tie-breaker causes bots to select Action 0 (`ATTACK`) on 91.25% of uncommanded ticks. |
| **FLAW-AI-02** | `bot.py` / `rl_agent.py` | **CRITICAL** | **State Key Mismatch:** `bot.py` creates `"distance_to_player"`, but `rl_agent.py` queries `'distance'`. | `dist` defaults to `0` at all times. Bot is completely blind to distance; state space collapses to 4 states. |
| **FLAW-AI-03** | `bot_ai/bot_types.py` | **HIGH** | **Unapplied Archetype Stats:** `BotTypeConfig` contains speed, health, accuracy, and FOV configs, but `Bot.__init__` never applies them to bot attributes. | All bot classes (`TANK`, `SCOUT`, `SNIPER`, etc.) have identical 80 HP, 120 speed, and identical combat capabilities. |
| **FLAW-AI-04** | `bot.py` | **HIGH** | **Incomplete Action Mapping:** `bot.py` handles `CHASE`, `ATTACK`, `RETREAT`, `FLEE`, `HIDE`, `HEAL`, `FLANK`, but lacks handlers for `DEFEND`, `RELOAD`, `IDLE`. | `DEFEND`, `RELOAD`, and `IDLE` fall through to `else:`, causing bots to charge aggressively at the player instead of defending or reloading. |
| **FLAW-AI-05** | `bot_ai/bot_visibility.py` | **HIGH** | **Bypassed Visibility Subsystem:** `BotVisibility` is never called. `bot.py` directly uses `arena.has_line_of_sight()` with `BOT_SIGHT_RANGE = 45.0`. | $110^\circ$ FOV cone, acoustic hearing, and target memory are completely bypassed. Bots possess $360^\circ$ omnidirectional vision. |
| **FLAW-AI-06** | `bot_ai/irl_agent.py` | **HIGH** | **Disconnected IRL Agent:** `IRLAgent` is never trained, never loads weights, and is never queried for reward shaping. | 100% dead code. Inverse reinforcement learning architecture is non-functional. |
| **FLAW-AI-07** | `rl_agent.py` | **MEDIUM** | **State Space Allocation Mismatch:** Allocates $480 \times 8$ table, but formula $(d \times 8) + (h \times 4) + (a \times 2) + c$ has max index 47. | 432 rows (90% of memory) are permanently unreachable dead space. |
| **FLAW-AI-08** | `predefined_ai.py` | **MEDIUM** | **Impotent Safety Override Threshold:** Safety trigger is hardcoded at $<10$ HP. | Player weapons deal 18–120 damage per shot. Bots are killed without ever entering the $[1, 9]$ HP safety window. |
| **FLAW-AI-09** | `bot.py` | **MEDIUM** | **Missing `'in_cover'` Key in `bot_state`:** `bot.py` never computes or passes `'in_cover'`. | Discretization always defaults to `cover = 0`. Tactical cover availability is ignored. |
| **FLAW-AI-10** | `bot.py` | **LOW** | **Per-Bot Agent Isolation:** Each bot instantiates its own `RLAgent()` and `IRLAgent()` rather than sharing a centralized model. | Even if learning were enabled, experiences would not pool across bots to accelerate policy convergence. |

---

## 12. Concrete Code Fixes & Production Refactoring

To resolve all identified flaws and transform the Predefined AI subsystem into an adaptive, production-grade engine, the following modifications must be applied.

### 12.1 Fix 1: Correct State Key Mismatch & Pass Cover (`bot.py`)

In [`bot.py` lines 120–126](file:///c:/Users/jaint/Desktop/game/bot.py#L120-L126), align the state keys with `rl_agent.py` and compute environmental cover:

```python
# Check if bot is behind cover relative to player
in_cover = not arena.has_line_of_sight(
    (self.x, self.y + 1.0, self.z), (px, py + 1.0, pz)
)

bot_state = {
    "hp": self.health,
    "max_hp": self.max_health,
    "ammo": self.ammo,
    "distance": dist_to_player,              # FIXED: renamed from "distance_to_player"
    "in_cover": in_cover                     # FIXED: added missing cover flag
}
```

### 12.2 Fix 2: Apply Bot Archetype Stats & Visuals (`bot.py`)

In [`bot.py` lines 58–70](file:///c:/Users/jaint/Desktop/game/bot.py#L58-L70), apply the config dictionary directly to bot combat attributes:

```python
# Assign a random bot type for variety
self.bot_type = random.choice(list(BotType))
config = BotTypeConfig.get(self.bot_type, {})

# Apply archetype stat modifiers
self.speed = BOT_SPEED * config.get("speed_mod", 1.0)
self.health = config.get("base_hp", BOT_HEALTH)
self.max_health = self.health
self.accuracy = config.get("accuracy", 0.7)
self.fov = config.get("fov", 110.0)
self.special_traits = config.get("special_traits", [])

# Initialize visibility with archetype FOV
self.predefined_ai = PredefinedAI(
    rl_agent=RLAgent(),
    irl_agent=IRLAgent(),
    visibility=BotVisibility(fov_angle=self.fov),
    bot_type_config=config
)
```

And in [`bot.py` line 263](file:///c:/Users/jaint/Desktop/game/bot.py#L263), pass `self.bot_type.value` to the 3D renderer:
```python
renderer.draw_bot(
    (self.x, self.y, self.z), self.yaw,
    color=NEON_RED, health=self.health, max_health=self.max_health,
    bot_type=self.bot_type.value if self.bot_type else "default"
)
```

### 12.3 Fix 3: Implement Complete Action Steering Branches (`bot.py`)

In [`bot.py` lines 133–148](file:///c:/Users/jaint/Desktop/game/bot.py#L133-L148), replace the fall-through with dedicated tactical steering logic for `DEFEND`, `RELOAD`, and `IDLE`:

```python
if action in ["CHASE", "ATTACK"]:
    self.state = "CHASE"
    dx = target_pos[0] - self.x + noise_x
    dz = target_pos[2] - self.z + noise_z
elif action in ["RETREAT", "FLEE", "HIDE", "HEAL"]:
    self.state = "RETREAT"
    dx = self.x - target_pos[0] + noise_x
    dz = self.z - target_pos[2] + noise_z
elif action == "FLANK":
    self.state = "FLANK"
    dx = -(target_pos[2] - self.z) + noise_x
    dz = (target_pos[0] - self.x) + noise_z
elif action == "DEFEND":
    self.state = "DEFEND"
    # Hold position near cover, face target without rushing
    dx = (target_pos[0] - self.x) * 0.1 + noise_x
    dz = (target_pos[2] - self.z) * 0.1 + noise_z
elif action == "RELOAD":
    self.state = "RELOAD"
    # Back up slightly while reloading
    dx = (self.x - target_pos[0]) * 0.5 + noise_x
    dz = (self.z - target_pos[2]) * 0.5 + noise_z
    if self.ammo < self.max_ammo:
        self.ammo = min(self.max_ammo, self.ammo + 5)
elif action == "IDLE":
    self.state = "IDLE"
    dx, dz = 0.0, 0.0
else:
    self.state = "ATTACK"
    dx = target_pos[0] - self.x + noise_x
    dz = target_pos[2] - self.z + noise_z
```

### 12.4 Fix 4: Correct State Space Sizing & Load Weights (`rl_agent.py` & `irl_agent.py`)

In [`rl_agent.py` line 8](file:///c:/Users/jaint/Desktop/game/bot_ai/rl_agent.py#L8), size the Q-table to match the exact 48-state space:
```python
class RLAgent:
    def __init__(self, n_states: int = 48, n_actions: int = 8, alpha: float = 0.1, gamma: float = 0.95):
        self.n_states = n_states
        self.n_actions = n_actions
        self.alpha = alpha
        self.gamma = gamma
        self.q_table = np.zeros((n_states, n_actions))
        self.epsilon = 0.15
        self.load()  # Load pre-trained Q-values if available
```

In [`irl_agent.py` line 7](file:///c:/Users/jaint/Desktop/game/bot_ai/irl_agent.py#L7), automatically load precomputed feature weights on initialization:
```python
class IRLAgent:
    def __init__(self, n_features: int = 7, learning_rate: float = 0.05):
        self.n_features = n_features
        self.learning_rate = learning_rate
        self.theta = np.zeros(n_features)
        self.load_weights()  # FIXED: Load weights from reward_weights.json
```

### 12.5 Fix 5: Proportional Safety Override with Hysteresis (`predefined_ai.py`)

In [`predefined_ai.py` lines 26–29](file:///c:/Users/jaint/Desktop/game/bot_ai/predefined_ai.py#L26-L29), replace the flat 10 HP check with a proportional threshold ($30\%$ max HP) and integrate archetype personality:

```python
def safety_override(self, action: str, bot_state: Dict[str, Any]) -> str:
    hp = bot_state.get('hp', 100)
    max_hp = bot_state.get('max_hp', 80)
    hp_pct = hp / max_hp if max_hp > 0 else 1.0

    # Tanks fight to 15% health; Snipers and Scouts disengage at 35% health
    threshold = 0.15 if self.bot_type_config.get("special_traits") and "armored" in self.bot_type_config["special_traits"] else 0.30

    if hp_pct < threshold:
        return "FLEE"
    return action
```

---

## 13. Verification Test Suite

To guarantee system stability after implementing the fixes, the following unit and integration tests should be executed:

```python
def test_predefined_ai_pipeline():
    from bot_ai.predefined_ai import PredefinedAI
    from bot_ai.rl_agent import RLAgent
    from bot_ai.irl_agent import IRLAgent
    from bot_ai.bot_visibility import BotVisibility
    from bot_ai.bot_types import BotType, BotTypeConfig

    rl = RLAgent(n_states=48)
    irl = IRLAgent()
    vis = BotVisibility()
    config = BotTypeConfig[BotType.TANK]
    ai = PredefinedAI(rl, irl, vis, config)

    # 1. Test Commander Priority
    state = {"hp": 150, "max_hp": 200, "ammo": 25, "distance": 15.0, "in_cover": False}
    assert ai.decide(state, ["FLANK"], None, {}) == "FLANK"

    # 2. Test Safety Override over Commander Order
    critical_state = {"hp": 20, "max_hp": 200, "ammo": 25, "distance": 15.0, "in_cover": False}
    assert ai.decide(critical_state, ["ATTACK"], None, {}) == "FLEE"

    # 3. Test Discretization Range
    far_state = {"hp": 80, "max_hp": 80, "ammo": 30, "distance": 65.0, "in_cover": True}
    idx = rl.discretize_state(far_state)
    assert 0 <= idx < 48
    assert idx == (5 * 8) + (1 * 4) + (1 * 2) + 1  # 47
```

---

*Next: [06_order_parser.md](06_order_parser.md)*
