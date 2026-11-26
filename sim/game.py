# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-33b5f533938145e28d51
"""GameSim: headless, deterministic Adaptive Arena match.

Reuses the game's Arena (procedural layout, spawn search, rotating powerup,
BFS), Player physics/weapons (via SimPlayer) and settings. Emits protocol-style
events and 10 Hz state samples for the brain.

Determinism: arena.py and bot.py use the global `random` module, so each match
reseeds it. One match runs at a time per process.
"""
from __future__ import annotations

import math
import random

from settings import (BOT_HEALTH, BOT_MIN_SPAWN_DIST, WORLD_DEPTH, WORLD_WIDTH, WALL_HEIGHT)
from arena import Arena

from sim.grid import GridIndex
from sim.inputs import PlayerInput
from sim.sim_bot import SimBot, SimBullet
from sim.sim_player import SimPlayer

DT = 0.05            # 20 Hz simulation step
SAMPLE_EVERY = 2     # 10 Hz state samples
POWERUP_ROTATE_S = 10.0


def _seg_sphere(x0, y0, z0, x1, y1, z1, cx, cy, cz, r) -> bool:
    dx, dy, dz = x1 - x0, y1 - y0, z1 - z0
    fx, fy, fz = x0 - cx, y0 - cy, z0 - cz
    a = dx * dx + dy * dy + dz * dz
    if a < 1e-12:
        return fx * fx + fy * fy + fz * fz <= r * r
    t = max(0.0, min(1.0, -(fx * dx + fy * dy + fz * dz) / a))
    qx, qy, qz = fx + dx * t, fy + dy * t, fz + dz * t
    return qx * qx + qy * qy + qz * qz <= r * r


class GameSim:
    def __init__(self, seed: int, level: int = 1, movement: str = "astar",
                 round_duration: float = 180.0, n_bots: int | None = None):
        self.seed = seed
        random.seed(seed)
        self.rng = random.Random(seed * 7919 + 13)
        self.level = level
        self.round_duration = round_duration
        self.t = 0.0
        self.step_i = 0
        self.arena = Arena()
        self.grid = GridIndex(self.arena)
        spawn = self.arena.find_open_3d_position(radius=0.6, ref_pos=(WORLD_WIDTH / 2, 0.0, WORLD_DEPTH / 2), min_dist=0.0)
        self.player = SimPlayer(spawn)
        n = n_bots if n_bots is not None else min(5, max(4, 3 + level))
        hp = BOT_HEALTH + (level - 1) * 15
        self.bots: list[SimBot] = []
        for i in range(n):
            b = self.arena.find_open_3d_position(radius=0.6, ref_pos=(self.player.x, 0.0, self.player.z),
                                                 min_dist=BOT_MIN_SPAWN_DIST)
            self.bots.append(SimBot(i, b, hp, movement, self.rng))
        self.arena.spawn_rotating_powerup(player_pos=(self.player.x, 0.0, self.player.z))
        self._powerup_t = POWERUP_ROTATE_S
        self.bullets: list[SimBullet] = []
        self.events: list[dict] = []
        self.outcome: str | None = None
        self.plan_params = {"aim_noise": 0.03, "fire_mult": 1.0, "lead": 0.7}
        self.player_near_cover = self.grid.near_cover(self.player.x, self.player.z)
        self.contested = [self.grid.center_of(c, r) for c, r in self.arena.contested_zones[::4]]

    # ------------------------------------------------------------------ api
    def pickups(self) -> list:
        return [(p["type"], p["x"], p["z"]) for p in self.arena.pickups_3d if p["alive"]]

    def state_sample(self) -> dict:
        p = self.player
        return {"t": self.t, "pos": (p.x, p.z), "vel": (p.vx, p.vz), "yaw": p.yaw, "hp": p.health,
                "near_cover": self.player_near_cover,
                "bots": [(b.id, b.x, b.z, b.health, b.alive) for b in self.bots]}

    def apply_orders(self, orders: list[dict]) -> None:
        by_id = {o["bot_id"]: o for o in orders}
        for b in self.bots:
            if b.id in by_id:
                b.order = by_id[b.id]

    def damage_player(self, amount: float, source) -> None:
        p = self.player
        if not p.alive:
            return
        before = p.health
        p.take_damage(amount)
        dealt = before - p.health
        if dealt > 0:
            self.events.append({"t": self.t, "kind": "damage_taken", "amount": dealt, "source": source})
        if not p.alive:
            self.events.append({"t": self.t, "kind": "death"})

    def _player_strafing(self) -> bool:
        p = self.player
        sp = math.hypot(p.vx, p.vz)
        if sp < 1.2:
            return False
        yaw = math.radians(p.yaw)
        return abs(p.vx * math.cos(yaw) + p.vz * math.sin(yaw)) / sp > 0.6

    def _damage_bot(self, bot: SimBot, amount: float) -> None:
        p = self.player
        before = bot.health
        bot.take_damage(amount)
        dealt = before - bot.health
        dist = math.hypot(bot.x - p.x, bot.z - p.z)
        self.events.append({"t": self.t, "kind": "hit", "dist": dist, "amount": dealt})
        self.events.append({"t": self.t, "kind": "damage_dealt", "amount": dealt, "dist": dist,
                            "cover": self.player_near_cover, "moving": p.moving,
                            "strafing": self._player_strafing()})
        if not bot.alive:
            self.events.append({"t": self.t, "kind": "kill", "bot": bot.id})

    def step(self, inp: PlayerInput) -> list[dict]:
        """Advance one DT step. Returns the events emitted during the step."""
        self.events = []
        t = self.t
        p = self.player
        for off, cat in inp.key_events:
            self.events.append({"t": t + off, "kind": "key", "cat": cat})

        shots = p.apply_input(inp, DT, self.arena) if p.alive else []
        for s in shots:
            self.bullets.append(SimBullet(s.pos, s.dir, s.speed, s.damage, "player"))
            self.events.append({"t": t, "kind": "shot"})
        if p.melee_attack_requested:
            for b in self.bots:
                if b.alive and math.hypot(b.x - p.x, b.z - p.z) <= 1.8:
                    self._damage_bot(b, p.melee_attack_damage)
        p.update(DT)

        # Rotating powerup (arena.spawn_rotating_powerup) and pickup (main.py rules, ammo fix).
        self._powerup_t -= DT
        if self._powerup_t <= 0:
            self.arena.spawn_rotating_powerup(player_pos=(p.x, 0.0, p.z))
            self._powerup_t = POWERUP_ROTATE_S
        for pk in self.arena.pickups_3d:
            if pk["alive"] and math.hypot(p.x - pk["x"], p.z - pk["z"]) < 1.2:
                pk["alive"] = False
                kind = pk["type"]
                if kind == "health":
                    p.health = min(p.max_health, p.health + 40)
                elif kind == "ammo":
                    p.add_ammo(30)
                elif kind == "shield":
                    p.shield_timer = 5.0
                elif kind == "speed":
                    p.speed_timer = 6.0
                elif kind == "triple_shot":
                    p.triple_shot_timer = 6.0
                self.events.append({"t": t, "kind": "pickup", "ptype": kind})

        for b in self.bots:
            for bl in b.update(DT, t, self, self.plan_params):
                self.bullets.append(bl)

        self._update_bullets()

        self.step_i += 1
        self.t = t + DT
        if self.step_i % SAMPLE_EVERY == 0:
            self.player_near_cover = self.grid.near_cover(p.x, p.z)

        if not p.alive:
            self.outcome = "loss"
        elif all(not b.alive for b in self.bots):
            self.outcome = "win"
        elif self.t >= self.round_duration:
            self.outcome = "timeout"
        return self.events

    def _update_bullets(self) -> None:
        grid = self.grid
        p = self.player
        alive_bullets = []
        for bl in self.bullets:
            x0, y0, z0 = bl.x, bl.y, bl.z
            x1, y1, z1 = x0 + bl.vx * DT, y0 + bl.vy * DT, z0 + bl.vz * DT
            step_len = math.sqrt((x1 - x0) ** 2 + (y1 - y0) ** 2 + (z1 - z0) ** 2)
            bl.range_left -= step_len
            hit = False
            if bl.owner == "player":
                for b in self.bots:
                    if b.alive and _seg_sphere(x0, y0, z0, x1, y1, z1, b.x, 0.8, b.z, 0.75):
                        self._damage_bot(b, bl.damage)
                        p.shots_hit += 1
                        hit = True
                        break
            elif p.alive and _seg_sphere(x0, y0, z0, x1, y1, z1, p.x, p.y + 0.8, p.z, 0.75):
                if p.shield_timer <= 0:
                    self.damage_player(bl.damage, bl.src)
                hit = True
            if hit:
                continue
            # wall / log / platform collision at the midpoint and the end point
            blocked = False
            for qx, qy, qz in (((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2), (x1, y1, z1)):
                if (not grid.in_world(qx, qz)) or qy < 0 or qy > WALL_HEIGHT + 2.0 or qy <= grid.height_at(qx, qz):
                    blocked = True
                    break
            if blocked or bl.range_left <= 0:
                continue
            bl.x, bl.y, bl.z = x1, y1, z1
            alive_bullets.append(bl)
        self.bullets = alive_bullets
