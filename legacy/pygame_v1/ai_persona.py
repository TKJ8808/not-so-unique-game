# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-b1926274c5b6c78e4c6a
import pygame
import time
import random
from settings import *


class AIPersona:
    """
    Layer 4b — Bot personality & dialogue.
    Generates contextual teasing, praising, hints, and surprise messages
    based on the player's behavioral state and game events.
    """

    def __init__(self):
        self.messages = []  # list of {"text", "x", "y", "color", "lifetime", "max_lifetime"}
        self.last_message_time = 0
        self.message_cooldown = 4  # seconds between messages

        self.tease_lines = {
            "PANIC": [
                "Panicking? Your movements are a mess.",
                "I can hear you mashing keys from here.",
                "Breathe. Or don't. It won't help.",
                "Is the pressure getting to you?",
                "That was almost coordinated. Almost.",
                "You're spiraling. I love it.",
            ],
            "miss": [
                "Were you aiming at me or the wall?",
                "Interesting strategy — missing on purpose?",
                "My grandmother shoots better than that.",
                "You know bullets are limited, right?",
            ],
            "camp": [
                "Planning to grow roots there?",
                "Hiding won't save you. The map knows.",
                "Cute spot. Shame it's about to change.",
                "Still there? I was getting bored.",
            ],
            "repeat": [
                "Again? Really?",
                "Same route. Bold.",
                "You're getting predictable.",
                "I already know what you'll do next.",
            ],
        }

        self.praise_lines = {
            "FLOW": [
                "Calculated. Impressive.",
                "Okay... you're learning.",
                "That was clean. Do it again.",
                "Fast and precise. Finally, a challenge.",
                "You adapted. Interesting.",
            ],
            "kill": [
                "Didn't expect you to notice that.",
                "Good shot. I'll remember that.",
                "One down. Don't get cocky.",
                "Efficient. I'm adjusting.",
            ],
            "dodge": [
                "Nice dodge. Luck or skill?",
                "You saw that coming? Noted.",
                "Quick reflexes. Let's test that.",
            ],
        }

        self.hint_lines = [
            "Try a different route this time.",
            "There might be ammo nearby...",
            "The map is watching you.",
            "Maybe there's another way through.",
            "Cover won't last forever here.",
        ]

        self.event_lines = {
            "THUNDER": [
                "Did that scare you?",
                "The storm knows your fear.",
                "Thunder. How dramatic.",
            ],
            "DARKNESS": [
                "Lights out. Good luck.",
                "Can you fight what you can't see?",
                "The darkness is my advantage.",
            ],
            "FOG": [
                "Getting foggy in here...",
                "I can still see you. Can you see me?",
                "The fog doesn't slow me down.",
            ],
        }

        self._consecutive_misses = 0
        self._last_player_state = "CALM"
        self._stationary_time = 0

    def on_player_miss(self):
        self._consecutive_misses += 1
        if self._consecutive_misses >= 4:
            self._say_tease("miss")
            self._consecutive_misses = 0

    def on_player_hit(self):
        self._consecutive_misses = 0

    def on_player_kill(self):
        self._say_praise("kill")

    def on_kill(self, strategy_name=None):
        self.on_player_kill()

    def on_death(self):
        self._say_tease("PANIC")

    def on_player_dodge(self):
        if random.random() < 0.3:
            self._say_praise("dodge")

    def on_event(self, event_name):
        if event_name in self.event_lines:
            self._say(random.choice(self.event_lines[event_name]), NEON_PURPLE)

    def on_state_change(self, old_state, new_state):
        if new_state == "PANIC":
            self._say_tease("PANIC")
        elif new_state == "FLOW" and old_state != "FLOW":
            self._say_praise("FLOW")

    def update_context(self, player_state, player_moving, dt):
        if not player_moving:
            self._stationary_time += dt
            if self._stationary_time > 5:
                self._say_tease("camp")
                self._stationary_time = 0
        else:
            self._stationary_time = 0

        if player_state != self._last_player_state:
            self.on_state_change(self._last_player_state, player_state)
            self._last_player_state = player_state

    def give_hint(self):
        if time.time() - self.last_message_time > self.message_cooldown:
            self._say(random.choice(self.hint_lines), NEON_YELLOW)

    def generate_taunt(self, strategy_name, player_embedding=None):
        taunts = {
            "AGGRESSIVE": [("Pushing forward! Can you handle this heat?", NEON_RED), ("Full assault initiated!", NEON_RED)],
            "DEFENSIVE": [("Falling back to fortified cover...", NEON_CYAN), ("Holding defensive perimeter!", NEON_CYAN)],
            "AMBUSH": [("Laying a trap for you right now...", NEON_PINK), ("Ambush set! Don't step forward!", NEON_PINK)],
            "FLANK": [("Encircling your flank! Look behind you!", NEON_ORANGE), ("Pincer movement in progress!", NEON_ORANGE)],
            "EVASIVE": [("Too fast for you! Catch me if you can!", NEON_YELLOW), ("Evasive maneuvers active!", NEON_YELLOW)],
            "COUNTER": [("Adapting to your movement pattern!", NEON_PURPLE), ("Predicting your next shot!", NEON_PURPLE)],
        }
        lines = taunts.get(strategy_name, [("Adapting combat parameters...", NEON_CYAN)])
        return random.choice(lines)

    def _say_tease(self, category):
        if category in self.tease_lines:
            self._say(random.choice(self.tease_lines[category]), NEON_PINK)

    def _say_praise(self, category):
        if category in self.praise_lines:
            self._say(random.choice(self.praise_lines[category]), NEON_CYAN)

    def _say(self, text, color):
        now = time.time()
        if now - self.last_message_time < self.message_cooldown:
            return
        self.last_message_time = now
        self.messages.append({
            "text": text,
            "x": WIDTH // 2,
            "y": 80,
            "color": color,
            "lifetime": 3.5,
            "max_lifetime": 3.5,
        })

    def update(self, dt, player_state=None, current_strategy=None, player_moving=False):
        if player_state is not None:
            self.update_context(player_state, player_moving, dt)
        for msg in self.messages:
            msg["lifetime"] -= dt
            msg["y"] -= 8 * dt  # slowly float up
        self.messages = [m for m in self.messages if m["lifetime"] > 0]

    def draw(self, surface, font=None):
        if font is None:
            font = pygame.font.SysFont("Consolas", 18, bold=True)
        for msg in self.messages:
            alpha = min(msg["lifetime"] / 0.5, 1.0)  # fade out in last 0.5s
            alpha = min(alpha, min((msg["max_lifetime"] - msg["lifetime"]) / 0.3, 1.0))  # fade in
            r, g, b = msg["color"]
            text_surf = font.render(msg["text"], True, (r, g, b))
            alpha_surf = pygame.Surface(text_surf.get_size(), pygame.SRCALPHA)
            alpha_surf.blit(text_surf, (0, 0))
            alpha_surf.set_alpha(int(alpha * 255))
            rect = alpha_surf.get_rect(center=(int(msg["x"]), int(msg["y"])))
            surface.blit(alpha_surf, rect)
