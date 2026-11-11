# 08 — Complete Flaw Audit & Proposed Fixes

> **Status (2026-10-23):** an audit of the original game. Many items are addressed by the rebuild; see the correction entry in `dev_diary.md` and the current failure analysis in `docs/approach_pairing_and_failure_report.md` section 8.

## Overview

This document catalogues every identified bug, design flaw, and missed opportunity in the AI system, organized by severity.

---

## 🔴 P0 — Critical Bugs (System Non-Functional)

### FLAW-001: game_state Dictionary Has Only 2 Variables

**File:** `main.py` line 398
**Root Cause:**
```python
game_state = {"player_health": self.player.health, "player_near_cover": True}
```
Only 2 of the ~15 variables used in `tactical_playbook.json` conditions are provided. The remaining variables are replaced with `False` by the regex in `tactical_db.py`.

**Impact:** 19 of 20 tactical rules are unreachable. Only T003 fires (due to the False→0 bug below).

**Fix:**
```python
game_state = {
    "player_health": self.player.health,
    "player_near_cover": is_near_cover(self.player, self.arena),
    "player_has_sniper": getattr(self.player, "weapon_type", "") == "sniper",
    "player_reloading": getattr(self.player, "is_reloading", False),
    "player_stationary": not self.player.moving,
    "player_charging": is_advancing(self.player, self.bots),
    "player_using_explosives": getattr(self.player, "emp_grenades", 0) > 0,
    "player_cornered": count_nearby_walls(self.player, self.arena) >= 3,
    "player_unseen_time": min((b.last_seen_age for b in self.bots), default=999),
    "bot_health": min((b.health for b in self.bots if b.alive), default=100),
    "bot_health_avg": sum(b.health for b in self.bots if b.alive) / max(1, sum(1 for b in self.bots if b.alive)),
    "ammo_low": any(b.ammo < 5 for b in self.bots if b.alive),
    "outnumbered": sum(1 for b in self.bots if b.alive) < 2,
    "squad_wiped": not any(b.alive for b in self.bots),
    "health_pack_nearby": any_resource_nearby(resources, "health_pack", self.bots, 100),
    "flank_exposed": not all_flanks_covered(self.bots, self.player),
    "player_aggressive": emb.get("aggression_score", 0) > 0.6,
    "player_camping": emb.get("movement_speed_mean", 0) < 0.01,
    "player_dodging": emb.get("dodge_frequency", 0) > 0.7,
}
```

---

### FLAW-002: T003 Always Fires (False→0 Regex Bug)

**File:** `rag_system/tactical_db.py` line 70
**Root Cause:**
```python
eval_str = re.sub(r'\b[a-zA-Z_]+\b', 'False', eval_str)
```
Unknown variables become `False` (Python integer `0`). Condition `bot_health < 20` becomes `0 < 20` → `True`.

**Impact:** T003 (RETREAT) fires every single cycle regardless of actual bot health.

**Fix:** This bug goes away when FLAW-001 is fixed (all variables populated). As defense-in-depth, unknown variables should default to a neutral value that prevents spurious matches:
```python
# Replace unknown numeric comparisons with a high sentinel
eval_str = re.sub(r'\b[a-zA-Z_]+\b', '999', eval_str)
# bot_health < 20 → 999 < 20 → False (safe default)
```

---

### FLAW-003: Qwen System Prompt is 5 Words

**File:** `main.py` line 410
**Root Cause:**
```python
self.llm_engine.submit_request(
    system_prompt="You are the AI Commander.",  # ← This is the entire prompt
    user_message=prompt
)
```
No format instructions. No valid actions list. No JSON schema. No examples.

**Impact:** Qwen writes narrative essays instead of actionable JSON commands. Every response triggers the keyword fallback path.

**Fix:** Replace with a comprehensive system prompt that specifies:
- Required output format (JSON only)
- Valid action names (ATTACK, DEFEND, FLANK, RETREAT, etc.)
- Valid formation names (PINCER, TRIANGLE, LINE, etc.)
- Per-bot order structure with bot_id
- Rules for when to use which action

See `04_qwen_llm_commander.md` for the full proposed system prompt.

---

### FLAW-004: Keyword Fallback Creates Orders Without bot_id

**File:** `llm_commander/order_parser.py` line 73
**Root Cause:**
```python
bot_order = {"action": "defend", "target": None}  # ← No "bot_id" key
```

**Impact:** In `main.py` line 420, `bot.id == bot_order.get("bot_id")` compares int to None → never matches. Zero bots ever receive fallback orders.

**Fix:**
```python
def keyword_fallback(self, text):
    orders = CommanderOrders()
    upper_text = text.upper()
    action = "defend"
    if "ATTACK" in upper_text: action = "attack"
    elif "FLANK" in upper_text: action = "flank"
    elif "RETREAT" in upper_text: action = "retreat"
    # Broadcast to ALL bots
    for bot_id in range(10):
        orders.bot_orders.append({"bot_id": bot_id, "action": action, "target": None})
    orders.commander_broadcast = self.extract_broadcast(text)
    return orders
```

---

### FLAW-005: max_tokens=128 is Too Small

**File:** `main.py` line 410 (inherited from `qwen_engine.py` default)
**Root Cause:** 128 tokens ≈ 30 words. Qwen uses all tokens narrating the battlefield situation before it can generate any orders.

**Impact:** Every response is truncated mid-sentence. No orders are ever completed.

**Fix:** Increase to 512:
```python
self.llm_engine.submit_request(
    system_prompt=COMMANDER_SYSTEM_PROMPT,
    user_message=prompt,
    max_tokens=512
)
```

---

## 🟡 P1 — Major Design Flaws (System Degraded)

### FLAW-006: RL Q-Table Key Mismatch

**File:** `bot_ai/rl_agent.py` line 17
**Root Cause:** `bot_state.get('distance', 0)` reads key `distance`, but `bot.py` passes `distance_to_player`.
**Impact:** Distance is always 0. State space collapses to 4 states instead of 48.
**Fix:** Change to `bot_state.get('distance_to_player', bot_state.get('distance', 0))`

---

### FLAW-007: RL Q-Table Never Trained

**File:** `bot_ai/rl_agent.py` — `update()` method exists but is never called
**Root Cause:** No code in `bot.py` or `main.py` calls `rl_agent.update(state, action, reward, next_state)`
**Impact:** Q-table is all zeros → `argmax` always returns 0 (ATTACK) unless epsilon-random (10%).
**Fix:** After each bot action resolves, compute a reward signal and call `rl_agent.update()`.

---

### FLAW-008: Human Vector Dumped as Raw Floats

**File:** `main.py` line 401, `rag_system/context_builder.py`
**Root Cause:** `report["human_behavior_vector"] = player_vec` — 30 floats with no labels sent directly to Qwen.
**Impact:** Qwen cannot interpret `[0.014, 0.048, 0.04, 0.758, ...]` — it has no mapping from float positions to behavioral traits.
**Fix:** Create a `BehaviorInterpreter` that converts the vector into natural language descriptions (see `04_qwen_llm_commander.md`).

---

### FLAW-009: FAISS Results Have No Tactical Labels

**File:** `rag_system/rag_retriever.py` lines 36-44
**Root Cause:** Vector indices map to raw historical episodes with no tactic/outcome attached. Comment in code: "In a real app, indices would map to a database."
**Impact:** Historical vector results in the prompt are just `"Past encounter 42 shows similarity score 0.89"` — meaningless to Qwen.
**Fix:** When committing episodes to VectorDB, tag them with the active tactic and its outcome (success/failure). When retrieved, format as: "Last time the player behaved like this, tactic RUSH succeeded."

---

### FLAW-010: Behavior-Reactive Tactical Rules Missing

**File:** `rag_system/tactical_playbook.json`
**Root Cause:** All 20 rules are based on game state conditions (health, ammo, positions) but none react to the human behavior vector (aggression, dodging, camping).
**Impact:** The RAG system cannot adapt tactics based on player personality.
**Fix:** Add 8+ new rules (BV001-BV008) that trigger on `player_aggressive`, `player_camping`, `player_dodging`, etc. See `09_tactical_playbook_reference.md`.

---

## 🟢 P2 — Unused Components (Wasted Potential)

### FLAW-011: IRL Agent Never Called

**File:** `bot_ai/irl_agent.py`
**Status:** Initialized in every bot, theta loaded from `reward_weights.json`, but `train()` and `get_reward()` are never invoked.
**Potential:** Could shape the RL reward function based on observed player demonstrations.

---

### FLAW-012: BotVisibility Never Called

**File:** `bot_ai/bot_visibility.py`
**Status:** FOV cone, raycast occlusion, and hearing system are fully implemented but never used. Bots use `arena.has_line_of_sight()` directly.
**Potential:** Could make bots unaware of flanking players, creating tactical opportunities.

---

### FLAW-013: Bot Type Configs Never Applied

**File:** `bot_ai/bot_types.py`
**Status:** Each bot is assigned a random type (SCOUT/TANK/SNIPER/MEDIC/FLANKER) at creation, but the config's `speed_mod`, `base_hp`, `accuracy`, and `fov` are never applied to actual bot attributes.
**Potential:** Would create diverse bot personalities — fast fragile scouts, slow armored tanks, etc.

---

### FLAW-014: Dynamic Tactic Recording Never Used

**File:** `rag_system/rag_retriever.py` — `record_new_tactic()` method
**Status:** Method exists to let the LLM invent and store new tactics. Never called.
**Potential:** Could let Qwen evolve its own playbook over time.

---

### FLAW-015: TacticalDB Query Methods Unused

**File:** `rag_system/tactical_db.py`
**Status:** `query_by_bot_type()` and `get_counter_tactics()` are implemented but never called.
**Potential:** Could filter rules by bot type (only SNIPER rules for SNIPER bots) and suggest counter-strategies.

---

## 🔵 P3 — Vector Quality Issues

### FLAW-016: 5 Duplicate/Dead Vector Dimensions

**File:** `player_model.py`
**Affected dims:** 7 (=dim 4), 11 (hardcoded), 17 (=dim 3), 18 (=dim 14), 25 (binary)
**Impact:** 30D vector effectively has only 25 unique signals.
**Fix:** Replace with: headshot_ratio, sustained_fire_duration, path_predictability, engagement_distance_pref, power_item_priority.

---

### FLAW-017: VectorDB Grows Unbounded

**File:** `vector_db.py`
**Root Cause:** `vector_index` list grows forever. No pruning, no TTL, no max capacity.
**Impact:** After many sessions, `vector_store.json` becomes large, FAISS rebuilds slow down.
**Fix:** Cap at 10,000 episodes, prune oldest when exceeded.

---

## Summary Table

| ID | Severity | File | Description |
|---|---|---|---|
| FLAW-001 | 🔴 P0 | main.py | game_state has only 2 of 15+ needed variables |
| FLAW-002 | 🔴 P0 | tactical_db.py | False→0 regex makes T003 always True |
| FLAW-003 | 🔴 P0 | main.py | System prompt is 5 words, no format spec |
| FLAW-004 | 🔴 P0 | order_parser.py | Fallback orders have no bot_id, never assigned |
| FLAW-005 | 🔴 P0 | main.py/qwen_engine.py | 128 max_tokens too small for any useful output |
| FLAW-006 | 🟡 P1 | rl_agent.py | Key mismatch: 'distance' vs 'distance_to_player' |
| FLAW-007 | 🟡 P1 | rl_agent.py | Q-table never trained (update() never called) |
| FLAW-008 | 🟡 P1 | context_builder.py | Raw 30 floats sent to Qwen, uninterpretable |
| FLAW-009 | 🟡 P1 | rag_retriever.py | FAISS results have no tactical labels |
| FLAW-010 | 🟡 P1 | tactical_playbook.json | No behavior-reactive rules |
| FLAW-011 | 🟢 P2 | irl_agent.py | Never called during gameplay |
| FLAW-012 | 🟢 P2 | bot_visibility.py | Never called during gameplay |
| FLAW-013 | 🟢 P2 | bot_types.py | Config assigned but never applied |
| FLAW-014 | 🟢 P2 | rag_retriever.py | Dynamic tactic recording never used |
| FLAW-015 | 🟢 P2 | tactical_db.py | Bot-type and counter-tactic queries unused |
| FLAW-016 | 🔵 P3 | player_model.py | 5 duplicate/dead vector dimensions |
| FLAW-017 | 🔵 P3 | vector_db.py | Unbounded vector storage growth |

---

*Next: [09_tactical_playbook_reference.md](09_tactical_playbook_reference.md) — All existing and proposed tactical rules*
