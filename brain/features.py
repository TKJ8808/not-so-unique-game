# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-0b949c9352be92eef62f
"""Feature extractor v2.

Computes measured player-behavior features per decision window from
protocol-style events and 10 Hz state samples. Every feature has a stated
formula and unit; nothing is a placeholder constant.

Event dicts (subset of protocol v1):
  {"t", "kind": "key", "cat"}            key category (no raw keycodes)
  {"t", "kind": "shot"}
  {"t", "kind": "hit", "dist", "amount"} player bullet hit a bot
  {"t", "kind": "damage_dealt", "amount", "dist", "cover", "moving"}
  {"t", "kind": "damage_taken", "amount", "source"}
  {"t", "kind": "pickup", "ptype"}
  {"t", "kind": "kill"} / {"t", "kind": "death"}
State samples:
  {"t", "pos": (x, z), "vel": (vx, vz), "yaw", "hp", "near_cover",
   "bots": [(id, x, z, hp, alive), ...]}
"""
from __future__ import annotations

import json
import math
import os
from collections import Counter

SCHEMA_VERSION = 2
MAX_SPEED = 12.0        # settings.PLAYER_SPEED
SIGHT_RANGE = 90.0      # settings.BOT_SIGHT_RANGE
MAX_FIRE_RATE = 1.0 / 0.15
N_KEY_CATS = 11

FEATURE_NAMES = [
    "move_fraction",        # share of samples with speed > 10% of max
    "speed_norm",           # mean speed / max speed
    "heading_change_rate",  # mean |d heading| per second while moving (rad/s)
    "strafe_ratio",         # mean |v . right(yaw)| / |v| while moving
    "jump_rate",            # JUMP keys per second
    "dash_rate",            # DASH keys per second
    "accuracy",             # (hits + 0.9) / (shots + 3)  (prior 0.3, weight 3)
    "fire_rate",            # shots per second / weapon max rate
    "reaction_time",        # median s from damage_taken to next shot or heading change (clip 1.5)
    "apm",                  # key events per minute
    "iki_mean",             # mean inter-key interval (ms)
    "iki_cv",               # std / mean of inter-key intervals
    "burstiness",           # share of intervals < 80 ms
    "input_entropy",        # Shannon entropy of key categories / log2(11)
    "off_task_rate",        # share of OTHER keys
    "engagement_distance",  # mean nearest-bot distance at shot time / sight range
    "approach_rate",        # mean closing speed toward nearest bot / max speed
    "retreat_after_damage", # share of damage events followed by moving away within 1 s
    "cover_proximity",      # share of samples with near_cover
    "stationary_streak",    # longest stationary run / window length
    "pickup_rate",          # pickups per minute
    "hp_mean",              # mean hp / 100
]
CONTEXT_NAMES = [
    "bots_alive_frac", "bot_hp_mean", "player_hp", "time_frac", "level_norm",
    "player_recent_advantage",
]
CONTEXT_DIM = len(FEATURE_NAMES) + len(CONTEXT_NAMES) + 1  # + bias

_STATS_PATH = os.path.join(os.path.dirname(__file__), "data", "feature_stats_v2.json")


class WindowAccumulator:
    """Collects one decision window of events and state samples."""

    def __init__(self, t0: float):
        self.t0 = t0
        self.samples: list[dict] = []
        self.keys: list[tuple[float, str]] = []
        self.shot_times: list[float] = []
        self.hits = 0
        self.damage_dealt = 0.0
        self.damage_taken_events: list[dict] = []
        self.damage_taken = 0.0
        self.dealt_events: list[dict] = []
        self.kills = 0
        self.deaths = 0
        self.pickups = 0

    def add_event(self, ev: dict) -> None:
        k = ev["kind"]
        if k == "key":
            self.keys.append((ev["t"], ev["cat"]))
        elif k == "shot":
            self.shot_times.append(ev["t"])
        elif k == "hit":
            self.hits += 1
        elif k == "damage_dealt":
            self.damage_dealt += ev["amount"]
            self.dealt_events.append(ev)
        elif k == "damage_taken":
            self.damage_taken += ev["amount"]
            self.damage_taken_events.append(ev)
        elif k == "kill":
            self.kills += 1
        elif k == "death":
            self.deaths += 1
        elif k == "pickup":
            self.pickups += 1

    def add_sample(self, s: dict) -> None:
        self.samples.append(s)

    @property
    def combat(self) -> bool:
        return (self.damage_dealt + self.damage_taken) > 0 or self.kills or self.deaths

    def damage_share(self, kill_weight: float = 25.0, eps: float = 1e-6) -> float:
        """Original v1 definition (kept for comparison). Biased: an even fight scores ~0.75
        because the bots' combined HP pool is ~4x the player's."""
        num = self.damage_dealt + kill_weight * self.kills
        den = num + self.damage_taken + kill_weight * self.deaths + eps
        return num / den

    def advantage(self, bot_hp_pool: float = 400.0, player_max_hp: float = 100.0, eps: float = 1e-9) -> float:
        """HP-race advantage: share of the opponent's HP pool each side removed this window.

        p = damage_dealt / bot_hp_pool,  b = damage_taken / player_max_hp,  a = p / (p + b).
        0.5 means both sides depleted equal fractions of their opponent (an even fight).
        """
        p = self.damage_dealt / max(bot_hp_pool, 1.0)
        b = self.damage_taken / max(player_max_hp, 1.0)
        return p / (p + b + eps) if (p + b) > 0 else 0.5


def _nearest_bot(sample: dict):
    px, pz = sample["pos"]
    best, best_d = None, math.inf
    for bid, bx, bz, _hp, alive in sample["bots"]:
        if not alive:
            continue
        d = math.hypot(bx - px, bz - pz)
        if d < best_d:
            best, best_d = (bid, bx, bz), d
    return best, best_d


def compute_features(acc: WindowAccumulator, t_end: float) -> dict:
    """Raw (unnormalized) v2 features for a window. Missing values are NaN."""
    dur = max(1e-3, t_end - acc.t0)
    s = acc.samples
    f = {name: math.nan for name in FEATURE_NAMES}

    # --- movement --------------------------------------------------------
    speeds, moving_flags, strafe, heading_changes = [], [], [], []
    prev_heading, prev_t = None, None
    approach = []
    longest, run = 0, 0
    dt_s = (s[-1]["t"] - s[0]["t"]) / max(1, len(s) - 1) if len(s) > 1 else 0.1
    for i, smp in enumerate(s):
        vx, vz = smp["vel"]
        sp = math.hypot(vx, vz)
        speeds.append(sp)
        mv = sp > 0.1 * MAX_SPEED
        moving_flags.append(mv)
        run = 0 if mv else run + 1
        longest = max(longest, run)
        if mv:
            yaw = math.radians(smp["yaw"])
            rx, rz = math.cos(yaw), math.sin(yaw)
            strafe.append(abs(vx * rx + vz * rz) / sp)
            heading = math.atan2(vx, -vz)
            if prev_heading is not None and smp["t"] > prev_t:
                d = abs((heading - prev_heading + math.pi) % (2 * math.pi) - math.pi)
                heading_changes.append(d / (smp["t"] - prev_t))
            prev_heading, prev_t = heading, smp["t"]
        else:
            prev_heading = None
        if i > 0:
            nb, d_now = _nearest_bot(smp)
            if nb is not None:
                prev = s[i - 1]
                ppx, ppz = prev["pos"]
                d_prev = math.hypot(nb[1] - ppx, nb[2] - ppz)
                dt = smp["t"] - prev["t"]
                if dt > 0 and d_now < SIGHT_RANGE * 1.5:
                    approach.append((d_prev - d_now) / dt / MAX_SPEED)
    if s:
        f["move_fraction"] = sum(moving_flags) / len(s)
        f["speed_norm"] = min(1.5, (sum(speeds) / len(s)) / MAX_SPEED)
        f["cover_proximity"] = sum(1 for smp in s if smp["near_cover"]) / len(s)
        f["stationary_streak"] = min(1.0, longest * dt_s / dur)
        f["hp_mean"] = sum(smp["hp"] for smp in s) / len(s) / 100.0
    if heading_changes:
        f["heading_change_rate"] = sum(heading_changes) / len(heading_changes)
    if strafe:
        f["strafe_ratio"] = sum(strafe) / len(strafe)
    if approach:
        f["approach_rate"] = max(-1.5, min(1.5, sum(approach) / len(approach)))

    # --- keys --------------------------------------------------------------
    keys = sorted(acc.keys)
    cats = [c for _, c in keys]
    f["jump_rate"] = cats.count("JUMP") / dur
    f["dash_rate"] = cats.count("DASH") / dur
    f["apm"] = len(keys) * 60.0 / dur
    if len(keys) >= 3:
        ikis = [(keys[i][0] - keys[i - 1][0]) * 1000.0 for i in range(1, len(keys))]
        m = sum(ikis) / len(ikis)
        sd = math.sqrt(sum((x - m) ** 2 for x in ikis) / len(ikis))
        f["iki_mean"] = m
        f["iki_cv"] = sd / m if m > 0 else 0.0
        f["burstiness"] = sum(1 for x in ikis if x < 80.0) / len(ikis)
    if len(cats) >= 5:
        cnt = Counter(cats)
        n = len(cats)
        ent = -sum((v / n) * math.log2(v / n) for v in cnt.values())
        f["input_entropy"] = ent / math.log2(N_KEY_CATS)
        f["off_task_rate"] = cnt.get("OTHER", 0) / n

    # --- combat --------------------------------------------------------------
    shots = len(acc.shot_times)
    f["accuracy"] = (acc.hits + 0.9) / (shots + 3.0)
    f["fire_rate"] = min(1.5, shots / dur / MAX_FIRE_RATE)
    if acc.shot_times and s:
        dists = []
        j = 0
        for t in acc.shot_times:
            while j + 1 < len(s) and s[j + 1]["t"] <= t:
                j += 1
            nb, d = _nearest_bot(s[j])
            if nb is not None:
                dists.append(min(d, SIGHT_RANGE * 1.5) / SIGHT_RANGE)
        if dists:
            f["engagement_distance"] = sum(dists) / len(dists)

    # Reaction time and retreat after damage.
    if acc.damage_taken_events and s:
        rts, retreats, n_dmg = [], 0, 0
        shot_times = acc.shot_times
        for ev in acc.damage_taken_events:
            t = ev["t"]
            n_dmg += 1
            resp = None
            for st in shot_times:
                if st > t:
                    resp = st - t
                    break
            # heading change > 30 degrees after t
            base = None
            for smp in s:
                if smp["t"] < t:
                    continue
                vx, vz = smp["vel"]
                if math.hypot(vx, vz) < 0.1 * MAX_SPEED:
                    continue
                h = math.atan2(vx, -vz)
                if base is None:
                    base = h
                    continue
                if abs((h - base + math.pi) % (2 * math.pi) - math.pi) > math.radians(30):
                    dt = smp["t"] - t
                    resp = dt if resp is None else min(resp, dt)
                    break
                if smp["t"] - t > 1.5:
                    break
            rts.append(min(1.5, resp) if resp is not None else 1.5)
            src = ev.get("source")
            before = after = None
            for smp in s:
                if before is None and smp["t"] >= t:
                    before = smp
                if smp["t"] >= t + 1.0:
                    after = smp
                    break
            if before is not None and after is not None and src is not None:
                def _d(smp):
                    for bid, bx, bz, _hp, _al in smp["bots"]:
                        if bid == src:
                            return math.hypot(bx - smp["pos"][0], bz - smp["pos"][1])
                    return None
                d0, d1 = _d(before), _d(after)
                if d0 is not None and d1 is not None and d1 > d0 + 1.0:
                    retreats += 1
        rts.sort()
        f["reaction_time"] = rts[len(rts) // 2]
        f["retreat_after_damage"] = retreats / n_dmg
    f["pickup_rate"] = acc.pickups * 60.0 / dur
    return f


class FeatureStats:
    """Z-score normalization. Missing (NaN) values map to 0 (the population mean)."""

    def __init__(self, mean: dict, std: dict):
        self.mean = mean
        self.std = std

    @classmethod
    def load(cls, path: str = _STATS_PATH) -> "FeatureStats":
        if not os.path.exists(path):
            return cls.identity()
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return cls(data["mean"], data["std"])

    @classmethod
    def identity(cls) -> "FeatureStats":
        return cls({n: 0.0 for n in FEATURE_NAMES}, {n: 1.0 for n in FEATURE_NAMES})

    @classmethod
    def fit(cls, rows: list[dict]) -> "FeatureStats":
        mean, std = {}, {}
        for n in FEATURE_NAMES:
            vals = [r[n] for r in rows if r.get(n) is not None and not math.isnan(r[n])]
            if len(vals) < 2:
                mean[n], std[n] = 0.0, 1.0
                continue
            m = sum(vals) / len(vals)
            sd = math.sqrt(sum((v - m) ** 2 for v in vals) / (len(vals) - 1))
            mean[n], std[n] = m, max(sd, 1e-6)
        return cls(mean, std)

    def save(self, path: str = _STATS_PATH, meta: dict | None = None) -> None:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"schema_version": SCHEMA_VERSION, "mean": self.mean, "std": self.std,
                       "meta": meta or {}}, fh, indent=2)

    def normalize(self, raw: dict) -> list[float]:
        out = []
        for n in FEATURE_NAMES:
            v = raw.get(n, math.nan)
            if v is None or math.isnan(v):
                out.append(0.0)
                continue
            z = (v - self.mean.get(n, 0.0)) / self.std.get(n, 1.0)
            out.append(max(-3.0, min(3.0, z)))
        return out
