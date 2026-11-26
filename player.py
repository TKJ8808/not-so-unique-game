# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-1add1b1946bbece0fa1d
import math
import copy
from settings import *
from bullet import Bullet
import pygame


class Player:
    """
    3D Player Entity.
    3D WASD movement relative to camera yaw, mouse pitch/yaw look,
    Spacebar vertical jumping (Z-axis gravity physics, jumping onto/over 3D logs),
    dashing, and 3D bullet firing.
    """

    def __init__(self, pos=(20.0, 0.0, 15.0)):
        self.x, self.y, self.z = pos
        self.vy = 0.0          # Vertical height velocity
        self.grounded = True   # True if standing on floor or log top
        self.radius = 0.5      # 3D bounding radius
        self.height = 1.6      # 3D character height

        self.speed = PLAYER_SPEED
        self.health = PLAYER_HEALTH
        self.max_health = PLAYER_HEALTH
        self.armor = 0
        self.max_armor = 75
        self.ammo = PLAYER_AMMO_MAX
        self.max_ammo = PLAYER_AMMO_MAX
        self.emp_grenades = 0
        self.data_corruptors = 0

        self.yaw = 0.0     # Horizontal rotation (0 = looking down -Z axis)
        self.pitch = 0.0   # Vertical pitch (-60 to +60 degrees)

        self.fire_timer = 0.0
        self.shots_fired = 0
        self.shots_hit = 0

        self.dashing = False
        self.dash_timer = 0.0
        self.dash_dir = (0.0, 0.0)

        self.moving = False
        self.hit_flash = 0.0
        self.alive = True

        self.shield_timer = 0.0
        self.speed_timer = 0.0
        self.triple_shot_timer = 0.0
        self.melee_stamina = 100.0
        self.melee_stamina_max = 100.0
        self.melee_cooldown = 0.0
        self.melee_attack_requested = False
        self.melee_attack_damage = 0.0

        self.active_weapon_idx = 0
        self.weapons = []
        self.secondary_action = False
        
        try:
            from weapons.weapon_registry import WeaponRegistry
            from weapons.equipment import EquipmentLoadout
            self.weapon_registry = WeaponRegistry()
            self.equipment = EquipmentLoadout()
            for w in self.weapon_registry.get_all_ranged()[:2] + self.weapon_registry.get_all_melee()[:1]:
                self.weapons.append(copy.deepcopy(w))
        except ImportError:
            self.weapon_registry = None
            self.equipment = None

    def handle_mouse_look(self, dx, dy):
        """Update 3D camera yaw and pitch from mouse movement deltas."""
        self.yaw += dx * MOUSE_SENSITIVITY
        self.pitch -= dy * MOUSE_SENSITIVITY
        self.pitch = max(-65.0, min(65.0, self.pitch))

    def take_damage(self, dmg):
        if self.shield_timer > 0:
            return  # Shield active!
        absorbed = min(self.armor, dmg)
        self.armor -= absorbed
        self.health -= dmg - absorbed
        self.hit_flash = 0.15
        if self.health <= 0:
            self.health = 0
            self.alive = False

    def input(self, keys, mouse_click, dt, arena):
        self.melee_attack_requested = False
        self.melee_attack_damage = 0.0
        move_x, move_z = 0.0, 0.0
        rad_yaw = math.radians(self.yaw)

        if keys[pygame.K_w] or keys[pygame.K_UP]:
            move_x += math.sin(rad_yaw)
            move_z -= math.cos(rad_yaw)
        if keys[pygame.K_s] or keys[pygame.K_DOWN]:
            move_x -= math.sin(rad_yaw)
            move_z += math.cos(rad_yaw)

        if keys[pygame.K_a] or keys[pygame.K_LEFT]:
            move_x -= math.cos(rad_yaw)
            move_z -= math.sin(rad_yaw)
        if keys[pygame.K_d] or keys[pygame.K_RIGHT]:
            move_x += math.cos(rad_yaw)
            move_z += math.sin(rad_yaw)

        mag = math.hypot(move_x, move_z)
        if mag > 0:
            move_x /= mag
            move_z /= mag
        self.moving = mag > 0

        if keys[pygame.K_SPACE] and self.grounded:
            self.vy = JUMP_FORCE
            self.grounded = False

        if (keys[pygame.K_LSHIFT] or keys[pygame.K_RSHIFT]) and not self.dashing and self.moving:
            self.dashing = True
            self.dash_timer = PLAYER_DASH_DUR
            self.dash_dir = (move_x, move_z)

        if self.dashing:
            spd = PLAYER_DASH_SPEED
            self.dash_timer -= dt
            if self.dash_timer <= 0:
                self.dashing = False
            cur_move_x, cur_move_z = self.dash_dir
        else:
            spd = self.speed * (1.4 if self.speed_timer > 0 else 1.0)
            cur_move_x, cur_move_z = move_x, move_z

        next_x = self.x + cur_move_x * spd * dt
        next_z = self.z + cur_move_z * spd * dt

        self.x, self.z = self.resolve_horizontal_collisions(next_x, next_z, arena)

        if not self.grounded:
            self.vy += GRAVITY * dt

        self.y += self.vy * dt

        ground_height = 0.0
        for lx, ly, lz, sx, sy, sz in arena.get_3d_logs():
            if (lx - self.radius <= self.x <= lx + sx + self.radius and
                lz - self.radius <= self.z <= lz + sz + self.radius):
                if self.y >= sy - 0.2 and self.vy <= 0:
                    ground_height = max(ground_height, sy)

        if self.y <= ground_height:
            self.y = ground_height
            self.vy = 0.0
            self.grounded = True

        if self.weapons:
            for i, key in enumerate([pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_4, pygame.K_5, pygame.K_6, pygame.K_7]):
                if keys[key] and i < len(self.weapons):
                    self.active_weapon_idx = i

        if self.equipment:
            self.equipment.update(dt)
        if keys[pygame.K_q] and self.equipment:
            self.equipment.use_equipment()

        self.fire_timer -= dt
        self.melee_cooldown = max(0.0, self.melee_cooldown - dt)
        self.melee_stamina = min(self.melee_stamina_max, self.melee_stamina + 5.0 * dt)
        bullets = []
        is_firing = mouse_click or pygame.mouse.get_pressed()[0]
        self.secondary_action = pygame.mouse.get_pressed()[2] # Right click

        if self.weapons and self.active_weapon_idx < len(self.weapons):
            current_weapon = self.weapons[self.active_weapon_idx]
            current_weapon.update(dt)

            if hasattr(current_weapon, "attack") and not hasattr(current_weapon, "can_fire"):
                if is_firing and self.melee_cooldown <= 0:
                    success, stamina_cost, damage = current_weapon.attack(self.melee_stamina)
                    if success:
                        self.melee_stamina -= stamina_cost
                        self.melee_cooldown = current_weapon.attack_speed
                        self.melee_attack_requested = True
                        self.melee_attack_damage = damage
                return bullets
            
            rad_pitch = math.radians(self.pitch)
            dir_x = math.cos(rad_pitch) * math.sin(rad_yaw)
            dir_y = math.sin(rad_pitch)
            dir_z = -math.cos(rad_pitch) * math.cos(rad_yaw)
            spawn_pos = (self.x + dir_x * 0.8, self.y + 1.2 + dir_y * 0.8, self.z + dir_z * 0.8)

            if is_firing and current_weapon.can_fire():
                current_weapon.fire()
                
                if self.triple_shot_timer > 0:
                    for spread in [-0.15, 0.0, 0.15]:
                        spread_yaw = rad_yaw + spread
                        s_dx = math.cos(rad_pitch) * math.sin(spread_yaw)
                        s_dy = math.sin(rad_pitch)
                        s_dz = -math.cos(rad_pitch) * math.cos(spread_yaw)
                        bullets.append(Bullet(spawn_pos, (s_dx, s_dy, s_dz),
                                              PLAYER_BULLET_SPEED, current_weapon.damage,
                                              NEON_PINK, owner="player"))
                    self.shots_fired += 3
                else:
                    bullets.append(Bullet(spawn_pos, (dir_x, dir_y, dir_z),
                                          PLAYER_BULLET_SPEED, current_weapon.damage,
                                          NEON_CYAN, owner="player"))
                    self.shots_fired += 1
            elif is_firing and current_weapon.current_ammo <= 0 and current_weapon.total_ammo <= 0:
                self._try_melee_fallback()
                
        else:
            if is_firing and self.fire_timer <= 0 and self.ammo > 0:
                rad_pitch = math.radians(self.pitch)
                dir_x = math.cos(rad_pitch) * math.sin(rad_yaw)
                dir_y = math.sin(rad_pitch)
                dir_z = -math.cos(rad_pitch) * math.cos(rad_yaw)
    
                spawn_pos = (self.x + dir_x * 0.8, self.y + 1.2 + dir_y * 0.8, self.z + dir_z * 0.8)
    
                if self.triple_shot_timer > 0:
                    for spread in [-0.15, 0.0, 0.15]:
                        spread_yaw = rad_yaw + spread
                        s_dx = math.cos(rad_pitch) * math.sin(spread_yaw)
                        s_dy = math.sin(rad_pitch)
                        s_dz = -math.cos(rad_pitch) * math.cos(spread_yaw)
                        bullets.append(Bullet(spawn_pos, (s_dx, s_dy, s_dz),
                                              PLAYER_BULLET_SPEED, PLAYER_BULLET_DMG,
                                              NEON_PINK, owner="player"))
                    self.shots_fired += 3
                else:
                    bullets.append(Bullet(spawn_pos, (dir_x, dir_y, dir_z),
                                          PLAYER_BULLET_SPEED, PLAYER_BULLET_DMG,
                                          NEON_CYAN, owner="player"))
                    self.shots_fired += 1
    
                self.fire_timer = PLAYER_FIRE_RATE
                self.ammo -= 1

        return bullets

    def _try_melee_fallback(self):
        if self.melee_cooldown > 0 or self.melee_stamina < 10:
            return
        self.melee_stamina -= 10
        self.melee_cooldown = 0.3
        self.melee_attack_requested = True
        self.melee_attack_damage = 15.0

    def resolve_horizontal_collisions(self, next_x, next_z, arena):
        """Keep player inside 3D arena boundaries and out of 3D walls."""
        r = self.radius
        next_x = max(r, min(WORLD_WIDTH - r, next_x))
        next_z = max(r, min(WORLD_DEPTH - r, next_z))

        for wx, wy, wz, sx, sy, sz in arena.get_3d_walls():
            if wy <= self.y + self.height and self.y <= wy + sy:
                if (wx - r <= next_x <= wx + sx + r and
                    wz - r <= next_z <= wz + sz + r):
                    overlap_x = min(abs(next_x - (wx - r)), abs(next_x - (wx + sx + r)))
                    overlap_z = min(abs(next_z - (wz - r)), abs(next_z - (wz + sz + r)))
                    if overlap_x < overlap_z:
                        next_x = self.x
                    else:
                        next_z = self.z

        for lx, ly, lz, sx, sy, sz in arena.get_3d_logs():
            if self.y < sy - 0.2:  # If below log top height, block horizontal movement
                if (lx - r <= next_x <= lx + sx + r and
                    lz - r <= next_z <= lz + sz + r):
                    overlap_x = min(abs(next_x - (lx - r)), abs(next_x - (lx + sx + r)))
                    overlap_z = min(abs(next_z - (lz - r)), abs(next_z - (lz + sz + r)))
                    if overlap_x < overlap_z:
                        next_x = self.x
                    else:
                        next_z = self.z

        return next_x, next_z

    def update(self, dt):
        self.hit_flash = max(0, self.hit_flash - dt)
        self.shield_timer = max(0.0, self.shield_timer - dt)
        self.speed_timer = max(0.0, self.speed_timer - dt)
        self.triple_shot_timer = max(0.0, self.triple_shot_timer - dt)

    def check_resource_pickups(self, resource_manager):
        if not resource_manager:
            return
        px, py, pz = self.get_3d_pos()
        for r in resource_manager.get_available_resources():
            rx, ry, rz = r.position
            if math.hypot(rx - px, rz - pz) < 1.5:
                if resource_manager.pickup(r):
                    if r.type == "ammo_cache":
                        self.ammo = min(self.max_ammo, self.ammo + r.amount)
                    elif r.type == "health_pack":
                        self.health = min(self.max_health, self.health + r.amount)
                    elif r.type == "armor_shard":
                        self.armor = min(self.max_armor, self.armor + r.amount)
                    elif r.type == "emp_grenade":
                        self.emp_grenades = min(2, self.emp_grenades + r.amount)
                    elif r.type == "data_corruptor":
                        self.data_corruptors = min(1, self.data_corruptors + r.amount)

    def get_3d_pos(self):
        return (self.x, self.y, self.z)

    def draw_3d(self, renderer):
        renderer.draw_player((self.x, self.y, self.z), self.yaw,
                             color=NEON_CYAN, hit_flash=self.hit_flash,
                             shield_timer=self.shield_timer)
