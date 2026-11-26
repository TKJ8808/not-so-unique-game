# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-d70136ad599ae26bc9ee
from enum import Enum
from typing import Dict, Any

class BotType(Enum):
    SCOUT = "SCOUT"
    TANK = "TANK"
    SNIPER = "SNIPER"
    MEDIC = "MEDIC"
    FLANKER = "FLANKER"

BotTypeConfig: Dict[BotType, Dict[str, Any]] = {
    BotType.SCOUT: {
        "speed_mod": 1.5,
        "base_hp": 80,
        "accuracy": 0.7,
        "fov": 120,
        "special_traits": ["agile", "low_health"]
    },
    BotType.TANK: {
        "speed_mod": 0.7,
        "base_hp": 200,
        "accuracy": 0.5,
        "fov": 90,
        "special_traits": ["armored", "slow"]
    },
    BotType.SNIPER: {
        "speed_mod": 0.9,
        "base_hp": 70,
        "accuracy": 0.95,
        "fov": 60,
        "special_traits": ["high_damage", "long_range"]
    },
    BotType.MEDIC: {
        "speed_mod": 1.1,
        "base_hp": 100,
        "accuracy": 0.6,
        "fov": 110,
        "special_traits": ["healer"]
    },
    BotType.FLANKER: {
        "speed_mod": 1.3,
        "base_hp": 90,
        "accuracy": 0.8,
        "fov": 115,
        "special_traits": ["stealth", "flanker"]
    }
}
