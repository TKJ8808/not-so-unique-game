# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-df4caf765aaa6e706d24
from dataclasses import dataclass


@dataclass
class ContributionTracker:
    """Scores individual tactical value during one round."""

    kills: int = 0
    assists: int = 0
    damage_dealt: float = 0.0
    resources_secured: int = 0
    emp_bots_disrupted: int = 0
    data_corruption_triggered: int = 0
    longest_alive: float = 0.0

    def reset(self) -> None:
        self.kills = 0
        self.assists = 0
        self.damage_dealt = 0.0
        self.resources_secured = 0
        self.emp_bots_disrupted = 0
        self.data_corruption_triggered = 0
        self.longest_alive = 0.0

    def record_damage(self, amount: float) -> None:
        self.damage_dealt += max(0.0, amount)

    def score(self) -> int:
        return int(
            self.kills * 100
            + self.assists * 60
            + self.damage_dealt * 0.5
            + self.resources_secured * 75
            + self.emp_bots_disrupted * 150
            + self.data_corruption_triggered * 200
            + self.longest_alive
        )

    def as_dict(self) -> dict:
        return {
            "kills": self.kills,
            "assists": self.assists,
            "damage_dealt": round(self.damage_dealt, 1),
            "resources_secured": self.resources_secured,
            "emp_bots_disrupted": self.emp_bots_disrupted,
            "data_corruption_triggered": self.data_corruption_triggered,
            "contribution_score": self.score(),
        }
