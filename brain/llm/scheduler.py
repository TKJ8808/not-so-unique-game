# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-61aaeef233db2942eff1
"""LLM scheduler with per-match latest-only slots.

- Worker threads call engine.chat(system, user, schema). One worker for a local GPU model
  (the engine serialises anyway); several for remote APIs, where requests can overlap.
- Each match has one pending slot; a new request replaces the old one (latest only).
- Requests older than `max_age_s` or whose roster changed are dropped as stale.
- At most `max_active` matches may use the shared (server) engine; others get template orders only.
  A request may carry its own engine (a player's own API key); those matches do not count
  against the cap, since they do not use the server's model.
- Results are delivered through a callback; metrics track latency and validity.
"""
from __future__ import annotations

import logging
import threading
import time
from collections import OrderedDict, deque
from dataclasses import dataclass, field

from brain.llm.commander import SYSTEM_PROMPT, PromptContext, build_prompt, request_schema, validate_output

log = logging.getLogger("brain.llm")


@dataclass
class LLMRequest:
    match_id: str
    window_id: int
    roster_key: tuple
    ctx: PromptContext
    created: float = field(default_factory=time.monotonic)
    engine: object = field(default=None, repr=False)     # the player's own engine; None = shared engine


class LLMScheduler:
    def __init__(self, engine, deliver, max_active: int = 4, max_age_s: float = 8.0, repair: bool = True,
                 workers: int = 1):
        self.engine = engine            # shared engine (the server's own model), or None
        self.deliver = deliver          # deliver(match_id, window_id, ValidationResult, meta)
        self.max_active = max_active
        self.max_age_s = max_age_s
        self.repair = repair
        self._slots: "OrderedDict[str, LLMRequest]" = OrderedDict()
        self._active: set = set()
        self._shared: set = set()       # active matches that use the shared engine
        self._current_roster: dict = {}
        self._cv = threading.Condition()
        self._stats_lock = threading.Lock()
        self._stop = False
        self.latencies = deque(maxlen=500)
        self.last_error = ""
        self.stats = {"submitted": 0, "completed": 0, "valid": 0, "invalid": 0, "repaired": 0,
                      "stale_dropped": 0, "replaced": 0, "rejected_cap": 0, "errors": 0}
        self._threads = [threading.Thread(target=self._run, name=f"llm-worker-{i}", daemon=True)
                         for i in range(max(1, workers))]
        self._thread = self._threads[0]
        for th in self._threads:
            th.start()

    def _count(self, key: str, n: int = 1) -> None:
        with self._stats_lock:
            self.stats[key] += n

    # ------------------------------------------------------------- public
    def register(self, match_id: str, shared: bool = True) -> bool:
        """shared: the match uses the server's engine (counted against max_active)."""
        with self._cv:
            if match_id in self._active:
                return True
            if shared:
                if self.engine is None:
                    return False
                if len(self._shared) >= self.max_active:
                    self._count("rejected_cap")
                    return False
                self._shared.add(match_id)
            self._active.add(match_id)
            return True

    def unregister(self, match_id: str) -> None:
        with self._cv:
            self._active.discard(match_id)
            self._shared.discard(match_id)
            self._slots.pop(match_id, None)
            self._current_roster.pop(match_id, None)

    def set_roster(self, match_id: str, roster_key: tuple) -> None:
        with self._cv:
            self._current_roster[match_id] = roster_key

    def submit(self, req: LLMRequest) -> bool:
        with self._cv:
            if req.match_id not in self._active:
                return False
            if req.match_id in self._slots:
                self._count("replaced")
            self._slots[req.match_id] = req
            self._slots.move_to_end(req.match_id)
            self._current_roster[req.match_id] = req.roster_key
            self._count("submitted")
            self._cv.notify()
        return True

    def close(self) -> None:
        with self._cv:
            self._stop = True
            self._cv.notify_all()
        for th in self._threads:
            th.join(timeout=5)

    def metrics(self) -> dict:
        lat = sorted(self.latencies)

        def pct(p):
            return round(lat[min(len(lat) - 1, int(p * len(lat)))], 3) if lat else None
        done = max(1, self.stats["completed"])
        return dict(self.stats, p50_s=pct(0.5), p95_s=pct(0.95), active_matches=len(self._active),
                    player_key_matches=len(self._active) - len(self._shared),
                    valid_rate=round(self.stats["valid"] / done, 3),
                    fallback_rate=round(1 - self.stats["valid"] / done, 3) if self.stats["completed"] else None,
                    workers=len(self._threads), last_error=self.last_error[:200],
                    engine=getattr(self.engine, "info", lambda: {})())

    # ------------------------------------------------------------- worker
    def _take(self):
        with self._cv:
            while not self._stop and not self._slots:
                self._cv.wait(timeout=0.5)
            if self._stop:
                return None
            _mid, req = self._slots.popitem(last=False)
            return req

    def _stale(self, req: LLMRequest) -> bool:
        if time.monotonic() - req.created > self.max_age_s:
            return True
        with self._cv:
            return self._current_roster.get(req.match_id) != req.roster_key or req.match_id not in self._active

    def _run(self):
        while True:
            req = self._take()
            if req is None:
                return
            if self._stale(req):
                self._count("stale_dropped")
                continue
            engine = req.engine or self.engine
            if engine is None:
                self._count("stale_dropped")
                continue
            t0 = time.monotonic()
            try:
                schema = request_schema(req.ctx)
                raw = engine.chat(SYSTEM_PROMPT, build_prompt(req.ctx), schema)
                res = validate_output(raw, req.ctx)
                repaired = False
                if not res.ok and self.repair and time.monotonic() - req.created < self.max_age_s / 2:
                    fix = (build_prompt(req.ctx) + f"\n\nYour previous answer was rejected: {res.error}. "
                           "Return corrected JSON only.")
                    raw = engine.chat(SYSTEM_PROMPT, fix, schema)
                    res = validate_output(raw, req.ctx)
                    repaired = res.ok
            except Exception as exc:  # engine failure must never kill the worker
                self._count("errors")
                text = f"{type(exc).__name__}: {exc}"
                if req.engine is not None:
                    # a player's provider may echo part of their key in its error text: keep the status only
                    text = ": ".join(text.split(": ")[:2]) + " (player key)"
                self.last_error = text[:300]
                log.warning("LLM generation failed: %s", self.last_error)
                continue
            dt = time.monotonic() - t0
            with self._stats_lock:
                self.latencies.append(dt)
                self.stats["completed"] += 1
                self.stats["valid" if res.ok else "invalid"] += 1
                if repaired:
                    self.stats["repaired"] += 1
            if self._stale(req):
                self._count("stale_dropped")
                continue
            try:
                self.deliver(req.match_id, req.window_id, res, {"latency_s": dt, "repaired": repaired})
            except Exception:
                log.exception("LLM delivery failed")
