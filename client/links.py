# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-7213ae5a4bb9f22a0be7
"""Brain links: where the bots' plan and orders come from.

Both links are driven the same way as sim/engine.py::run_match drives MatchBrain:
    pre_step(sim)          before GameSim.step (brain tick: new plan, refreshed orders)
    post_step(sim, events) after GameSim.step (events, 10 Hz state samples)
so the bots behave exactly as they did in the simulation experiments.
"""
from __future__ import annotations

import os
import time
from dataclasses import dataclass, field

from client import messages as msgs
from client.chatter import Chatter
from sim.game import SAMPLE_EVERY

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DESKTOP_POLICY_DIR = os.path.join(ROOT, "data", "policies", "desktop")
BOOTSTRAP_POLICY = os.path.join(ROOT, "data", "policies", "policy_v001")
EVENTS_EVERY = 5          # steps between event batches (4 per second), as in tools/sim_client.py


@dataclass
class LinkStatus:
    mode: str
    connected: bool = True
    detail: str = ""
    plan_id: str | None = None
    archetype: str | None = None
    scores: dict | None = None
    signals: list = field(default_factory=list)
    rationale: str = ""
    propensity: float | None = None
    policy_version: int | None = None
    order_source: str = "template"
    broadcast: str = ""
    broadcast_t: float = -99.0
    window_id: int = 0
    plan_history: list = field(default_factory=list)      # (t, plan_id, archetype label)
    summary: dict | None = None
    llm: bool = False
    roles: dict = field(default_factory=dict)             # bot id (str) -> role
    actions: dict = field(default_factory=dict)           # bot id (str) -> action
    chatter: Chatter = field(default_factory=Chatter)     # callouts while no language model writes them

    def new_match(self) -> None:
        self.plan_id = self.archetype = self.scores = self.propensity = None
        self.signals, self.plan_history, self.roles, self.actions = [], [], {}, {}
        self.rationale, self.broadcast, self.broadcast_t, self.summary = "", "", -99.0, None


def apply_plan(sim, status: LinkStatus, plan: dict) -> None:
    sim.plan_params = {"aim_noise": plan["aim_noise"], "fire_mult": plan["fire_mult"], "lead": plan["lead"]}
    a = plan.get("archetype") or {}
    status.plan_id = plan.get("plan_id")
    status.archetype = a.get("label")
    status.scores = a.get("scores")
    status.signals = list(a.get("signals") or [])
    status.rationale = plan.get("rationale", "")
    status.propensity = plan.get("propensity")
    status.window_id = plan.get("window_id", status.window_id)
    if plan.get("policy_version") is not None:
        status.policy_version = plan["policy_version"]
    if plan.get("roles"):
        status.roles = {str(k): v for k, v in plan["roles"].items()}
    status.plan_history.append((round(sim.t, 1), status.plan_id, status.archetype))
    # No language model writing callouts (or it has been quiet for a while): the commander still talks.
    if not status.llm or sim.t - status.broadcast_t > 30.0:
        status.broadcast, status.broadcast_t = status.chatter.line(status.plan_id, status.archetype), sim.t


def _note_orders(status: LinkStatus, orders: list[dict]) -> None:
    for o in orders:
        bid = str(o["bot_id"])
        status.actions[bid] = o.get("action")
        if o.get("role"):
            status.roles[bid] = o["role"]


class OfflineLink:
    """MatchBrain + LinUCB in this process. The policy persists in data/policies/desktop/."""

    mode = "offline"

    def __init__(self, window_s: float = 20.0, learn: bool = True, persist: bool = True,
                 policy_dir: str = DESKTOP_POLICY_DIR, bootstrap: str = BOOTSTRAP_POLICY, seed: int | None = None):
        from brain.archetypes import ArchetypeModel
        from brain.features import FeatureStats
        from brain.match_brain import SessionState
        self.stats = FeatureStats.load()
        self.arch = ArchetypeModel.load()
        self.window_s, self.learn, self.persist, self.policy_dir = window_s, learn, persist, policy_dir
        self.policy, self.source = self._load_policy(policy_dir, bootstrap, seed)
        self.session = SessionState()          # one player across levels, like a simulated career session
        self.brain = None
        self.active = True                     # False: shadow mode, decisions are tracked but not applied
        self.last_plan: dict | None = None
        self.status = LinkStatus("offline", connected=True, policy_version=self.policy.version,
                                 detail=f"in-process brain; policy {self.source}")

    @staticmethod
    def _load_policy(policy_dir: str, bootstrap: str, seed: int | None):
        from brain.policy.linucb import LinUCBPolicy
        rng_seed = seed if seed is not None else int(time.time() * 1000) & 0x7FFFFFFF
        latest = os.path.join(policy_dir, "latest")
        for prefix, name in ((latest, "desktop/latest"), (bootstrap, os.path.basename(bootstrap))):
            if prefix and os.path.exists(prefix + ".npz"):
                return LinUCBPolicy.load(prefix, seed=rng_seed), name
        from brain.features import CONTEXT_DIM
        from brain.plans import PLAN_NAMES
        from brain.archetypes import ArchetypeModel
        from brain.priors import designer_theta_prior
        return (LinUCBPolicy(PLAN_NAMES, CONTEXT_DIM, theta_prior=designer_theta_prior(ArchetypeModel.load()),
                             seed=rng_seed), "designer priors")

    # -------------------------------------------------------------- match
    def start_match(self, sim, match_id: str) -> None:
        from brain.match_brain import BrainConfig, MatchBrain
        cfg = BrainConfig(window_s=self.window_s, learn=self.learn)
        self.brain = MatchBrain(self.policy, self.stats, self.arch, cfg, self.session, match_id=match_id,
                                meta={"role": "desktop"})
        self.status.new_match()
        res = self.brain.start_match(0.0, sim.level, sim.round_duration, sim.grid.cover_points, sim.contested)
        self.brain.on_state(sim.state_sample())
        self.brain.set_pickups(sim.pickups())
        self._apply(sim, res)

    def pre_step(self, sim) -> None:
        if self.brain is not None:
            self._apply(sim, self.brain.tick(sim.t))

    def post_step(self, sim, events: list[dict]) -> None:
        if self.brain is None:
            return
        for ev in events:
            self.brain.on_event(ev)
        if sim.step_i % SAMPLE_EVERY == 0:
            self.brain.on_state(sim.state_sample())
            self.brain.set_pickups(sim.pickups())

    def _apply(self, sim, res: dict) -> None:
        if "plan" in res:
            self.last_plan = res["plan"]
            if self.active:
                apply_plan(sim, self.status, res["plan"])
        if "orders" in res and self.active:
            sim.apply_orders(res["orders"])
            _note_orders(self.status, res["orders"])

    def activate(self, sim) -> None:
        """Take over from the server (shadow -> active): current plan now, fresh orders next tick."""
        self.active = True
        if self.brain is not None:
            if self.last_plan is not None:
                apply_plan(sim, self.status, self.last_plan)
            self.brain.next_order_t = sim.t

    def end_match(self, sim, outcome: str | None = None) -> list[dict]:
        if self.brain is None:
            return []
        self.brain.end_match(sim.t, outcome or sim.outcome or "abort")
        recs = self.brain.records
        used = sum(1 for r in recs if r.get("used_for_update"))
        if self.learn and self.persist and used:
            self.policy.version += 1
            self.policy.save(os.path.join(self.policy_dir, "latest"),
                             meta={"source": self.source, "reason": "desktop match", "match_id": self.brain.match_id})
        self.status.policy_version = self.policy.version
        self.status.summary = {"windows": len(recs), "windows_used_for_update": used,
                               "policy_version": self.policy.version}
        self.brain = None
        return recs

    def idle(self, sim) -> None:
        pass

    def close(self) -> None:
        pass


class TemplateLink:
    """Pure-Python local bots (no numpy, nothing recorded): a random counter plan per window with
    the plan's template orders. Used by the browser build when the player declines consent, and
    as its fallback while the server is unreachable. In simulation, random plan choice scored
    0.74-0.75 match flow against 0.75-0.77 for the learned policy with BFS movement."""

    mode = "local"

    def __init__(self, window_s: float = 20.0, seed: int | None = None):
        import random
        self.window_s = window_s
        self.rng = random.Random(seed)
        self.active = True
        self.status = LinkStatus("local", connected=True, detail="local bots; nothing is sent or stored")
        self.plan = None

    def _choose(self, sim) -> None:
        from brain.plans import PLAN_NAMES, PLANS, PlanState
        self.plan = self.rng.choice(PLAN_NAMES)
        self.plan_state = PlanState(self.plan)
        self.window_t0 = sim.t
        self.next_order_t = sim.t
        spec = PLANS[self.plan]
        self.last_plan = {"plan_id": self.plan, "aim_noise": spec.aim_noise, "fire_mult": spec.fire_mult,
                          "lead": spec.lead, "rationale": spec.rationale, "propensity": 1.0 / len(PLAN_NAMES),
                          "archetype": {"label": None}, "window_id": self.window_idx}
        if self.active:
            apply_plan(sim, self.status, self.last_plan)
        self.window_idx += 1

    def start_match(self, sim, match_id: str) -> None:
        from brain.plans import CoverIndex
        self.cover = CoverIndex(sim.grid.cover_points)
        self.window_idx = 0
        self.status.new_match()
        self._choose(sim)

    def activate(self, sim) -> None:
        self.active = True
        if self.plan is not None:
            apply_plan(sim, self.status, self.last_plan)
            self.next_order_t = sim.t

    def pre_step(self, sim) -> None:
        from brain.plans import TacticalView, generate_orders
        if self.plan is None:
            return
        if sim.t - self.window_t0 >= self.window_s:
            self._choose(sim)
        if self.active and sim.t >= self.next_order_t:
            s = sim.state_sample()
            bots = [{"id": b[0], "x": b[1], "z": b[2], "hp": b[3], "alive": b[4]} for b in s["bots"]]
            view = TacticalView(t=sim.t, player_pos=s["pos"], player_vel=s["vel"], player_hp=s["hp"], bots=bots,
                                cover=self.cover, pickups=sim.pickups(), contested=sim.contested,
                                world_size=(800.0, 600.0), world_bounds=None)
            orders = [o.as_dict() for o in generate_orders(self.plan, view, self.plan_state)]
            sim.apply_orders(orders)
            _note_orders(self.status, orders)
            self.next_order_t = sim.t + 2.0

    def post_step(self, sim, events) -> None:
        pass

    def end_match(self, sim, outcome=None) -> list:
        self.status.summary = {"note": "local bots: nothing was sent or stored"}
        self.plan = None
        return []

    def idle(self, sim) -> None:
        pass

    def close(self) -> None:
        pass


class ServerLink:
    """The brain server commands the bots (protocol v1). A shadow OfflineLink follows the same
    match and takes over while the connection is down, so bots never freeze."""

    mode = "server"

    def __init__(self, url: str, role: str = "desktop", api_key: str | None = None, token: str | None = None,
                 window_s: float = 20.0, transport_factory=None, client_version: str = "desktop-1",
                 headers: dict | None = None, fallback: bool = True, max_cover: int = 4000,
                 llm: dict | None = None):
        """llm: the player's own model for the server to use, {"preset", "model", "api_key"}."""
        self.max_cover = max_cover
        hello = msgs.hello(role, client_version, api_key=api_key, token=token, llm=llm)
        if transport_factory is None:
            from client.transport import WsTransport
            self.transport = WsTransport(url, hello, headers=headers)
        else:
            self.transport = transport_factory(url, hello)
        self.url, self.role = url, role
        self.status = LinkStatus("server", connected=False, detail=f"connecting to {url}")
        # Local fallback while the connection is down: the full brain (needs numpy) on the desktop,
        # pure-Python template bots in the browser build.
        self.shadow = (OfflineLink(window_s=window_s, learn=False, persist=False) if fallback
                       else TemplateLink(window_s=window_s))
        self.shadow.active = False
        self.sim = None
        self.match_id: str | None = None
        self.base_match_id: str | None = None
        self.match_conn = -1          # transport.connects value when match_start was sent
        self.welcomed_conn = -1       # transport.connects value of the last welcome processed
        self.acked = False
        self.restarts = 0
        self.seq = 0
        self.pending: list[dict] = []
        self.transport.start()

    # -------------------------------------------------------------- helpers
    def _ready(self) -> bool:
        """Connected and the welcome for this connection has been handled."""
        return self.transport.connected and self.welcomed_conn == self.transport.connects

    def _live(self) -> bool:
        """The current match was started (or resumed) on the current connection."""
        return self.transport.connected and self.match_conn == self.transport.connects

    def _send_match_start(self, sim) -> None:
        if self.transport.send(msgs.match_start(sim, self.match_id, max_cover=self.max_cover)):
            self.match_conn = self.transport.connects
            self.acked = False

    def _fallback(self, sim, on: bool) -> None:
        if on and not self.shadow.active:
            self._own_status = self.shadow.status
            self.shadow.status = self.status         # the HUD shows the fallback's plan and orders
            self.shadow.activate(sim)
            self.status.order_source = "local fallback"
        elif not on and self.shadow.active:
            self.shadow.active = False
            self.shadow.status = getattr(self, "_own_status", self.shadow.status)

    def _drain(self, sim) -> None:
        for m in self.transport.poll():
            self._on_message(sim, m)
        self.status.connected = self.transport.connected
        if self.transport.fatal:
            self.status.detail = f"rejected by server ({self.transport.error}); local brain in control"
        if sim is not None and self.match_id and not self._live():
            self._fallback(sim, True)

    def _on_message(self, sim, m: dict) -> None:
        t = m.get("type")
        st = self.status
        if t == "welcome":
            self.welcomed_conn = self.transport.connects
            st.policy_version = m.get("policy_version")
            st.llm = bool(m.get("llm"))
            st.detail = f"connected, session {str(m.get('session_id', ''))[:12]}"
            if m.get("llm_error"):
                st.detail += f"; your model was not used: {str(m['llm_error'])[:80]}"
            if self.match_id and sim is not None and not sim.outcome:
                if m.get("resumed") and self.match_conn >= 0:
                    self.match_conn = self.transport.connects       # the server kept this match
                    self._fallback(sim, False)
                else:
                    if self.match_conn >= 0:                        # the server lost it: start again
                        self.restarts += 1
                        self.match_id = f"{self.base_match_id}-r{self.restarts}"
                    self._send_match_start(sim)
        elif t == "_disconnected":
            st.detail = "connection lost; local brain in control"
        elif t == "match_ack":
            if m.get("match_id") == self.match_id:
                self.acked = True
                st.llm = bool(m.get("llm"))
                if m.get("policy_version") is not None:
                    st.policy_version = m["policy_version"]
                if sim is not None:
                    self._fallback(sim, False)
        elif t == "plan":
            if self.acked and sim is not None and not self.shadow.active:
                apply_plan(sim, st, m)
        elif t == "orders":
            if self.acked and sim is not None and not self.shadow.active:
                for o in m.get("orders", []):
                    order = msgs.bot_order(o)
                    for b in sim.bots:
                        if str(b.id) == str(o["bot_id"]):
                            b.order = order
                _note_orders(st, m.get("orders", []))
                st.order_source = m.get("source", "template")
        elif t == "broadcast":
            st.broadcast = str(m.get("text", ""))[:200]
            st.broadcast_t = sim.t if sim is not None else 0.0
        elif t == "match_summary":
            st.summary = m
            if m.get("policy_version") is not None:
                st.policy_version = m["policy_version"]
        elif t == "error":
            st.detail = f"server error {m.get('code')}: {m.get('message', '')}"[:120]

    # ---------------------------------------------------------------- match
    def start_match(self, sim, match_id: str) -> None:
        self._drain(None)             # leftovers from the last match, pending welcome
        self.sim = sim
        self.match_id = self.base_match_id = match_id
        self.restarts, self.seq, self.pending = 0, 0, []
        self.match_conn = -1
        self.acked = False
        self.status.new_match()
        self.shadow.start_match(sim, match_id)
        self.shadow.active = False
        if self._ready():
            self._send_match_start(sim)
        if not self._live():
            self._fallback(sim, True)

    def pre_step(self, sim) -> None:
        self._drain(sim)
        self.shadow.pre_step(sim)

    def post_step(self, sim, events: list[dict]) -> None:
        self.shadow.post_step(sim, events)
        for ev in events:
            it = msgs.event_item(ev)
            if it:
                self.pending.append(it)
        if len(self.pending) > msgs.MAX_EVENTS:
            self.pending = self.pending[-msgs.MAX_EVENTS:]
        if not self._live():
            return
        if sim.step_i % EVENTS_EVERY == 0 and self.pending:
            self.seq += 1
            self.transport.send({"type": "events", "seq": self.seq, "items": self.pending[:msgs.MAX_EVENTS]})
            self.pending = []
        if sim.step_i % SAMPLE_EVERY == 0:
            self.transport.send(msgs.state(sim))

    def end_match(self, sim, outcome: str | None = None) -> list[dict]:
        pv = self.status.policy_version
        recs = self.shadow.end_match(sim, outcome)
        self.status.policy_version = pv              # keep the server's policy version on screen
        if self._live():
            if self.pending:
                self.seq += 1
                self.transport.send({"type": "events", "seq": self.seq, "items": self.pending[:msgs.MAX_EVENTS]})
            self.transport.send(msgs.state(sim))
            self.transport.send(msgs.match_end(sim, outcome))
        else:
            self.status.summary = {"note": "match not reported: server unreachable"}
        self.pending = []
        self.match_id = None
        self.match_conn = -1
        self.acked = False
        if self.shadow.active:
            self.shadow.active = False
            self.shadow.status = getattr(self, "_own_status", self.shadow.status)
        return recs

    def idle(self, sim) -> None:
        """Between matches: keep reading (match_summary, broadcasts, reconnects)."""
        self._drain(None)

    def close(self) -> None:
        self.transport.close()
