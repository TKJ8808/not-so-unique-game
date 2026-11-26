# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-b669cc7e59bbfa957064
"""Headless player built on the game's Player class.

`apply_input` mirrors `Player.input` (player.py) but takes a PlayerInput
instead of reading pygame state. Two documented fixes vs the game:
- shots use the weapon's own bullet speed (the game always used PLAYER_BULLET_SPEED)
- `fire_timer` is set on every shot, so recoil/fire cadence is tracked
"""
from __future__ import annotations

import math

from settings import GRAVITY, JUMP_FORCE, PLAYER_DASH_DUR, PLAYER_DASH_SPEED
from player import Player

from sim.inputs import PlayerInput

CROUCH_SPEED = 0.5          # movement speed factor while crouched
CROUCH_GUN_Y = 0.8          # gun height above the feet while crouched (standing: 1.2)
PARRY_WINDOW_S = 0.3        # how long a parry blocks
PARRY_COOLDOWN_S = 1.2      # time from one parry to the next (window included)
PARRY_ARC_DEG = 70.0        # blocks hits arriving within this angle of where the fighter faces


class SimShot:
    """Lightweight projectile description; GameSim turns it into a SimBullet."""
    __slots__ = ("pos", "dir", "speed", "damage")

    def __init__(self, pos, direction, speed, damage):
        self.pos = pos
        self.dir = direction
        self.speed = speed
        self.damage = damage


class SimPlayer(Player):
    def __init__(self, pos):
        super().__init__(pos)
        self.vx = 0.0
        self.vz = 0.0
        self.crouching = False
        self.parry_timer = 0.0           # > 0 while a parry blocks
        self.parry_cooldown = 0.0

    def parry_blocks(self, from_x: float, from_z: float) -> bool:
        """True if a hit coming from (from_x, from_z) lands on an active parry (in front of us)."""
        if self.parry_timer <= 0:
            return False
        dx, dz = from_x - self.x, from_z - self.z
        if abs(dx) + abs(dz) < 1e-6:
            return True
        to_src = math.degrees(math.atan2(dx, -dz))
        return abs(((to_src - self.yaw + 540.0) % 360.0) - 180.0) <= PARRY_ARC_DEG

    def apply_input(self, inp: PlayerInput, dt: float, arena) -> list[SimShot]:
        self.melee_attack_requested = False
        self.melee_attack_damage = 0.0
        self.crouching = bool(inp.crouch) and self.grounded
        self.parry_timer = max(0.0, self.parry_timer - dt)
        self.parry_cooldown = max(0.0, self.parry_cooldown - dt)
        if inp.parry and self.parry_cooldown <= 0:
            self.parry_timer, self.parry_cooldown = PARRY_WINDOW_S, PARRY_COOLDOWN_S

        self.yaw = (self.yaw + inp.yaw_delta) % 360.0
        self.pitch = max(-65.0, min(65.0, self.pitch + inp.pitch_delta))
        rad_yaw = math.radians(self.yaw)

        # Same basis as Player.input: W -> (sin, -cos), D -> (cos, sin)
        move_x = inp.forward * math.sin(rad_yaw) + inp.strafe * math.cos(rad_yaw)
        move_z = -inp.forward * math.cos(rad_yaw) + inp.strafe * math.sin(rad_yaw)
        mag = math.hypot(move_x, move_z)
        if mag > 1e-6:
            move_x /= mag
            move_z /= mag
        self.moving = mag > 1e-6

        if inp.jump and self.grounded:
            self.vy = JUMP_FORCE
            self.grounded = False

        if inp.dash and not self.dashing and self.moving and not self.crouching:
            self.dashing = True
            self.dash_timer = PLAYER_DASH_DUR
            self.dash_dir = (move_x, move_z)

        if self.dashing:
            spd = PLAYER_DASH_SPEED
            self.dash_timer -= dt
            if self.dash_timer <= 0:
                self.dashing = False
            cur_x, cur_z = self.dash_dir
        else:
            spd = self.speed * (1.4 if self.speed_timer > 0 else 1.0) * (CROUCH_SPEED if self.crouching else 1.0)
            cur_x, cur_z = (move_x, move_z) if self.moving else (0.0, 0.0)

        old_x, old_z = self.x, self.z
        next_x = self.x + cur_x * spd * dt
        next_z = self.z + cur_z * spd * dt
        self.x, self.z = self.resolve_horizontal_collisions(next_x, next_z, arena)
        self.vx = (self.x - old_x) / dt
        self.vz = (self.z - old_z) / dt

        if not self.grounded:
            self.vy += GRAVITY * dt
        self.y += self.vy * dt
        ground = 0.0
        for lx, ly, lz, sx, sy, sz in arena.logs_3d:
            if (lx - self.radius <= self.x <= lx + sx + self.radius and
                    lz - self.radius <= self.z <= lz + sz + self.radius):
                if self.y >= sy - 0.2 and self.vy <= 0:
                    ground = max(ground, sy)
        if self.y <= ground:
            self.y = ground
            self.vy = 0.0
            self.grounded = True

        if inp.weapon_slot is not None and 0 <= inp.weapon_slot < len(self.weapons):
            self.active_weapon_idx = inp.weapon_slot

        self.fire_timer -= dt
        self.melee_cooldown = max(0.0, self.melee_cooldown - dt)
        self.melee_stamina = min(self.melee_stamina_max, self.melee_stamina + 5.0 * dt)

        shots: list[SimShot] = []
        if not self.weapons:
            return shots
        weapon = self.weapons[self.active_weapon_idx]
        weapon.update(dt)

        if hasattr(weapon, "attack") and not hasattr(weapon, "can_fire"):
            if inp.fire and self.melee_cooldown <= 0:
                ok, stamina_cost, damage = weapon.attack(self.melee_stamina)
                if ok:
                    self.melee_stamina -= stamina_cost
                    self.melee_cooldown = weapon.attack_speed
                    self.melee_attack_requested = True
                    self.melee_attack_damage = damage
            return shots

        rad_pitch = math.radians(self.pitch)
        dir_x = math.cos(rad_pitch) * math.sin(rad_yaw)
        dir_y = math.sin(rad_pitch)
        dir_z = -math.cos(rad_pitch) * math.cos(rad_yaw)
        gun_y = CROUCH_GUN_Y if self.crouching else 1.2
        spawn = (self.x + dir_x * 0.8, self.y + gun_y + dir_y * 0.8, self.z + dir_z * 0.8)

        if inp.fire and weapon.can_fire():
            weapon.fire()
            self.fire_timer = weapon.fire_rate
            if self.triple_shot_timer > 0:
                for spread in (-0.15, 0.0, 0.15):
                    sy = rad_yaw + spread
                    d = (math.cos(rad_pitch) * math.sin(sy), dir_y, -math.cos(rad_pitch) * math.cos(sy))
                    shots.append(SimShot(spawn, d, weapon.bullet_speed, weapon.damage))
                self.shots_fired += 3
            else:
                shots.append(SimShot(spawn, (dir_x, dir_y, dir_z), weapon.bullet_speed, weapon.damage))
                self.shots_fired += 1
        elif inp.fire and weapon.current_ammo <= 0 and not weapon.is_reloading:
            if weapon.total_ammo > 0:
                weapon.reload()
            else:
                self._try_melee_fallback()
        return shots

    def add_ammo(self, amount: int) -> None:
        """Fixed pickup: refill the ranged weapons' reserves (the game added to player.ammo)."""
        for w in self.weapons:
            if hasattr(w, "total_ammo"):
                w.total_ammo += amount
