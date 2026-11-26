# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-abee7b70670446891a3b
from typing import Dict, Any, List
from .rl_agent import RLAgent
from .irl_agent import IRLAgent
from .bot_visibility import BotVisibility

class PredefinedAI:
    def __init__(self, rl_agent: RLAgent, irl_agent: IRLAgent, visibility: BotVisibility, bot_type_config: Dict):
        self.rl_agent = rl_agent
        self.irl_agent = irl_agent
        self.visibility = visibility
        self.bot_type_config = bot_type_config

    def decide(self, bot_state: Dict[str, Any], commander_orders: List[str], player_vector: Any, game_state: Dict[str, Any]) -> str:
        if commander_orders and commander_orders[0]:
            action = commander_orders[0].upper()
            return self.safety_override(action, bot_state)

        state_idx = self.rl_agent.discretize_state(bot_state)
        rl_action = self.rl_agent.select_action(state_idx)

        action_map = {0: "ATTACK", 1: "DEFEND", 2: "FLANK", 3: "HIDE", 4: "RELOAD", 5: "HEAL", 6: "FLEE", 7: "IDLE"}
        action_str = action_map.get(rl_action, "IDLE")

        return self.safety_override(action_str, bot_state)

    def safety_override(self, action: str, bot_state: Dict[str, Any]) -> str:
        if bot_state.get('hp', 100) < 10:
            return "FLEE"
        return action
