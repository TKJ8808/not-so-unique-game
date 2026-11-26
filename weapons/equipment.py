# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-36d2052f66a29f63c00d
from typing import Dict, Optional, Any

class Equipment:
    """Base class for all equipment types."""
    def __init__(self, name: str, slot: int, cooldown: float, duration: float, special: Dict[str, Any]):
        self.name = name
        self.slot = slot
        self.cooldown_max = cooldown
        self.duration_max = duration
        self.special = special
        
        self.cooldown_timer = 0.0
        self.active_timer = 0.0
        self.is_active = False
        self.activation_count = 0

    def is_ready(self) -> bool:
        return self.cooldown_timer <= 0.0 and not self.is_active

    def activate(self) -> bool:
        if self.is_ready():
            self.is_active = True
            self.active_timer = self.duration_max
            self.activation_count += 1
            return True
        return False

    def deactivate(self):
        self.is_active = False
        self.active_timer = 0.0
        self.cooldown_timer = self.cooldown_max

    def update(self, dt: float):
        if self.is_active:
            self.active_timer -= dt
            if self.active_timer <= 0:
                self.deactivate()
        elif self.cooldown_timer > 0:
            self.cooldown_timer = max(0.0, self.cooldown_timer - dt)

class EquipmentLoadout:
    """Manages player's equipment slots."""
    def __init__(self):
        self.slots: Dict[int, Optional[Equipment]] = {1: None, 2: None, 3: None}
        self.active_slot = 1
        self._initialize_default_loadout()

    @property
    def active_equipment(self) -> Optional[Equipment]:
        return self.slots.get(self.active_slot)

    @property
    def name(self) -> str:
        equipment = self.active_equipment
        return equipment.name if equipment else "NONE"

    @property
    def cooldown_timer(self) -> float:
        equipment = self.active_equipment
        return equipment.cooldown_timer if equipment else 0.0

    def can_use(self) -> bool:
        equipment = self.active_equipment
        return equipment is not None and equipment.is_ready()

    def _initialize_default_loadout(self):
        self.slots[1] = Equipment("EMP Grenade", 1, 45.0, 5.0, {"radius": 8.0, "disconnect_llm": True})
        self.slots[2] = Equipment("Firewall Shield", 2, 60.0, 0.0, {"absorb": 100})
        self.slots[3] = Equipment("Overclock", 3, 45.0, 6.0, {"speed_mult": 2.0, "fire_rate_mult": 2.0, "accuracy_mult": 0.5})

    def get_equipment(self, slot: int) -> Optional[Equipment]:
        return self.slots.get(slot)

    def set_equipment(self, slot: int, equipment: Equipment):
        if slot in self.slots and equipment.slot == slot:
            self.slots[slot] = equipment

    def select_slot(self, slot: int) -> bool:
        if slot in self.slots and self.slots[slot] is not None:
            self.active_slot = slot
            return True
        return False

    def update(self, dt: float):
        for eq in self.slots.values():
            if eq:
                eq.update(dt)

    def use_equipment(self, slot: Optional[int] = None) -> bool:
        eq = self.slots.get(slot or self.active_slot)
        if eq:
            return eq.activate()
        return False
