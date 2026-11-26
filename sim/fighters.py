# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-d8892e87cd6e715f2651
"""Arena deathmatch between fighters that all have the player's body (same speed, weapons, health).

Each fighter is driven by a controller that returns a PlayerInput every step: a human (keyboard
and mouse), a scripted agent, or an LLM pilot (client/pilot.py). Because AI fighters use exactly
the player's body, a duel against an LLM is fair: it moves, aims and shoots under the same rules.

Crouch (C) makes a fighter a lower, smaller target at half speed; parry (K) blocks bullets and
melee arriving from the front for 0.3 s (once every 1.2 s). Both are part of every fighter's body,
so human players and AIs have them alike.

Modes are just team assignments: duel (2 fighters), free-for-all (everyone on their own team),
teams (2v2, 3v3). First fighter or team to `kills_to_win` kills wins, or the most kills when time
runs out. Dead fighters respawn after `respawn_s` away from their enemies.
"""
from __future__ import annotations

import math
import random

from arena import Arena
from settings import WALL_HEIGHT
from sim.game import DT, _seg_sphere
from sim.grid import GridIndex
from sim.sim_player import PARRY_WINDOW_S, SimPlayer

ZONE_RADIUS = 70.0
CROUCH_CENTER_Y = 0.5       # crouched hit sphere: centre above the feet and radius (standing 0.8, 0.75)
CROUCH_RADIUS = 0.55
PICKUP_RESPAWN_S = 15.0
PICKUP_KINDS = ["health", "ammo", "health", "shield", "speed", "triple_shot"]


class Fighter:
    def __init__(self, fid: int, name: str, team: int, body: SimPlayer, controller=None, info: str = ""):
        self.id, self.name, self.team = fid, name, team
        self.body = body
        body.id = fid
        self.controller = controller
        self.info = info                 # e.g. the model name
        self.kills = self.deaths = 0
        self.damage = 0.0
        self.respawn_at: float | None = None
        self.events: list[dict] = []

    @property
    def alive(self) -> bool:
        return self.body.alive


class FighterBullet:
    __slots__ = ("x", "y", "z", "vx", "vy", "vz", "damage", "owner", "team", "range_left")

    def __init__(self, pos, direction, speed, damage, owner, team, max_range=120.0):
        dx, dy, dz = direction
        m = math.sqrt(dx * dx + dy * dy + dz * dz) or 1.0
        self.x, self.y, self.z = pos
        self.vx, self.vy, self.vz = dx / m * speed, dy / m * speed, dz / m * speed
        self.damage, self.owner, self.team, self.range_left = damage, owner, team, max_range


class FighterGrid:
    """The match's GridIndex as fighters see it. Line of sight skips the cells the two ends stand
    in: the grid is coarse (1.25 x 1.67 m cells), so a fighter pressed against a platform can have
    its centre in a platform cell, and GridIndex.los would make it blind to someone 1 m away."""

    def __init__(self, grid: GridIndex):
        self._g = grid

    def __getattr__(self, name):
        return getattr(self._g, name)

    def los(self, x0: float, z0: float, x1: float, z1: float) -> bool:
        g = self._g
        cells = list(g._traverse(x0, z0, x1, z1))
        for c, r in cells[1:-1]:
            if c < 0 or r < 0 or c >= g.cols or r >= g.rows or g.sight[r][c]:
                return False
        return True


class FighterView:
    """What one fighter's controller sees, shaped like GameSim for the scripted agents:
    .player is this fighter's body, .bots are the living enemies' bodies."""

    def __init__(self, match: "FighterMatch", fighter: Fighter):
        self.match, self.fighter = match, fighter
        self.grid = match.sight_grid
        self.arena = match.arena

    @property
    def player(self):
        return self.fighter.body

    @property
    def bots(self):
        return [f.body for f in self.match.fighters if f.team != self.fighter.team and f.alive]

    @property
    def t(self):
        return self.match.t

    def pickups(self):
        return self.match.pickups()


def zone_radius_for(n_fighters: int) -> float:
    """Battle zone size: tight for a duel (fights start within seconds), wider for crowds."""
    return min(ZONE_RADIUS, 30.0 + 5.0 * n_fighters)


class FighterMatch:
    def __init__(self, seed: int, specs: list[dict], kills_to_win: int = 5, round_s: float = 180.0,
                 respawn_s: float = 3.0, zone_radius: float | None = None):
        """specs: [{"name": str, "team": int, "controller": obj, "info": str}, ...]"""
        random.seed(seed)
        self.rng = random.Random(seed * 7919 + 31)
        self.seed = seed
        self.arena = Arena()
        self.grid = GridIndex(self.arena)
        self.sight_grid = FighterGrid(self.grid)
        self.arena.pickups_3d = []
        self.zone_radius = zone_radius if zone_radius is not None else zone_radius_for(len(specs))
        self.zone = self._zone_center()
        self.kills_to_win, self.round_s, self.respawn_s = kills_to_win, round_s, respawn_s
        self.t = 0.0
        self.step_i = 0
        self.bullets: list[FighterBullet] = []
        self.feed: list[tuple[float, str]] = []        # kill feed lines
        self.outcome: str | None = None
        self.winner: str | None = None
        self.fighters: list[Fighter] = []
        for i, s in enumerate(specs):
            body = SimPlayer(self._spawn_point())
            self.fighters.append(Fighter(i, s["name"], s.get("team", i), body, s.get("controller"), s.get("info", "")))
        for f in self.fighters:
            self._face_zone(f.body)
        self._pickup_slots = [{"kind": k, "pos": self._zone_point(8.0, self.zone_radius * 0.8), "alive": True,
                               "at": 0.0} for k in ("health", "ammo", self.rng.choice(PICKUP_KINDS[3:]))]
        self._sync_pickups()

    # ------------------------------------------------------------ geometry
    def _zone_center(self):
        """The fight happens around the densest cluster of cover (the arena is 800 x 600 m)."""
        pts = [c for c in self.grid.cover_points if 60.0 < c[0] < 740.0 and 60.0 < c[1] < 540.0]
        if not pts:
            return (400.0, 300.0)
        scored = [(sum(1 for d in pts if math.hypot(d[0] - c[0], d[1] - c[1]) < self.zone_radius), self.rng.random(), c)
                  for c in pts]
        best = max(scored)[2]
        for r in (0.0, 4.0, 8.0, 12.0):
            for k in range(12):
                a = k * math.pi / 6
                x, z = best[0] + math.cos(a) * r, best[1] + math.sin(a) * r
                if not self.grid.blocked_circle(x, z, 1.5):
                    return (x, z)
        return best

    def _zone_point(self, rmin: float, rmax: float):
        cx, cz = self.zone
        for _ in range(300):
            a = self.rng.uniform(0, 2 * math.pi)
            r = self.rng.uniform(rmin, rmax)
            x, z = cx + math.cos(a) * r, cz + math.sin(a) * r
            if self.grid.in_world(x, z) and not self.grid.blocked_circle(x, z, 0.9):
                return (x, z)
        return self.zone

    def _spawn_point(self):
        enemies = [(f.body.x, f.body.z) for f in self.fighters if f.alive] if self.fighters else []
        best, best_d = None, -1.0
        for _ in range(40):
            x, z = self._zone_point(min(20.0, self.zone_radius * 0.5), self.zone_radius)
            d = min((math.hypot(x - ex, z - ez) for ex, ez in enemies), default=99.0)
            if d > best_d:
                best, best_d = (x, z), d
        return (best[0], 0.0, best[1])

    def _face_zone(self, body):
        dx, dz = self.zone[0] - body.x, self.zone[1] - body.z
        body.yaw = math.degrees(math.atan2(dx, -dz)) % 360.0

    # ------------------------------------------------------------- pickups
    def _sync_pickups(self):
        self.arena.pickups_3d = [{"type": s["kind"], "x": s["pos"][0], "y": 0.5, "z": s["pos"][1], "alive": True}
                                 for s in self._pickup_slots if s["alive"]]

    def pickups(self):
        return [(s["kind"], s["pos"][0], s["pos"][1]) for s in self._pickup_slots if s["alive"]]

    def _update_pickups(self):
        changed = False
        for s in self._pickup_slots:
            if not s["alive"]:
                if self.t >= s["at"]:
                    s["alive"], s["pos"] = True, self._zone_point(8.0, self.zone_radius * 0.8)
                    if s["kind"] not in ("health", "ammo"):
                        s["kind"] = self.rng.choice(PICKUP_KINDS[3:])
                    changed = True
                continue
            for f in self.fighters:
                p = f.body
                if f.alive and math.hypot(p.x - s["pos"][0], p.z - s["pos"][1]) < 1.4:
                    k = s["kind"]
                    if k == "health":
                        p.health = min(p.max_health, p.health + 40)
                    elif k == "ammo":
                        p.add_ammo(30)
                    elif k == "shield":
                        p.shield_timer = 5.0
                    elif k == "speed":
                        p.speed_timer = 6.0
                    elif k == "triple_shot":
                        p.triple_shot_timer = 6.0
                    f.events.append({"t": self.t, "kind": "pickup", "ptype": k})
                    s["alive"], s["at"] = False, self.t + PICKUP_RESPAWN_S
                    changed = True
                    break
        if changed:
            self._sync_pickups()

    # ---------------------------------------------------------------- step
    def view(self, f: Fighter) -> FighterView:
        return FighterView(self, f)

    def step(self, inputs: dict) -> None:
        """inputs: fighter id -> PlayerInput (missing = idle). Events go to fighter.events."""
        if self.outcome:
            return
        for f in self.fighters:
            f.events = []
        t = self.t
        for f in self.fighters:
            p = f.body
            if not f.alive:
                if f.respawn_at is not None and t >= f.respawn_at:
                    self._respawn(f)
                continue
            inp = inputs.get(f.id)
            if inp is None:
                continue
            for off, cat in inp.key_events:
                f.events.append({"t": t + off, "kind": "key", "cat": cat})
            for s in p.apply_input(inp, DT, self.arena):
                self.bullets.append(FighterBullet(s.pos, s.dir, s.speed, s.damage, f.id, f.team))
                f.events.append({"t": t, "kind": "shot"})
            if inp.parry and p.parry_timer >= PARRY_WINDOW_S - 1e-9:
                f.events.append({"t": t, "kind": "parry_start"})
            self._melee(f)
            p.update(DT)
        self._update_pickups()
        self._update_bullets()
        self.step_i += 1
        self.t = t + DT
        self._check_end()

    def extra_step(self, f: Fighter, inp) -> None:
        """Apply one more input to one fighter before this step: a LAN player whose packets came
        in late catches up, so its fighter follows the same inputs in the same order as on the
        player's PC (fighters with no input in a step do not move at all, see step())."""
        p = f.body
        if self.outcome or not f.alive:
            return
        for s in p.apply_input(inp, DT, self.arena):
            self.bullets.append(FighterBullet(s.pos, s.dir, s.speed, s.damage, f.id, f.team))
        self._melee(f)
        p.update(DT)

    def _melee(self, f: Fighter) -> None:
        p = f.body
        if not p.melee_attack_requested:
            return
        for e in self.fighters:
            if e.team != f.team and e.alive and math.hypot(e.body.x - p.x, e.body.z - p.z) <= 1.8:
                if e.body.parry_blocks(p.x, p.z):
                    self._parried(e, f)
                else:
                    self._hit(f, e, p.melee_attack_damage)

    def _parried(self, target: Fighter, shooter: Fighter) -> None:
        target.events.append({"t": self.t, "kind": "parry", "source": shooter.id})
        shooter.events.append({"t": self.t, "kind": "parried", "target": target.id})

    def _hit(self, shooter: Fighter, target: Fighter, amount: float) -> None:
        tb = target.body
        if not tb.alive:
            return
        before = tb.health
        tb.take_damage(amount)
        dealt = before - tb.health
        if dealt <= 0:
            return
        shooter.damage += dealt
        d = math.hypot(tb.x - shooter.body.x, tb.z - shooter.body.z)
        shooter.events.append({"t": self.t, "kind": "hit", "amount": dealt, "dist": d, "target": target.id})
        shooter.events.append({"t": self.t, "kind": "damage_dealt", "amount": dealt, "dist": d, "target": target.id})
        target.events.append({"t": self.t, "kind": "damage_taken", "amount": dealt, "source": shooter.id})
        if not tb.alive:
            shooter.kills += 1
            target.deaths += 1
            target.respawn_at = self.t + self.respawn_s
            shooter.events.append({"t": self.t, "kind": "kill", "bot": target.id})
            target.events.append({"t": self.t, "kind": "death", "source": shooter.id})
            self.feed.append((self.t, f"{shooter.name} took down {target.name}"))

    def _respawn(self, f: Fighter) -> None:
        old = f.body
        x, y, z = self._spawn_point()
        body = SimPlayer((x, y, z))
        body.id = f.id
        f.body = body
        f.respawn_at = None
        self._face_zone(body)
        if old is not None and hasattr(f.controller, "on_respawn"):
            f.controller.on_respawn()

    def _update_bullets(self) -> None:
        grid = self.grid
        keep = []
        for bl in self.bullets:
            x0, y0, z0 = bl.x, bl.y, bl.z
            x1, y1, z1 = x0 + bl.vx * DT, y0 + bl.vy * DT, z0 + bl.vz * DT
            bl.range_left -= math.sqrt((x1 - x0) ** 2 + (y1 - y0) ** 2 + (z1 - z0) ** 2)
            hit = False
            for f in self.fighters:
                if f.team == bl.team or not f.alive or f.id == bl.owner:
                    continue
                b = f.body
                cy, r = (b.y + CROUCH_CENTER_Y, CROUCH_RADIUS) if b.crouching else (b.y + 0.8, 0.75)
                if _seg_sphere(x0, y0, z0, x1, y1, z1, b.x, cy, b.z, r):
                    shooter = self.fighters[bl.owner]
                    if b.parry_blocks(x0, z0):
                        self._parried(f, shooter)
                    else:
                        shooter.body.shots_hit += 1
                        self._hit(shooter, f, bl.damage)
                    hit = True
                    break
            if hit:
                continue
            blocked = False
            for qx, qy, qz in (((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2), (x1, y1, z1)):
                if (not grid.in_world(qx, qz)) or qy < 0 or qy > WALL_HEIGHT + 2.0 or qy <= grid.height_at(qx, qz):
                    blocked = True
                    break
            if blocked or bl.range_left <= 0:
                continue
            bl.x, bl.y, bl.z = x1, y1, z1
            keep.append(bl)
        self.bullets = keep

    def team_kills(self) -> dict:
        out: dict = {}
        for f in self.fighters:
            out[f.team] = out.get(f.team, 0) + f.kills
        return out

    def _check_end(self) -> None:
        tk = self.team_kills()
        best_team = max(tk, key=tk.get)
        if tk[best_team] >= self.kills_to_win or self.t >= self.round_s:
            top = sorted(tk.values(), reverse=True)
            if len(top) > 1 and top[0] == top[1] and self.t >= self.round_s:
                self.outcome, self.winner = "draw", None
            else:
                self.outcome = "win" if tk[best_team] >= self.kills_to_win else "timeout"
                names = [f.name for f in self.fighters if f.team == best_team]
                self.winner = " & ".join(names)
