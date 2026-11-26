# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-352ac2e127c23a67d8a3
import math
from settings import *


class Bullet:
    """A single 3D bullet fired by player or bot."""

    def __init__(self, pos, dir_vec, speed, damage, color, owner="player"):
        self.x, self.y, self.z = pos
        dx, dy, dz = dir_vec
        mag = math.sqrt(dx * dx + dy * dy + dz * dz)
        if mag == 0:
            dx, dy, dz = 0, 0, -1
            mag = 1.0

        self.vx = (dx / mag) * speed
        self.vy = (dy / mag) * speed
        self.vz = (dz / mag) * speed

        self.speed = speed
        self.damage = damage
        self.color = color
        self.owner = owner  # "player" or "bot"
        self.radius = 0.25   # 3D bounding radius
        self.alive = True
        self.trail = []

    def update(self, dt, arena):
        self.trail.append((self.x, self.y, self.z))
        if len(self.trail) > 5:
            self.trail.pop(0)

        self.x += self.vx * dt
        self.y += self.vy * dt
        self.z += self.vz * dt

        if not (0 <= self.x <= WORLD_WIDTH and 0 <= self.z <= WORLD_DEPTH and 0 <= self.y <= WALL_HEIGHT + 2.0):
            self.alive = False
            return

        for wall in arena.get_3d_walls():
            wx, wy, wz, sx, sy, sz = wall
            if (wx <= self.x <= wx + sx and
                wy <= self.y <= wy + sy and
                wz <= self.z <= wz + sz):
                self.alive = False
                return

        for log in arena.get_3d_logs():
            lx, ly, lz, sx, sy, sz = log
            if (lx <= self.x <= lx + sx and
                ly <= self.y <= ly + sy and
                lz <= self.z <= lz + sz):
                self.alive = False
                return

    def get_3d_bounds(self):
        return (self.x, self.y, self.z, self.radius)

    def draw_3d(self, renderer):
        renderer.draw_bullet((self.x, self.y, self.z), self.color, self.radius)
