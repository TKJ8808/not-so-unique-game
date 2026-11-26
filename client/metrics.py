# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-af3a234d3be4b99ba069
"""Match-level numbers for the round-end screen.

Same formulas as sim/engine.py::run_match (HP-race advantage, engagement, match flow), computed
from the damage events the client saw.
"""
from __future__ import annotations

from brain.reward import linear_band


def match_numbers(totals: dict, sim) -> dict:
    pool = sum(b.max_health for b in sim.bots) or 1.0
    p_frac = totals["dealt"] / pool
    b_frac = totals["taken"] / max(1.0, sim.player.max_health)
    adv = p_frac / (p_frac + b_frac) if (p_frac + b_frac) > 0 else 0.5
    engagement = min(1.0, (p_frac + b_frac) / 0.5)
    return {"dealt": totals["dealt"], "taken": totals["taken"], "kills": totals["kills"], "advantage": adv,
            "engagement": engagement, "flow": engagement * linear_band(adv)}
