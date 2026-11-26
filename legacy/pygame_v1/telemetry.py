# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-71e2daf4c317d8d45950
import time
import math
import collections
import pygame
from settings import *


class TelemetryEngine:
    """
    Layer 1 — Sensor Layer.
    Tracks raw keystroke dynamics, mouse input, and game events.
    Computes: APM, inter-keystroke intervals, burstiness, action entropy,
    random input rate (unassigned keys), non-task input rate (anxiety signals).
    """

    def __init__(self):
        self.key_events = collections.deque(maxlen=200)
        self.mouse_events = collections.deque(maxlen=200)

        self.valid_game_keys = {
            pygame.K_w, pygame.K_a, pygame.K_s, pygame.K_d,
            pygame.K_UP, pygame.K_LEFT, pygame.K_DOWN, pygame.K_RIGHT,
            pygame.K_SPACE, pygame.K_LSHIFT, pygame.K_RSHIFT, pygame.K_TAB, pygame.K_ESCAPE, pygame.K_p,
            pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_r, pygame.K_m, pygame.K_q
        }

        self.current_apm = 0
        self.avg_iki = 0             # average inter-keystroke interval (ms)
        self.iki_std = 0             # standard deviation of IKI
        self.burstiness = 0          # ratio of rapid keypresses in a window
        self.action_entropy = 0      # Shannon entropy of recent key distribution
        self.movement_variance = 0   # how erratic the movement direction is
        self.accuracy = 0.5          # shots hit / shots fired
        self.reaction_time = 0       # avg time between taking damage and responding
        self.random_input_rate = 0   # ratio of non-game keys pressed (anxiety)
        self.non_task_input_rate = 0 # jitter/bursts outside combat focus

        self.state = "CALM"          # CALM / FLOW / PANIC

        self._recent_directions = collections.deque(maxlen=60)   # last 1s of movement dirs
        self._recent_keys = collections.deque(maxlen=200)        # recent key codes
        self._iki_buffer = collections.deque(maxlen=50)          # inter-keystroke intervals
        self._last_key_time = None
        self._damage_response_times = collections.deque(maxlen=20)
        self._last_damage_time = None
        self._unassigned_key_count = 0
        self._total_key_presses = 0

    def log_keydown(self, key):
        now = time.time()
        self.key_events.append((now, key, "down"))
        self._recent_keys.append(key)
        self._total_key_presses += 1

        if key not in self.valid_game_keys:
            self._unassigned_key_count += 1

        if self._last_key_time is not None:
            iki = (now - self._last_key_time) * 1000  # ms
            self._iki_buffer.append(iki)
        self._last_key_time = now

    def log_mouse_click(self, button, pos):
        now = time.time()
        self.mouse_events.append((now, button, pos))

    def log_movement_direction(self, dx, dy):
        self._recent_directions.append((dx, dy))

    def log_damage_taken(self):
        self._last_damage_time = time.time()

    def log_damage_response(self):
        if self._last_damage_time is not None:
            rt = (time.time() - self._last_damage_time) * 1000
            self._damage_response_times.append(rt)
            self._last_damage_time = None

    def update(self, shots_fired, shots_hit):
        now = time.time()

        recent_keys = [t for t, k, e in self.key_events if now - t <= 10]
        recent_clicks = [t for t, b, p in self.mouse_events if now - t <= 10]
        total_actions = len(recent_keys) + len(recent_clicks)
        self.current_apm = total_actions * 6

        if len(self._iki_buffer) > 0:
            self.avg_iki = sum(self._iki_buffer) / len(self._iki_buffer)
            variance = sum((x - self.avg_iki) ** 2 for x in self._iki_buffer) / len(self._iki_buffer)
            self.iki_std = math.sqrt(variance)
        else:
            self.avg_iki = 999
            self.iki_std = 0

        if len(self._iki_buffer) > 3:
            rapid = sum(1 for iki in self._iki_buffer if iki < 80)
            self.burstiness = rapid / len(self._iki_buffer)
        else:
            self.burstiness = 0

        if len(self._recent_keys) > 5:
            freq = collections.Counter(self._recent_keys)
            total = len(self._recent_keys)
            entropy = sum(-(count / total) * math.log2(count / total) for count in freq.values())
            max_entropy = math.log2(len(freq)) if len(freq) > 1 else 1
            self.action_entropy = entropy / max_entropy if max_entropy > 0 else 0
        else:
            self.action_entropy = 0.5

        if len(self._recent_directions) > 5:
            xs = [d[0] for d in self._recent_directions]
            ys = [d[1] for d in self._recent_directions]
            mean_x = sum(xs) / len(xs)
            mean_y = sum(ys) / len(ys)
            var = sum((x - mean_x) ** 2 + (y - mean_y) ** 2 for x, y in self._recent_directions) / len(self._recent_directions)
            self.movement_variance = min(var, 2.0)
        else:
            self.movement_variance = 0

        self.accuracy = (shots_hit / shots_fired) if shots_fired > 0 else 0.5

        if len(self._damage_response_times) > 0:
            self.reaction_time = sum(self._damage_response_times) / len(self._damage_response_times)

        recent_window_keys = [k for t, k, e in self.key_events if now - t <= 15]
        if recent_window_keys:
            unassigned_in_window = sum(1 for k in recent_window_keys if k not in self.valid_game_keys)
            self.random_input_rate = unassigned_in_window / len(recent_window_keys)
        else:
            self.random_input_rate = 0.0

        jitter_factor = min(self.iki_std / 200.0, 1.0) if self.iki_std > 0 else 0.0
        self.non_task_input_rate = min(0.6 * self.random_input_rate + 0.4 * jitter_factor, 1.0)

        if self.current_apm < 60:
            self.state = "CALM"
        elif self.burstiness > 0.4 and self.movement_variance > 0.8:
            self.state = "PANIC"
        elif self.current_apm > 120 and self.burstiness < 0.3:
            self.state = "FLOW"
        elif self.current_apm >= 60:
            self.state = "FLOW"
        else:
            self.state = "CALM"

    def get_features(self):
        return {
            "apm": self.current_apm,
            "avg_iki": self.avg_iki,
            "iki_std": self.iki_std,
            "burstiness": self.burstiness,
            "action_entropy": self.action_entropy,
            "movement_variance": self.movement_variance,
            "accuracy": self.accuracy,
            "reaction_time": self.reaction_time,
            "random_input_rate": self.random_input_rate,
            "non_task_input_rate": self.non_task_input_rate,
            "state": self.state,
        }
