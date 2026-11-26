# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-c8427fe6b7ec71af8e80
import random
import math
from settings import *
from bullet import Bullet


class Bot:
    """
    3D Adaptive AI Bot.
    Navigates 3D arena using 3D spatial pathing, detects 3D log obstacles and jumps over them,
    tracks 3D player elevation, injects Gaussian noise perturbation, and fires 3D bullets.
    """

    def __init__(self, pos=(30.0, 0.0, 20.0), strategy_name="AGGRESSIVE", bot_id=1):
        self.x, self.y, self.z = pos
        self.vy = 0.0
        self.grounded = True
        self.radius = 0.5
        self.height = 1.5

        self.id = bot_id
        self.strategy_name = strategy_name
        self.strategy = STRATEGIES.get(strategy_name, STRATEGIES["AGGRESSIVE"])

        self.speed = BOT_SPEED
        self.health = BOT_HEALTH
        self.max_health = BOT_HEALTH
        self.ammo = BOT_AMMO_MAX
        self.max_ammo = BOT_AMMO_MAX
        self.melee_stamina = 100.0
        self.melee_cooldown = 0.0

        self.yaw = 0.0
        self.fire_timer = random.uniform(0.1, 0.5)
        self.alive = True
        self.hit_flash = 0.0

        self.current_path = []
        self.path_recalc_timer = 0.0
        self.dodge_dir = (0.0, 0.0)
        self.dodge_timer = 0.0
        self.state = "CHASE"
        self.last_known_player_pos = None
        self.last_seen_age = BOT_MEMORY_TIME
        self.explore_target = None
        self.explore_timer = random.uniform(0.0, BOT_EXPLORE_TIME)
        
        self.llm_order = None
        self.emp_timer = 0.0
        self.hallucination = None
        try:
            from bot_ai.predefined_ai import PredefinedAI
            from bot_ai.bot_types import BotType, BotTypeConfig
            from bot_ai.rl_agent import RLAgent
            from bot_ai.irl_agent import IRLAgent
            from bot_ai.bot_visibility import BotVisibility
            
            self.bot_type = random.choice(list(BotType))
            self.predefined_ai = PredefinedAI(
                rl_agent=RLAgent(),
                irl_agent=IRLAgent(),
                visibility=BotVisibility(),
                bot_type_config=BotTypeConfig.get(self.bot_type, {})
            )
            cfg = BotTypeConfig.get(self.bot_type, {})
            self.speed = BOT_SPEED * cfg.get('speed_mod', 1.0)
            self.max_health = cfg.get('base_hp', BOT_HEALTH)
            self.health = self.max_health
            if 'accuracy' in cfg:
                self.accuracy_mod_base = cfg['accuracy']

        except ImportError as e:
            print(f"Failed to load AI modules: {e}")
            self.predefined_ai = None
            self.bot_type = None

    def take_damage(self, dmg):
        self.health -= dmg
        self.hit_flash = 0.15
        if self.health <= 0:
            self.health = 0
            self.alive = False

    def update(self, dt, player, arena, noise_sigma=0.0, tracer=None):
        if not self.alive:
            return []

        self.emp_timer = max(0.0, self.emp_timer - dt)

        px, py, pz = player.get_3d_pos()
        true_dist = math.hypot(self.x - px, self.z - pz)
        if self.predefined_ai and self.predefined_ai.visibility:
            can_see_player = self.predefined_ai.visibility.can_see(
                (self.x, self.y + 1.0, self.z), self.yaw, (px, py + 1.0, pz), arena
            )
        else:
            can_see_player = true_dist <= BOT_SIGHT_RANGE and arena.has_line_of_sight(
                (self.x, self.y + 1.0, self.z), (px, py + 1.0, pz)
            )
        if can_see_player:
            self.last_known_player_pos = (px + random.uniform(-8.0, 8.0), py, pz + random.uniform(-8.0, 8.0))
            self.last_seen_age = 0.0
        else:
            self.last_seen_age += dt
        target_pos = self.last_known_player_pos if self.last_seen_age <= BOT_MEMORY_TIME else None
        dist_to_player = math.hypot(self.x - target_pos[0], self.z - target_pos[2]) if target_pos else float("inf")

        noise_x = random.gauss(0, noise_sigma) if noise_sigma > 0 else 0
        noise_z = random.gauss(0, noise_sigma) if noise_sigma > 0 else 0

        aggression, accuracy_mod, dodge_freq, retreat_bias, flank_tend, rush_dist = self.strategy

        dx, dz = 0.0, 0.0

        if self.emp_timer > 0:
            if self.hallucination is None:
                self.hallucination = random.choice(("SPIN", "WANDER", "FREEZE"))
            if self.hallucination == "FREEZE":
                return []
            if self.hallucination == "SPIN":
                self.yaw = (self.yaw + 240.0 * dt) % 360.0
                return []
            dx = random.uniform(-1.0, 1.0)
            dz = random.uniform(-1.0, 1.0)
        else:
            self.hallucination = None
        
        if self.emp_timer <= 0 and self.predefined_ai and target_pos:
            bot_state = {
                "hp": self.health,
                "ammo": self.ammo,
                "distance_to_player": dist_to_player
            }
            orders = [self.llm_order] if self.llm_order else []
            
            next_state_idx = self.predefined_ai.rl_agent.discretize_state(bot_state)
            if hasattr(self, 'last_state_idx') and hasattr(self, 'last_action_idx'):
                reward = 0.1
                if self.health < getattr(self, 'last_hp', self.health):
                    reward -= 5.0
                self.predefined_ai.rl_agent.update(self.last_state_idx, self.last_action_idx, reward, next_state_idx)
            
            action = self.predefined_ai.decide(bot_state, orders, None, {})
            
            self.last_state_idx = next_state_idx
            self.last_hp = self.health
            action_map_inv = {'ATTACK':0,'DEFEND':1,'FLANK':2,'HIDE':3,'RELOAD':4,'HEAL':5,'FLEE':6,'IDLE':7}
            self.last_action_idx = action_map_inv.get(action.upper(), 0)

            action = action.upper()
            
            if tracer:
                tracer.record("predefined_ai_decision", {"bot_id": self.id, "state": bot_state, "orders": orders, "action": action})
            
            if action in ["CHASE", "ATTACK"]:
                self.state = "CHASE"
                dx = target_pos[0] - self.x + noise_x
                dz = target_pos[2] - self.z + noise_z
            elif action in ["RETREAT", "FLEE", "HIDE", "HEAL"]:
                self.state = "RETREAT"
                dx = self.x - target_pos[0] + noise_x
                dz = self.z - target_pos[2] + noise_z
            elif action == "FLANK":
                self.state = "FLANK"
                dx = -(target_pos[2] - self.z) + noise_x
                dz = (target_pos[0] - self.x) + noise_z
            else:
                self.state = "ATTACK"
                dx = target_pos[0] - self.x + noise_x
                dz = target_pos[2] - self.z + noise_z
        else:
            self.explore_timer -= dt
            if self.explore_target is None or self.explore_timer <= 0 or math.hypot(self.x - self.explore_target[0], self.z - self.explore_target[2]) < 3.0:
                self.explore_target = arena.find_open_3d_position(radius=self.radius, ref_pos=(self.x, self.y, self.z), min_dist=20.0)
                self.explore_timer = BOT_EXPLORE_TIME
            if self.health < 30 and retreat_bias > 0.4:
                self.state = "RETREAT"
            elif target_pos and dist_to_player > rush_dist:
                self.state = "CHASE"
            else:
                self.state = "EXPLORE" if not target_pos else ("FLANK" if flank_tend > 0.5 else "ATTACK")
                
            if self.state == "CHASE":
                dx = target_pos[0] - self.x + noise_x if target_pos else self.explore_target[0] - self.x
                dz = target_pos[2] - self.z + noise_z if target_pos else self.explore_target[2] - self.z
            elif self.state == "RETREAT":
                dx = self.x - target_pos[0] + noise_x if target_pos else self.explore_target[0] - self.x
                dz = self.z - target_pos[2] + noise_z if target_pos else self.explore_target[2] - self.z
            elif self.state == "FLANK":
                dx = -(target_pos[2] - self.z) + noise_x
                dz = (target_pos[0] - self.x) + noise_z
            else:  # ATTACK
                dx = target_pos[0] - self.x + noise_x if target_pos else self.explore_target[0] - self.x
                dz = target_pos[2] - self.z + noise_z if target_pos else self.explore_target[2] - self.z

        if hasattr(self, 'formation_target') and self.formation_target:
            fdx = self.formation_target[0] - self.x
            fdz = self.formation_target[2] - self.z
            if math.hypot(fdx, fdz) < 2.0:
                self.formation_target = None
                dx = target_pos[0] - self.x if target_pos else dx
                dz = target_pos[2] - self.z if target_pos else dz
            else:
                dx, dz = fdx, fdz

        mag = math.hypot(dx, dz)
        if mag > 0:
            dx /= mag
            dz /= mag

        self.yaw = math.degrees(math.atan2(dx, -dz))

        next_x = self.x + dx * self.speed * dt
        next_z = self.z + dz * self.speed * dt

        for lx, ly, lz, sx, sy, sz in arena.get_3d_logs():
            if (lx - 0.8 <= next_x <= lx + sx + 0.8 and
                lz - 0.8 <= next_z <= lz + sz + 0.8):
                if self.grounded:
                    self.vy = JUMP_FORCE * 0.95
                    self.grounded = False

        next_x, next_z = arena.resolve_motion((self.x, self.z), (next_x, next_z), self.radius)

        self.x, self.z = next_x, next_z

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

        bullets = []
        self.melee_cooldown = max(0.0, self.melee_cooldown - dt)
        self.melee_stamina = min(100.0, self.melee_stamina + 5.0 * dt)
        self.fire_timer -= dt
        if self.ammo <= 0 and can_see_player and true_dist < 1.8:
            if self.melee_cooldown <= 0 and self.melee_stamina >= 10:
                self.melee_stamina -= 10
                self.melee_cooldown = 0.35
                player.take_damage(15)
        elif self.fire_timer <= 0 and can_see_player and true_dist < BOT_SIGHT_RANGE and self.ammo > 0:
            aim_dx = px - self.x
            aim_dy = (py + 1.0) - (self.y + 1.0)
            aim_dz = pz - self.z

            aim_mag = math.sqrt(aim_dx**2 + aim_dy**2 + aim_dz**2)
            if aim_mag > 0:
                aim_dx /= aim_mag
                aim_dy /= aim_mag
                aim_dz /= aim_mag

                error = (1.0 - accuracy_mod) * 0.15
                aim_dx += random.uniform(-error, error)
                aim_dy += random.uniform(-error, error)
                aim_dz += random.uniform(-error, error)

                spawn_pos = (self.x + aim_dx * 0.8, self.y + 1.0 + aim_dy * 0.8, self.z + aim_dz * 0.8)
                bullets.append(Bullet(spawn_pos, (aim_dx, aim_dy, aim_dz),
                                      BOT_BULLET_SPEED, BOT_BULLET_DMG,
                                      NEON_RED, owner="bot"))
                self.ammo -= 1

            self.fire_timer = BOT_FIRE_RATE * random.uniform(0.8, 1.2)

        return bullets

    def get_3d_pos(self):
        return (self.x, self.y, self.z)

    def draw_3d(self, renderer):
        if self.alive:
            renderer.draw_bot((self.x, self.y, self.z), self.yaw,
                              color=NEON_RED, health=self.health, max_health=self.max_health)
