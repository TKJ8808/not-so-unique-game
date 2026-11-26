# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-35f2c015f9273d993fb1
"""Player archetypes: explanation labels only (never the policy's input).

Each archetype has designer signature features. Prototypes live in
normalized feature space (z-scores). Designer prototypes are the starting
point; `sim.calibrate` can refit them as class means from scripted agents
and save them to brain/data/archetype_prototypes.json.
"""
from __future__ import annotations

import json
import math
import os

from brain.features import FEATURE_NAMES

ARCHETYPES = ["RUSHER", "CAMPER", "FLANKER", "LONG_RANGE", "PANICKER", "METHODICAL"]

# Designer signatures in z-score units (unlisted features are 0).
DESIGNER_SIGNATURES = {
    "RUSHER": {"approach_rate": 1.5, "apm": 1.0, "fire_rate": 0.8, "engagement_distance": -1.2,
               "cover_proximity": -0.8, "dash_rate": 1.0, "move_fraction": 0.8},
    "CAMPER": {"stationary_streak": 2.0, "cover_proximity": 1.2, "move_fraction": -1.5,
               "speed_norm": -1.2, "apm": -0.8},
    "FLANKER": {"strafe_ratio": 1.5, "heading_change_rate": 1.0, "move_fraction": 0.6,
                "approach_rate": 0.0},
    "LONG_RANGE": {"engagement_distance": 1.5, "accuracy": 1.0, "approach_rate": -1.0,
                   "fire_rate": -0.4},
    "PANICKER": {"burstiness": 1.5, "off_task_rate": 2.0, "iki_cv": 1.2,
                 "retreat_after_damage": 1.0, "accuracy": -1.0},
    "METHODICAL": {"iki_cv": -1.2, "accuracy": 0.8, "cover_proximity": 0.8, "apm": -0.3,
                   "burstiness": -0.8},
}

_PROTO_PATH = os.path.join(os.path.dirname(__file__), "data", "archetype_prototypes.json")


def _vector(sig: dict) -> list[float]:
    return [float(sig.get(n, 0.0)) for n in FEATURE_NAMES]


class ArchetypeModel:
    def __init__(self, prototypes: dict[str, list[float]] | None = None, tau: float = 4.0,
                 source: str = "designer", weights: list[float] | None = None):
        self.prototypes = prototypes or {a: _vector(DESIGNER_SIGNATURES[a]) for a in ARCHETYPES}
        self.tau = tau
        self.source = source
        # Per-feature weights (inverse pooled within-class variance when calibrated).
        self.weights = weights or [1.0] * len(FEATURE_NAMES)

    @classmethod
    def load(cls, path: str = _PROTO_PATH) -> "ArchetypeModel":
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            return cls(data["prototypes"], tau=data.get("tau", 4.0), source=data.get("source", "file"),
                       weights=data.get("weights"))
        return cls()

    def save(self, path: str = _PROTO_PATH, meta: dict | None = None) -> None:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"prototypes": self.prototypes, "tau": self.tau, "source": self.source,
                       "weights": self.weights, "feature_names": FEATURE_NAMES, "meta": meta or {}},
                      fh, indent=2)

    def scores(self, z: list[float]) -> dict[str, float]:
        w = self.weights
        d2 = {a: sum(wi * (zi - pi) ** 2 for wi, zi, pi in zip(w, z, p)) for a, p in self.prototypes.items()}
        m = min(d2.values())
        ex = {a: math.exp(-(v - m) / self.tau) for a, v in d2.items()}
        tot = sum(ex.values())
        return {a: v / tot for a, v in ex.items()}

    def label(self, z: list[float]) -> tuple[str, dict[str, float]]:
        sc = self.scores(z)
        return max(sc, key=sc.get), sc

    @staticmethod
    def signals(z: list[float], top: int = 3) -> list[str]:
        """Top deviating features as short text, e.g. 'approach_rate high (+1.8)'."""
        idx = sorted(range(len(z)), key=lambda i: abs(z[i]), reverse=True)[:top]
        out = []
        for i in idx:
            if abs(z[i]) < 0.3:
                continue
            out.append(f"{FEATURE_NAMES[i]} {'high' if z[i] > 0 else 'low'} ({z[i]:+.1f})")
        return out
