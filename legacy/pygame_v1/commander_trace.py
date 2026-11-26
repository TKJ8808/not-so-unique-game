# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-2c1752adffcfab0295df
import json
import logging
import os
import threading
import time
from typing import Any


class CommanderTrace:
    """Append-only JSONL trace of vector, RAG, prompt, and Qwen decisions."""

    def __init__(self, path: str = "logs/commander_trace.jsonl"):
        self.path = os.path.join(os.path.dirname(__file__), path)
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        self._lock = threading.Lock()
        self.logger = logging.getLogger("neural_warfare.commander")
        self.logger.setLevel(logging.INFO)
        if not self.logger.handlers:
            handler = logging.FileHandler(self.path, encoding="utf-8")
            handler.setFormatter(logging.Formatter("%(message)s"))
            self.logger.addHandler(handler)
            self.logger.propagate = False
            
        timestamp_str = time.strftime("%Y%m%d_%H%M%S")
        self.md_path = os.path.join(os.path.dirname(self.path), "reports", f"commander_report_{timestamp_str}.md")
        os.makedirs(os.path.dirname(self.md_path), exist_ok=True)
        with open(self.md_path, "w", encoding="utf-8") as f:
            f.write(f"# Commander AI Trace Report\nGenerated at: {timestamp_str}\n\n")

    def record(self, event: str, payload: Any) -> None:
        entry = {
            "timestamp": time.time(),
            "event": event,
            "payload": self._safe(payload),
        }
        with self._lock:
            self.logger.info(json.dumps(entry, ensure_ascii=True, default=str))
            for handler in self.logger.handlers:
                handler.flush()
                
            try:
                with open(self.md_path, "a", encoding="utf-8") as f:
                    f.write(f"## Event: {event}\n")
                    f.write(f"**Time:** {entry['timestamp']}\n\n")
                    f.write("```json\n")
                    f.write(json.dumps(entry['payload'], indent=2, ensure_ascii=True, default=str))
                    f.write("\n```\n\n")
            except Exception:
                pass

    def _safe(self, value: Any) -> Any:
        if hasattr(value, "tolist"):
            return value.tolist()
        if isinstance(value, dict):
            return {str(k): self._safe(v) for k, v in value.items()}
        if isinstance(value, (list, tuple)):
            return [self._safe(v) for v in value]
        return value
