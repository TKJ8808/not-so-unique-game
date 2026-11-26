# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-683128fe26a1d6dda3b9
"""Per-match session: protocol messages in, plan/orders out. Independent of FastAPI.

The hub holds everything shared between sessions (policy, storage, LLM scheduler,
feature stats, archetypes, retrieval history). All methods here are synchronous
and return lists of outgoing message dicts; the app layer does the I/O.
"""
from __future__ import annotations

import itertools
import logging
import math
import os
import threading
import time
import uuid
from collections import OrderedDict, deque

import numpy as np

from brain.archetypes import ArchetypeModel
from brain.coords import WorldFrame
from brain.features import SCHEMA_VERSION, FeatureStats
from brain.llm.commander import TONES, PromptContext, _resolve, matching_doctrine, similar_line
from brain.llm.scheduler import LLMRequest
from brain.match_brain import BrainConfig, MatchBrain, SessionState
from brain.plans import PLANS, Order, PlanState, generate_orders
from brain.protocol import (BotRemoved, BotSpawned, Events, MatchEnd, MatchStart, OrderResult, RosterEntry,
                            State)

log = logging.getLogger("brain.server")
MAX_PLAYER_SPEED = 40.0     # m/s; faster sample-to-sample movement is treated as a teleport
ORDER_TTL_S = 6.0
_session_ids = itertools.count(1)


# ------------------------------------------------------------------ plausibility
def plausibility(rec: dict, acc) -> tuple[bool, str]:
    f = rec["features"]
    apm = f.get("apm")
    if apm is not None and not math.isnan(apm) and apm > 1500:
        return False, "impossible APM"
    if len(acc.keys) >= 30 and f.get("iki_cv") is not None and not math.isnan(f["iki_cv"]) and f["iki_cv"] < 0.03:
        return False, "perfectly regular keystrokes"
    s = acc.samples
    for a, b in zip(s, s[1:]):
        dt = b["t"] - a["t"]
        if dt > 0 and math.hypot(b["pos"][0] - a["pos"][0], b["pos"][1] - a["pos"][1]) / dt > MAX_PLAYER_SPEED:
            return False, "teleporting position"
    return True, ""


class History:
    """Recent non-idle windows for 'similar past situations' retrieval (cosine + RRF with reward)."""

    def __init__(self, cap: int = 5000):
        self.cap = cap
        self.X: list = []
        self.meta: list = []
        self._lock = threading.Lock()

    def add(self, x, plan: str, reward: float) -> None:
        v = np.asarray(x, dtype=float)
        n = np.linalg.norm(v)
        if n == 0:
            return
        with self._lock:
            self.X.append(v / n)
            self.meta.append((plan, reward))
            if len(self.X) > self.cap:
                self.X.pop(0)
                self.meta.pop(0)

    def query(self, x, k: int = 4, pool: int = 20, c: int = 60) -> list[dict]:
        with self._lock:
            if len(self.X) < 5:
                return []
            M = np.stack(self.X)
            meta = list(self.meta)
        q = np.asarray(x, dtype=float)
        q = q / (np.linalg.norm(q) or 1.0)
        sims = M @ q
        idx = np.argsort(-sims)[:pool]
        by_sim = {int(i): r for r, i in enumerate(idx)}
        by_rew = {int(i): r for r, i in enumerate(sorted(idx, key=lambda i: -meta[i][1]))}
        fused = sorted(idx, key=lambda i: -(1 / (c + by_sim[int(i)] + 1) + 1 / (c + by_rew[int(i)] + 1)))
        return [{"plan": meta[i][0], "reward": float(meta[i][1]), "similarity": float(sims[i])} for i in fused[:k]]


class Hub:
    def __init__(self, settings, storage, secrets, policy_store, scheduler=None, playbook_rules=None):
        self.settings = settings
        self.storage = storage
        self.secrets = secrets
        self.policy_store = policy_store
        self.scheduler = scheduler
        self.stats = FeatureStats.load()
        self.archetypes = ArchetypeModel.load()
        self.rules = playbook_rules or []
        self.history = History()
        for xj, plan, reward, _arch in reversed(storage.recent_windows()):
            try:
                import json
                self.history.add(json.loads(xj), plan, reward)
            except (ValueError, TypeError):
                pass
        self.session_states: "OrderedDict[str, SessionState]" = OrderedDict()
        self.session_lessons: dict[str, list[str]] = {}
        self.sessions: dict = {}
        self.suspended: dict = {}
        self.loop = None
        self._lock = threading.Lock()
        self.started = time.time()
        self.counters = {"connections": 0, "rejected_auth": 0, "rejected_rate": 0, "rejected_size": 0,
                         "invalid_messages": 0, "matches_started": 0, "matches_ended": 0}

    def session_state(self, key: str) -> SessionState:
        with self._lock:
            st = self.session_states.get(key)
            if st is None:
                st = SessionState()
                self.session_states[key] = st
                if len(self.session_states) > 2000:
                    self.session_states.popitem(last=False)
            self.session_states.move_to_end(key)
            return st

    def active_matches(self) -> int:
        return sum(1 for s in list(self.sessions.values()) if s.brain is not None)

    def deliver_llm(self, match_id, window_id, result, meta) -> None:
        """Called from the LLM worker thread."""
        sess = self.sessions.get(match_id)
        if sess is None:
            return
        msgs = sess.on_llm_result(window_id, result, meta)
        if msgs and sess.push is not None:
            sess.push(msgs)


class MatchSession:
    def __init__(self, hub: Hub, role: str, frame: WorldFrame, anon_id: str | None, client_version: str,
                 engine=None):
        """engine: the player's own LLM engine (built from hello.llm with their key), or None to use
        the server's model if it has one. It is held in memory only and dropped on close."""
        self.hub = hub
        self.role = role
        self.frame = frame
        self.anon_id = anon_id
        self.client_version = client_version
        self.engine = engine
        self.llm_ok = False
        self.session_id = f"s{next(_session_ids)}_{uuid.uuid4().hex[:8]}"
        self.identity = anon_id if role == "web" else None
        self.brain: MatchBrain | None = None
        self.match_id: str | None = None
        self.push = None                    # set by the app: callable(list[dict]) thread-safe
        self._lock = threading.RLock()
        # this session's last broadcasts, across its matches: shown to the LLM so it does not repeat itself
        self.recent_broadcasts: deque = deque(maxlen=5)
        self._reset_match_state()

    def _reset_match_state(self):
        self.roster: dict = {}              # bot_id -> {"max_hp", "seen", "up", "alive"}
        self.player_up = 0.0
        self.last_t = 0.0
        self.last_player = None             # (t, x, z)
        self.last_sent: dict = {}           # bot_id -> (action, (x, z), t)
        self.order_seq = itertools.count(1)
        self.orders: dict = {}              # order_id -> (bot_id, Order)
        self.attempts: dict = {}            # bot_id -> alternate attempts
        self.llm_assignment: dict = {}
        self.llm_window = None
        self.next_llm_t = 0.0
        self.events_by_window: dict = {}
        self.persisted = 0
        self.decided_window = None
        self.policy_version_start = None

    # ------------------------------------------------------------ helpers
    def _now(self) -> float:
        return time.monotonic()

    def _gate(self, rec: dict, acc) -> bool:
        ok, why = plausibility(rec, acc)
        rec["plausible"] = ok
        if not ok:
            rec["implausible_reason"] = why
            return False
        ps = self.hub.policy_store
        if not ps.may_update(self.identity):
            rec["capped"] = True
            return False
        ps.record_update(self.identity)
        return True

    def _brain_bots(self):
        out = []
        for bid, r in self.roster.items():
            out.append((bid, r["x"], r["z"], r["hp"], r["alive"]))
        return out

    # ------------------------------------------------------------ dispatch
    def handle(self, msg) -> list[dict]:
        with self._lock:
            if isinstance(msg, MatchStart):
                return self._match_start(msg)
            if self.brain is None:
                return [{"type": "error", "code": "no_match", "message": "send match_start first"}]
            if isinstance(msg, State):
                return self._state(msg)
            if isinstance(msg, Events):
                return self._events(msg)
            if isinstance(msg, BotSpawned):
                self._add_bot(msg.bot)
                return []
            if isinstance(msg, BotRemoved):
                self.roster.pop(msg.bot_id, None)
                self._roster_changed()
                return []
            if isinstance(msg, OrderResult):
                return self._order_result(msg)
            if isinstance(msg, MatchEnd):
                return self._match_end(msg.outcome, msg.t)
        return []

    # --------------------------------------------------------- match start
    def _match_start(self, msg: MatchStart) -> list[dict]:
        out = []
        if self.brain is not None:
            out += self._match_end("abort", None)
        if self.hub.active_matches() >= self.hub.settings.max_matches:
            return [{"type": "error", "code": "server_full", "message": "too many active matches"}]
        self._reset_match_state()
        self.match_id = f"{self.session_id}:{msg.match_id[:40]}"
        st = self.hub.session_state(self.anon_id or self.session_id)
        ps = self.hub.policy_store
        cfg = BrainConfig(window_s=self.hub.settings.window_s)
        self.brain = MatchBrain(ps.policy, self.hub.stats, self.hub.archetypes, cfg, st, match_id=self.match_id,
                                meta={"role": self.role}, update_gate=self._gate)
        now = self._now()
        for r in msg.roster:
            self.roster[r.bot_id] = {"max_hp": r.max_hp, "seen": now, "up": 0.0, "alive": True,
                                     "x": 0.0, "z": 0.0, "hp": r.max_hp}
        cover = [self.frame.ground_to_brain(p) for p in msg.cover_points]
        contested = [self.frame.ground_to_brain(p) for p in msg.contested]
        bounds = None
        if msg.world_bounds is not None:
            (ax, az), (bx, bz) = (self.frame.ground_to_brain(msg.world_bounds[0]),
                                  self.frame.ground_to_brain(msg.world_bounds[1]))
            bounds = (min(ax, bx), min(az, bz), max(ax, bx), max(az, bz))
        elif self.frame.up_axis == "z" or self.frame.units_per_meter != 1.0:
            bounds = (-1e5, -1e5, 1e5, 1e5)
        res = self.brain.start_match(0.0, msg.level, msg.round_duration, cover, contested, world_bounds=bounds)
        self.brain.set_hp_pools(sum(r.max_hp for r in msg.roster), msg.player_max_hp)
        self.policy_version_start = ps.policy.version
        self.hub.sessions[self.match_id] = self
        self.hub.storage.start_match(self.match_id, self.anon_id, self.role, ps.policy.version, SCHEMA_VERSION,
                                     msg.level, self.client_version)
        self.hub.counters["matches_started"] += 1
        sch = self.hub.scheduler
        if self.engine is not None:
            # the player's own key and provider: their choice where their match state goes
            self.llm_ok = bool(sch and sch.register(self.match_id, shared=False))
        else:
            third_party = bool(sch and getattr(sch.engine, "third_party", False))
            privacy_ok = (self.role != "web" or not third_party or self.hub.settings.llm_allow_third_party_for_web)
            self.llm_ok = bool(sch and privacy_ok and sch.register(self.match_id, shared=True))
        if sch and self.llm_ok:
            sch.set_roster(self.match_id, self._roster_key())
        self.pending_plan = res.get("plan")
        out.append({"type": "match_ack", "match_id": msg.match_id, "policy_version": ps.policy.version,
                    "llm": self.llm_ok})
        return out

    def _add_bot(self, r: RosterEntry) -> None:
        self.roster[r.bot_id] = {"max_hp": r.max_hp, "seen": self._now(), "up": 0.0, "alive": True,
                                 "x": 0.0, "z": 0.0, "hp": r.max_hp}
        self._roster_changed()

    def _roster_key(self) -> tuple:
        return tuple(sorted(b for b, r in self.roster.items() if r["alive"]))

    def _roster_changed(self) -> None:
        sch = self.hub.scheduler
        if sch and self.llm_ok and self.match_id:
            sch.set_roster(self.match_id, self._roster_key())
        self.llm_assignment = {k: v for k, v in self.llm_assignment.items() if k in self.roster}

    # --------------------------------------------------------------- state
    def _state(self, msg: State) -> list[dict]:
        now = self._now()
        t = float(msg.t)
        p = msg.player
        px, pz = self.frame.ground_to_brain(p.pos)
        vx, vz = self.frame.vel_to_brain(p.vel)
        if abs(vx) + abs(vz) < 1e-6 and self.last_player is not None and t > self.last_player[0]:
            dt = t - self.last_player[0]
            vx, vz = (px - self.last_player[1]) / dt, (pz - self.last_player[2]) / dt
        self.last_player = (t, px, pz)
        self.player_up = self.frame.up_of(p.pos)
        changed = False
        for b in msg.bots:
            r = self.roster.get(b.id)
            if r is None:
                self.roster[b.id] = r = {"max_hp": max(100.0, b.hp), "seen": now, "up": 0.0, "alive": True,
                                         "x": 0.0, "z": 0.0, "hp": b.hp}
                self.brain.bot_hp_pool += r["max_hp"]
                changed = True
            bx, bz = self.frame.ground_to_brain(b.pos)
            alive = bool(b.alive and b.hp > 0)
            if alive != r["alive"]:
                changed = True
            r.update({"x": bx, "z": bz, "hp": b.hp, "alive": alive, "seen": now, "up": self.frame.up_of(b.pos)})
        for bid in [k for k, r in self.roster.items() if now - r["seen"] > self.hub.settings.bot_prune_s]:
            self.roster.pop(bid)
            changed = True
        if changed:
            self._roster_changed()
        sample = {"t": t, "pos": (px, pz), "vel": (vx, vz), "yaw": self.frame.yaw_to_brain(p.yaw),
                  "hp": p.hp, "near_cover": p.near_cover, "bots": self._brain_bots()}
        self.last_t = t
        if msg.pickups is not None:
            self.brain.set_pickups([(pk.ptype, *self.frame.ground_to_brain(pk.pos)) for pk in msg.pickups])
        self.brain.on_state(sample)
        return self._tick(t)

    # -------------------------------------------------------------- events
    def _events(self, msg: Events) -> list[dict]:
        lat = self.brain.latest
        for it in msg.items:
            ev = {"t": float(it.t), "kind": it.kind}
            if it.kind == "key":
                if it.cat is None:
                    continue
                ev["cat"] = it.cat
            elif it.kind in ("hit", "damage_dealt", "damage_taken"):
                ev["amount"] = float(it.amount or 0.0)
            if it.kind == "damage_taken":
                ev["source"] = it.source
            if it.kind in ("hit", "damage_dealt") and lat is not None:
                ppos = lat["pos"]
                tgt = self.roster.get(it.target) if it.target else None
                if tgt is not None:
                    ev["dist"] = math.hypot(tgt["x"] - ppos[0], tgt["z"] - ppos[1])
                else:
                    alive = [r for r in self.roster.values() if r["alive"]]
                    ev["dist"] = min((math.hypot(r["x"] - ppos[0], r["z"] - ppos[1]) for r in alive), default=50.0)
                sp = math.hypot(*lat["vel"])
                yaw = math.radians(lat["yaw"])
                ev["cover"] = lat["near_cover"]
                ev["moving"] = sp > 1.2
                ev["strafing"] = sp > 1.2 and abs(lat["vel"][0] * math.cos(yaw) + lat["vel"][1] * math.sin(yaw)) / sp > 0.6
            if it.kind == "pickup":
                ev["ptype"] = it.ptype
            self.brain.on_event(ev)
        self.events_by_window.setdefault(self.brain.window_idx, []).extend(
            it.model_dump(exclude_none=True) for it in msg.items)
        return []

    # ---------------------------------------------------------------- tick
    def _tick(self, t: float) -> list[dict]:
        out = []
        res = self.brain.tick(t)
        self._persist_new_windows()
        plan_msg = res.get("plan") or self.pending_plan
        self.pending_plan = None
        orders = res.get("orders")
        if plan_msg is not None:
            self.llm_assignment = {}
            self.llm_window = None
            self.attempts = {}
            self.decided_window = plan_msg["window_id"]
            if orders is None:
                orders = self.brain._orders(t)
            self.next_llm_t = t
        if orders is not None:
            merged, source = self._merge(orders, t)
            if plan_msg is not None:
                out.append(self._plan_message(plan_msg, merged))
            out += self._order_messages(merged, t, source, force=plan_msg is not None)
        if self.llm_ok and t >= self.next_llm_t and self.brain.latest is not None:
            self._submit_llm(t)
            self.next_llm_t = t + self.hub.settings.llm_cadence_s
        return out

    def _merge(self, order_dicts: list[dict], t: float):
        view = self.brain.tactical_view(t)
        merged, used_llm = [], False
        for d in order_dicts:
            tmpl = Order(d["bot_id"], d["action"], tuple(d["target"]), d["role"], d["hold"], d["engage_range"])
            a = self.llm_assignment.get(str(d["bot_id"])) if self.llm_window == self.brain.window_idx else None
            if a is not None and view is not None:
                merged.append(_resolve(a, tmpl, view))
                used_llm = True
            else:
                merged.append(tmpl)
        if used_llm:
            self.brain.mark_llm_orders()
        return merged, ("llm" if used_llm else "template")

    def _plan_message(self, plan_msg: dict, orders: list[Order]) -> dict:
        roles = {str(o.bot_id): o.role for o in orders}
        m = dict(plan_msg)
        m.update({"type": "plan", "roles": roles, "policy_version": self.hub.policy_store.policy.version,
                  "blackboard": {"Strategy": plan_msg["plan_id"], "Roles": roles}})
        return m

    def _client_target(self, bot_id, x: float, z: float) -> list[float]:
        up = self.roster.get(str(bot_id), {}).get("up", self.player_up)
        return [round(v, 3) for v in self.frame.ground_from_brain(x, z, up)]

    def _order_messages(self, orders: list[Order], t: float, source: str, force: bool = False) -> list[dict]:
        s = self.hub.settings
        changed = []
        for o in orders:
            bid = str(o.bot_id)
            last = self.last_sent.get(bid)
            moved = last is None or math.hypot(o.target[0] - last[1][0], o.target[1] - last[1][1]) > s.order_move_threshold_m
            if force or last is None or last[0] != o.action or moved or t - last[2] > s.order_resend_s:
                oid = next(self.order_seq)
                self.orders[oid] = (bid, o)
                if len(self.orders) > 500:
                    for k in list(self.orders)[:250]:
                        self.orders.pop(k, None)
                self.last_sent[bid] = (o.action, o.target, t)
                changed.append((oid, o))
        if not changed:
            return []
        return [{"type": "orders", "window_id": self.brain.window_idx, "source": source,
                 "orders": [{"order_id": oid, "bot_id": str(o.bot_id), "action": o.action, "role": o.role,
                             "target_pos": self._client_target(o.bot_id, *o.target), "hold": o.hold,
                             "engage_range_m": o.engage_range, "ttl_s": ORDER_TTL_S} for oid, o in changed]}]

    # -------------------------------------------------------- order results
    def _order_result(self, msg: OrderResult) -> list[dict]:
        entry = self.orders.get(msg.order_id)
        if entry is None or entry[0] != msg.bot_id:
            return []
        bid, o = entry
        if msg.status == "SUCCESS":
            self.attempts.pop(bid, None)
            return []
        if msg.status == "ALREADY_AT_GOAL" and o.hold:
            return []
        lat = self.brain.latest
        if lat is None:
            return []
        n = self.attempts.get(bid, 0) + 1
        self.attempts[bid] = n
        if msg.status == "ALREADY_AT_GOAL":
            # not a hold order: re-plan toward the player's current position
            alt = Order(o.bot_id, "ATTACK", tuple(lat["pos"]), o.role, False, 8.0)
        else:
            px, pz = lat["pos"]
            dx, dz = o.target[0] - px, o.target[1] - pz
            ang = math.radians(50.0 * ((n + 1) // 2) * (1 if n % 2 else -1))
            ca, sa = math.cos(ang), math.sin(ang)
            r = max(4.0, math.hypot(dx, dz) * (0.85 ** n))
            ux, uz = (dx * ca - dz * sa), (dx * sa + dz * ca)
            m = math.hypot(ux, uz) or 1.0
            view = self.brain.tactical_view(self.last_t)
            from brain.plans import _clamp
            tgt = _clamp(view, px + ux / m * r, pz + uz / m * r)
            alt = Order(o.bot_id, o.action, tgt, o.role, o.hold, o.engage_range)
        self.last_sent.pop(bid, None)
        return self._order_messages([alt], self.last_t, "template", force=True)

    # ---------------------------------------------------------------- LLM
    def _submit_llm(self, t: float) -> None:
        b = self.brain
        view = b.tactical_view(t)
        if view is None:
            return
        tmpl = generate_orders(b.plan, view, PlanState(b.plan))
        if not tmpl:
            return
        lat = b.latest
        alive_hp = [r["hp"] for r in self.roster.values() if r["alive"]]
        label = b.info.get("archetype")
        game_state = {"player_health": lat["hp"], "player_near_cover": bool(lat["near_cover"]),
                      "bot_health": min(alive_hp, default=100), "bot_health_avg": sum(alive_hp) / max(1, len(alive_hp)),
                      "outnumbered": len(alive_hp) < 2, "squad_wiped": not alive_hp,
                      "player_stationary": math.hypot(*lat["vel"]) < 1.0,
                      "player_aggressive": label == "RUSHER", "player_camping": label == "CAMPER",
                      "player_dodging": label in ("FLANKER", "PANICKER")}
        ctx = PromptContext(plan=b.plan, archetype=label, archetype_scores=b.info.get("scores"),
                            signals=self.hub.archetypes.signals(b.session.z_ema) if b.session.z_ema else [],
                            propensity=b.prop, ucb=b.ucb, view=view, template=tmpl,
                            doctrine=matching_doctrine(self.hub.rules, game_state),
                            history=self.hub.history.query(b.x), recent_lines=list(self.recent_broadcasts),
                            tone=TONES[(b.window_idx + len(self.recent_broadcasts)) % len(TONES)],
                            coach_lessons=list(self.hub.session_lessons.get(self.anon_id, ())))
        self.hub.scheduler.submit(LLMRequest(self.match_id, b.window_idx, self._roster_key(), ctx,
                                             engine=self.engine))

    def on_llm_result(self, window_id: int, result, meta: dict) -> list[dict]:
        with self._lock:
            if self.brain is None or window_id != self.brain.window_idx or not result.ok:
                return []
            self.llm_assignment = dict(result.assignment or {})
            self.llm_window = window_id
            out = []
            # a broadcast that repeats a recent one is dropped (the orders still apply)
            if result.broadcast and not any(similar_line(result.broadcast, s) for s in self.recent_broadcasts):
                self.recent_broadcasts.append(result.broadcast)
                out.append({"type": "broadcast", "text": result.broadcast})
            orders = self.brain._orders(self.last_t)
            merged, source = self._merge(orders, self.last_t)
            out += self._order_messages(merged, self.last_t, source, force=True)
            return out

    # ---------------------------------------------------------- persistence
    def _persist_new_windows(self) -> None:
        recs = self.brain.records[self.persisted:]
        if not recs:
            return
        self.hub.storage.add_windows(self.anon_id, recs, self.events_by_window)
        for r in recs:
            self.events_by_window.pop(r["window"], None)
            if not r["idle"]:
                self.hub.history.add(r["x"], r["plan"], r["reward"])
        self.persisted += len(recs)

    def _match_end(self, outcome: str, t: float | None) -> list[dict]:
        if self.brain is None:
            return []
        t_end = float(t) if t is not None else self.last_t
        self.brain.end_match(max(t_end, self.last_t), outcome)
        self._persist_new_windows()
        ps = self.hub.policy_store
        version = ps.snapshot(reason=f"match_end {self.match_id}") if not ps.policy.frozen else ps.policy.version
        self.hub.storage.end_match(self.match_id, outcome, version)
        if self.hub.scheduler and self.llm_ok:
            self.hub.scheduler.unregister(self.match_id)
        self.hub.sessions.pop(self.match_id, None)
        self.hub.counters["matches_ended"] += 1
        n_windows = len(self.brain.records)
        used = sum(1 for r in self.brain.records if r.get("used_for_update"))
        recs = list(self.brain.records)
        eng = self.engine or (self.hub.scheduler.engine if self.hub.scheduler else None)
        if outcome != "abort" and self.llm_ok and eng is not None and recs:
            import threading
            facts = {
                "outcome": outcome,
                "duration_s": round(max(t_end, self.last_t), 1),
                "windows": n_windows,
                "last_plan": recs[-1].get("plan", ""),
                "avg_reward": round(sum(float(r.get("reward", 0.0)) for r in recs) / len(recs), 2),
                "prior_lessons": "; ".join(self.hub.session_lessons.get(self.anon_id, ()))[:180],
            }
            threading.Thread(
                target=_run_post_match_coach,
                args=(self.hub, self.anon_id, eng, facts, getattr(self, "push", None)),
                daemon=True,
            ).start()
        mid = self.match_id
        self.brain = None
        self.match_id = None
        return [{"type": "match_summary", "match_id": mid.split(":", 1)[-1], "windows": n_windows,
                 "windows_used_for_update": used, "policy_version": version}]

    def close(self, outcome: str = "abort") -> None:
        with self._lock:
            if self.brain is not None:
                self._match_end(outcome, None)
            self.drop_engine()

    def drop_engine(self) -> None:
        """Forget the player's engine (and with it their key)."""
        eng, self.engine = self.engine, None
        client = getattr(eng, "_client", None)
        if client is not None:
            try:
                client.close()
            except Exception:  # noqa: BLE001 - closing an HTTP client must never break shutdown
                pass


def _run_post_match_coach(hub: Hub, anon_id: str | None, eng, facts: dict, push) -> None:
    """Ask the Commander LLM for one short lesson after match end and carry it into the session."""
    from brain.llm.commander import coach_prompt, parse_coach_lesson
    sys_p, usr_p, schema = coach_prompt(facts)
    eng_lock = getattr(eng, "_lock", None)
    try:
        if eng_lock is not None:
            with eng_lock:
                raw = eng.chat(sys_p, usr_p, schema)
        else:
            raw = eng.chat(sys_p, usr_p, schema)
    except Exception:  # noqa: BLE001 - post-round coaching must never break teardown
        return
    lesson = parse_coach_lesson(raw)
    if not lesson:
        return
    lessons = hub.session_lessons.setdefault(anon_id, [])
    if not lessons or lessons[-1] != lesson:
        lessons.append(lesson)
        if len(lessons) > 3:
            del lessons[:-3]
    if push is not None:
        try:
            push([{"type": "coach_note", "lesson": lesson, "outcome": facts.get("outcome", "")}])
        except Exception:  # noqa: BLE001 - socket may already be closed
            pass
