# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-90a6965ccaa7c1376115
import random
import math
from settings import STRATEGIES


class MetaController:
    """
    Layer 2.5 — Contextual Bandit & Vector DB Similarity Strategy Selection.
    Queries VectorDB Cosine Similarity KNN to recall past high-performance tactics.
    """

    def __init__(self):
        self.strategy_names = list(STRATEGIES.keys())
        self.n_strategies = len(self.strategy_names)

        self.counts = {s: 1 for s in self.strategy_names}
        self.rewards = {s: 0.5 for s in self.strategy_names}
        self.total_pulls = self.n_strategies

        self.current_strategy = "AGGRESSIVE"
        self.epsilon = 0.15
        self.history = []

    def select_strategy(self, player_embedding, vector_db=None, current_30d_vector=None):
        """
        Select a strategy using Cosine KNN Vector DB matches + UCB1.
        """
        if vector_db and current_30d_vector:
            knn_matches = vector_db.search_knn(current_30d_vector, k=3)
            if knn_matches:
                top_sim, top_entry = knn_matches[0]
                if top_sim > 0.85 and "strategy" in top_entry.get("metadata", {}):
                    recalled_strat = top_entry["metadata"]["strategy"]
                    if recalled_strat in self.strategy_names:
                        self.current_strategy = recalled_strat
                        return self.current_strategy

        pressure = player_embedding.get("pressure_proxy", 0.5)
        aggression = player_embedding.get("aggression", 0.5)

        if pressure > 0.75:
            self.current_strategy = random.choice(["DEFENSIVE", "EVASIVE"])
            return self.current_strategy

        if aggression > 0.8:
            self.current_strategy = random.choice(["COUNTER", "AMBUSH"])
            return self.current_strategy

        if random.random() < self.epsilon:
            self.current_strategy = random.choice(self.strategy_names)
        else:
            best_score = -1
            best_strategy = self.strategy_names[0]
            for s in self.strategy_names:
                avg_reward = self.rewards[s] / self.counts[s] if self.counts[s] > 0 else 0
                exploration_bonus = math.sqrt(2 * math.log(self.total_pulls + 1) / (self.counts[s] + 1))
                score = avg_reward + exploration_bonus
                if score > best_score:
                    best_score = score
                    best_strategy = s
            self.current_strategy = best_strategy

        return self.current_strategy

    def update_strategy(self, player_embedding, dt=0, vector_db=None, current_30d_vector=None):
        return self.select_strategy(player_embedding, vector_db, current_30d_vector)

    def report_reward(self, strategy, reward, player_embedding=None):
        self.counts[strategy] = self.counts.get(strategy, 0) + 1
        self.rewards[strategy] = self.rewards.get(strategy, 0) + reward
        self.total_pulls += 1
        self.history.append((strategy, reward, player_embedding))

    def compute_engagement_reward(self, player_embedding):
        engagement = player_embedding.get("engagement_proxy", 0.5)
        pressure = player_embedding.get("pressure_proxy", 0.5)
        precision = player_embedding.get("precision", 0.5)

        engagement_score = 1 - abs(engagement - 0.7) * 2
        pressure_score = 1 - abs(pressure - 0.4) * 2

        reward = 0.5 * max(engagement_score, 0) + 0.3 * max(pressure_score, 0) + 0.2 * precision
        return max(0, min(1, reward))

    def get_strategy_vector(self):
        return STRATEGIES.get(self.current_strategy, STRATEGIES["AGGRESSIVE"])
