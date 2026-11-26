# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-8294ace270cf181b98bd
import math
from typing import List, Tuple

class BotVisibility:
    def __init__(self, fov_angle: float = 110.0, max_range: float = 25.0, hearing_radius: float = 20.0):
        self.fov_angle = fov_angle
        self.max_range = max_range
        self.hearing_radius = hearing_radius
        self.memory: List[dict] = []

    def can_see(self, bot_pos: Tuple[float, float, float], bot_yaw: float, target_pos: Tuple[float, float, float], arena: List[List[int]]) -> bool:
        dx = target_pos[0] - bot_pos[0]
        dz = target_pos[2] - bot_pos[2]
        distance = math.sqrt(dx**2 + dz**2)

        if distance > self.max_range:
            return False

        angle_to_target = math.degrees(math.atan2(-dz, dx))
        angle_diff = (angle_to_target - bot_yaw + 180) % 360 - 180

        if abs(angle_diff) > self.fov_angle / 2.0:
            return False

        if hasattr(arena, 'has_line_of_sight'):
            if not arena.has_line_of_sight(bot_pos, target_pos):
                return False
        elif self.raycast_occlusion(bot_pos, target_pos, arena):
            return False

        return True

    def raycast_occlusion(self, origin: Tuple[float, float, float], target: Tuple[float, float, float], arena: List[List[int]]) -> bool:
        steps = 10
        dx = (target[0] - origin[0]) / steps
        dz = (target[2] - origin[2]) / steps

        for i in range(1, steps):
            x = int(origin[0] + dx * i)
            z = int(origin[2] + dz * i)
            if 0 <= z < len(arena) and 0 <= x < len(arena[0]):
                if arena[z][x] in [1, 2]:
                    return True
        return False

    def can_hear(self, bot_pos: Tuple[float, float, float], sound_pos: Tuple[float, float, float], sound_type: str) -> bool:
        dx = sound_pos[0] - bot_pos[0]
        dz = sound_pos[2] - bot_pos[2]
        distance = math.sqrt(dx**2 + dz**2)
        return distance <= self.hearing_radius

    def update_memory(self, dt: float, visible_targets: List[dict]):
        self.memory = visible_targets

    def get_known_targets(self) -> List[dict]:
        return self.memory
