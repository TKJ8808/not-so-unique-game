# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-b9f8b60e6491cbcb8a09
import math
import collections
from vector_db import VECTOR_FEATURE_NAMES


class PlayerModel:
    """
    Layer 2 — Cognitive State Inference & 30D Vector Embedding Extraction.
    Extracts the complete 30-Dimensional PlayerEmbedding schema specified for Vector DB storage.
    """

    def __init__(self):
        self.short_term = {name: 0.5 for name in VECTOR_FEATURE_NAMES}
        self.long_term = dict(self.short_term)
        self.embedding = dict(self.short_term)

        self._speed_buffer = collections.deque(maxlen=60)
        self._aim_error_buffer = collections.deque(maxlen=60)
        self._reaction_time_buffer = collections.deque(maxlen=20)

        self._update_count = 0
        self._alpha = 0.7
        self._prev_state = "CALM"

    def update(self, telemetry_features, player_health, player_max_health,
               distance_to_nearest_bot, player_moving, player_shooting,
               player_speed=0, mouse_delta=(0, 0), kills=0, deaths=0):
        """
        Computes the complete 30-Dimensional PlayerEmbedding vector.
        """
        self._update_count += 1
        f = telemetry_features

        self._speed_buffer.append(player_speed)
        speed_mean = sum(self._speed_buffer) / len(self._speed_buffer) if self._speed_buffer else player_speed
        speed_std = math.sqrt(sum((s - speed_mean) ** 2 for s in self._speed_buffer) / len(self._speed_buffer)) if len(self._speed_buffer) > 1 else 0.0

        aim_err = math.hypot(mouse_delta[0], mouse_delta[1])
        self._aim_error_buffer.append(aim_err)
        aim_err_std = math.sqrt(sum((e - min(aim_err, 50)) ** 2 for e in self._aim_error_buffer) / len(self._aim_error_buffer)) if len(self._aim_error_buffer) > 1 else 0.0

        if f.get("reaction_time", 0) > 0:
            self._reaction_time_buffer.append(f["reaction_time"])
        rt_mean = sum(self._reaction_time_buffer) / len(self._reaction_time_buffer) if self._reaction_time_buffer else 250.0
        rt_std = math.sqrt(sum((r - rt_mean) ** 2 for r in self._reaction_time_buffer) / len(self._reaction_time_buffer)) if len(self._reaction_time_buffer) > 1 else 0.0

        health_ratio = player_health / player_max_health if player_max_health > 0 else 1.0
        apm_norm = min(f.get("apm", 0) / 400.0, 1.0)
        dist_norm = min(distance_to_nearest_bot / 500.0, 1.0) if distance_to_nearest_bot > 0 else 1.0

        v = {}
        v["movement_speed_mean"] = min(speed_mean / 300.0, 1.0)
        v["movement_speed_std"] = min(speed_std / 100.0, 1.0)
        v["acceleration_mean"] = min(player_speed / 250.0, 1.0) if player_moving else 0.0
        v["direction_change_rate"] = min(f.get("movement_variance", 0) / 1.5, 1.0)

        v["aim_accuracy"] = f.get("accuracy", 0.5)
        v["aim_error_std"] = min(aim_err_std / 50.0, 1.0)
        v["shots_per_second"] = min(1.0 if player_shooting else 0.0, 1.0)
        v["hit_ratio"] = f.get("accuracy", 0.5)

        v["reaction_time_mean"] = min(rt_mean / 1000.0, 1.0)
        v["reaction_time_std"] = min(rt_std / 500.0, 1.0)
        v["key_press_rate"] = apm_norm
        v["key_hold_duration"] = 0.2
        v["inter_key_interval"] = min(f.get("avg_iki", 200) / 1000.0, 1.0)

        v["input_burstiness"] = f.get("burstiness", 0.0)
        v["input_entropy"] = f.get("action_entropy", 0.5)
        v["random_input_rate"] = f.get("random_input_rate", 0.0)
        v["non_task_input_rate"] = f.get("non_task_input_rate", 0.0)

        v["movement_entropy"] = min(f.get("movement_variance", 0) / 1.5, 1.0)
        v["action_sequence_entropy"] = f.get("action_entropy", 0.5)
        v["dodge_frequency"] = min(f.get("movement_variance", 0) / 1.2, 1.0)
        v["retreat_frequency"] = (1.0 - health_ratio) * dist_norm

        v["cover_usage"] = max(0.0, 1.0 - dist_norm)
        v["exploration_rate"] = min(speed_mean / 200.0, 1.0)
        v["risk_score"] = (1.0 - health_ratio) * (1.0 if player_moving else 0.5)
        v["aggression_score"] = 0.4 * apm_norm + 0.4 * (1.0 if player_shooting else 0.0) + 0.2 * (1.0 - dist_norm)

        v["objective_focus"] = 0.8 if player_shooting else 0.4
        v["resource_conservation"] = max(0.0, 1.0 - (1.0 if player_shooting else 0.0))
        v["recent_success_rate"] = min(kills / max(1, kills + deaths), 1.0)
        v["recent_failure_rate"] = min(deaths / max(1, kills + deaths), 1.0)
        v["behavioral_change_rate"] = 0.1  # Calculated dynamically by VectorDB Change Detector

        for name in VECTOR_FEATURE_NAMES:
            val = v.get(name, 0.5)
            self.short_term[name] = _ema(self.short_term[name], val, 0.15)
            self.long_term[name] = _ema(self.long_term[name], self.short_term[name], 0.02)
            self.embedding[name] = self._alpha * self.short_term[name] + (1 - self._alpha) * self.long_term[name]

    def get_embedding(self):
        """Return dict of core behavioral features for backwards compatibility."""
        emb = dict(self.embedding)
        emb["aggression"] = self.embedding.get("aggression_score", 0.5)
        emb["precision"] = self.embedding.get("aim_accuracy", 0.5)
        emb["dodge_intensity"] = self.embedding.get("dodge_frequency", 0.5)
        emb["retreat_bias"] = self.embedding.get("retreat_frequency", 0.5)
        emb["pressure_proxy"] = self.embedding.get("non_task_input_rate", 0.3)
        emb["engagement_proxy"] = self.embedding.get("key_press_rate", 0.5)
        emb["risk_taking"] = self.embedding.get("risk_score", 0.5)
        return emb

    def get_30d_vector(self):
        """Returns the 30-element list for Vector DB storage."""
        return [round(self.embedding.get(name, 0.5), 4) for name in VECTOR_FEATURE_NAMES]

    def get_vector(self):
        """Return the current behavioral vector for RAG retrieval."""
        return self.get_30d_vector()


def _ema(old, new, alpha):
    return old * (1 - alpha) + new * alpha
