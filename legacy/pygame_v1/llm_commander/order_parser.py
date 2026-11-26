# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-94daa680969b0022f179
import json
import re
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional

@dataclass
class CommanderOrders:
    bot_orders: List[Dict[str, Any]] = field(default_factory=list)
    commander_broadcast: str = ""

class OrderParser:
    """
    Parses text output from the LLM into structured tactical orders.
    """
    def __init__(self) -> None:
        pass

    def parse(self, llm_response: str) -> CommanderOrders:
        """
        Attempts to parse the response as JSON. Falls back to keyword parsing.
        """
        json_data = self.extract_json(llm_response)
        
        if json_data:
            orders = CommanderOrders()
            if "bot_orders" in json_data and isinstance(json_data["bot_orders"], list):
                orders.bot_orders = json_data["bot_orders"]
            if "commander_broadcast" in json_data and isinstance(json_data["commander_broadcast"], str):
                orders.commander_broadcast = json_data["commander_broadcast"]
            return orders
            
        return self.keyword_fallback(llm_response)

    def extract_json(self, text: str) -> Optional[Dict[str, Any]]:
        """
        Finds a JSON block inside markdown ```json ... ``` or just parses the raw text.
        """
        match = re.search(r'```json\s*(.*?)\s*```', text, re.DOTALL)
        if match:
            json_str = match.group(1)
        else:
            json_str = text

        try:
            start_idx = json_str.find('{')
            end_idx = json_str.rfind('}')
            if start_idx != -1 and end_idx != -1 and end_idx > start_idx:
                clean_json = json_str[start_idx:end_idx+1]
                return json.loads(clean_json)
        except json.JSONDecodeError:
            pass
            
        return None

    def keyword_fallback(self, text: str) -> CommanderOrders:
        """
        Maps words like ATTACK/FLANK if JSON fails.
        """
        orders = CommanderOrders()
        upper_text = text.upper()
        action = 'defend'
        if 'ATTACK' in upper_text or 'CHARGE' in upper_text:
            action = 'attack'
        elif 'FLANK' in upper_text:
            action = 'flank'
        elif 'RETREAT' in upper_text or 'FALL BACK' in upper_text:
            action = 'retreat'
            
        for bot_id in range(10):
            orders.bot_orders.append({'bot_id': bot_id, 'action': action, 'target': None})
            
        orders.commander_broadcast = self.extract_broadcast(text)
        return orders

    def extract_broadcast(self, text: str) -> str:
        """
        Extracts dialogue meant for players (e.g. quotes).
        """
        matches = re.findall(r'"([^"]*)"', text)
        if matches:
            return matches[0]
        
        lines = text.split('\n')
        for line in lines:
            if line.strip() and not line.strip().startswith(('{', '}', '[', ']', '```')):
                return line.strip()[:100]
                
        return "Orders received."
