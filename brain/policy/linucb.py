# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-b4271c1972c202b1fd09
"""Disjoint LinUCB with designer priors, discounting and softmax selection.

Per arm a:   A_a = lambda I,  b_a = lambda * theta_prior_a
Update:      all arms  A <- gamma A + (1 - gamma) lambda I,  b <- gamma b
             chosen    A_a += x x^T,  b_a += r x
Score:       UCB_a = theta_a . x + alpha sqrt(x^T A_a^-1 x),  theta_a = A_a^-1 b_a
Select:      p = softmax(UCB / tau); propensities are logged for off-policy evaluation.
gamma = 1 gives plain LinUCB (Li et al. 2010); gamma < 1 is the discounted
variant for non-stationary players (Russac et al. 2019).
"""
from __future__ import annotations

import json
import os
import threading
import time

import numpy as np


class LinUCBPolicy:
    kind = "linucb"

    def __init__(self, arms: list[str], d: int, alpha: float = 0.5, lam: float = 1.0,
                 gamma: float = 0.995, tau: float = 0.1, theta_prior: np.ndarray | None = None,
                 seed: int = 0):
        self.arms = list(arms)
        self.d = d
        self.alpha = alpha
        self.lam = lam
        self.gamma = gamma
        self.tau = tau
        k = len(arms)
        prior = np.zeros((k, d)) if theta_prior is None else np.asarray(theta_prior, dtype=float)
        self.A = np.stack([lam * np.eye(d) for _ in range(k)])
        self.b = lam * prior.copy()
        self.n_updates = 0
        self.version = 0
        self.frozen = False
        self.rng = np.random.default_rng(seed)
        self._lock = threading.Lock()

    # ------------------------------------------------------------ inference
    def scores(self, x: np.ndarray) -> np.ndarray:
        x = np.asarray(x, dtype=float)
        out = np.empty(len(self.arms))
        for a in range(len(self.arms)):
            Ainv_x = np.linalg.solve(self.A[a], x)
            theta = np.linalg.solve(self.A[a], self.b[a])
            out[a] = theta @ x + self.alpha * np.sqrt(max(0.0, x @ Ainv_x))
        return out

    def select(self, x, info: dict | None = None):
        with self._lock:
            ucb = self.scores(x)
        z = (ucb - ucb.max()) / max(self.tau, 1e-6)
        p = np.exp(z)
        p /= p.sum()
        a = int(self.rng.choice(len(self.arms), p=p))
        return a, float(p[a]), p.tolist(), ucb.tolist()

    # -------------------------------------------------------------- learning
    def update(self, arm: int, x, r: float) -> None:
        if self.frozen:
            return
        x = np.asarray(x, dtype=float)
        with self._lock:
            if self.gamma < 1.0:
                eye = np.eye(self.d)
                self.A = self.gamma * self.A + (1.0 - self.gamma) * self.lam * eye[None, :, :]
                self.b = self.gamma * self.b
            self.A[arm] += np.outer(x, x)
            self.b[arm] += r * x
            self.n_updates += 1

    # ----------------------------------------------------------- persistence
    def to_state(self) -> dict:
        return {"A": self.A.copy(), "b": self.b.copy()}

    def save(self, path_prefix: str, meta: dict | None = None) -> str:
        """Atomic save: <prefix>.npz + <prefix>.json written via temp files + os.replace."""
        os.makedirs(os.path.dirname(path_prefix) or ".", exist_ok=True)
        with self._lock:
            tmp_npz = path_prefix + ".tmp.npz"
            np.savez(tmp_npz, A=self.A, b=self.b)
            os.replace(tmp_npz, path_prefix + ".npz")
            info = {"arms": self.arms, "d": self.d, "alpha": self.alpha, "lam": self.lam,
                    "gamma": self.gamma, "tau": self.tau, "n_updates": self.n_updates,
                    "version": self.version, "saved_at": time.time(), "meta": meta or {}}
            tmp_json = path_prefix + ".tmp.json"
            with open(tmp_json, "w", encoding="utf-8") as fh:
                json.dump(info, fh, indent=2)
            os.replace(tmp_json, path_prefix + ".json")
        return path_prefix

    @classmethod
    def load(cls, path_prefix: str, **overrides) -> "LinUCBPolicy":
        with open(path_prefix + ".json", "r", encoding="utf-8") as fh:
            info = json.load(fh)
        params = {k: info[k] for k in ("alpha", "lam", "gamma", "tau")}
        params.update(overrides)
        seed = params.pop("seed", 0)
        pol = cls(info["arms"], info["d"], seed=seed, **params)
        data = np.load(path_prefix + ".npz")
        pol.A = data["A"].copy()
        pol.b = data["b"].copy()
        pol.n_updates = info.get("n_updates", 0)
        pol.version = info.get("version", 0)
        return pol

    def theta(self) -> np.ndarray:
        return np.stack([np.linalg.solve(self.A[a], self.b[a]) for a in range(len(self.arms))])
