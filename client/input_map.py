# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-1ef12a4a8eeb9b76ce43
"""Keyboard and mouse -> sim.inputs.PlayerInput, with privacy-safe key categories.

Bindings follow player.py: WASD / arrows move, Space jumps, Shift dashes, 1-7 pick a weapon,
left mouse fires, mouse looks. In the fighter arena (combat=True) C crouches and K parries. Only key *categories* and times are recorded for telemetry
(sim.inputs.KEY_CATEGORIES), never key codes or text.
"""
from __future__ import annotations

import pygame

from settings import MOUSE_SENSITIVITY
from sim.game import DT
from sim.inputs import PlayerInput

CATEGORY = {
    pygame.K_w: "MOVE_F", pygame.K_UP: "MOVE_F", pygame.K_s: "MOVE_B", pygame.K_DOWN: "MOVE_B",
    pygame.K_a: "MOVE_L", pygame.K_LEFT: "MOVE_L", pygame.K_d: "MOVE_R", pygame.K_RIGHT: "MOVE_R",
    pygame.K_SPACE: "JUMP", pygame.K_LSHIFT: "DASH", pygame.K_RSHIFT: "DASH", pygame.K_e: "USE",
}
WEAPON_KEYS = [pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_4, pygame.K_5, pygame.K_6, pygame.K_7]
# Client controls used during play (pause, panel, camera, help, debug view): not recorded.
# Every other key counts as OTHER, which feeds the off-task feature like the simulated agents.
UI_KEYS = {pygame.K_ESCAPE, pygame.K_TAB, pygame.K_v, pygame.K_F1, pygame.K_F3}


class InputMapper:
    def __init__(self, sensitivity: float = MOUSE_SENSITIVITY, combat: bool = False):
        """combat: the fighter arena's extra moves, C (hold) crouches and K parries. Elsewhere those
        keys stay ordinary (OTHER) keys, as the commander game has no crouch or parry."""
        self.sens = sensitivity
        self.combat = combat
        self.parry_pressed = False
        self.pending: list[tuple[float, str]] = []   # (sim time of the key press, category)
        self.weapon_slot: int | None = None
        self.mouse_dx = 0.0
        self.mouse_dy = 0.0

    def key_category(self, key: int) -> str | None:
        if key in UI_KEYS:
            return None
        if key in WEAPON_KEYS:
            return "WEAPON"
        return CATEGORY.get(key, "OTHER")

    def handle_event(self, ev, sim_now: float) -> None:
        """Record one pygame event. sim_now = simulation time that corresponds to 'now'."""
        if ev.type == pygame.KEYDOWN:
            cat = self.key_category(ev.key)
            if cat is None:
                return
            if ev.key in WEAPON_KEYS:
                self.weapon_slot = WEAPON_KEYS.index(ev.key)
            if self.combat and ev.key == pygame.K_k:
                self.parry_pressed = True
            self.pending.append((sim_now, cat))
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            self.pending.append((sim_now, "FIRE"))
        elif ev.type == pygame.MOUSEMOTION:
            self.mouse_dx += ev.rel[0]
            self.mouse_dy += ev.rel[1]

    def take_look(self) -> tuple[float, float]:
        """Mouse look since the last call, in degrees (yaw, pitch); same signs as player.py."""
        dx, dy = self.mouse_dx, self.mouse_dy
        self.mouse_dx = self.mouse_dy = 0.0
        return dx * self.sens, -dy * self.sens

    def clear(self) -> None:
        self.pending.clear()
        self.weapon_slot = None
        self.parry_pressed = False
        self.mouse_dx = self.mouse_dy = 0.0

    def build(self, pressed, fire_held: bool, step_t: float) -> PlayerInput:
        """PlayerInput for the step [step_t, step_t + DT). pressed: pygame.key.get_pressed()."""
        fwd = int(bool(pressed[pygame.K_w] or pressed[pygame.K_UP])) - int(bool(pressed[pygame.K_s] or pressed[pygame.K_DOWN]))
        strafe = int(bool(pressed[pygame.K_d] or pressed[pygame.K_RIGHT])) - int(bool(pressed[pygame.K_a] or pressed[pygame.K_LEFT]))
        end = step_t + DT
        keys = [(min(DT * 0.999, max(0.0, t - step_t)), c) for t, c in self.pending if t < end]
        self.pending = [(t, c) for t, c in self.pending if t >= end]
        inp = PlayerInput(forward=float(fwd), strafe=float(strafe), fire=bool(fire_held),
                          jump=bool(pressed[pygame.K_SPACE]),
                          dash=bool(pressed[pygame.K_LSHIFT] or pressed[pygame.K_RSHIFT]),
                          weapon_slot=self.weapon_slot, key_events=keys,
                          crouch=bool(self.combat and pressed[pygame.K_c]), parry=self.parry_pressed)
        self.weapon_slot = None
        self.parry_pressed = False
        return inp
