# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-7ecc204c20493b1d3300
"""Scripted player agents, one per archetype.

Agents only use what a human could perceive: their own state, bots within
view range with line of sight, remembered sightings, damage they take, and
the visible powerup. Each agent has a skill in [0, 1] (aim error, reaction
delay, turn rate, target lead) and a synthetic input-timing profile
(key rate, inter-key variability, bursts, off-task keys).
"""
from __future__ import annotations

import math
import random

from sim.inputs import PlayerInput

VIEW_RANGE = 110.0

# rate keys/s, lognormal sigma of inter-key interval, burst prob, OTHER prob
KEY_PROFILES = {
    "RUSHER": (6.0, 0.6, 0.25, 0.01),
    "CAMPER": (1.2, 0.7, 0.05, 0.01),
    "FLANKER": (4.5, 0.5, 0.15, 0.01),
    "LONG_RANGE": (2.0, 0.5, 0.05, 0.01),
    "PANICKER": (5.0, 1.2, 0.45, 0.15),
    "METHODICAL": (2.5, 0.15, 0.0, 0.0),
}
BASE_AIM_DEG = {"RUSHER": 2.0, "CAMPER": 1.6, "FLANKER": 1.8, "LONG_RANGE": 0.9,
                "PANICKER": 4.0, "METHODICAL": 1.1}
FIRE_RANGE = {"RUSHER": 70, "CAMPER": 85, "FLANKER": 75, "LONG_RANGE": 105,
              "PANICKER": 90, "METHODICAL": 80}


def _angle_diff(a: float, b: float) -> float:
    """Signed smallest difference a - b in degrees."""
    return (a - b + 180.0) % 360.0 - 180.0


class ScriptedAgent:
    archetype = "BASE"

    def __init__(self, skill: float, seed: int):
        self.skill = max(0.0, min(1.0, skill))
        self.rng = random.Random(seed)
        arch = self.archetype
        self.aim_sigma = BASE_AIM_DEG[arch] * (1.8 - 1.2 * self.skill)
        self.reaction = 0.55 - 0.35 * self.skill
        self.turn_rate = 200.0 + 400.0 * self.skill
        self.lead = 0.2 + 0.7 * self.skill
        self.fire_range = FIRE_RANGE[arch]
        rate, sig, burst, other = KEY_PROFILES[arch]
        self.key_rate, self.key_sigma, self.burst_p, self.other_p = rate, sig, burst, other
        self.next_key_t = self.rng.expovariate(rate)
        self.memory: dict = {}
        self.visible: list = []
        self.target = None
        self.target_seen_t = None
        self.aim_err = (0.0, 0.0)
        self.aim_err_t = 0.0
        self.perceive_t = 0.0
        self.last_damage_t = -99.0
        self.last_damage_src = None
        self.nav_goal = None
        self.nav_path: list = []
        self.nav_t = -99.0
        self.explore_goal = None
        self.explore_t = -99.0
        self.prev_keys: set = set()
        self.prev_fire = False
        self.slot = 0

    # ------------------------------------------------------------ perception
    def notice_events(self, events: list, t: float) -> None:
        for ev in events:
            if ev["kind"] == "damage_taken":
                self.last_damage_t = t
                self.last_damage_src = ev.get("source")

    def _perceive(self, sim, t: float) -> None:
        if t < self.perceive_t:
            return
        self.perceive_t = t + 0.1
        p = sim.player
        vis = []
        for b in sim.bots:
            if not b.alive:
                self.memory.pop(b.id, None)
                continue
            d = math.hypot(b.x - p.x, b.z - p.z)
            if d <= VIEW_RANGE and sim.grid.los(p.x, p.z, b.x, b.z):
                vis.append((d, b))
                self.memory[b.id] = (b.x, b.z, t)
        if self.last_damage_src is not None and t - self.last_damage_t < 0.5:
            for b in sim.bots:
                if b.id == self.last_damage_src and b.alive:
                    self.memory[b.id] = (b.x, b.z, t)
        vis.sort(key=lambda e: e[0])
        self.visible = [b for _, b in vis]
        new_target = self.visible[0] if self.visible else None
        if new_target is not self.target:
            self.target = new_target
            self.target_seen_t = t if new_target is not None else None

    def known_enemy(self, sim, t: float, max_age: float = 6.0):
        if self.target is not None:
            return (self.target.x, self.target.z)
        best, best_d = None, math.inf
        p = sim.player
        for bid, (x, z, ts) in list(self.memory.items()):
            if t - ts > max_age:
                continue
            d = math.hypot(x - p.x, z - p.z)
            if d < best_d:
                best, best_d = (x, z), d
        return best

    # ------------------------------------------------------------ navigation
    def nav_dir(self, sim, goal, t: float):
        """World-space unit direction toward `goal` following an A* path."""
        p = sim.player
        g = sim.grid
        if (self.nav_goal is None or math.hypot(goal[0] - self.nav_goal[0], goal[1] - self.nav_goal[1]) > 4.0
                or t - self.nav_t > 2.0 or not self.nav_path):
            self.nav_goal = goal
            self.nav_t = t
            if g.walkable_segment(p.x, p.z, goal[0], goal[1], 0.5):
                self.nav_path = [goal]
            else:
                pts = g.astar((p.x, p.z), goal)
                self.nav_path = g.string_pull((p.x, p.z), pts, 0.5) if pts else [goal]
        while len(self.nav_path) > 1 and math.hypot(self.nav_path[0][0] - p.x, self.nav_path[0][1] - p.z) < 1.5:
            self.nav_path.pop(0)
        wp = self.nav_path[0]
        dx, dz = wp[0] - p.x, wp[1] - p.z
        d = math.hypot(dx, dz)
        if d < 0.5:
            return (0.0, 0.0)
        return (dx / d, dz / d)

    def explore(self, sim, t: float, min_dist: float = 60.0):
        p = sim.player
        if (self.explore_goal is None or t - self.explore_t > 12.0 or
                math.hypot(self.explore_goal[0] - p.x, self.explore_goal[1] - p.z) < 4.0):
            for _ in range(20):
                x = self.rng.uniform(10.0, 790.0)
                z = self.rng.uniform(10.0, 590.0)
                if not sim.grid.blocked_circle(x, z, 0.8) and math.hypot(x - p.x, z - p.z) >= min_dist:
                    self.explore_goal = (x, z)
                    break
            self.explore_t = t
        return self.explore_goal or (400.0, 300.0)

    def health_goal(self, sim, threshold: float):
        p = sim.player
        if p.health >= threshold:
            return None
        for kind, x, z in sim.pickups():
            if kind == "health" and math.hypot(x - p.x, z - p.z) < 60.0:
                return (x, z)
        return None

    # ---------------------------------------------------------------- aiming
    def aim(self, sim, t: float, inp: PlayerInput, stationary_bonus: bool = False) -> bool:
        """Turn toward the current target; returns True if aligned enough to fire."""
        p = sim.player
        tgt = self.target
        if t >= self.aim_err_t:
            s = self.aim_sigma * (0.7 if stationary_bonus else 1.0)
            self.aim_err = (self.rng.gauss(0.0, s), self.rng.gauss(0.0, s * 0.6))
            self.aim_err_t = t + self.rng.uniform(0.25, 0.4)
        if tgt is None:
            desired_yaw = None
            # turn toward last damage source or movement direction
            if self.last_damage_src is not None and t - self.last_damage_t < 2.0:
                m = self.memory.get(self.last_damage_src)
                if m:
                    desired_yaw = math.degrees(math.atan2(m[0] - p.x, -(m[1] - p.z)))
            if desired_yaw is None:
                sp = math.hypot(p.vx, p.vz)
                if sp > 1.0:
                    desired_yaw = math.degrees(math.atan2(p.vx, -p.vz))
            if desired_yaw is not None:
                diff = _angle_diff(desired_yaw, p.yaw)
                lim = self.turn_rate * 0.05
                inp.yaw_delta = max(-lim, min(lim, diff))
            inp.pitch_delta = -p.pitch * 0.3
            return False
        d = math.hypot(tgt.x - p.x, tgt.z - p.z)
        bullet_speed = getattr(p.weapons[p.active_weapon_idx], "bullet_speed", 30.0)
        tf = d / max(1.0, bullet_speed)
        tx = tgt.x + tgt.vx * tf * self.lead
        tz = tgt.z + tgt.vz * tf * self.lead
        desired_yaw = math.degrees(math.atan2(tx - p.x, -(tz - p.z))) + self.aim_err[0]
        dy = 0.8 - (p.y + 1.2)
        desired_pitch = math.degrees(math.atan2(dy, max(0.5, d))) + self.aim_err[1]
        diff = _angle_diff(desired_yaw, p.yaw)
        lim = self.turn_rate * 0.05
        inp.yaw_delta = max(-lim, min(lim, diff))
        inp.pitch_delta = max(-lim, min(lim, desired_pitch - p.pitch))
        reacted = self.target_seen_t is not None and (t - self.target_seen_t) >= self.reaction
        return reacted and abs(diff) < 3.0 and d <= self.fire_range

    # --------------------------------------------------------------- output
    @staticmethod
    def set_move(sim, inp: PlayerInput, wx: float, wz: float) -> None:
        p = sim.player
        yaw = math.radians(p.yaw)
        f = (math.sin(yaw), -math.cos(yaw))
        r = (math.cos(yaw), math.sin(yaw))
        fwd = wx * f[0] + wz * f[1]
        st = wx * r[0] + wz * r[1]
        m = max(abs(fwd), abs(st))
        if m > 1e-6:
            fwd, st = fwd / m, st / m
        inp.forward = fwd if abs(fwd) > 0.2 else 0.0
        inp.strafe = st if abs(st) > 0.2 else 0.0

    def _emit_keys(self, inp: PlayerInput, t: float, dt: float) -> None:
        keys = set()
        if inp.forward > 0:
            keys.add("MOVE_F")
        elif inp.forward < 0:
            keys.add("MOVE_B")
        if inp.strafe > 0:
            keys.add("MOVE_R")
        elif inp.strafe < 0:
            keys.add("MOVE_L")
        events = []
        for k in sorted(keys - self.prev_keys):
            events.append((self.rng.uniform(0, dt), k))
        if inp.fire and not self.prev_fire:
            events.append((self.rng.uniform(0, dt), "FIRE"))
        if inp.jump:
            events.append((self.rng.uniform(0, dt), "JUMP"))
        if inp.dash:
            events.append((self.rng.uniform(0, dt), "DASH"))
        if inp.weapon_slot is not None:
            events.append((self.rng.uniform(0, dt), "WEAPON"))
        # Background tapping process gives each archetype its timing signature.
        active = sorted(keys) or ["MOVE_F"]
        while self.next_key_t < t + dt:
            off = max(0.0, self.next_key_t - t)
            if self.rng.random() < self.other_p:
                cat = "OTHER"
            elif inp.fire and self.rng.random() < 0.4:
                cat = "FIRE"
            else:
                cat = self.rng.choice(active)
            events.append((off, cat))
            if self.rng.random() < self.burst_p:
                gap = self.rng.uniform(0.03, 0.07)
                self.next_key_t += gap
            else:
                mean = 1.0 / self.key_rate
                mu = math.log(mean) - self.key_sigma ** 2 / 2
                self.next_key_t += min(5.0, self.rng.lognormvariate(mu, self.key_sigma))
        self.prev_keys = keys
        self.prev_fire = inp.fire
        events.sort()
        inp.key_events = events

    def act(self, sim, t: float, dt: float) -> PlayerInput:
        self._perceive(sim, t)
        inp = PlayerInput()
        self.decide(sim, t, inp)
        self._emit_keys(inp, t, dt)
        return inp

    def decide(self, sim, t: float, inp: PlayerInput) -> None:  # pragma: no cover - abstract
        raise NotImplementedError


class RusherAgent(ScriptedAgent):
    archetype = "RUSHER"

    def decide(self, sim, t, inp):
        p = sim.player
        hg = self.health_goal(sim, 30.0)
        enemy = self.known_enemy(sim, t)
        if hg:
            d = self.nav_dir(sim, hg, t)
        elif enemy:
            dist = math.hypot(enemy[0] - p.x, enemy[1] - p.z)
            if self.target is not None and dist < 8.0:
                ux, uz = (enemy[0] - p.x) / dist, (enemy[1] - p.z) / dist
                side = 1 if int(t / 1.5) % 2 == 0 else -1
                d = (-uz * side, ux * side)
            else:
                d = self.nav_dir(sim, enemy, t)
            if self.target is not None and 12.0 < dist < 40.0 and self.rng.random() < 0.3 * 0.05:
                inp.dash = True
        else:
            d = self.nav_dir(sim, self.explore(sim, t), t)
        if d != (0.0, 0.0) and self.rng.random() < 0.4 * 0.05:
            inp.jump = True
        self.set_move(sim, inp, *d)
        inp.fire = self.aim(sim, t, inp)


class CamperAgent(ScriptedAgent):
    archetype = "CAMPER"

    def __init__(self, skill, seed):
        super().__init__(skill, seed)
        self.spot = None

    def decide(self, sim, t, inp):
        p = sim.player
        if self.spot is None:
            self.spot = sim.grid.cover_near(p.x, p.z, max_dist=40.0) or (p.x, p.z)
        dist = math.hypot(self.spot[0] - p.x, self.spot[1] - p.z)
        if dist > 1.0:
            self.set_move(sim, inp, *self.nav_dir(sim, self.spot, t))
        inp.fire = self.aim(sim, t, inp, stationary_bonus=dist <= 1.0)


class FlankerAgent(ScriptedAgent):
    archetype = "FLANKER"

    def __init__(self, skill, seed):
        super().__init__(skill, seed)
        self.side = 1
        self.flip_t = 0.0

    def decide(self, sim, t, inp):
        p = sim.player
        if t >= self.flip_t:
            self.side = -self.side
            self.flip_t = t + self.rng.uniform(2.0, 4.0)
        hg = self.health_goal(sim, 45.0)
        enemy = self.known_enemy(sim, t)
        if hg:
            d = self.nav_dir(sim, hg, t)
        elif enemy:
            dist = math.hypot(enemy[0] - p.x, enemy[1] - p.z) or 1.0
            ux, uz = (enemy[0] - p.x) / dist, (enemy[1] - p.z) / dist
            radial = max(-1.0, min(1.0, (dist - 28.0) / 10.0))
            if self.target is None and dist > 40.0:
                d = self.nav_dir(sim, enemy, t)
            else:
                d = (-uz * self.side * 0.85 + ux * radial * 0.6, ux * self.side * 0.85 + uz * radial * 0.6)
        else:
            d = self.nav_dir(sim, self.explore(sim, t), t)
        if self.rng.random() < 0.15 * 0.05:
            inp.jump = True
        self.set_move(sim, inp, *d)
        inp.fire = self.aim(sim, t, inp)


class LongRangeAgent(ScriptedAgent):
    archetype = "LONG_RANGE"

    def decide(self, sim, t, inp):
        p = sim.player
        enemy = self.known_enemy(sim, t)
        hg = self.health_goal(sim, 45.0)
        still = False
        if enemy:
            dist = math.hypot(enemy[0] - p.x, enemy[1] - p.z) or 1.0
            want = 1 if dist > 30.0 else 0
            if want != self.slot:
                self.slot = want
                inp.weapon_slot = want
            ux, uz = (enemy[0] - p.x) / dist, (enemy[1] - p.z) / dist
            if dist < 45.0:
                d = (-ux * 0.9 - uz * 0.3, -uz * 0.9 + ux * 0.3)
            elif dist > 85.0 or self.target is None:
                d = self.nav_dir(sim, enemy, t)
            else:
                d = (0.0, 0.0)
                still = True
        elif hg:
            d = self.nav_dir(sim, hg, t)
        else:
            d = self.nav_dir(sim, self.explore(sim, t), t)
            d = (d[0] * 0.6, d[1] * 0.6)
        self.set_move(sim, inp, *d)
        inp.fire = self.aim(sim, t, inp, stationary_bonus=still)


class PanickerAgent(ScriptedAgent):
    archetype = "PANICKER"

    def __init__(self, skill, seed):
        super().__init__(skill, seed)
        self.dir = (1.0, 0.0)
        self.dir_t = 0.0

    def decide(self, sim, t, inp):
        p = sim.player
        if t - self.last_damage_t < 1.5 and self.last_damage_src is not None:
            m = self.memory.get(self.last_damage_src)
            if m:
                dx, dz = p.x - m[0], p.z - m[1]
                dd = math.hypot(dx, dz) or 1.0
                j = self.rng.uniform(-0.5, 0.5)
                self.dir = (dx / dd - dz / dd * j, dz / dd + dx / dd * j)
        elif t >= self.dir_t:
            a = self.rng.uniform(0, 2 * math.pi)
            enemy = self.known_enemy(sim, t)
            if enemy and self.rng.random() < 0.4:
                a = math.atan2(enemy[1] - p.z, enemy[0] - p.x) + self.rng.uniform(-1.0, 1.0)
            self.dir = (math.cos(a), math.sin(a))
            self.dir_t = t + self.rng.uniform(0.3, 1.0)
        if self.rng.random() < 0.6 * 0.05:
            self.slot = 1 - self.slot
            inp.weapon_slot = self.slot
        if self.rng.random() < 0.3 * 0.05:
            inp.jump = True
        self.set_move(sim, inp, *self.dir)
        aligned = self.aim(sim, t, inp)
        fire_any = self.target is not None and self.target_seen_t is not None and t - self.target_seen_t > 0.15
        inp.fire = aligned or (fire_any and abs(_angle_diff(math.degrees(math.atan2(
            self.target.x - p.x, -(self.target.z - p.z))), p.yaw)) < 12.0)


class MethodicalAgent(ScriptedAgent):
    archetype = "METHODICAL"

    def __init__(self, skill, seed):
        super().__init__(skill, seed)
        self.cover_goal = None
        self.pause_until = 0.0

    def decide(self, sim, t, inp):
        p = sim.player
        enemy = self.known_enemy(sim, t)
        hg = self.health_goal(sim, 45.0)
        still = False
        if hg and not enemy:
            d = self.nav_dir(sim, hg, t)
        elif t < self.pause_until:
            d = (0.0, 0.0)
            still = True
        else:
            if self.cover_goal is None or math.hypot(self.cover_goal[0] - p.x, self.cover_goal[1] - p.z) < 1.0:
                if self.cover_goal is not None:
                    self.pause_until = t + 2.5
                ref = enemy or self.explore(sim, t)
                dist_ref = math.hypot(ref[0] - p.x, ref[1] - p.z)
                best = None
                if dist_ref > 20.0:
                    best = sim.grid.cover_near(p.x, p.z, max_dist=22.0, min_dist=6.0,
                                               exclude=[(p.x, p.z)], spacing=3.0)
                    cands = [c for c in sim.grid.cover_points
                             if 6.0 <= math.hypot(c[0] - p.x, c[1] - p.z) <= 22.0
                             and math.hypot(c[0] - ref[0], c[1] - ref[1]) < dist_ref - 4.0]
                    if cands:
                        best = min(cands, key=lambda c: math.hypot(c[0] - ref[0], c[1] - ref[1]))
                self.cover_goal = best or (p.x, p.z)
            d = self.nav_dir(sim, self.cover_goal, t) if self.cover_goal else (0.0, 0.0)
        self.set_move(sim, inp, *d)
        inp.fire = self.aim(sim, t, inp, stationary_bonus=still)


AGENTS = {
    "RUSHER": RusherAgent, "CAMPER": CamperAgent, "FLANKER": FlankerAgent,
    "LONG_RANGE": LongRangeAgent, "PANICKER": PanickerAgent, "METHODICAL": MethodicalAgent,
}


def make_agent(archetype: str, skill: float, seed: int) -> ScriptedAgent:
    return AGENTS[archetype](skill, seed)
