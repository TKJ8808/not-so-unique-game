# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-5904d0477a0054733fed
import json
import random
import os
from typing import Dict, Any
import numpy as np

class RLAgent:
    def __init__(self, n_states: int = 480, n_actions: int = 8, alpha: float = 0.1, gamma: float = 0.95):
        self.n_states = n_states
        self.n_actions = n_actions
        self.alpha = alpha
        self.gamma = gamma
        self.q_table = np.zeros((n_states, n_actions))
        self.epsilon = 0.1

    def discretize_state(self, bot_state: Dict[str, Any]) -> int:
        dist = min(int(bot_state.get('distance_to_player', bot_state.get('distance', 0)) / 10), 5)
        hp = 1 if bot_state.get('hp', 100) > 50 else 0
        ammo = 1 if bot_state.get('ammo', 30) > 10 else 0
        cover = 1 if bot_state.get('in_cover', False) else 0
        return (dist * 8) + (hp * 4) + (ammo * 2) + cover

    def select_action(self, state: int) -> int:
        if random.random() < self.epsilon:
            return random.randint(0, self.n_actions - 1)
        return int(np.argmax(self.q_table[state]))

    def update(self, state: int, action: int, reward: float, next_state: int):
        best_next_action = np.argmax(self.q_table[next_state])
        td_target = reward + self.gamma * self.q_table[next_state][best_next_action]
        td_error = td_target - self.q_table[state][action]
        self.q_table[state][action] += self.alpha * td_error

    def save(self, path: str = "q_table.json"):
        with open(path, 'w') as f:
            json.dump(self.q_table.tolist(), f)

    def load(self, path: str = "q_table.json"):
        if os.path.exists(path):
            with open(path, 'r') as f:
                self.q_table = np.array(json.load(f))
