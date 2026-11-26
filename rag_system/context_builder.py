# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-16bdbcf2501eff30ea6d
from typing import List, Dict, Any
import json

class ContextBuilder:
    """
    Builds the final LLM prompt from RAG results within a token budget.
    """
    def __init__(self, max_tokens: int = 1500):
        self.max_tokens = max_tokens
        self.max_chars = max_tokens * 4

    def build_prompt(self, battlefield_report: Dict[str, Any], rag_results: List[Dict[str, Any]], bot_statuses: List[Dict[str, Any]]) -> str:
        """Constructs the full prompt context for the LLM Commander."""
        
        report_str = json.dumps(battlefield_report, indent=2)
        bots_str = json.dumps(bot_statuses, indent=2)
        
        tactics_context = self.format_tactical_context(rag_results)
        history_context = self.format_historical_examples(rag_results)
        
        prompt = f"""COMMANDER BRIEFING
==================
BATTLEFIELD REPORT:
{report_str}

UNIT STATUS:
{bots_str}

TACTICAL DOCTRINE (RAG Context):
{tactics_context}

HISTORICAL OUTCOMES:
{history_context}

MISSION: Based on the current state and tactical doctrine, issue orders to your units.
"""
        return self.truncate_to_budget(prompt)

    def format_tactical_context(self, results: List[Dict[str, Any]]) -> str:
        """Formats DB rules into readable tactical context."""
        tactics = []
        for res in results:
            if res.get('source') == 'db':
                rule = res.get('rule', {})
                tactic_str = f"- [{rule.get('id', 'UNK')}] {rule.get('tactic', 'No description')} (Formation: {rule.get('formation', 'N/A')})"
                tactics.append(tactic_str)
        
        if not tactics:
            return "No relevant doctrine found for current situation."
            
        return "\n".join(tactics)

    def format_historical_examples(self, results: List[Dict[str, Any]]) -> str:
        """Formats vector search results into historical context."""
        history = []
        for res in results:
            if res.get('source') == 'vector':
                hist_str = f"- Past encounter {res.get('id', 'N/A')} shows similarity score {res.get('score', 0.0):.2f}"
                history.append(hist_str)
                
        if not history:
            return "No historical matches found."
            
        return "\n".join(history)

    def truncate_to_budget(self, text: str) -> str:
        """Truncates the prompt to fit within the token budget."""
        if len(text) <= self.max_chars:
            return text
            
        warning = "\n...[CONTENT TRUNCATED TO MEET TOKEN BUDGET]..."
        truncate_length = self.max_chars - len(warning)
        
        return text[:truncate_length] + warning
