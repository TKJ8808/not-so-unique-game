# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-504a7bdc31b984da46ce
import random
from enum import Enum
from dataclasses import dataclass
from typing import List, Tuple

class ResourcePhase(Enum):
    ARMED_COMBAT = 1
    SCARCITY = 2
    MELEE_BRAWL = 3
    SUDDEN_DEATH = 4

@dataclass
class ResourceSpawn:
    type: str
    position: Tuple[float, float, float]
    respawn_time_max: float
    amount: int
    respawn_timer: float = 0.0
    is_available: bool = True

class ResourceManager:
    """Manages resource spawns and phase transitions."""
    def __init__(self):
        self.phase = ResourcePhase.ARMED_COMBAT
        self.elapsed_time = 0.0
        self.resources: List[ResourceSpawn] = []
        self.arena_size = (40.0, 30.0)
        self.toxic_fog_radius = 50.0

    def spawn_resources(self, arena_bounds: Tuple[float, float]):
        self.arena_size = arena_bounds
        w, d = arena_bounds
        self.resources.clear()
        
        def get_pos():
            return (random.uniform(1.5, w - 1.5), 0.0, random.uniform(1.5, d - 1.5))

        for _ in range(6):
            self.resources.append(ResourceSpawn("ammo_cache", get_pos(), 45.0, 15))
        
        for _ in range(3):
            self.resources.append(ResourceSpawn("health_pack", get_pos(), 60.0, 40))
            
        for _ in range(2):
            self.resources.append(ResourceSpawn("armor_shard", get_pos(), 90.0, 25))
            
        for _ in range(2):
            self.resources.append(ResourceSpawn("emp_grenade", get_pos(), 120.0, 1))
            
        self.resources.append(ResourceSpawn("data_corruptor", get_pos(), 180.0, 1))

    def update(self, dt: float, global_ammo_depleted: bool = False):
        self.elapsed_time += dt
        self._update_phase(global_ammo_depleted)
        
        if self.phase == ResourcePhase.SCARCITY:
            pass  # 50% slower respawns
            
        for res in self.resources:
            if not res.is_available:
                if self.phase in (ResourcePhase.MELEE_BRAWL, ResourcePhase.SUDDEN_DEATH) and res.type == "ammo_cache":
                    continue # No more ammo spawns
                    
                res.respawn_timer -= dt
                if res.respawn_timer <= 0:
                    res.is_available = True
                    
        if self.phase == ResourcePhase.SUDDEN_DEATH:
            self.toxic_fog_radius = max(5.0, self.toxic_fog_radius - dt * 0.2)

    def _update_phase(self, global_ammo_depleted: bool):
        mins = self.elapsed_time / 60.0
        
        if mins >= 7.0:
            self.phase = ResourcePhase.SUDDEN_DEATH
        elif mins >= 5.0 or global_ammo_depleted:
            self.phase = ResourcePhase.MELEE_BRAWL
        elif mins >= 3.0:
            self.phase = ResourcePhase.SCARCITY
        else:
            self.phase = ResourcePhase.ARMED_COMBAT

    def get_phase(self) -> ResourcePhase:
        return self.phase
        
    def get_available_resources(self) -> List[ResourceSpawn]:
        return [r for r in self.resources if r.is_available]

    def pickup(self, resource: ResourceSpawn) -> bool:
        if resource.is_available:
            resource.is_available = False
            multiplier = 2.0 if self.phase == ResourcePhase.SCARCITY else 1.0
            resource.respawn_timer = resource.respawn_time_max * multiplier
            return True
        return False
