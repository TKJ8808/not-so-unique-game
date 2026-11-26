# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-cca5e3f8e03591ed46ff
"""MatchBrain: per-match decision loop shared by the simulator and the server.

Every `window_s` seconds it:
  1. computes v2 features and the advantage for the finished window,
  2. rewards the previous decision and updates the policy (unless frozen),
  3. builds the next context, labels the archetype (explanation only),
  4. selects the next counter plan and logs its propensity.
Template orders are refreshed every `order_refresh_s` seconds.

Pure Python + numpy; no asyncio, so it runs in-process in simulator workers.
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass, field

import numpy as np

from brain.archetypes import ArchetypeModel
from brain.features import (CONTEXT_DIM, FEATURE_NAMES, SCHEMA_VERSION, FeatureStats,
                            WindowAccumulator, compute_features)
from brain.plans import PLAN_NAMES, PLANS, CoverIndex, PlanState, TacticalView, generate_orders
from brain.reward import IDLE_REWARD, REWARDS, in_band

_IDX = {n: i for i, n in enumerate(FEATURE_NAMES)}

# Damage-mode predicates for counter-effectiveness (logged only, never rewarded).
_MODE = {
    "RUSHER": lambda ev: ev.get("dist", 99) < 15.0,
    "CAMPER": lambda ev: ev.get("cover") and not ev.get("moving"),
    "LONG_RANGE": lambda ev: ev.get("dist", 0) > 45.0,
    "FLANKER": lambda ev: ev.get("strafing", False),
    "PANICKER": lambda ev: True,
    "METHODICAL": lambda ev: ev.get("cover", False),
}


def _sigmoid(v: float) -> float:
    return 1.0 / (1.0 + math.exp(-v))


@dataclass
class SessionState:
    """Player memory carried across the matches of one session."""
    z_ema: list | None = None
    adv_ema: float = 0.5
    mode_baseline: dict = field(default_factory=dict)
    windows_seen: int = 0


@dataclass
class BrainConfig:
    window_s: float = 20.0
    order_refresh_s: float = 2.0
    reward: str = "linear"
    ema_alpha: float = 0.5
    learn: bool = True
    min_window_s: float = 5.0
    # Which context the policy sees: "full", "behavior" (player features only)
    # or "battlefield" (no player features; tests whether reading the player helps).
    context: str = "full"
    # Reward for windows without combat. 0.5 is the plan's spec; lower values
    # penalize "avoid the player" strategies (a reward-hacking risk).
    idle_reward: float = IDLE_REWARD


class MatchBrain:
    def __init__(self, policy, stats: FeatureStats, archetypes: ArchetypeModel,
                 config: BrainConfig | None = None, session: SessionState | None = None,
                 match_id: str = "m0", meta: dict | None = None, update_gate=None):
        """update_gate(record, accumulator) -> bool decides whether a window may update
        the shared policy (server: influence caps and plausibility). None = always."""
        self.update_gate = update_gate
        self.order_source = "template"   # set to "llm" when LLM orders were applied this window
        self.policy = policy
        self.stats = stats
        self.arch = archetypes
        self.cfg = config or BrainConfig()
        self.session = session or SessionState()
        self.reward_fn = REWARDS[self.cfg.reward]
        self.match_id = match_id
        self.meta = meta or {}
        self.records: list[dict] = []
        self.plan_switches = 0
        self.spoof_until = 0.0

    # ------------------------------------------------------------ lifecycle
    def start_match(self, t: float, level: int, round_duration: float, cover_points: list,
                    contested: list, world_size=(800.0, 600.0), world_bounds=None) -> dict:
        self.level = level
        self.round_duration = round_duration
        self.cover = CoverIndex(cover_points)
        self.contested = contested
        self.world_size = world_size
        self.world_bounds = world_bounds
        self.acc = WindowAccumulator(t)
        self.latest = None
        self.bot_hp_pool = 400.0
        self.player_max_hp = 100.0
        self.pickups: list = []
        self.window_idx = 0
        self.next_order_t = t
        self.x = self._context(None, t)
        return self._decide(t)

    def on_event(self, ev: dict) -> None:
        self.acc.add_event(ev)

    def set_hp_pools(self, bot_hp_pool: float, player_max_hp: float) -> None:
        """Explicit HP pools from the roster (server path). Overrides the first-sample estimate."""
        self.bot_hp_pool = max(1.0, float(bot_hp_pool))
        self.player_max_hp = max(1.0, float(player_max_hp))
        self._pools_fixed = True

    def on_state(self, sample: dict) -> None:
        if self.latest is None and not getattr(self, "_pools_fixed", False):
            # Opponent HP pools for the HP-race advantage, fixed at match start.
            self.bot_hp_pool = max(1.0, float(sum(b[3] for b in sample["bots"])))
            self.player_max_hp = float(sample.get("max_hp", 100.0))
        self.latest = sample
        self.acc.add_sample(sample)

    def set_pickups(self, pickups: list) -> None:
        self.pickups = pickups

    def tick(self, t: float) -> dict:
        out = {}
        if t - self.acc.t0 >= self.cfg.window_s:
            self._close_window(t)
            out.update(self._decide(t))
        if t >= self.next_order_t and self.latest is not None:
            out["orders"] = self._orders(t)
            self.next_order_t = t + self.cfg.order_refresh_s
        return out

    def end_match(self, t: float, outcome: str) -> None:
        if t - self.acc.t0 >= self.cfg.min_window_s or not self.records:
            self._close_window(t, final=True, outcome=outcome)

    # -------------------------------------------------------------- internals
    def _context(self, raw: dict | None, t: float) -> np.ndarray:
        s = self.session
        if raw is not None:
            z = self.stats.normalize(raw)
            if s.z_ema is None:
                s.z_ema = z
            else:
                a = self.cfg.ema_alpha
                s.z_ema = [a * zi + (1 - a) * ei for zi, ei in zip(z, s.z_ema)]
        beh = s.z_ema if s.z_ema is not None else [0.0] * len(FEATURE_NAMES)
        lat = self.latest
        if lat is not None and lat["bots"]:
            alive = [b for b in lat["bots"] if b[4]]
            bots_alive = len(alive) / len(lat["bots"])
            bot_hp = (sum(b[3] for b in alive) / len(alive) / 100.0) if alive else 0.0
            php = lat["hp"] / 100.0
        else:
            bots_alive, bot_hp, php = 1.0, 0.8, 1.0
        ctx = [bots_alive, bot_hp, php, min(1.0, t / self.round_duration), min(1.0, self.level / 3.0), s.adv_ema]
        if self.cfg.context == "battlefield":
            beh = [0.0] * len(FEATURE_NAMES)
        elif self.cfg.context == "behavior":
            ctx = [0.0] * len(ctx)
        x = np.asarray(list(beh) + ctx + [1.0], dtype=float)
        assert x.shape[0] == CONTEXT_DIM
        return x

    def _decision_info(self) -> dict:
        beh = self.session.z_ema
        if beh is None:
            return {"archetype": None, "scores": None, "pressure": 0.5, "aggression": 0.5}
        label, scores = self.arch.label(beh)
        pressure = _sigmoid((beh[_IDX["burstiness"]] + beh[_IDX["off_task_rate"]] + beh[_IDX["iki_cv"]]) / 3.0)
        aggression = _sigmoid((beh[_IDX["approach_rate"]] + beh[_IDX["fire_rate"]] + beh[_IDX["apm"]]) / 3.0)
        return {"archetype": label, "scores": scores, "pressure": pressure, "aggression": aggression}

    def _decide(self, t: float) -> dict:
        info = self._decision_info()
        # Only the simulator's oracle reference policy may read the true archetype.
        info["archetype_true"] = self.meta.get("archetype_true")
        info["skill_true"] = self.meta.get("skill")
        vec = -self.x if time.monotonic() < self.spoof_until else self.x
        arm, prop, probs, ucb = self.policy.select(vec, info)
        prev = getattr(self, "plan", None)
        self.arm = arm
        self.plan = PLAN_NAMES[arm]
        if prev is not None and prev != self.plan:
            self.plan_switches += 1
        self.prop, self.probs, self.ucb = prop, probs, ucb
        self.info = info
        self.decision_t = t
        self.plan_state = PlanState(self.plan)
        spec = PLANS[self.plan]
        self.aim_noise = spec.aim_noise * (0.5 + info["pressure"])
        self.next_order_t = t
        return {"plan": {"window_id": self.window_idx, "plan_id": self.plan,
                         "strategy_vector": list(spec.strategy_vector), "formation": spec.formation,
                         "aim_noise": self.aim_noise, "fire_mult": spec.fire_mult, "lead": spec.lead,
                         "archetype": {"label": info["archetype"], "scores": info["scores"],
                                       "signals": self.arch.signals(self.session.z_ema)
                                       if self.session.z_ema is not None else []},
                         "rationale": spec.rationale, "propensity": prop}}

    def mark_llm_orders(self) -> None:
        """Record that LLM-written orders were applied in the current window."""
        self.order_source = "llm"

    def tactical_view(self, t: float) -> TacticalView | None:
        lat = self.latest
        if lat is None:
            return None
        bots = [{"id": b[0], "x": b[1], "z": b[2], "hp": b[3], "alive": b[4]} for b in lat["bots"]]
        return TacticalView(t=t, player_pos=lat["pos"], player_vel=lat["vel"], player_hp=lat["hp"],
                            bots=bots, cover=self.cover, pickups=self.pickups,
                            contested=self.contested, world_size=self.world_size,
                            world_bounds=self.world_bounds)

    def _orders(self, t: float) -> list[dict]:
        view = self.tactical_view(t)
        return [o.as_dict() for o in generate_orders(self.plan, view, self.plan_state)]

    def _counter_eff(self, label: str | None, acc: WindowAccumulator, dur: float):
        if label is None:
            return None
        pred = _MODE[label]
        dps = sum(ev["amount"] for ev in acc.dealt_events if pred(ev)) / max(dur, 1e-3)
        base = self.session.mode_baseline.get(label)
        eff = None
        if base is not None and base > 0.05:
            eff = max(-1.0, min(1.0, 1.0 - dps / base))
        self.session.mode_baseline[label] = dps if base is None else 0.7 * base + 0.3 * dps
        return eff

    def _close_window(self, t: float, final: bool = False, outcome: str | None = None) -> None:
        acc = self.acc
        dur = t - acc.t0
        raw = compute_features(acc, t)
        idle = not acc.combat
        adv = acc.advantage(self.bot_hp_pool, self.player_max_hp)
        r = self.cfg.idle_reward if idle else self.reward_fn(adv)
        ce = self._counter_eff(self.info["archetype"], acc, dur)
        rec = {
            "match_id": self.match_id, "window": self.window_idx, "t0": acc.t0, "t1": t,
            "plan": self.plan, "propensity": self.prop, "probs": self.probs,
            "x": [round(float(v), 4) for v in self.x],
            "archetype_pred": self.info["archetype"],
            "advantage": adv, "damage_share": acc.damage_share(), "reward": r, "idle": idle,
            "in_band": (not idle) and in_band(adv),
            "dealt": acc.damage_dealt, "taken": acc.damage_taken, "kills": acc.kills,
            "deaths": acc.deaths, "counter_eff": ce, "order_source": self.order_source,
            "schema_version": SCHEMA_VERSION, "policy_version": getattr(self.policy, "version", 0),
            "final": final, "outcome": outcome, "features": raw,
        }
        rec.update(self.meta)
        allowed = self.update_gate(rec, acc) if self.update_gate is not None else True
        rec["used_for_update"] = bool(self.cfg.learn and allowed)
        if rec["used_for_update"]:
            self.policy.update(self.arm, self.x, r)
        if not idle:
            self.session.adv_ema = 0.7 * self.session.adv_ema + 0.3 * adv
        self.order_source = "template"
        self.records.append(rec)
        self.session.windows_seen += 1
        self.window_idx += 1
        self.acc = WindowAccumulator(t)
        self.x = self._context(raw, t)
