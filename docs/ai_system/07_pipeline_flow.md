# 07 — End-to-End Pipeline Flow

> **Status (2026-10-23):** traces the original game's pipeline. The current decision cycle is in `docs/SYSTEM_ARCHITECTURE.md` section 2.

## Overview

This document traces a single AI decision cycle from raw player input to bot movement, showing exactly how data flows through every system and where it breaks.

---

## Timing

| Event | Frequency | Thread |
|---|---|---|
| PlayerModel.update() | Every frame (60/s) | Main |
| VectorDB drift check | Every frame (60/s) | Async worker |
| VectorDB commit | Every ~45s or on drift ≥ 0.18 | Async worker |
| LLM prompt submission | Every 5s (`llm_order_interval`) | Main → LLM worker |
| LLM response poll | Every frame (60/s) | Main |
| PredefinedAI.decide() | Every frame (60/s) per bot | Main |

---

## Step-by-Step: One Complete AI Cycle

### Step 1: Telemetry Collection (Every Frame)
```
Player presses keys, moves mouse, fires
         │
         ▼
┌──────────────────────────────┐
│ TelemetryEngine.update()     │
│ Logs: keystrokes, mouse pos, │
│ shots fired, shots hit,      │
│ movement direction, APM      │
│ Returns: features dict       │
│   {                          │
│     "apm": 245,              │
│     "accuracy": 0.65,        │
│     "movement_variance": 1.2,│
│     "burstiness": 0.3,       │
│     "action_entropy": 0.7,   │
│     "reaction_time": 180,    │
│     ...                      │
│   }                          │
└──────────────┬───────────────┘
               │
               ▼
```

### Step 2: 30D Vector Computation (Every Frame)
```
┌─────────────────────────────────────┐
│ PlayerModel.update(                 │
│   telemetry_features,               │
│   player_health=85,                 │
│   player_max_health=100,            │
│   distance_to_nearest_bot=42.5,     │
│   player_moving=True,               │
│   player_shooting=False,            │
│   player_speed=4.2,                 │
│   mouse_delta=(3, -1),              │
│   kills=2, deaths=0                 │
│ )                                   │
│                                     │
│ Output: 30D float vector            │
│ [0.014, 0.048, 0.04, 0.758, 0.5,   │
│  0.241, 0.0, 0.5, 0.250, 0.0,      │
│  0.039, 0.2, 0.999, 0.0, 0.5,      │
│  0.0, 0.296, 0.758, 0.5, 0.767,    │
│  0.0, 0.309, 0.024, 0.0, 0.078,    │
│  0.4, 1.0, 0.0, 0.0, 0.1]         │
└──────────────┬──────────────────────┘
               │
       ┌───────┴──────────┐
       ▼                  ▼
```

### Step 3: Behavioral Memory (Every Frame → Async)
```
┌─────────────────────────────┐
│ AsyncVectorDB               │
│ .evaluate_change_and_commit │
│                             │
│ L2 drift from prev vector:  │
│   0.0432 (< 0.18 threshold) │
│   → SKIP (no commit)        │
│                             │
│ OR:                         │
│   0.2341 (≥ 0.18 threshold) │
│   → COMMIT episode          │
│   → Add to FAISS index      │
│   → Maybe flush to disk     │
└─────────────────────────────┘
```

### Step 4: LLM Prompt Assembly (Every 5 Seconds)
```
┌──────────────────────────────────────┐
│ 4a. BattlefieldReporter.generate()   │
│                                      │
│ {                                    │
│   "phase": "ARMED_COMBAT",          │
│   "time_remaining": 54.99,          │
│   "score": {"player": 500, "ai": 0},│
│   "bots": [                          │
│     {"id":0, "hp":80, "ammo":20,     │
│      "position":[15,0,22],           │
│      "state":"EXPLORE", "alive":true}│
│     ...                              │
│   ],                                 │
│   "players": [                       │
│     {"id":0, "last_pos":[30,0,20],   │
│      "health":85, "ammo":45,         │
│      "threat":"unknown"}             │
│   ],                                 │
│   "resources": [                     │
│     {"id":0, "type":"ammo_cache",    │
│      "position":[10,0,35]}           │
│     ...                              │
│   ],                                 │
│   "human_behavior_vector":           │
│     [0.014, 0.048, ...]  // 30 raw   │
│ }                                    │
└──────────────┬───────────────────────┘
               │
               ▼
┌──────────────────────────────────────┐
│ 4b. RAG Retrieval                    │
│                                      │
│ game_state = {                       │
│   "player_health": 85,              │
│   "player_near_cover": True          │
│ }   ← ONLY 2 VARIABLES!             │
│                                      │
│ TacticalDB evaluates 20 rules:      │
│   T001: 85<30 AND True → False      │
│   T002: player_has_sniper → False    │
│   T003: bot_health<20 → 0<20 → TRUE │ ← BUG
│   T004-T020: all → False            │
│                                      │
│ FAISS vector search:                 │
│   3 nearest past behaviors found     │
│   But no tactical labels attached    │
│                                      │
│ RRF Fusion result:                   │
│   [db_T003 (score 0.049),            │
│    vec_42 (score 0.016),             │
│    vec_18 (score 0.016),             │
│    vec_7 (score 0.016)]             │
└──────────────┬───────────────────────┘
               │
               ▼
┌──────────────────────────────────────┐
│ 4c. ContextBuilder.build_prompt()    │
│                                      │
│ COMMANDER BRIEFING                   │
│ ==================                   │
│ BATTLEFIELD REPORT:                  │
│ {full JSON report...}                │
│                                      │
│ UNIT STATUS:                         │
│ [{bot statuses JSON...}]             │
│                                      │
│ TACTICAL DOCTRINE (RAG Context):     │
│ - [T003] RETREAT - Bot is heavily    │
│   damaged. Fall back to cover.       │
│   (Formation: DEFENSIVE)            │
│                                      │
│ HISTORICAL OUTCOMES:                 │
│ - Past encounter 42 similarity 0.89 │
│ - Past encounter 18 similarity 0.82 │
│                                      │
│ MISSION: Based on current state,     │
│ issue orders to your units.          │
│                                      │
│ Token count: ~1200 / 1500 budget     │
└──────────────┬───────────────────────┘
               │
               ▼
```

### Step 5: Qwen LLM Inference (Background Thread)
```
┌──────────────────────────────────────┐
│ QwenEngine.generate()                │
│                                      │
│ System: "You are the AI Commander."  │
│ User:   [full prompt from step 4c]   │
│ max_tokens: 128                      │
│ temperature: 0.3                     │
│                                      │
│ Qwen output (128 tokens):           │
│ "Based on the current battlefield    │
│  report, the situation is as         │
│  follows: Time Remaining: 54.99      │
│  minutes. Score: 0-0. Bots: 4 units  │
│  all in EXPLORE state with 80        │
│  health and 20 ammo each..."         │
│                                      │
│ ← RUNS OUT OF TOKENS HERE           │
│    Never issues any actual orders    │
└──────────────┬───────────────────────┘
               │
               ▼
```

### Step 6: Order Parsing (When Response Arrives)
```
┌──────────────────────────────────────┐
│ OrderParser.parse(qwen_output)       │
│                                      │
│ 1. extract_json() → looks for {}     │
│    Found: {"situation": "..."}       │
│    But no "bot_orders" key           │
│    Result: CommanderOrders(          │
│      bot_orders=[], broadcast=""     │
│    )                                 │
│                                      │
│ OR (if no JSON found):              │
│                                      │
│ 2. keyword_fallback() →             │
│    Scans for ATTACK/FLANK/RETREAT    │
│    None found in scoreboard narration│
│    Default: {"action":"defend",      │
│              "target": None}         │
│    ← NO "bot_id" FIELD!             │
│                                      │
│ Result: 1 order with no bot_id      │
└──────────────┬───────────────────────┘
               │
               ▼
```

### Step 7: Order Dispatch (Main Thread)
```
┌──────────────────────────────────────┐
│ main.py order assignment loop:       │
│                                      │
│ for bot_order in orders.bot_orders:  │
│   for bot in self.bots:              │
│     if bot.id == bot_order.get(       │
│         "bot_id"):                   │
│       ← bot_id is None              │
│       ← bot.id is 0,1,2,3           │
│       ← None != 0,1,2,3             │
│       ← NEVER MATCHES               │
│                                      │
│ Result: bot.llm_order stays None     │
│         for ALL bots                 │
└──────────────┬───────────────────────┘
               │
               ▼
```

### Step 8: Bot Decision (Every Frame, Per Bot)
```
┌──────────────────────────────────────┐
│ PredefinedAI.decide(                 │
│   bot_state={"hp":80,"ammo":20,      │
│     "distance_to_player":65},        │
│   orders=[None],  ← llm_order=None  │
│   player_vector=None,                │
│   game_state={}                      │
│ )                                    │
│                                      │
│ 1. commander_orders = [None]         │
│    orders[0] = None → falsy          │
│    → Skip LLM path                  │
│                                      │
│ 2. RL Agent fallback:               │
│    discretize_state:                 │
│      distance = get('distance', 0)   │
│      ← KEY MISMATCH! Gets 0 always  │
│      dist = min(0/10, 5) = 0        │
│      hp = 1 (80 > 50)               │
│      ammo = 1 (20 > 10)             │
│      cover = 0                       │
│      state_idx = 0*8+1*4+1*2+0 = 6  │
│                                      │
│    Q-table[6] = [0,0,0,0,0,0,0,0]   │
│    argmax([0,...,0]) = 0 → ATTACK    │
│    (or 10% chance random)            │
│                                      │
│ 3. safety_override:                  │
│    hp=80 ≥ 10 → no override          │
│                                      │
│ Result: "ATTACK" (almost always)     │
└──────────────────────────────────────┘
```

---

## The Vicious Cycle

```
Bad system prompt ─────► Qwen writes essay
        ▲                        │
        │                        ▼
  No feedback          No JSON in output
  to improve                     │
        ▲                        ▼
        │                keyword_fallback
  Bots act                       │
  randomly                       ▼
        ▲              No bot_id in order
        │                        │
        │                        ▼
        └──── Orders discarded ──┘
```

---

## Data Logged by CommanderTrace

Every 5 seconds, these events are appended to `logs/reports/commander_report_YYYYMMDD_HHMMSS.md`:

| Event | Payload | Purpose |
|---|---|---|
| `human_vector` | 30D vector + named features dict | What the player is doing |
| `rag_interpretation` | game_state + retrieved rules | What the RAG thinks is relevant |
| `qwen_prompt` | Full assembled prompt string | What Qwen receives |
| `qwen_response` | Raw LLM output text | What Qwen says back |
| `predefined_ai_decision` | bot_id, state, orders, action | What each bot actually does |

---

*Next: [08_flaws_and_fixes.md](08_flaws_and_fixes.md) — Complete audit of every flaw and proposed fix*
