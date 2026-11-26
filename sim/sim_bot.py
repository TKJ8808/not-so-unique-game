# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-54c3c449581537247677
"""Plan-executing bot for the simulator.

Movement modes (experiment factor A):
  straight - steer straight at the target and cancel the move on wall contact
             (the original bot.py / arena.resolve_motion behavior)
  bfs      - follow arena.find_bfs_path_3d waypoints (the game's unused BFS)
  astar    - 8-directional A* + string pulling + Reynolds seek/arrive/separation,
             sliding along walls
Combat uses settings.py bot stats. Bots get a magazine of BOT_AMMO_MAX with a
reserve and reload (the original bots never regained ammo; documented sim choice).
"""
from __future__ import annotations

import math

from settings import (BOT_AMMO_MAX, BOT_BULLET_DMG, BOT_BULLET_SPEED, BOT_FIRE_RATE,
                      BOT_SIGHT_RANGE, BOT_SPEED)

BOT_RESERVE_AMMO = 60
BOT_RELOAD_S = 2.0
PERCEPTION_DT = 0.2


class SimBullet:
    __slots__ = ("x", "y", "z", "vx", "vy", "vz", "damage", "owner", "range_left", "alive", "src")

    def __init__(self, pos, direction, speed, damage, owner, src=None, max_range=140.0):
        dx, dy, dz = direction
        m = math.sqrt(dx * dx + dy * dy + dz * dz) or 1.0
        self.x, self.y, self.z = pos
        self.vx, self.vy, self.vz = dx / m * speed, dy / m * speed, dz / m * speed
        self.damage = damage
        self.owner = owner
        self.src = src
        self.range_left = max_range
        self.alive = True


class SimBot:
    def __init__(self, bot_id, pos, hp, movement: str, rng):
        self.id = bot_id
        self.x, self.z = pos[0], pos[2]
        self.y = 0.0
        self.radius = 0.5
        self.speed = BOT_SPEED
        self.health = hp
        self.max_health = hp
        self.alive = True
        self.ammo = BOT_AMMO_MAX
        self.reserve = BOT_RESERVE_AMMO
        self.reload_t = 0.0
        self.fire_timer = rng.uniform(0.1, 0.5)
        self.melee_cd = 0.0
        self.movement = movement
        self.rng = rng
        self.vx = 0.0
        self.vz = 0.0
        self.order = None
        self.path: list = []
        self.path_goal = None
        self.path_t = -99.0
        self.perceive_t = 0.0
        self.can_see = False
        self.stuck_time = 0.0
        self.move_time = 0.0
        self.distance_moved = 0.0

    def take_damage(self, dmg: float) -> None:
        self.health -= dmg
        if self.health <= 0:
            self.health = 0
            self.alive = False

    # ------------------------------------------------------------ navigation
    def _replan(self, grid, arena, goal, t):
        self.path_goal = goal
        self.path_t = t
        if self.movement == "bfs":
            # grid.bfs_path is an exact, faster copy of arena.find_bfs_path_3d (test-verified).
            pts = grid.bfs_path((self.x, 0.0, self.z), (goal[0], 0.0, goal[1]))
            self.path = [(p[0], p[2]) for p in pts] + [goal] if pts else [goal]
        elif self.movement == "astar":
            if grid.walkable_segment(self.x, self.z, goal[0], goal[1], self.radius):
                self.path = [goal]
            else:
                pts = grid.astar((self.x, self.z), goal)
                self.path = grid.string_pull((self.x, self.z), pts, self.radius) if pts else [goal]
        else:
            self.path = [goal]

    def _next_waypoint(self):
        while len(self.path) > 1 and math.hypot(self.path[0][0] - self.x, self.path[0][1] - self.z) < 1.5:
            self.path.pop(0)
        return self.path[0] if self.path else None

    # --------------------------------------------------------------- update
    def update(self, dt: float, t: float, sim, plan_params: dict) -> list:
        if not self.alive:
            return []
        grid, arena, player = sim.grid, sim.arena, sim.player
        px, pz = player.x, player.z
        dist_p = math.hypot(px - self.x, pz - self.z)

        if t >= self.perceive_t:
            self.can_see = dist_p <= BOT_SIGHT_RANGE and player.alive and grid.los(self.x, self.z, px, pz)
            self.perceive_t = t + PERCEPTION_DT

        # ---- movement intent
        order = self.order
        want_move = False
        goal = None
        if order is not None:
            goal = (order["target"][0], order["target"][1])
            d_goal = math.hypot(goal[0] - self.x, goal[1] - self.z)
            engage_stop = (self.can_see and order["engage_range"] > 0 and dist_p < order["engage_range"]
                           and order["action"] not in ("RETREAT",))
            if order["hold"] and d_goal < 1.5:
                want_move = False
            elif engage_stop and not order["hold"]:
                want_move = False
            else:
                want_move = d_goal > 1.0

        sep_x = sep_z = 0.0
        if want_move:
            replan_needed = (self.path_goal is None or
                             math.hypot(goal[0] - self.path_goal[0], goal[1] - self.path_goal[1]) > 4.0 or
                             (t - self.path_t) > (1.0 if self.movement == "bfs" else 1.5) or not self.path)
            if replan_needed:
                self._replan(grid, arena, goal, t)
            wp = self._next_waypoint() or goal
            dx, dz = wp[0] - self.x, wp[1] - self.z
            dw = math.hypot(dx, dz) or 1.0
            if self.movement == "astar":
                # Reynolds seek + arrive + separation, acceleration-limited
                final = len(self.path) <= 1
                desired_speed = self.speed * (min(1.0, dw / 3.0) if final else 1.0)
                dvx, dvz = dx / dw * desired_speed, dz / dw * desired_speed
                for other in sim.bots:
                    if other is self or not other.alive:
                        continue
                    ox, oz = self.x - other.x, self.z - other.z
                    od = math.hypot(ox, oz)
                    if 1e-6 < od < 3.0:
                        sep_x += ox / od * (3.0 - od)
                        sep_z += oz / od * (3.0 - od)
                dvx += sep_x * 1.5
                dvz += sep_z * 1.5
                max_acc = 30.0 * dt
                ax, az = dvx - self.vx, dvz - self.vz
                am = math.hypot(ax, az)
                if am > max_acc:
                    ax, az = ax / am * max_acc, az / am * max_acc
                self.vx += ax
                self.vz += az
                vm = math.hypot(self.vx, self.vz)
                if vm > self.speed:
                    self.vx, self.vz = self.vx / vm * self.speed, self.vz / vm * self.speed
            else:
                self.vx, self.vz = dx / dw * self.speed, dz / dw * self.speed
        else:
            self.vx *= 0.5
            self.vz *= 0.5
            if math.hypot(self.vx, self.vz) < 0.2:
                self.vx = self.vz = 0.0

        nx, nz = self.x + self.vx * dt, self.z + self.vz * dt
        moved = 0.0
        if nx != self.x or nz != self.z:
            if not grid.blocked_circle(nx, nz, self.radius):
                moved = math.hypot(nx - self.x, nz - self.z)
                self.x, self.z = nx, nz
            elif self.movement == "astar":
                # slide along walls
                if not grid.blocked_circle(nx, self.z, self.radius):
                    moved = abs(nx - self.x)
                    self.x = nx
                    self.vz = 0.0
                elif not grid.blocked_circle(self.x, nz, self.radius):
                    moved = abs(nz - self.z)
                    self.z = nz
                    self.vx = 0.0
                else:
                    self.vx = self.vz = 0.0
            else:
                # original behavior: cancel the move
                self.vx = self.vz = 0.0
        if want_move:
            self.move_time += dt
            if moved < 0.1 * self.speed * dt:
                self.stuck_time += dt
        self.distance_moved += moved

        # ---- combat
        out = []
        self.fire_timer -= dt
        self.melee_cd = max(0.0, self.melee_cd - dt)
        if self.reload_t > 0:
            self.reload_t -= dt
            if self.reload_t <= 0:
                take = min(BOT_AMMO_MAX - self.ammo, self.reserve)
                self.ammo += take
                self.reserve -= take
        if self.ammo <= 0 and self.reserve > 0 and self.reload_t <= 0:
            self.reload_t = BOT_RELOAD_S
        if not player.alive:
            return out
        if self.ammo <= 0 and self.reserve <= 0:
            if dist_p < 1.8 and self.melee_cd <= 0:
                self.melee_cd = 0.35
                sim.damage_player(15.0, self.id)
            return out
        if self.can_see and self.fire_timer <= 0 and self.ammo > 0 and self.reload_t <= 0:
            lead = plan_params.get("lead", 0.7)
            sigma = plan_params.get("aim_noise", 0.03)
            t_flight = dist_p / BOT_BULLET_SPEED
            tx = px + player.vx * t_flight * lead
            tz = pz + player.vz * t_flight * lead
            ty = player.y + 1.0
            ox, oy, oz = self.x, 1.0, self.z
            dx, dy, dz = tx - ox, ty - oy, tz - oz
            horiz = math.hypot(dx, dz) or 1e-6
            yaw = math.atan2(dz, dx) + self.rng.gauss(0.0, sigma)
            pitch = math.atan2(dy, horiz) + self.rng.gauss(0.0, sigma * 0.6)
            d = (math.cos(pitch) * math.cos(yaw), math.sin(pitch), math.cos(pitch) * math.sin(yaw))
            spawn = (ox + d[0] * 0.8, oy + d[1] * 0.8, oz + d[2] * 0.8)
            out.append(SimBullet(spawn, d, BOT_BULLET_SPEED, BOT_BULLET_DMG, "bot", src=self.id))
            self.ammo -= 1
            self.fire_timer = BOT_FIRE_RATE * self.rng.uniform(0.8, 1.2) / max(0.1, plan_params.get("fire_mult", 1.0))
        return out
