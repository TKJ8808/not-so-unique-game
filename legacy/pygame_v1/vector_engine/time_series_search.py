# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-6918bd081f6589cd3b05
import numpy as np
import scipy.stats as stats
from dataclasses import dataclass
from typing import List

@dataclass
class SignificantMatch:
    start_idx: int
    distance: float
    p_value: float
    p_adjusted: float

class TimeSeriesSearch:
    """
    Time series similarity search with Bonferroni correction.
    Treats a sequence of 30D vectors as a time series and uses a sliding window.
    """
    def __init__(self, d: int = 30):
        self.d = d
        self.history = None

    def add_history(self, vectors: np.ndarray):
        """Add to the time series history."""
        if self.history is None:
            self.history = vectors
        else:
            self.history = np.vstack([self.history, vectors])

    def search(self, query_window: np.ndarray, alpha: float = 0.05, method: str = 'holm') -> List[SignificantMatch]:
        """
        Search for similar windows in the history.
        Uses sliding window average Euclidean distance.
        """
        if self.history is None or len(self.history) < len(query_window):
            return []

        N = len(query_window)
        H = len(self.history)
        M = H - N + 1 # Number of windows

        distances = []
        for i in range(M):
            window = self.history[i:i+N]
            dist = np.mean(np.linalg.norm(window - query_window, axis=1))
            distances.append((i, dist))
        
        dist_vals = np.array([d for _, d in distances])
        if len(dist_vals) < 2:
            return []

        mu, std = np.mean(dist_vals), np.std(dist_vals)
        if std == 0:
            std = 1e-9

        p_values = stats.norm.cdf(dist_vals, loc=mu, scale=std)
        
        matches = []
        
        if method == 'bonferroni':
            alpha_adj = alpha / M
            for (idx, dist), p in zip(distances, p_values):
                if p < alpha_adj:
                    matches.append(SignificantMatch(idx, dist, p, p * M))
        
        elif method == 'holm':
            sorted_indices = np.argsort(p_values)
            for rank, orig_idx in enumerate(sorted_indices):
                p = p_values[orig_idx]
                idx, dist = distances[orig_idx]
                
                adj_alpha = alpha / (M - rank)
                if p < adj_alpha:
                    matches.append(SignificantMatch(idx, dist, p, p * (M - rank)))
                else:
                    break # Step-down condition fails, stop
        
        return sorted(matches, key=lambda x: x.distance)
