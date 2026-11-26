# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-d32ed7f3a4b6aab51ea2
"""Answer bases for the Godot game's "Hybrid" fighters (one per AI profile, shared by its fighters).

Each base is a client.answer_cache.HybridCache: this model's earlier answers, searched by nearest
neighbours on the situation, serving only a first action, trusted per situation type by shadow checks
against every live answer. Stored in data/answer_cache/<profile>.json and saved when a match ends.
A new profile starts from a base built offline (tools/experiments/batch_cache.py build) when one is
present under data/answer_cache/seed/, else empty: it then fills from the live answers as it plays.
"""
from __future__ import annotations

import logging
import os
import queue
import re
import threading
import time

from client.answer_cache import AnswerCache, HybridCache

log = logging.getLogger("brain.server")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIR = os.path.join(ROOT, "data", "answer_cache")
CAMPAIGNS_DIR = os.path.join(ROOT, "data", "campaigns")
FIELDS = {"hp": (int, float), "ammo": (int, float), "free_ahead": (int, float), "enemy": (str,)}
ENEMY = {"visible", "last_seen", "heard", "unknown", "down"}

_bases: dict[str, "Base"] = {}
_lock = threading.Lock()


def tag_of(profile_id: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", profile_id)[:120]


def clean_feats(f) -> dict | None:
    """The situation numbers from the game (loopback, but still checked): None when malformed."""
    if not isinstance(f, dict):
        return None
    for k, types in FIELDS.items():
        if not isinstance(f.get(k), types):
            return None
    if f["enemy"] not in ENEMY:
        return None
    out = {"hp": float(f["hp"]), "ammo": float(f["ammo"]), "free_ahead": float(f["free_ahead"]), "enemy": f["enemy"]}
    for k in ("rel", "dist"):
        v = f.get(k)
        out[k] = float(v) if isinstance(v, (int, float)) else None
    for k in ("aiming", "incoming", "health_pick"):
        out[k] = bool(f.get(k, False))
    return out


class Base:
    def __init__(self, profile_id: str, namespace: str | None = None, base_dir: str | None = None):
        self.tag = tag_of(profile_id)
        self.namespace = tag_of(namespace) if namespace else ""
        root_dir = base_dir or (os.path.join(CAMPAIGNS_DIR, self.namespace, "faiss") if self.namespace else DIR)
        self.path = os.path.join(root_dir, self.tag + ".json")
        seed = os.path.join(DIR, "seed", self.tag + ".json") if not self.namespace else ""
        src = self.path if os.path.exists(self.path) else (seed if seed and os.path.exists(seed) else None)
        try:
            self.cache = HybridCache.load(src) if src else HybridCache(self.tag)
        except (OSError, ValueError, KeyError) as exc:
            log.warning("answer base %s unreadable (%s): starting empty", self.tag, exc)
            self.cache = HybridCache(self.tag)
        self.lock = threading.Lock()
        self.scramble_until = 0.0
        self._l1: dict[str, str] = {}               # L1 lock-free signature -> single head snapshot
        self._l1_best: dict[str, str] = {}          # L1 snapshot of chunk or single head for serve_best
        self._pending_fb: tuple[dict, str] | None = None   # fallback served on error, verified on next live answer
        self._wq: queue.SimpleQueue = queue.SimpleQueue()
        self._writer = threading.Thread(target=self._writer_loop, daemon=True, name=f"cache-{self.tag[:24]}")
        self._writer.start()
        log.info("answer base %s: %d answers (%s)", self.tag, len(self.cache.items), src or "new")

    def _writer_loop(self) -> None:
        while True:
            job = self._wq.get()
            kind = job[0]
            if kind == "flush":
                job[1].set()
            elif kind == "learn":
                _, feats, shadow, keys, on_sync = job
                sig, head = self._apply_learn(feats, shadow, keys)
                if on_sync is not None:
                    on_sync(sig, head)

    def _apply_learn(self, feats: dict, shadow, keys: list[str]) -> tuple[str, str]:
        with self.lock:
            if self._pending_fb is not None:
                fb_feats, fb_head = self._pending_fb
                self._pending_fb = None
                self.cache.shadow(self.cache.key(fb_feats), fb_head, keys)
            k = self.cache.key(feats)
            sig = k["sig"]
            self.cache.shadow(k, shadow, keys)
            self.cache.observe(k, keys, [])
            if self.cache.items:
                self.cache._sync_index()            # L3 pre-warm FAISS so L2 reads never pay rebuild spikes
            rate = self.cache.type_rate(sig)
            head = self.cache.lookup(k["v"]) if rate >= self.cache.min_rate else None
            _a, n_sig = self.cache.by_sig.get(sig, (0, 0))
            best = (self.cache.lookup_chunk(k["v"]) if rate >= 0.72 and n_sig >= 2 else None) or head
            new_l1 = dict(self._l1)
            new_best = dict(self._l1_best)
            if head:
                new_l1[sig] = head
            else:
                new_l1.pop(sig, None)
            if best:
                new_best[sig] = best
            else:
                new_best.pop(sig, None)
            self._l1 = new_l1
            self._l1_best = new_best
            return sig, (best or head or "")

    def set_scrambled(self, seconds: float) -> None:
        self.scramble_until = max(self.scramble_until, time.monotonic() + max(0.0, float(seconds)))

    def is_scrambled(self) -> bool:
        return time.monotonic() < self.scramble_until

    def l1_head(self, feats: dict) -> tuple[str, str | None]:
        sig = AnswerCache.key(feats)
        if self.is_scrambled():
            return sig, None
        return sig, self._l1.get(sig)

    def head_with_sig(self, feats: dict) -> tuple[str, str | None]:
        sig, fast = self.l1_head(feats)
        if self.is_scrambled():
            return sig, None
        if fast is not None:
            return sig, fast
        with self.lock:
            k = self.cache.key(feats)
            head = self.cache.serve_head(k)
        return k["sig"], head

    def best_with_sig(self, feats: dict, fallback: bool = False) -> tuple[str, str | None]:
        if self.is_scrambled():
            return AnswerCache.key(feats), None
        if not fallback:
            sig = AnswerCache.key(feats)
            fast = self._l1_best.get(sig)
            if fast is not None:
                return sig, fast
        with self.lock:
            k = self.cache.key(feats)
            head = self.cache.serve_best(k, fallback=fallback)
        return k["sig"], head

    def record_fallback(self, feats: dict, head: str) -> None:
        with self.lock:
            self._pending_fb = (dict(feats), head)

    def head(self, feats: dict) -> str | None:
        return self.head_with_sig(feats)[1]

    def predict(self, feats: dict):
        _, fast = self.l1_head(feats)
        if fast is not None:
            return fast
        with self.lock:
            return self.cache.predict(self.cache.key(feats))

    def learn(self, feats: dict, shadow, keys: list[str]) -> None:
        self.flush()
        self._apply_learn(feats, shadow, keys)

    def learn_async(self, feats: dict, shadow, keys: list[str], on_sync=None) -> None:
        self._wq.put(("learn", feats, shadow, list(keys), on_sync))

    def flush(self) -> None:
        ev = threading.Event()
        self._wq.put(("flush", ev))
        ev.wait(timeout=5.0)

    def save(self) -> None:
        self.flush()
        with self.lock:
            self.cache.save(self.path)


def get(profile_id: str, namespace: str | None = None, base_dir: str | None = None) -> Base:
    ns = tag_of(namespace) if namespace else ""
    key = f"{ns}:{profile_id}" if ns else profile_id
    with _lock:
        b = _bases.get(key)
        if b is None:
            b = _bases[key] = Base(profile_id, namespace=ns or None, base_dir=base_dir)
        return b


def scramble_namespace(namespace: str, seconds: float = 10.0) -> int:
    ns = tag_of(namespace)
    n = 0
    with _lock:
        bases = [b for b in _bases.values() if b.namespace == ns]
    for b in bases:
        b.set_scrambled(seconds)
        n += 1
    return n


def save_all() -> None:
    with _lock:
        bases = list(_bases.values())
    for b in bases:
        try:
            b.save()
        except OSError as exc:
            log.warning("answer base %s not saved: %s", b.tag, exc)
