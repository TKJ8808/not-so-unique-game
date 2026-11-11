# 10 — Formation System (Proposed)

> **Status (2026-10-23):** still a proposal. Each plan carries a formation name (`brain/plans.py`) that is sent in the `plan` message, but no code arranges bots into formations; positions come from the plan's role offsets.

## Overview

Currently, Qwen can reference formations (PINCER, TRIANGLE, LINE, etc.) in its orders, and the tactical playbook specifies formations per rule. However, **no code exists to execute formations**. When a bot receives an order like `"FLANK"`, it simply moves perpendicular to the player. There is no coordination between bots.

This document proposes a formation execution system.

---

## Current State: No Formation Logic

### What Happens Now

```python
# bot.py — all bots compute movement independently
if action in ["CHASE", "ATTACK"]:
    dx = target_pos[0] - self.x    # Move directly toward player
    dz = target_pos[2] - self.z

elif action == "FLANK":
    dx = -(target_pos[2] - self.z)  # Move perpendicular
    dz = (target_pos[0] - self.x)

elif action in ["RETREAT", "FLEE"]:
    dx = self.x - target_pos[0]    # Move directly away
    dz = self.z - target_pos[2]
```

**Problems:**
1. All bots flank in the same perpendicular direction (they clump together)
2. No bot knows where other bots are positioned
3. No concept of "formation slots" or "assigned positions"
4. Bots can't coordinate converge/pincer/triangle patterns

---

## Proposed Architecture

### Formation Manager (New File: `bot_ai/formation_manager.py`)

A centralized coordinator that assigns positions to bots based on the active formation:

```
┌─────────────────────────────────────────────┐
│           FormationManager                   │
│                                              │
│  Input:                                      │
│    - Active formation name (e.g. "TRIANGLE") │
│    - Target position (player location)       │
│    - List of alive bot positions             │
│    - Formation radius / spacing              │
│                                              │
│  Output:                                     │
│    - Dict[bot_id, (target_x, target_z)]      │
│    - Each bot gets a unique slot position     │
│                                              │
│  Called by: main.py (after LLM order parsed)  │
│  Consumed by: bot.py (replaces dx/dz calc)   │
└─────────────────────────────────────────────┘
```

---

## Formation Definitions

### TRIANGLE Formation
```
                    Player
                      ▲
                     / \
                    /   \
                   /     \
                Bot0    Bot1
                   \     /
                    \   /
                     \ /
                    Bot2
```

**Slot computation:**
```python
def triangle_slots(target, num_bots, radius=15.0):
    """Place bots at vertices of equilateral triangle around target."""
    slots = []
    for i in range(num_bots):
        angle = (2 * math.pi * i / max(num_bots, 3)) - math.pi / 2
        x = target[0] + radius * math.cos(angle)
        z = target[2] + radius * math.sin(angle)
        slots.append((x, z))
    return slots
```

### PINCER Formation
```
    Bot0 ──────►  Player  ◄────── Bot2
    Bot1 ──────►          ◄────── Bot3
         LEFT WING         RIGHT WING
```

**Slot computation:**
```python
def pincer_slots(target, bots, radius=20.0):
    """Split bots into two groups attacking from opposite sides."""
    slots = []
    half = len(bots) // 2
    for i in range(len(bots)):
        if i < half:
            # Left wing: approach from -90 degrees
            angle = math.pi + (i * 0.3)
        else:
            # Right wing: approach from +90 degrees
            angle = 0 + ((i - half) * 0.3)
        x = target[0] + radius * math.cos(angle)
        z = target[2] + radius * math.sin(angle)
        slots.append((x, z))
    return slots
```

### CIRCLE Formation
```
              Bot0
            /      \
        Bot3        Bot1
            \      /
              Bot2
```

**Slot computation:**
```python
def circle_slots(target, num_bots, radius=12.0):
    """Evenly space bots in a ring around target."""
    slots = []
    for i in range(num_bots):
        angle = 2 * math.pi * i / num_bots
        x = target[0] + radius * math.cos(angle)
        z = target[2] + radius * math.sin(angle)
        slots.append((x, z))
    return slots
```

### LINE Formation
```
    Bot0    Bot1    Bot2    Bot3
     ─────────────────────────►  (sweep direction)
```

**Slot computation:**
```python
def line_slots(target, num_bots, spacing=8.0, facing_angle=0):
    """Line bots up side-by-side, perpendicular to facing direction."""
    slots = []
    offset = -(num_bots - 1) * spacing / 2
    perp_x = math.cos(facing_angle + math.pi/2)
    perp_z = math.sin(facing_angle + math.pi/2)
    for i in range(num_bots):
        x = target[0] + (offset + i * spacing) * perp_x
        z = target[2] + (offset + i * spacing) * perp_z
        slots.append((x, z))
    return slots
```

### V_SHAPE Formation
```
                  Bot0
                /
    Bot1      /
            /
          Target ──────► (direction of advance)
            \
    Bot2      \
                \
                  Bot3
```

### L_SHAPE Formation (Crossfire)
```
    Bot0 ─── Bot1
                │
                │
                Bot2 ─── Bot3
                
    (90° angle creates crossfire on target)
```

### CONVERGE Formation
```
    Bot0 ──────┐
               │
    Bot1 ──────┤
               ├──► Player (all rush)
    Bot2 ──────┤
               │
    Bot3 ──────┘
```

### DISPERSED Formation
```
    Bot0                    Bot1
    
    
    
    
                Bot2
    
    
    Bot3
    
    (Maximum spacing, minimum clustering)
```

### RETREATING_LINE Formation
```
              Player
                │
                │ (advancing)
                ▼
    Bot0    Bot1    Bot2    Bot3
     ◄──────────────────────────  (all retreating while facing player)
```

### DEFENSIVE_CLUSTER Formation
```
         ┌─────────┐
         │Bot0 Bot1 │
         │  (cover) │
         │Bot2 Bot3 │
         └─────────┘
    (All within 5m radius, near wall/cover)
```

---

## Integration Point

### In main.py (after LLM order parsing):
```python
# After parsing orders, compute formation positions
if active_formation and active_formation != "NONE":
    formation_targets = formation_manager.compute_slots(
        formation=active_formation,
        target=player.get_3d_pos(),
        bots=[b for b in self.bots if b.alive],
        arena=self.arena
    )
    # Assign each bot its formation target
    for bot_id, (fx, fz) in formation_targets.items():
        for bot in self.bots:
            if bot.id == bot_id:
                bot.formation_target = (fx, 0.0, fz)
```

### In bot.py (movement computation):
```python
# If bot has a formation target, move toward it instead of directly at/away from player
if hasattr(self, 'formation_target') and self.formation_target:
    dx = self.formation_target[0] - self.x
    dz = self.formation_target[2] - self.z
    
    # Once at formation position, face the player
    if math.hypot(dx, dz) < 2.0:
        # At position — aim at player and fire
        dx = target_pos[0] - self.x
        dz = target_pos[2] - self.z
        self.formation_target = None  # Formation achieved
```

---

## Formation Selection Logic

The formation should come from the LLM order or the RAG tactical rule:

```python
# Priority order:
# 1. LLM explicitly specifies formation in JSON response
# 2. RAG rule's formation field
# 3. Default to DISPERSED

active_formation = None

# From LLM response:
if orders.formation:
    active_formation = orders.formation

# From RAG rule (if LLM didn't specify):
if not active_formation:
    for result in rag_results:
        if result.get('source') == 'db':
            rule = result.get('rule', {})
            active_formation = rule.get('formation')
            if active_formation:
                break
```

---

## Key Design Decisions

| Decision | Choice | Rationale |
|---|---|---|
| Centralized vs distributed | Centralized (FormationManager) | Bots need global knowledge of each other's positions |
| Formation persistence | Cleared after reaching position | Prevents bots from permanently chasing formation slots |
| Collision with walls | Formation manager checks arena | Slots that land in walls are pushed to nearest open position |
| Fewer bots than slots | Skip slots evenly | 2 bots in triangle → use slots 0 and 2 |
| Formation + individual action | Formation overrides movement, not combat | Bots still fire/dodge independently while moving to slot |

---

*This completes the AI System Documentation.*

*Return to [README.md](README.md) for the full index.*
