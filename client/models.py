# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-83e3360f2f0309b0f363
"""Box models for fighters and bots, shared by the OpenGL and the software renderer.

A part is (centre, half size, colour, edge colour or None) in model space: x to the model's
right, y up from its feet, z forward (metres). Both renderers turn and place the parts with
the model's facing direction, so the two looks match.
"""
from __future__ import annotations

import math

WHITE = (255, 255, 255)
VISOR = (225, 245, 255)
GUN = (46, 50, 64)
BOT_LEGS = (50, 44, 54)
BOT_EDGE = (255, 150, 90)
BOT_EYE = (255, 255, 0)


def lerp(c, f, t):
    return (int(c[0] + (f[0] - c[0]) * t), int(c[1] + (f[1] - c[1]) * t), int(c[2] + (f[2] - c[2]) * t))


def scale(c, k):
    return (min(255, int(c[0] * k)), min(255, int(c[1] * k)), min(255, int(c[2] * k)))


CROUCH_SQUASH = 0.62                     # a crouched fighter is drawn this much lower (heights scaled)


def fighter_parts(color, flash: float = 0.0, walk: float = 0.0, crouch: bool = False, parry: float = 0.0) -> list:
    """A soldier the size of the player's hitbox (about 1.75 m): legs, torso, helmet, visor, rifle.
    crouch: squashed to the crouched hitbox's height. parry > 0: the arms flash white (blocking)."""
    base = lerp(color, WHITE, min(1.0, flash / 0.15)) if flash > 0 else color
    dark = scale(base, 0.42)
    helmet = lerp(base, WHITE, 0.25)
    edge = lerp(base, WHITE, 0.55)
    gun = lerp(GUN, WHITE, 0.8) if parry > 0 else GUN
    swing = math.sin(walk) * (0.07 if crouch else 0.14)
    parts = [((-0.14, 0.42, swing), (0.1, 0.42, 0.11), dark, None),
             ((0.14, 0.42, -swing), (0.1, 0.42, 0.11), dark, None),
             ((0.0, 1.08, 0.0), (0.3, 0.3, 0.17), base, edge),
             ((0.0, 1.58, 0.0), (0.15, 0.16, 0.15), helmet, edge),
             ((0.0, 1.6, 0.16), (0.12, 0.045, 0.02), VISOR, None),
             ((0.22, 1.14, 0.36), (0.05, 0.06, 0.3), gun, WHITE if parry > 0 else edge)]
    if crouch:
        k = CROUCH_SQUASH
        parts = [((c[0], c[1] * k, c[2]), (h[0], h[1] * k, h[2]), col, e) for c, h, col, e in parts]
    return parts


FIGHTER_MUZZLE = (0.22, 1.15, 0.72)      # rifle tip in model space


def bot_parts(color, hp: float = 1.0) -> list:
    """The commander's squad bots: a squat robot whose body darkens as it loses health."""
    hp = max(0.3, min(1.0, hp))
    base = lerp((70, 60, 70), color, hp)
    return [((-0.18, 0.17, 0.0), (0.1, 0.17, 0.13), BOT_LEGS, None),
            ((0.18, 0.17, 0.0), (0.1, 0.17, 0.13), BOT_LEGS, None),
            ((0.0, 0.86, 0.0), (0.38, 0.52, 0.32), base, BOT_EDGE),
            ((0.0, 1.55, 0.0), (0.21, 0.15, 0.2), scale(base, 0.8), BOT_EDGE),
            ((0.0, 1.57, 0.21), (0.15, 0.04, 0.02), BOT_EYE, None)]
