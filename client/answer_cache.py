# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-90a2786e1ee8ef647b38
"""Per-model answer base (the user's cache proposal), for the architecture comparison only.

key(features) turns a key-mode situation into a coarse signature (health band, ammo, enemy state,
bearing and distance buckets, aiming / incoming / wall / low-health flags). Each signature keeps a count
of the model's answers, stored as intents: leading turn keys become AIM, so "R R M S S" and "L S S" at
other angles are the same intent "AIM S S". Serving turns AIM back into the turn keys for the current
angle (that one step is game logic, not the model).

serve() answers only when the signature has at least `min_votes` answers and one answer has at least
`min_share` of them, and while the live model agrees with what was served at least `gate` of the time
(over the last `gate_window` checks). observe() is called with every live answer: it updates the counts
and, if a cached answer was served for the same signature, records whether the live answer agreed.
"""
from __future__ import annotations

import json
import math
import os
from collections import Counter, deque

from client.key_pilot import KEYS, MAX_PRESSES

TURN_KEYS = {"L", "R", "N", "M"}


def _bucket_rel(rel: float) -> str:
    a = abs(rel)
    side = "r" if rel > 0 else "l"
    if a < 3:
        return "ahead"
    if a < 20:
        return side + "1"
    if a < 60:
        return side + "2"
    return side + "3"


def _bucket_dist(d: float) -> str:
    return "d0" if d < 10 else "d1" if d < 25 else "d2" if d < 50 else "d3"


def intent_of(keys: list[str]) -> str:
    """Model keys ("R", "R", "M", "S", "+U") -> intent "AIM S +U"."""
    toks = list(keys)
    i = 0
    while i < len(toks) and toks[i] in TURN_KEYS:
        i += 1
    rest = toks[i:]
    return " ".join((["AIM"] if i else []) + rest)


def first_action(intent: str) -> str:
    toks = [x for x in intent.split() if x != "AIM"]
    return toks[0].lstrip("+") if toks else ""


class AnswerCache:
    def __init__(self, tag: str, min_votes: int = 2, min_share: float = 0.5, gate: float = 0.6,
                 gate_window: int = 30, gate_min: int = 10):
        self.tag = tag
        self.min_votes, self.min_share = min_votes, min_share
        self.gate, self.gate_window, self.gate_min = gate, gate_window, gate_min
        self.table: dict[str, Counter] = {}
        self.checks: deque = deque(maxlen=gate_window)
        self.served: dict[str, str] = {}
        self.stats = Counter()

    # ------------------------------------------------------------ keys
    @staticmethod
    def key(f: dict) -> str:
        hp = f["hp"]
        parts = ["h0" if hp < 30 else "h1" if hp < 60 else "h2",
                 "a0" if f["ammo"] <= 0 else "a1" if f["ammo"] < 10 else "a2", f["enemy"]]
        if f["enemy"] in ("visible", "last_seen") and f["rel"] is not None:
            parts += [_bucket_rel(f["rel"]), _bucket_dist(f["dist"] or 0.0)]
        if f.get("aiming"):
            parts.append("aim")
        if f.get("incoming"):
            parts.append("inc")
        if f.get("free_ahead", 15) < 2:
            parts.append("wall")
        if f.get("health_pick") and hp < 30:
            parts.append("hp!")
        return "|".join(parts)

    # ----------------------------------------------------------- serve
    def gate_open(self) -> bool:
        return len(self.checks) < self.gate_min or sum(self.checks) / len(self.checks) >= self.gate

    def lookup(self, key: str):
        c = self.table.get(key)
        if not c:
            return None
        intent, n = c.most_common(1)[0]
        total = sum(c.values())
        if total < self.min_votes or n / total < self.min_share:
            return None
        return intent

    def serve(self, key: str, hint: list[str]) -> list[tuple[str, bool]] | None:
        if not self.gate_open():
            self.stats["gate_closed"] += 1
            return None
        intent = self.lookup(key)
        if intent is None:
            self.stats["miss"] += 1
            return None
        self.stats["hit"] += 1
        self.served[key] = intent
        return self.expand(intent, hint)

    @staticmethod
    def expand(intent: str, hint: list[str]) -> list[tuple[str, bool]]:
        out, presses = [], 0
        for tok in intent.split():
            keys = hint if tok == "AIM" else [tok]
            for k in keys:
                chord = k.startswith("+")
                k = k.lstrip("+")
                if k not in KEYS:
                    continue
                if chord and presses > 0:
                    out.append((k, True))
                    continue
                if presses >= MAX_PRESSES:
                    return out
                presses += 1
                out.append((k, False))
        return out

    # ----------------------------------------------------------- learn
    def observe(self, key: str, keys: list[str], hint: list[str]) -> dict:
        intent = intent_of(keys)
        before = self.lookup(key)
        served = self.served.pop(key, None)
        rec = {"intent": intent, "top_before": before}
        if served is not None:
            agree = served == intent
            rec.update(served=served, agree=agree, first_agree=first_action(served) == first_action(intent))
            self.checks.append(agree)
            self.stats["checked"] += 1
            self.stats["agree"] += int(agree)
            self.stats["first_agree"] += int(rec["first_agree"])
        self.table.setdefault(key, Counter())[intent] += 1
        after = self.lookup(key)
        if before is not None and after != before:
            self.stats["flips"] += 1                     # the counts changed which answer leads
        self.stats["observed"] += 1
        return rec

    # ----------------------------------------------------------- files
    def save(self, path: str) -> None:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"tag": self.tag, "table": {k: dict(v) for k, v in self.table.items()}}, fh)

    @classmethod
    def load(cls, path: str, **kw) -> "AnswerCache":
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        c = cls(data["tag"], **kw)
        c.table = {k: Counter(v) for k, v in data["table"].items()}
        return c

    def summary(self) -> dict:
        s = dict(self.stats)
        s["signatures"] = len(self.table)
        s["answers"] = sum(sum(c.values()) for c in self.table.values())
        s["servable"] = sum(1 for k in self.table if self.lookup(k) is not None)
        return s


# ------------------------------------------------------------------ nearest-neighbour, first action
ENEMY_STATES = ("visible", "last_seen", "heard", "unknown", "down")


def vec_of(f: dict) -> list[float]:
    """The situation as numbers for nearest-neighbour search (every value scaled to about 0..1)."""
    rel = f.get("rel")
    dist = f.get("dist")
    v = [f["hp"] / 100.0, min(f["ammo"], 40) / 40.0, min(f.get("free_ahead", 15), 15) / 15.0]
    v += [2.0 if f["enemy"] == s else 0.0 for s in ENEMY_STATES]        # the enemy state counts most
    v += [max(-1.0, min(1.0, rel / 90.0)) if rel is not None else 0.0,
          min(dist, 60.0) / 60.0 if dist is not None else 1.0,
          1.0 if f.get("aiming") else 0.0, 1.0 if f.get("incoming") else 0.0,
          1.0 if f.get("health_pick") and f["hp"] < 30 else 0.0]
    return [round(x, 4) for x in v]


class KnnCache:
    """Answer base searched by nearest neighbours on the full situation vector, serving only the FIRST
    action (aim, then the first key of the answer most neighbours gave). The live answer replaces it as
    soon as it arrives and is added to the base. Measured in r2: the first action is what the model
    keeps across similar situations (71% for Gemini) and across batch and single answers (87-95%)."""

    def __init__(self, tag: str, k: int = 7, max_dist: float = 0.45, min_share: float = 0.6, gate: float = 0.5,
                 gate_window: int = 30, gate_min: int = 10):
        self.tag, self.k, self.max_dist, self.min_share = tag, k, max_dist, min_share
        self.gate, self.gate_window, self.gate_min = gate, gate_window, gate_min
        self.items: list[tuple[list[float], str]] = []
        self.checks: deque = deque(maxlen=gate_window)
        self.pending: str | None = None              # first action served since the last live answer
        self.stats = Counter()

    @staticmethod
    def key(f: dict) -> list[float]:
        return vec_of(f)

    def add(self, v: list[float], intent: str) -> None:
        if intent:
            self.items.append((list(v), intent))

    def gate_open(self) -> bool:
        return len(self.checks) < self.gate_min or sum(self.checks) / len(self.checks) >= self.gate

    def lookup(self, v: list[float]):
        if not self.items:
            return None
        near = []
        for iv, intent in self.items:
            d = math.sqrt(sum((a - b) ** 2 for a, b in zip(v, iv)))
            if d <= self.max_dist:
                near.append((d, intent))
        if len(near) < 3:
            return None
        near.sort(key=lambda x: x[0])
        near = near[:self.k]
        votes = Counter()
        for d, intent in near:
            votes[_head(intent)] += 1.0 / (0.05 + d)
        best, w = votes.most_common(1)[0]
        if not best or w / sum(votes.values()) < self.min_share:
            return None
        return best

    def serve(self, v, hint: list[str]):
        if not self.gate_open():
            self.stats["gate_closed"] += 1
            return None
        head = self.lookup(v)
        if head is None:
            self.stats["miss"] += 1
            return None
        self.stats["hit"] += 1
        self.pending = head
        return AnswerCache.expand(head, hint)

    def observe(self, v, keys: list[str], hint: list[str]) -> dict:
        intent = intent_of(keys)
        rec = {"intent": intent}
        if self.pending is not None:
            agree = first_action(self.pending) == first_action(intent)
            rec.update(served=self.pending, agree=agree, first_agree=agree)
            self.checks.append(agree)
            self.stats["checked"] += 1
            self.stats["agree"] += int(agree)
            self.stats["first_agree"] += int(agree)
            self.pending = None
        self.add(v, intent)
        self.stats["observed"] += 1
        return rec

    def save(self, path: str) -> None:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"tag": self.tag, "kind": "knn", "items": self.items}, fh)

    @classmethod
    def load(cls, path: str, **kw) -> "KnnCache":
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        c = cls(data["tag"], **kw)
        c.items = [(list(v), i) for v, i in data["items"]]
        return c

    def summary(self) -> dict:
        s = dict(self.stats)
        s["answers"] = len(self.items)
        return s


def _head(intent: str) -> str:
    """The first action of an intent, with its aim: "AIM S S E+S" -> "AIM S"; "U U" -> "U"."""
    out = []
    for tok in intent.split():
        out.append(tok)
        if tok != "AIM":
            break
    return " ".join(out)


def _chunk(intent: str, max_actions: int = 3) -> str:
    """Up to max_actions of an intent after any leading AIM: "AIM S S E+S" -> "AIM S S"."""
    out, acts = [], 0
    for tok in intent.split():
        out.append(tok)
        if tok != "AIM":
            acts += 1
            if acts >= max_actions:
                break
    return " ".join(out)


class HybridCache(KnnCache):
    """KnnCache for the hybrid arm, with the two failures of run r3 fixed:
    - agreement is measured on EVERY live answer by a shadow check (what the cache would have said
      for that situation, worked out when the request was sent), so the cache is judged all the time
      and never locks itself out;
    - it is trusted per situation type (AnswerCache signature), not globally: a type plays from the
      cache only while its shadow agreement, shrunk toward the overall rate, is at least min_rate.
    Search uses faiss-cpu (with numpy fallback) and replaces stale disagreeing neighbors on shadow mismatch."""

    def __init__(self, tag: str, min_rate: float = 0.5, prior: float = 4.0, **kw):
        super().__init__(tag, **kw)
        self.min_rate, self.prior = min_rate, prior
        self.by_sig: dict[str, list[int]] = {}
        self._mat = None
        self._index = None
        self._indexed_n = 0

    @staticmethod
    def key(f: dict) -> dict:
        return {"v": vec_of(f), "sig": AnswerCache.key(f)}

    def add(self, v, intent: str) -> None:
        super().add(v, intent)
        self._mat = None

    def _sync_index(self) -> None:
        import numpy as np
        try:
            import faiss
        except ImportError:
            faiss = None
        if faiss is None:
            if self._mat is None:
                self._mat = np.asarray([iv for iv, _i in self.items], dtype=np.float32)
            self._index = None
            return
        n = len(self.items)
        dim = len(self.items[0][0])
        if self._index is None or self._indexed_n > n:
            mat = np.asarray([iv for iv, _i in self.items], dtype=np.float32)
            idx = faiss.IndexFlatL2(dim)
            idx.add(mat)
            self._index = idx
            self._indexed_n = n
        elif self._indexed_n < n:
            add_mat = np.asarray([iv for iv, _i in self.items[self._indexed_n:]], dtype=np.float32)
            self._index.add(add_mat)
            self._indexed_n = n

    def _nearest(self, v, max_dist: float | None = None) -> list[tuple[int, float]]:
        import numpy as np
        self._sync_index()
        limit = self.max_dist if max_dist is None else max_dist
        take = min(len(self.items), max(self.k * 4, 32))
        if self._index is not None:
            q = np.asarray([v], dtype=np.float32)
            dists_sq, idxs = self._index.search(q, take)
            out = []
            for i, d2 in zip(idxs[0], dists_sq[0]):
                if i < 0:
                    continue
                d = math.sqrt(max(0.0, float(d2)))
                if d <= limit:
                    out.append((int(i), d))
        else:
            d = np.sqrt(((self._mat - np.asarray(v, dtype=np.float32)) ** 2).sum(axis=1))
            idx = np.argsort(d)[:take]
            out = [(int(i), float(d[i])) for i in idx if d[i] <= limit]
        # Break equal-distance ties in favor of newer entries so fresh live observations win.
        out.sort(key=lambda pair: (round(pair[1], 5), -pair[0]))
        return out[:self.k]

    def lookup(self, v):
        if len(self.items) < 3:
            return None
        near = self._nearest(v)
        if len(near) < 3:
            return None
        votes = Counter()
        for i, dist in near:
            votes[_head(self.items[i][1])] += 1.0 / (0.05 + dist)
        best, w = votes.most_common(1)[0]
        if not best or w / sum(votes.values()) < self.min_share:
            return None
        return best

    def lookup_chunk(self, v, min_share: float = 0.72) -> str | None:
        """Multi-action chunk when nearest neighbors strongly agree on the next 2-3 presses."""
        if len(self.items) < 3:
            return None
        near = self._nearest(v)
        if len(near) < 3:
            return None
        votes = Counter()
        for i, dist in near:
            votes[_chunk(self.items[i][1])] += 1.0 / (0.05 + dist)
        best, w = votes.most_common(1)[0]
        if not best or w / sum(votes.values()) < min_share:
            return None
        if sum(1 for tok in best.split() if tok != "AIM") < 2:
            return None
        return best

    def lookup_relaxed(self, v, max_dist: float = 0.65, min_share: float = 0.4) -> str | None:
        """Relaxed KNN lookup for error-time fallback (works with >=1 neighbor and wider radius)."""
        if not self.items:
            return None
        near = self._nearest(v, max_dist=max_dist)
        if not near:
            return None
        votes = Counter()
        for i, dist in near:
            votes[_head(self.items[i][1])] += 1.0 / (0.05 + dist)
        best, w = votes.most_common(1)[0]
        if not best or w / sum(votes.values()) < min_share:
            return None
        return best

    def predict(self, k: dict):
        return self.lookup(k["v"])

    def serve_head(self, k: dict) -> str | None:
        """serve() without expanding AIM: the game turns AIM into turn keys itself (Godot)."""
        head = self.lookup(k["v"])
        if head is None:
            self.stats["miss"] += 1
            return None
        if self.type_rate(k["sig"]) < self.min_rate:
            self.stats["type_blocked"] += 1
            return None
        self.stats["hit"] += 1
        self.pending = head
        return head

    def serve_best(self, k: dict, fallback: bool = False) -> str | None:
        """High-confidence multi-key chunk when trusted >= 0.72, or relaxed KNN head on fallback."""
        rate = self.type_rate(k["sig"])
        if fallback:
            if rate < 0.25:
                self.stats["fallback_blocked"] += 1
                return None
            head = self.lookup(k["v"]) or self.lookup_relaxed(k["v"])
            if head is None:
                self.stats["fallback_miss"] += 1
                return None
            self.stats["fallback_hit"] += 1
            self.pending = head
            return head
        if rate >= 0.72:
            chunk = self.lookup_chunk(k["v"])
            if chunk is not None:
                self.stats["chunk_hit"] += 1
                self.stats["hit"] += 1
                self.pending = chunk
                return chunk
        return self.serve_head(k)

    def overall(self) -> float:
        n = self.stats["shadow_checked"]
        return self.stats["shadow_agree"] / n if n else 0.5

    def type_rate(self, sig: str) -> float:
        a, n = self.by_sig.get(sig, (0, 0))
        return (a + self.prior * self.overall()) / (n + self.prior)

    def gate_open(self) -> bool:
        return True

    def serve(self, k: dict, hint: list[str]):
        head = self.lookup(k["v"])
        if head is None:
            self.stats["miss"] += 1
            return None
        if self.type_rate(k["sig"]) < self.min_rate:
            self.stats["type_blocked"] += 1
            return None
        self.stats["hit"] += 1
        self.pending = head
        return AnswerCache.expand(head, hint)

    def shadow(self, k: dict, head, keys: list[str]):
        if head is None:
            return None
        live_intent = intent_of(keys)
        live_first = first_action(live_intent)
        agree = first_action(head) == live_first
        a_n = self.by_sig.setdefault(k["sig"], [0, 0])
        a_n[0] += int(agree)
        a_n[1] += 1
        self.stats["shadow_checked"] += 1
        self.stats["shadow_agree"] += int(agree)
        if not agree and live_intent and len(self.items) >= 3:
            # Replace the closest disagreeing neighbor in-place so stale answers do not linger forever.
            for i, dist in self._nearest(k["v"]):
                if dist <= 0.25 and first_action(self.items[i][1]) != live_first:
                    self.items[i] = (list(k["v"]), live_intent)
                    self._index = None
                    self._mat = None
                    self.stats["evicted"] += 1
                    break
        return agree

    def observe(self, k: dict, keys: list[str], hint: list[str]) -> dict:
        return super().observe(k["v"], keys, hint)

    def save(self, path: str) -> None:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump({"tag": self.tag, "kind": "hybrid", "items": self.items, "by_sig": self.by_sig,
                       "shadow": [self.stats["shadow_checked"], self.stats["shadow_agree"]]},
                      fh, separators=(",", ":"))
        os.replace(tmp, path)

    @classmethod
    def load(cls, path: str, **kw) -> "HybridCache":
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        c = cls(data["tag"], **kw)
        c.items = [(list(v), i) for v, i in data["items"]]
        c.by_sig = {k: list(v) for k, v in data.get("by_sig", {}).items()}
        n, a = data.get("shadow", [0, 0])
        c.stats["shadow_checked"], c.stats["shadow_agree"] = int(n), int(a)
        return c

    def summary(self) -> dict:
        s = super().summary()
        s["types_trusted"] = sum(1 for sig in self.by_sig if self.type_rate(sig) >= self.min_rate)
        s["types_checked"] = len(self.by_sig)
        return s
