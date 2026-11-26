# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-f236bcea777423b9936f
"""Designer priors for LinUCB: theta_prior per arm in context space.

Context layout: [22 behavior z-scores, 6 battlefield values, bias].
For an archetype prototype p mapped to plan k by the designer table,
theta_prior[k] gets +0.3 * p / |p|^2 on the behavior dims, so a player who
matches p scores about 0.5 + 0.3 for the designed counter.
"""
from __future__ import annotations

import numpy as np

from brain.archetypes import ArchetypeModel
from brain.features import CONTEXT_DIM, FEATURE_NAMES
from brain.plans import DESIGNER_TABLE, PLAN_NAMES


def designer_theta_prior(model: ArchetypeModel | None = None, base: float = 0.5,
                         boost: float = 0.3) -> np.ndarray:
    model = model or ArchetypeModel()
    nb = len(FEATURE_NAMES)
    prior = np.zeros((len(PLAN_NAMES), CONTEXT_DIM))
    prior[:, -1] = base
    for arch, plan in DESIGNER_TABLE.items():
        p = np.asarray(model.prototypes[arch], dtype=float)
        norm2 = float(p @ p)
        if norm2 <= 1e-9:
            continue
        prior[PLAN_NAMES.index(plan), :nb] += boost * p / norm2
    return prior
