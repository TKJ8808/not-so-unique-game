# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-cf2f4d730c95bff30c8b
import random
import math
from settings import *


class Particle3D:
    """A single 3D particle with 3D position, 3D velocity, color, and lifetime."""

    def __init__(self, pos, vel, color, size=0.12, lifetime=0.5, shrink=True):
        self.x, self.y, self.z = pos
        self.vx, self.vy, self.vz = vel
        self.color = color
        self.size = size
        self.max_size = size
        self.lifetime = lifetime
        self.max_lifetime = lifetime
        self.shrink = shrink
        self.alive = True

    def update(self, dt):
        self.x += self.vx * dt
        self.y += self.vy * dt
        self.z += self.vz * dt
        self.lifetime -= dt
        if self.lifetime <= 0:
            self.alive = False
        if self.shrink:
            ratio = max(self.lifetime / self.max_lifetime, 0)
            self.size = self.max_size * ratio

    def draw_3d(self, renderer):
        if self.size < 0.02:
            return
        renderer.draw_particle((self.x, self.y, self.z), self.color, self.size)


class ParticleSystem:
    """Manages and renders all 3D particle effects."""

    def __init__(self):
        self.particles = []

    def emit_explosion(self, pos, color=NEON_ORANGE, count=25, speed=12.0):
        px, py, pz = pos
        for _ in range(count):
            theta = random.uniform(0, 2 * math.pi)
            phi = random.uniform(-math.pi / 2, math.pi / 2)
            spd = random.uniform(speed * 0.3, speed)
            vx = math.cos(phi) * math.sin(theta) * spd
            vy = math.sin(phi) * spd
            vz = math.cos(phi) * math.cos(theta) * spd
            size = random.uniform(0.1, 0.25)
            lt = random.uniform(0.2, 0.6)
            self.particles.append(Particle3D((px, py, pz), (vx, vy, vz), color, size, lt))

    def emit_muzzle_flash(self, pos, dir_vec, color=NEON_YELLOW):
        px, py, pz = pos
        dx, dy, dz = dir_vec
        for _ in range(8):
            vx = dx * random.uniform(5.0, 15.0) + random.uniform(-2, 2)
            vy = dy * random.uniform(5.0, 15.0) + random.uniform(-2, 2)
            vz = dz * random.uniform(5.0, 15.0) + random.uniform(-2, 2)
            size = random.uniform(0.08, 0.18)
            self.particles.append(Particle3D((px, py, pz), (vx, vy, vz), color, size, 0.15))

    def emit_trail(self, pos, color=NEON_CYAN, count=1):
        px, py, pz = pos
        for _ in range(count):
            vx = random.uniform(-1, 1)
            vy = random.uniform(-1, 1)
            vz = random.uniform(-1, 1)
            self.particles.append(Particle3D((px, py, pz), (vx, vy, vz), color, 0.1, 0.2))

    def emit_hit_sparks(self, pos, color=WHITE, count=10):
        px, py, pz = pos
        for _ in range(count):
            vx = random.uniform(-6, 6)
            vy = random.uniform(-2, 8)
            vz = random.uniform(-6, 6)
            self.particles.append(Particle3D((px, py, pz), (vx, vy, vz), color, 0.08, 0.3))

    def emit_hit(self, pos, color=WHITE, count=10):
        self.emit_hit_sparks(pos, color, count)

    def emit_sparks(self, pos, color=WHITE, count=10):
        self.emit_hit_sparks(pos, color, count)

    def emit_death(self, pos, color=NEON_RED, count=40):
        self.emit_explosion(pos, color, count, speed=18.0)

    def update(self, dt):
        for p in self.particles:
            p.update(dt)
        self.particles = [p for p in self.particles if p.alive]

    def draw_3d(self, renderer):
        for p in self.particles:
            p.draw_3d(renderer)
