# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-38ea590d5a5f2e139e9d
"""A log of every request the Godot game's AI fighters make and every answer they get
(<log dir>/ai_calls/<start time>.jsonl, normally data/logs/ai_calls; one file per match, on this
PC only).

Each line is one JSON record:
  {"rec": "prefix", "name", "text"}            the fixed part of a prompt (the system prompt and the
                                                 key-mode examples), written once per file
  {"rec": "fighter", "id", "profile", ...}     a fighter and its model
  {"rec": "call", "id", "n", "kind", "prefix", "request", "answer", "parsed", "first_s", "total_s",
   "usage", "cancelled", "error"}             one request: the varying text sent after the prefix,
                                                 the model's raw answer, what the game made of it,
                                                 seconds to the first key and to the whole answer,
                                                 token counts (when the model reports them)

Nothing in it leaves this PC. The newest 50 files are kept.
"""
from __future__ import annotations

import json
import os
import threading
import time

KEEP_FILES = 50


class CallLog:
    def __init__(self, d: str):
        os.makedirs(d, exist_ok=True)
        self.path = os.path.join(d, time.strftime("%Y-%m-%d_%H%M%S") + f"_{os.getpid() % 10000}_{id(self) % 1000}.jsonl")
        self._lock = threading.Lock()
        self._prefixes: set[str] = set()
        self._n: dict[str, int] = {}
        self._t0 = time.time()
        self._prune(d)

    @staticmethod
    def _prune(d: str) -> None:
        try:
            files = sorted(f for f in os.listdir(d) if f.endswith(".jsonl"))
            for f in files[:-KEEP_FILES]:
                os.remove(os.path.join(d, f))
        except OSError:
            pass

    def _write(self, rec: dict) -> None:
        rec["t"] = round(time.time() - self._t0, 3)
        line = json.dumps(rec, ensure_ascii=False)
        with self._lock, open(self.path, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")

    def prefix(self, name: str, text: str) -> None:
        with self._lock:
            if name in self._prefixes:
                return
            self._prefixes.add(name)
        self._write({"rec": "prefix", "name": name, "chars": len(text), "text": text})

    def fighter(self, fid: str, profile, control: str, engine_info: dict | None) -> None:
        self._write({"rec": "fighter", "id": fid, "profile": getattr(profile, "id", str(profile)),
                     "ai_kind": getattr(profile, "kind", ""), "model": getattr(profile, "model", ""),
                     "control": control, "engine": engine_info or {}})

    def call(self, fid: str, **fields) -> None:
        with self._lock:
            self._n[fid] = self._n.get(fid, 0) + 1
            n = self._n[fid]
        self._write({"rec": "call", "id": fid, "n": n, **fields})
