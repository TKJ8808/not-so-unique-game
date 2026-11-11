# 09 — Tactical Playbook Reference

> **Status (2026-10-23):** the playbook is still used. The brain server adds up to 3 matching rules to each LLM prompt; conditions are evaluated with the safe evaluator `brain/rules.py`.

## Overview

The tactical playbook (`rag_system/tactical_playbook.json`) contains the rules that the RAG retriever uses to advise the Qwen LLM. This document lists all 20 existing rules, their current activation status, and 8 proposed behavior-reactive rules.

---

## Existing Rules (T001–T020)

### Currently Functional

| Rule | Phase | Condition | Status | Why |
|---|---|---|---|---|
| T003 | COMBAT | `bot_health < 20` | ✅ Always fires | Bug: unknown variable → 0, and 0 < 20 is True |

### Never Activate (Missing game_state Variables)

| Rule | Phase | Condition | Missing Variable | Tactic |
|---|---|---|---|---|
| T001 | COMBAT | `player_health < 30 AND player_near_cover` | Works if player_health < 30 (rare) | RUSH — Press wounded hiding player |
| T002 | COMBAT | `player_has_sniper` | `player_has_sniper` | FLANK — Close distance from sides |
| T004 | SCOUTING | `player_unseen_time > 10` | `player_unseen_time` | SEARCH — Spread out and sweep |
| T005 | COMBAT | `player_reloading` | `player_reloading` | PUSH — Close in during reload |
| T006 | DEFENSE | `base_under_attack` | `base_under_attack` | DEFEND — Return to base perimeter |
| T007 | COMBAT | `player_using_explosives` | `player_using_explosives` | SCATTER — Increase spacing |
| T008 | RESOURCE | `ammo_low` | `ammo_low` | SCAVENGE — Secure ammo caches |
| T009 | COMBAT | `player_cornered` | `player_cornered` | PIN DOWN — Suppress and eliminate |
| T010 | DEFENSE | `chokepoint_breached` | `chokepoint_breached` | FALL BACK — Retreat to secondary |
| T011 | SCOUTING | `suspected_ambush` | `suspected_ambush` | PROBE — Scout ahead with overwatch |
| T012 | COMBAT | `outnumbered` | `outnumbered` | GUERRILLA — Hit and run |
| T013 | COMBAT | `player_stationary` | `player_stationary` | ARTILLERY — Use grenades/heavy weapons |
| T014 | DEFENSE | `vip_exposed` | `vip_exposed` | BODYGUARD — Barrier around objective |
| T015 | RESOURCE | `health_pack_nearby AND bot_health < 50` | `health_pack_nearby` | RECOVER — Secure health resource |
| T016 | COMBAT | `player_charging` | `player_charging` | KITE — Fall back while firing |
| T017 | SCOUTING | `high_ground_available` | `high_ground_available` | SECURE VANTAGE — Take high ground |
| T018 | COMBAT | `crossfire_setup` | `crossfire_setup` | CROSSFIRE — 90° angle positions |
| T019 | DEFENSE | `flank_exposed` | `flank_exposed` | REFUSE FLANK — Protect vulnerable side |
| T020 | EMERGENCY | `squad_wiped` | `squad_wiped` | SURVIVE — Evade and wait |

---

## Detailed Rule Breakdown

### T001 — RUSH
```json
{
  "id": "T001",
  "phase": "COMBAT",
  "condition": "player_health < 30 AND player_near_cover",
  "tactic": "RUSH - Player is wounded and hiding. Press advantage before they heal.",
  "formation": "PINCER",
  "priority": "HIGH",
  "applicable_bots": ["SCOUT", "FLANKER"]
}
```
**When it should fire:** Player is below 30 HP and near a wall/cover object.
**Formation PINCER:** Two groups attack from opposite sides of the player's cover.
**Currently fires:** Only if player_health actually drops below 30 (very specific).

### T003 — RETREAT (The Always-On Bug)
```json
{
  "id": "T003",
  "phase": "COMBAT",
  "condition": "bot_health < 20",
  "tactic": "RETREAT - Bot is heavily damaged. Fall back to cover and wait for reinforcement.",
  "formation": "DEFENSIVE",
  "priority": "CRITICAL",
  "applicable_bots": ["ANY"]
}
```
**When it should fire:** When any bot's HP drops below 20.
**Bug:** `bot_health` is not in game_state → replaced with `False` (0) → `0 < 20` → always True.
**Impact:** This CRITICAL priority rule dominates every RAG retrieval, pushing the doctrine to always recommend RETREAT.

### T008 — SCAVENGE
```json
{
  "id": "T008",
  "phase": "RESOURCE",
  "condition": "ammo_low",
  "tactic": "SCAVENGE - Fall back to secure ammo caches.",
  "formation": "PAIR",
  "priority": "MEDIUM",
  "applicable_bots": ["ANY"]
}
```
**When it should fire:** When bots are running low on ammunition.
**Missing:** `ammo_low` is never set in game_state. Easy to add: `any(b.ammo < 5 for b in self.bots if b.alive)`.

---

## Proposed New Rules — Behavior-Reactive (BV001–BV008)

These rules trigger based on the **human behavior vector** traits, enabling the AI to adapt its tactics to the player's playstyle.

### BV001 — KITE (Counter Aggressive Player)
```json
{
  "id": "BV001",
  "phase": "COMBAT",
  "condition": "player_aggressive AND player_health > 60",
  "tactic": "KITE - Player is aggressive with high health. Maintain distance, fire while retreating. Do NOT engage head-on. Let the player waste ammo chasing.",
  "formation": "RETREATING_LINE",
  "priority": "HIGH",
  "applicable_bots": ["ANY"],
  "counter_to": "aggressive_rusher",
  "behavior_trigger": "aggression_score > 0.6"
}
```
**Rationale:** Aggressive players rush in. Making bots retreat while firing wastes the player's health and ammo without risk.

### BV002 — PINCER (Counter Camping Player)
```json
{
  "id": "BV002",
  "phase": "COMBAT",
  "condition": "player_camping",
  "tactic": "PINCER - Player is stationary/camping. Surround from multiple angles simultaneously. At least 2 bots must approach from different compass directions.",
  "formation": "PINCER",
  "priority": "HIGH",
  "applicable_bots": ["FLANKER", "SCOUT"],
  "counter_to": "camper",
  "behavior_trigger": "movement_speed_mean < 0.01"
}
```
**Rationale:** Campers hold one angle. Multiple attack vectors force them out of position.

### BV003 — PREDICT (Counter Evasive Player)
```json
{
  "id": "BV003",
  "phase": "COMBAT",
  "condition": "player_dodging AND player_aggressive",
  "tactic": "PREDICT - Player dodges frequently while attacking. Use area denial. Form triangle around predicted player path. Cut off escape routes rather than chasing.",
  "formation": "TRIANGLE",
  "priority": "HIGH",
  "applicable_bots": ["ANY"],
  "counter_to": "evasive_aggressor",
  "behavior_trigger": "dodge_frequency > 0.7 AND aggression_score > 0.4"
}
```
**Rationale:** Evasive players are hard to hit individually. A formation creates overlapping fields of fire.

### BV004 — DENY HEALING (Resource Denial)
```json
{
  "id": "BV004",
  "phase": "RESOURCE",
  "condition": "player_health < 40",
  "tactic": "DENY_HEALING - Player is wounded. Send fastest bot to intercept nearest health pack BEFORE the player reaches it. Other bots maintain pressure but do not overcommit.",
  "formation": "INTERCEPT",
  "priority": "CRITICAL",
  "applicable_bots": ["SCOUT", "FLANKER"],
  "counter_to": "wounded_player",
  "behavior_trigger": "player_health < 40"
}
```
**Rationale:** Cutting off healing turns a wounded player into an eliminated player.

### BV005 — EXECUTE (Finish Wounded Player)
```json
{
  "id": "BV005",
  "phase": "COMBAT",
  "condition": "player_health < 25",
  "tactic": "EXECUTE - Player is critically wounded. ALL units converge on player position immediately. Maximum aggression. End the fight NOW before player recovers.",
  "formation": "CONVERGE",
  "priority": "CRITICAL",
  "applicable_bots": ["ANY"],
  "counter_to": "critical_player",
  "behavior_trigger": "player_health < 25"
}
```
**Rationale:** When the player is nearly dead, hesitation lets them escape to a health pack.

### BV006 — GUERRILLA (Weakened Squad vs Strong Player)
```json
{
  "id": "BV006",
  "phase": "COMBAT",
  "condition": "bot_health_avg < 40 AND player_health > 70",
  "tactic": "GUERRILLA - Squad is weakened against healthy player. Hit-and-run. One bot fires then retreats while another repositions. NEVER commit to sustained firefight. Preserve remaining forces.",
  "formation": "DISPERSED",
  "priority": "HIGH",
  "applicable_bots": ["ANY"],
  "counter_to": "health_disadvantage",
  "behavior_trigger": "avg_bot_hp < 40 AND player_health > 70"
}
```
**Rationale:** Weakened bots lose direct fights. Guerrilla tactics trade time for survivability.

### BV007 — LAST STAND (Few Bots Remaining)
```json
{
  "id": "BV007",
  "phase": "COMBAT",
  "condition": "outnumbered",
  "tactic": "LAST_STAND - Few bots remain. Group together near cover. Focus fire on player from protected position. Make the player come to you.",
  "formation": "DEFENSIVE_CLUSTER",
  "priority": "CRITICAL",
  "applicable_bots": ["ANY"],
  "counter_to": "attrition_loss",
  "behavior_trigger": "alive_bots < 2"
}
```
**Rationale:** Lone bots are easy pickings. Grouping multiplies firepower.

### BV008 — RESUPPLY (Ammo Conservation)
```json
{
  "id": "BV008",
  "phase": "RESOURCE",
  "condition": "ammo_low",
  "tactic": "RESUPPLY - Low ammo across squad. Nearest bot to ammo_cache should collect while others provide cover. Do NOT waste remaining ammo on long-range shots.",
  "formation": "ESCORT",
  "priority": "HIGH",
  "applicable_bots": ["ANY"],
  "counter_to": "resource_depletion",
  "behavior_trigger": "any bot ammo < 5"
}
```
**Rationale:** Bots without ammo are useless. Coordinated resupply prevents the squad from going dry.

---

## Formation Reference

| Formation | Shape | Bot Positions | Best For |
|---|---|---|---|
| PINCER | Two groups flanking | 2 bots left, 2 bots right of target | Camping players |
| TRIANGLE | Equilateral triangle | 120° spacing around target | Evasive players |
| LINE | Side-by-side | Equal spacing, same direction | Sweeping areas |
| CIRCLE | Ring around target | Equal angular spacing | Base defense |
| V_SHAPE | V pointing at target | 2 arms extending back | Advancing assault |
| L_SHAPE | 90° angle | One group ahead, one perpendicular | Crossfire |
| CONVERGE | All rushing center | Direct paths to target | Kill confirmation |
| DISPERSED | Spread wide | Maximum spacing | Guerrilla / survival |
| RETREATING_LINE | Backing up in line | Moving away from target while facing it | Kiting aggressor |
| DEFENSIVE_CLUSTER | Tight group near cover | All bots within 5m radius | Last stand |
| INTERCEPT | Heading off target | Cut between player and destination | Resource denial |
| ESCORT | 1 mover + N guards | 1 bot moves, others overwarch | Resupply runs |

---

*Next: [10_formation_system.md](10_formation_system.md) — How formations should be executed in code*
