# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-50d02741cb98dcf51780
from typing import Dict, List, Optional, Tuple, Any

class Weapon:
    """Base class for all weapons."""
    def __init__(self, name: str, damage: float, special_properties: Dict[str, Any]):
        self.name = name
        self.damage = damage
        self.special_properties = special_properties
        self.cooldown = 0.0

    def update(self, dt: float):
        if self.cooldown > 0:
            self.cooldown = max(0.0, self.cooldown - dt)

    def is_ready(self) -> bool:
        return self.cooldown <= 0.0

class RangedWeapon(Weapon):
    """Ranged weapon with ammo and reload mechanics."""
    def __init__(self, name: str, damage: float, fire_rate: float, magazine_size: int, reload_time: float, bullet_speed: float, special_properties: Dict[str, Any]):
        super().__init__(name, damage, special_properties)
        self.fire_rate = fire_rate
        self.magazine_size = magazine_size
        self.current_ammo = magazine_size
        self.total_ammo = magazine_size * 3
        self.reload_time = reload_time
        self.bullet_speed = bullet_speed
        self.is_reloading = False
        self.reload_timer = 0.0

    def update(self, dt: float):
        super().update(dt)
        if self.is_reloading:
            self.reload_timer -= dt
            if self.reload_timer <= 0:
                self.finish_reload()

    def can_fire(self) -> bool:
        return self.is_ready() and not self.is_reloading and self.current_ammo > 0

    def fire(self) -> bool:
        if self.can_fire():
            self.current_ammo -= 1
            self.cooldown = self.fire_rate
            return True
        elif self.current_ammo <= 0 and not self.is_reloading and self.total_ammo > 0:
            self.reload()
        return False

    def reload(self):
        if not self.is_reloading and self.total_ammo > 0 and self.current_ammo < self.magazine_size:
            self.is_reloading = True
            self.reload_timer = self.reload_time

    def finish_reload(self):
        self.is_reloading = False
        needed = self.magazine_size - self.current_ammo
        taken = min(needed, self.total_ammo)
        self.current_ammo += taken
        self.total_ammo -= taken

class MeleeWeapon(Weapon):
    """Melee weapon with combo and stamina mechanics."""
    def __init__(self, name: str, damage: float, attack_speed: float, range: float, stamina_cost: float, special_properties: Dict[str, Any]):
        super().__init__(name, damage, special_properties)
        self.attack_speed = attack_speed
        self.range = range
        self.stamina_cost = stamina_cost
        self.combo_count = 0
        self.combo_timer = 0.0
        self.is_blocking = False

    def update(self, dt: float):
        super().update(dt)
        if self.combo_count > 0:
            self.combo_timer -= dt
            if self.combo_timer <= 0:
                self.combo_count = 0

    def attack(self, current_stamina: float) -> Tuple[bool, float, float]:
        """Returns (success, stamina_cost, applied_damage)."""
        if self.is_ready() and current_stamina >= self.stamina_cost:
            self.cooldown = self.attack_speed
            
            damage_mult = 1.0
            if self.name == "Cybernetic Fists":
                damage_mult = 1.0 + min(self.combo_count, 3) * 0.2
                self.combo_count += 1
                self.combo_timer = 1.0
                
            applied_damage = self.damage * damage_mult
            return True, self.stamina_cost, applied_damage
        return False, 0.0, 0.0

    def block(self, state: bool):
        if self.name == "Plasma Blade":
            self.is_blocking = state

class WeaponRegistry:
    """Singleton registry for all weapon definitions."""
    _instance = None
    _ranged_weapons: Dict[str, RangedWeapon] = {}
    _melee_weapons: Dict[str, MeleeWeapon] = {}

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(WeaponRegistry, cls).__new__(cls)
            cls._instance._initialize()
        return cls._instance

    def _initialize(self):
        self._ranged_weapons = {
            "Plasma Rifle": RangedWeapon("Plasma Rifle", 18, 0.15, 30, 1.5, 30.0, {"type": "standard"}),
            "Railgun": RangedWeapon("Railgun", 65, 1.2, 5, 2.0, 60.0, {"pierce": 1}),
            "Shotgun": RangedWeapon("Shotgun", 12, 0.8, 8, 2.0, 25.0, {"pellets": 8, "spread": 15, "falloff": True}),
            "Needle Gun": RangedWeapon("Needle Gun", 8, 0.05, 50, 1.0, 35.0, {"suppression": True}),
            "Rocket Launcher": RangedWeapon("Rocket Launcher", 120, 2.5, 2, 3.0, 15.0, {"splash_radius": 3.0, "self_damage": True}),
            "Cryo Blaster": RangedWeapon("Cryo Blaster", 5, 0.1, 30, 4.0, 20.0, {"slow": 0.6, "duration": 2.0}),
            "Hacking Pistol": RangedWeapon("Hacking Pistol", 0, 3.0, 1, 5.0, 40.0, {"convert_bot": 10.0})
        }
        
        self._melee_weapons = {
            "Cybernetic Fists": MeleeWeapon("Cybernetic Fists", 15, 0.3, 1.2, 10, {"combo": True}),
            "Plasma Blade": MeleeWeapon("Plasma Blade", 35, 0.5, 1.8, 20, {"block_projectiles": True}),
            "Shock Gauntlets": MeleeWeapon("Shock Gauntlets", 20, 0.25, 1.0, 15, {"stun": 0.5, "chain_radius": 3.0}),
            "Gravity Hammer": MeleeWeapon("Gravity Hammer", 80, 1.2, 2.5, 40, {"knockback": True, "aoe": True}),
            "Whip Chain": MeleeWeapon("Whip Chain", 12, 0.2, 4.0, 12, {"pull_enemy": True}),
            "Drone Swarm Gloves": MeleeWeapon("Drone Swarm Gloves", 8, 0.1, 6.0, 5, {"auto_target": True})
        }

    def get_weapon(self, name: str) -> Optional[Weapon]:
        if name in self._ranged_weapons:
            return self._ranged_weapons[name]
        return self._melee_weapons.get(name)

    def get_all_ranged(self) -> List[RangedWeapon]:
        return list(self._ranged_weapons.values())

    def get_all_melee(self) -> List[MeleeWeapon]:
        return list(self._melee_weapons.values())
