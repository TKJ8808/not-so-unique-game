# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-5c6320a5d0ade5828303
import json
import os
import re
from typing import List, Dict, Any

class TacticalDB:
    """
    Database for tactical rules loaded from a JSON playbook.
    """

    def __init__(self, playbook_path: str = "rag_system/tactical_playbook.json"):
        self.playbook_path = playbook_path
        self.rules: List[Dict[str, Any]] = []
        self._load_playbook()

    def _load_playbook(self) -> None:
        """Loads the tactical playbook from the specified JSON file."""
        if not os.path.exists(self.playbook_path):
            print(f"Warning: Tactical playbook not found at {self.playbook_path}")
            return

        try:
            with open(self.playbook_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
                self.rules = data.get("rules", [])
        except Exception as e:
            print(f"Error loading playbook from {self.playbook_path}: {e}")

    def query_by_phase(self, phase: str) -> List[Dict[str, Any]]:
        """Finds all rules that apply to a specific game phase."""
        phase = phase.upper()
        return [rule for rule in self.rules if rule.get("phase", "").upper() == phase]

    def _evaluate_condition(self, condition_str: str, game_state: Dict[str, Any]) -> bool:
        """
        Evaluates a simple boolean condition string against the game_state.
        Supports AND, OR, <, >, ==, and boolean flags.
        """
        # Safe AST evaluator: no eval(), values are never interpolated into source text.
        from brain.rules import evaluate
        return evaluate(condition_str, game_state)

    def query_by_condition(self, game_state: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Finds rules where the condition evaluates to true given the game state."""
        applicable = []
        for rule in self.rules:
            cond = rule.get("condition", "")
            if self._evaluate_condition(cond, game_state):
                applicable.append(rule)
        return applicable

    def query_by_bot_type(self, bot_type: str) -> List[Dict[str, Any]]:
        """Finds rules applicable to a specific bot type."""
        bot_type = bot_type.upper()
        return [
            rule for rule in self.rules 
            if bot_type in [b.upper() for b in rule.get("applicable_bots", [])] 
            or "ANY" in [b.upper() for b in rule.get("applicable_bots", [])]
        ]

    def get_counter_tactics(self, observed_strategy: str) -> List[Dict[str, Any]]:
        """
        Returns tactics that counter the observed strategy.
        Uses basic keyword matching against the tactic condition or description.
        """
        observed = observed_strategy.lower()
        counters = []
        for rule in self.rules:
            cond = rule.get("condition", "").lower()
            tactic = rule.get("tactic", "").lower()
            if observed in cond or observed in tactic:
                counters.append(rule)
        return counters
