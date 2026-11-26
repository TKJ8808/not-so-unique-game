# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-c9c9df41cac4a9d407b1
import random
import pygame
from settings import *


class EventDirector:
    """
    Layer 4a — Environmental Event System.
    Dynamically triggers events (Thunder Flash, Dense Fog, Pitch Darkness, EMP Storm, Acid Rain)
    based on player behavioral state and telemetry.
    """

    def __init__(self):
        self.active_events = {}   # event_name: remaining_duration
        self.global_cooldown = 0  # time until next event can trigger

        self.shake_intensity = 0
        self.shake_offset = (0, 0)

        self.flash_alpha = 0
        self.fog_alpha = 0
        self.fog_target = 0
        self.darkness_alpha = 0
        self.darkness_target = 0
        self.emp_active = False
        self.emp_timer = 0

        self.fog_surf = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        self.darkness_surf = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        self.flash_surf = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)

        self.player_light_mask = self._create_light_mask(180)
        self.bot_light_mask = self._create_light_mask(90)
        self.bullet_light_mask = self._create_light_mask(45)

    def _create_light_mask(self, radius):
        surf = pygame.Surface((radius * 2, radius * 2), pygame.SRCALPHA)
        for r in range(radius, 0, -2):
            alpha = int(255 * (1.0 - (r / radius) ** 1.8))
            pygame.draw.circle(surf, (0, 0, 0, alpha), (radius, radius), r)
        return surf

    def trigger_shake(self, intensity=12):
        self.shake_intensity = max(self.shake_intensity, intensity)

    def get_shake_offset(self):
        return self.shake_offset

    def trigger_thunder(self):
        self.trigger_shake(5)
        self.flash_alpha = 0
        self.active_events["THUNDER"] = 0.4

    def trigger_fog(self, duration=8):
        """Dense atmospheric fog obscuring the arena."""
        self.fog_target = 140
        self.active_events["FOG"] = duration

    def trigger_darkness(self, duration=6):
        """Pitch darkness surge."""
        self.darkness_target = 210
        self.active_events["DARKNESS"] = duration

    def trigger_emp(self, duration=5):
        """EMP Storm disrupting UI electronics."""
        self.emp_active = True
        self.emp_timer = duration
        self.trigger_shake(8)
        self.active_events["EMP STORM"] = duration

    def evaluate_and_trigger(self, player_embedding, telemetry_state, round_time):
        """
        Evaluates player performance & psychological state to launch dramatic events.
        """
        if self.global_cooldown > 0:
            return None

        pressure = player_embedding.get("pressure_proxy", 0.5)
        aggression = player_embedding.get("aggression", 0.5)
        player_embedding.get("precision", 0.5)

        triggered = None
        r = random.random()

        if aggression > 0.65 and pressure < 0.4 and r < 0.4:
            self.trigger_darkness(7)
            triggered = "PITCH DARKNESS SURGE"

        elif telemetry_state == "CALM" and round_time > 5 and r < 0.35:
            if random.random() < 0.5:
                self.trigger_darkness(6)
                triggered = "PITCH DARKNESS SURGE"
            else:
                self.trigger_fog(7)
                triggered = "DENSE FOG ROLL"

        elif (telemetry_state == "PANIC" or pressure > 0.6) and r < 0.4:
            if random.random() < 0.5:
                self.trigger_emp(5)
                triggered = "EMP SYSTEM INTERFERENCE"
            else:
                self.trigger_fog(8)
                triggered = "DENSE FOG ROLL"

        elif r < 0.25:
            ev = random.choice(["FOG", "DARKNESS", "EMP"])
            if ev == "FOG":
                self.trigger_fog(7)
                triggered = "DENSE FOG ROLL"
            elif ev == "DARKNESS":
                self.trigger_darkness(6)
                triggered = "PITCH DARKNESS SURGE"
            elif ev == "EMP":
                self.trigger_emp(5)
                triggered = "EMP SYSTEM INTERFERENCE"

        if triggered:
            self.global_cooldown = EVENT_COOLDOWN

        return triggered

    def update(self, dt, player=None, bots=None, particles=None):
        if self.shake_intensity > 0:
            self.shake_offset = (
                random.randint(-int(self.shake_intensity), int(self.shake_intensity)),
                random.randint(-int(self.shake_intensity), int(self.shake_intensity))
            )
            self.shake_intensity *= 0.82
            if self.shake_intensity < 0.5:
                self.shake_intensity = 0
                self.shake_offset = (0, 0)
        else:
            self.shake_offset = (0, 0)

        if self.flash_alpha > 0:
            self.flash_alpha = max(0, self.flash_alpha - 500 * dt)

        if "FOG" in self.active_events:
            self.active_events["FOG"] -= dt
            if self.active_events["FOG"] <= 0:
                del self.active_events["FOG"]
                self.fog_target = 0

        if self.fog_alpha < self.fog_target:
            self.fog_alpha = min(self.fog_alpha + 100 * dt, self.fog_target)
        elif self.fog_alpha > self.fog_target:
            self.fog_alpha = max(self.fog_alpha - 70 * dt, self.fog_target)

        if "DARKNESS" in self.active_events:
            self.active_events["DARKNESS"] -= dt

            self._lightning_timer = getattr(self, "_lightning_timer", 0) + dt
            if self._lightning_timer >= random.uniform(1.2, 2.5):
                self._lightning_timer = 0
                self.trigger_thunder()

            if self.active_events["DARKNESS"] <= 0:
                del self.active_events["DARKNESS"]
                self.darkness_target = 0

        if self.darkness_alpha < self.darkness_target:
            self.darkness_alpha = min(self.darkness_alpha + 120 * dt, self.darkness_target)
        elif self.darkness_alpha > self.darkness_target:
            self.darkness_alpha = max(self.darkness_alpha - 90 * dt, self.darkness_target)

        if self.emp_active:
            self.emp_timer -= dt
            if particles and player and random.random() < 0.4:
                particles.emit_sparks((player.x, player.y), NEON_CYAN, 4)
            if self.emp_timer <= 0:
                self.emp_active = False
                if "EMP STORM" in self.active_events:
                    del self.active_events["EMP STORM"]

        if self.global_cooldown > 0:
            self.global_cooldown -= dt

    def draw_overlays(self, surface, player=None, bots=None, bullets=None):
        """Renders atmospheric weather & dynamic lighting effects over the arena."""
        if self.fog_alpha > 1:
            self.fog_surf.fill((80, 90, 110, int(self.fog_alpha)))
            surface.blit(self.fog_surf, (0, 0))

        if self.darkness_alpha > 1:
            self.darkness_surf.fill((2, 2, 8, int(self.darkness_alpha)))

            if player and player.alive:
                px, py = int(player.x), int(player.y)
                self.darkness_surf.blit(self.player_light_mask, (px - 180, py - 180), special_flags=pygame.BLEND_RGBA_SUB)

            if bots:
                for bot in bots:
                    if bot.alive:
                        bx, by = int(bot.x), int(bot.y)
                        self.darkness_surf.blit(self.bot_light_mask, (bx - 90, by - 90), special_flags=pygame.BLEND_RGBA_SUB)

            if bullets:
                for b in bullets:
                    if b.alive:
                        self.darkness_surf.blit(self.bullet_light_mask, (int(b.x) - 45, int(b.y) - 45), special_flags=pygame.BLEND_RGBA_SUB)

            surface.blit(self.darkness_surf, (0, 0))
