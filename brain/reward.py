# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-f97b9feaeacb308b9e0f
"""Flow reward: keep the player's advantage inside a target band.

advantage a = (D_dealt + 25 K) / (D_dealt + 25 K + D_taken + 25 Deaths)
Windows with no combat are 'idle' and get IDLE_REWARD.
"""
from __future__ import annotations

BAND = (0.40, 0.50)
IDLE_REWARD = 0.5


def linear_band(a: float, band=BAND) -> float:
    lo, hi = band
    if lo <= a <= hi:
        return 1.0
    dist = lo - a if a < lo else a - hi
    return max(0.0, 1.0 - dist / 0.4)


def asymmetric_band(a: float, band=BAND) -> float:
    """Penalizes stomping the player (advantage below the band) harder."""
    lo, hi = band
    if lo <= a <= hi:
        return 1.0
    if a < lo:
        return max(0.0, 1.0 - (lo - a) / 0.25)
    return max(0.0, 1.0 - (a - hi) / 0.5)


def gaussian_band(a: float, band=BAND, sigma: float = 0.15) -> float:
    import math
    lo, hi = band
    if lo <= a <= hi:
        return 1.0
    dist = lo - a if a < lo else a - hi
    return math.exp(-(dist ** 2) / (2 * sigma ** 2))


REWARDS = {"linear": linear_band, "asymmetric": asymmetric_band, "gaussian": gaussian_band}


def in_band(a: float, band=BAND) -> bool:
    return band[0] <= a <= band[1]
