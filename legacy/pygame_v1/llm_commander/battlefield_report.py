# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-ca2ce4385ec5bb60c551
from typing import List, Dict, Any

class BattlefieldReporter:
    """
    Aggregates game state into a JSON-serializable dictionary for the LLM.
    """
    def __init__(self) -> None:
        pass

    def generate_report(self, bots: List[Any], players: List[Any], arena: Any, resources: List[Any], score: Dict[str, int], phase: str, time_remaining: float = 0.0) -> Dict[str, Any]:
        """
        Formats raw game objects into a clean dictionary.
        """
        report: Dict[str, Any] = {
            "phase": phase,
            "time_remaining": time_remaining,
            "score": score,
            "bots": [],
            "players": [],
            "resources": []
        }

        for i, bot in enumerate(bots):
            position = getattr(bot, "position", None)
            if position is None and hasattr(bot, "get_3d_pos"):
                position = bot.get_3d_pos()
            bot_info = {
                "id": getattr(bot, "id", i),
                "hp": getattr(bot, "hp", getattr(bot, "health", 0)),
                "ammo": getattr(bot, "ammo", 0),
                "position": position or [0, 0, 0],
                "state": getattr(bot, "state", "IDLE"),
                "alive": getattr(bot, "alive", True),
            }
            report["bots"].append(bot_info)

        for i, player in enumerate(players):
            position = getattr(player, "position", None)
            if position is None and hasattr(player, "get_3d_pos"):
                position = player.get_3d_pos()
            player_info = {
                "id": getattr(player, "id", i),
                "last_pos": position or [0, 0, 0],
                "health": getattr(player, "health", 0),
                "ammo": getattr(player, "ammo", 0),
                "threat": getattr(player, "threat_level", "unknown"),
            }
            report["players"].append(player_info)

        for i, res in enumerate(resources):
            res_info = {
                "id": getattr(res, "id", i),
                "type": getattr(res, "type", "unknown"),
                "position": getattr(res, "position", [0, 0, 0]),
                "contested": getattr(res, "contested", False)
            }
            report["resources"].append(res_info)

        return report
