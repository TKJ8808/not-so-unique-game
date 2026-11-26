# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-4898567ae366d8af4ab1
"""Shared live policy: versioned snapshots, freeze, rollback and influence caps."""
from __future__ import annotations

import glob
import json
import logging
import os
import threading
import time
from collections import defaultdict, deque

from brain.archetypes import ArchetypeModel
from brain.features import CONTEXT_DIM
from brain.plans import PLAN_NAMES
from brain.policy.linucb import LinUCBPolicy
from brain.priors import designer_theta_prior

log = logging.getLogger("brain.server")


class PolicyStore:
    def __init__(self, policy_dir: str, bootstrap: str | None, keep: int = 20,
                 cap_per_day: int = 240, max_share: float = 0.25):
        self.dir = policy_dir
        self.keep = keep
        self.cap_per_day = cap_per_day
        self.max_share = max_share
        os.makedirs(self.dir, exist_ok=True)
        self._lock = threading.Lock()
        self._updates: dict = defaultdict(deque)   # identity -> timestamps
        self._all_updates: deque = deque()
        latest = self._latest_snapshot()
        if latest:
            self.policy = LinUCBPolicy.load(latest)
            source = latest
        elif bootstrap and os.path.exists(bootstrap + ".npz"):
            self.policy = LinUCBPolicy.load(bootstrap)
            source = bootstrap
        else:
            self.policy = LinUCBPolicy(PLAN_NAMES, CONTEXT_DIM, theta_prior=designer_theta_prior(ArchetypeModel.load()))
            source = "designer priors"
        state = self._read_state()
        self.policy.frozen = state.get("frozen", False)
        self.source = source
        if not latest:
            self.snapshot(reason="bootstrap")
        log.info("policy loaded from %s (version %s, frozen=%s)", source, self.policy.version, self.policy.frozen)

    # ------------------------------------------------------------ snapshots
    def _path(self, version: int) -> str:
        return os.path.join(self.dir, f"v{version:05d}")

    def _snapshots(self) -> list[str]:
        return sorted(p[:-4] for p in glob.glob(os.path.join(self.dir, "v*.npz")))

    def _latest_snapshot(self) -> str | None:
        snaps = self._snapshots()
        return snaps[-1] if snaps else None

    def _read_state(self) -> dict:
        p = os.path.join(self.dir, "state.json")
        if os.path.exists(p):
            with open(p, "r", encoding="utf-8") as fh:
                return json.load(fh)
        return {}

    def _write_state(self) -> None:
        p = os.path.join(self.dir, "state.json")
        tmp = p + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump({"frozen": self.policy.frozen, "version": self.policy.version, "updated": time.time()}, fh)
        os.replace(tmp, p)

    def snapshot(self, reason: str = "match_end") -> int:
        with self._lock:
            self.policy.version += 1
            self.policy.save(self._path(self.policy.version), meta={"reason": reason, "source": self.source})
            for old in self._snapshots()[:-self.keep]:
                for ext in (".npz", ".json"):
                    try:
                        os.remove(old + ext)
                    except OSError:
                        pass
            self._write_state()
            return self.policy.version

    def rollback(self) -> int:
        """Restore the parameters of the previous snapshot as a new version."""
        with self._lock:
            snaps = self._snapshots()
            if len(snaps) < 2:
                raise ValueError("no earlier snapshot to roll back to")
            prev = LinUCBPolicy.load(snaps[-2])
            frozen = self.policy.frozen
            self.policy.A, self.policy.b = prev.A.copy(), prev.b.copy()
            self.policy.n_updates = prev.n_updates
            self.policy.frozen = frozen
            restored_from = os.path.basename(snaps[-2])
        v = self.snapshot(reason=f"rollback to {restored_from}")
        return v

    def set_frozen(self, frozen: bool) -> None:
        with self._lock:
            self.policy.frozen = frozen
            self._write_state()

    # -------------------------------------------------------- influence caps
    def may_update(self, identity: str | None) -> bool:
        """Per-player cap on policy updates in the last 24 h, plus a max share once traffic is high."""
        if identity is None:
            return True
        now = time.time()
        with self._lock:
            q = self._updates[identity]
            while q and now - q[0] > 86400:
                q.popleft()
            while self._all_updates and now - self._all_updates[0] > 86400:
                self._all_updates.popleft()
            if len(q) >= self.cap_per_day:
                return False
            total = len(self._all_updates)
            if total > 200 and (len(q) + 1) / (total + 1) > self.max_share:
                return False
            return True

    def record_update(self, identity: str | None) -> None:
        now = time.time()
        with self._lock:
            self._all_updates.append(now)
            if identity is not None:
                self._updates[identity].append(now)

    def info(self) -> dict:
        return {"version": self.policy.version, "frozen": self.policy.frozen, "n_updates": self.policy.n_updates,
                "source": os.path.basename(str(self.source)), "snapshots": len(self._snapshots()),
                "gamma": self.policy.gamma, "alpha": self.policy.alpha, "tau": self.policy.tau}
