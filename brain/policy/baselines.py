# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-e827fbfb4e783199c889
"""Baseline policies for comparison with LinUCB."""
from __future__ import annotations

import math
import random

from brain.plans import DESIGNER_TABLE


class DesignerTablePolicy:
    """Fixed designer counter table keyed by the archetype label (no learning)."""
    kind = "designer"
    frozen = True
    version = 0
    n_updates = 0

    def __init__(self, arms: list[str], default: str = "SPREAD_HUNT"):
        self.arms = list(arms)
        self.default = default

    def select(self, x, info: dict | None = None):
        label = (info or {}).get("archetype")
        plan = DESIGNER_TABLE.get(label, self.default) if label else self.default
        a = self.arms.index(plan)
        p = [0.0] * len(self.arms)
        p[a] = 1.0
        return a, 1.0, p, None

    def update(self, arm, x, r):
        pass


class FixedPlanPolicy(DesignerTablePolicy):
    kind = "fixed"

    def __init__(self, arms: list[str], plan: str):
        super().__init__(arms, default=plan)

    def select(self, x, info=None):
        a = self.arms.index(self.default)
        p = [0.0] * len(self.arms)
        p[a] = 1.0
        return a, 1.0, p, None


class OracleTablePolicy(DesignerTablePolicy):
    """Simulation-only upper reference: best fixed plan per (true archetype, skill band).

    The table is measured from the fixed-plan sweep; real players never expose
    their true archetype, so this policy cannot be deployed.
    """
    kind = "oracle"

    def __init__(self, arms: list[str], table: dict):
        super().__init__(arms)
        self.table = table

    def select(self, x, info=None):
        info = info or {}
        arch = info.get("archetype_true")
        skill = info.get("skill_true") or 0.5
        band = "low" if skill < 0.43 else ("mid" if skill < 0.67 else "high")
        plan = self.table.get(f"{arch}|{band}") or self.table.get(arch) or self.default
        a = self.arms.index(plan)
        p = [0.0] * len(self.arms)
        p[a] = 1.0
        return a, 1.0, p, None


class RandomPolicy:
    kind = "random"
    frozen = True

    def __init__(self, arms: list[str], seed: int = 0):
        self.arms = list(arms)
        self.rng = random.Random(seed)

    def select(self, x, info=None):
        a = self.rng.randrange(len(self.arms))
        k = len(self.arms)
        return a, 1.0 / k, [1.0 / k] * k, None

    def update(self, arm, x, r):
        pass


class LegacyBanditPolicy:
    """Port of the original meta_controller.py logic onto the plan arms.

    Non-contextual UCB1 with epsilon = 0.15 and the two hard overrides
    (pressure > 0.75 -> defensive/evasive, aggression > 0.8 -> counter/ambush),
    mapped to PRESSURE_RELIEF/SPREAD_HUNT and AMBUSH_CHOKE/BAIT_AND_PUNISH.
    It is credited per window (more generous than the original's once-per-round).
    """
    kind = "legacy"
    frozen = False

    def __init__(self, arms: list[str], seed: int = 0, epsilon: float = 0.15):
        self.arms = list(arms)
        self.rng = random.Random(seed)
        self.epsilon = epsilon
        self.counts = [1.0] * len(arms)
        self.rewards = [0.5] * len(arms)
        self.total = float(len(arms))

    def select(self, x, info=None):
        info = info or {}
        k = len(self.arms)
        pressure = info.get("pressure", 0.5)
        aggression = info.get("aggression", 0.5)
        if pressure > 0.75:
            choices = ["PRESSURE_RELIEF", "SPREAD_HUNT"]
            a = self.arms.index(self.rng.choice(choices))
            p = [0.5 if self.arms[i] in choices else 0.0 for i in range(k)]
            return a, 0.5, p, None
        if aggression > 0.8:
            choices = ["AMBUSH_CHOKE", "BAIT_AND_PUNISH"]
            a = self.arms.index(self.rng.choice(choices))
            p = [0.5 if self.arms[i] in choices else 0.0 for i in range(k)]
            return a, 0.5, p, None
        scores = [self.rewards[i] / self.counts[i] + math.sqrt(2 * math.log(self.total + 1) / (self.counts[i] + 1))
                  for i in range(k)]
        best = max(range(k), key=lambda i: scores[i])
        p = [self.epsilon / k] * k
        p[best] += 1.0 - self.epsilon
        if self.rng.random() < self.epsilon:
            a = self.rng.randrange(k)
        else:
            a = best
        return a, p[a], p, scores

    def update(self, arm, x, r):
        self.counts[arm] += 1
        self.rewards[arm] += r
        self.total += 1
