# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-5de80af48f7d8f786b2c
"""Player input abstraction shared by the simulator and (later) the desktop client."""
from __future__ import annotations

from dataclasses import dataclass, field

# Privacy-safe key categories (no raw keycodes are ever recorded).
KEY_CATEGORIES = (
    "MOVE_F", "MOVE_B", "MOVE_L", "MOVE_R", "JUMP", "DASH",
    "FIRE", "WEAPON", "USE", "RELOAD", "OTHER",
)


@dataclass
class PlayerInput:
    forward: float = 0.0          # -1..1 along view direction
    strafe: float = 0.0           # -1..1, right is positive
    yaw_delta: float = 0.0        # degrees this step
    pitch_delta: float = 0.0      # degrees this step
    fire: bool = False
    jump: bool = False
    dash: bool = False
    weapon_slot: int | None = None
    use: bool = False
    crouch: bool = False          # held: lower and smaller target, half speed (fighter arena)
    parry: bool = False           # pressed: block frontal bullets and melee for a moment (fighter arena)
    # (time offset inside the step in seconds, category) for telemetry
    key_events: list = field(default_factory=list)
