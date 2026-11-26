# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-2d08b7392d70a4da359e
import json
import os
import numpy as np
from typing import List

class IRLAgent:
    def __init__(self, n_features: int = 7, learning_rate: float = 0.05):
        self.n_features = n_features
        self.learning_rate = learning_rate
        self.theta = np.zeros(n_features)

    def extract_demonstrations(self, vector_history: List[List[float]]) -> np.ndarray:
        return np.array(vector_history)

    def train(self, demonstrations: np.ndarray, epochs: int = 100) -> np.ndarray:
        if len(demonstrations) == 0:
            return self.theta
        mu_E = np.mean(demonstrations, axis=0)
        for _ in range(epochs):
            grad = mu_E - self.theta
            self.theta += self.learning_rate * grad
        return self.theta

    def get_reward(self, state_features: np.ndarray) -> float:
        return float(np.dot(self.theta, state_features))

    def save_weights(self, path: str = "bot_ai/reward_weights.json"):
        weights = {
            "proximity": self.theta[0] if len(self.theta) > 0 else 0.0,
            "health": self.theta[1] if len(self.theta) > 1 else 0.0,
            "ammo": self.theta[2] if len(self.theta) > 2 else 0.0,
            "cover": self.theta[3] if len(self.theta) > 3 else 0.0,
            "resource": self.theta[4] if len(self.theta) > 4 else 0.0,
            "aggression": self.theta[5] if len(self.theta) > 5 else 0.0,
            "accuracy": self.theta[6] if len(self.theta) > 6 else 0.0
        }
        with open(path, 'w') as f:
            json.dump(weights, f)

    def load_weights(self, path: str = "bot_ai/reward_weights.json"):
        if os.path.exists(path):
            with open(path, 'r') as f:
                weights = json.load(f)
                self.theta = np.array([
                    weights.get("proximity", 0),
                    weights.get("health", 0),
                    weights.get("ammo", 0),
                    weights.get("cover", 0),
                    weights.get("resource", 0),
                    weights.get("aggression", 0),
                    weights.get("accuracy", 0)
                ])
