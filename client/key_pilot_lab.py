# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-ea7ed514afdfbe962d51
"""Experimental key pilot for the architecture comparison (tools/experiments/arch_compare.py).

The game itself still uses client/key_pilot.py; nothing here changes how the game plays. LabKeyPilot
plays a fighter with the same prompt, grammar, streaming and executor as KeyPilot and adds the
switches the three proposals need, so they can be compared on the same seeds:

  gap         what moves the fighter when the model's keys run out:
              "standin" the built-in playbook after 0.3 s (the current game: the base line)
              "hold"    nothing: the fighter stands still until the model answers
              "glide"   the model's own last move for up to 1 s while there is room, then stand still
  parity      fair perception: a view cone, hearing only an enemy who just fired, the bullet warning
              only for shooters the fighter can see, aim hints with an error that grows with how fast
              the target crosses the view (panel N5)
  floor_s     reaction floor: no shot at an enemy until this long after it came into view (O11)
  delay_lead  aim hints lead by the expected answer delay as well as the bullet flight (Godot's lead)
  in_flight   requests in flight at once, staggered (for slow cloud models; local models queue anyway)
  cache       client/answer_cache.AnswerCache: the user's per-model answer base, served while the
              live answer is on its way and checked against it

Every step is counted by what drove it (live model keys, cache, glide, idle, playbook) and every
answer is logged (situation, keys, latencies, age of the situation when its keys ran).
"""
from __future__ import annotations

import math
import queue
import random
import time
from collections import Counter
from dataclasses import dataclass, field

from client.key_pilot import (DT, KEYS, MAX_PRESSES, STANDIN_AFTER_S, URGENT_GAP_S, KeyExecutor, KeyWorker,
                              _bearing, _free, _lead_point, aim_hint, aim_keys, few_shot_messages)
from client.pilot import _manage_weapons, compass
from sim.inputs import PlayerInput

SOURCES = ("live", "cache", "glide", "idle", "playbook")


@dataclass
class LabOptions:
    arm: str = "base"
    gap: str = "standin"              # standin | hold | glide
    parity: bool = False
    fov_deg: float = 120.0
    hear_s: float = 1.0
    hint_noise: bool = False
    floor_s: float | None = None      # e.g. 0.22
    delay_lead: bool = False
    in_flight: int = 1
    cache: object | None = None       # AnswerCache
    log_situations: bool = True
    min_gap_s: float = 0.0            # provider rate limit: at least this long between requests (60 / RPM)
    events: bool = False              # ask at once when an enemy comes into view (damage and respawn always do)
    bucket: bool = False              # rate budget: a token bucket at the provider's rate, one token kept for events,
                                      # doubling back-off after an HTTP 429
    cache_after_s: float = 0.0        # out of keys this long before a cached answer may play (hybrid: 0.4)
    extra: dict = field(default_factory=dict)


ARMS = {
    # the game as it is: playbook stand-in, full-information situation
    "base": dict(gap="standin"),
    # the panel's plan: no playbook, fair perception + reaction floor, honest logging
    "panel": dict(gap="hold", parity=True, hint_noise=True, floor_s=0.22),
    # Kiro's LLM-only low-latency plan: the panel's fairness + glide, delay lead, staggered requests
    "mine": dict(gap="glide", parity=True, hint_noise=True, floor_s=0.22, delay_lead=True, in_flight=-1),
    # the user's plan: Kiro's plan + a per-model answer base served while the live answer is on its way
    "user": dict(gap="glide", parity=True, hint_noise=True, floor_s=0.22, delay_lead=True, in_flight=-1),
    # the user's plan, improved after run r2: the base is built in batches, searched by nearest
    # neighbours, and serves only the first action (client/answer_cache.KnnCache)
    "user2": dict(gap="glide", parity=True, hint_noise=True, floor_s=0.22, delay_lead=True, in_flight=-1),
    # the three mixed where each failed (run r3): live answer first; out of keys, the model's own last
    # move for 0.4 s, then a cached first action only for situation types whose shadow checks agree,
    # then stand still; requests on a rate budget, spent first on events; fair perception for all
    "hybrid": dict(gap="hybrid", parity=True, hint_noise=True, floor_s=0.22, delay_lead=True, in_flight=-1,
                   events=True, bucket=True, cache_after_s=0.4),
}
CACHE_ARMS = ("user", "user2", "hybrid")


def options_for(arm: str, remote: bool, cache=None) -> LabOptions:
    o = dict(ARMS[arm])
    if o.get("in_flight") == -1:
        o["in_flight"] = 3 if remote else 1      # a local model has one GPU queue: more in flight only waits
    return LabOptions(arm=arm, cache=cache if arm in CACHE_ARMS else None, **o)


class _Proj:
    """A body moved forward in time (for the delay lead); same fields _bearing reads."""
    __slots__ = ("x", "z", "yaw")

    def __init__(self, x, z, yaw):
        self.x, self.z, self.yaw = x, z, yaw


def situation_lab(view, t: float, memory: dict, dealt: list, taken: list, o: LabOptions, last_shot: dict,
                  lead_s: float, rng: random.Random):
    """The key-mode situation (same wording as client.key_pilot.situation) with the lab switches.
    Returns (text, features for the cache key, aim keys toward the enemy that matters, visible ids)."""
    m, me, p = view.match, view.fighter, view.player
    w = p.weapons[p.active_weapon_idx] if p.weapons else None
    if w is None:
        gun, ammo = "no weapon", 0
    elif hasattr(w, "current_ammo"):
        gun, ammo = f"{getattr(w, 'name', 'gun').lower()} {w.current_ammo}/{w.total_ammo}", w.current_ammo + w.total_ammo
    else:
        gun, ammo = f"{getattr(w, 'name', 'melee').lower()} (melee, hit within 1.7m)", 0
    extra = []
    near_cover = bool(view.grid.near_cover(p.x, p.z))
    if near_cover:
        extra.append("near cover")
    if p.crouching:
        extra.append("crouched")
    extra.append("parry ready" if p.parry_cooldown <= 0 else "parry recharging")
    lines = [f"you hp {int(p.health)}, {gun}, " + ", ".join(extra)]
    free_ahead = _free(view.grid, p.x, p.z, p.yaw)
    lines.append(f"free: ahead {free_ahead}m, left {_free(view.grid, p.x, p.z, p.yaw - 90)}m, "
                 f"right {_free(view.grid, p.x, p.z, p.yaw + 90)}m, back {_free(view.grid, p.x, p.z, p.yaw + 180)}m")
    feats = {"hp": int(p.health), "ammo": ammo, "free_ahead": free_ahead, "enemy": "unknown", "rel": None,
             "dist": None, "aiming": False, "incoming": False, "health_pick": False}
    hint_keys: list[str] = []
    visible_ids = set()
    me_proj = _Proj(p.x + getattr(p, "vx", 0.0) * lead_s, p.z + getattr(p, "vz", 0.0) * lead_s, p.yaw) \
        if o.delay_lead else p
    enemies = sorted([f for f in m.fighters if f.team != me.team],
                     key=lambda f: math.hypot(f.body.x - p.x, f.body.z - p.z))
    for i, e in enumerate(enemies[:2]):
        b = e.body
        if not e.alive:
            lines.append(f"enemy {e.name}: down")
            if i == 0:
                feats["enemy"] = "down"
            continue
        d = math.hypot(b.x - p.x, b.z - p.z)
        rel_true, _ = _bearing(p, b.x, b.z)
        seen = d < 110 and view.grid.los(p.x, p.z, b.x, b.z)
        if seen and o.parity:
            seen = d < 4.0 or abs(rel_true) <= o.fov_deg / 2.0
        if seen:
            visible_ids.add(e.id)
            ax, az = _lead_point(p, b, w)
            if o.delay_lead:
                ax += getattr(b, "vx", 0.0) * lead_s
                az += getattr(b, "vz", 0.0) * lead_s
            rel, _turn = _bearing(me_proj, ax, az)
            if o.hint_noise:
                # how fast the target crosses the view (deg/s): a person's aim error grows with it
                vx, vz = getattr(b, "vx", 0.0) - getattr(p, "vx", 0.0), getattr(b, "vz", 0.0) - getattr(p, "vz", 0.0)
                ux, uz = (b.x - p.x) / max(d, 1e-6), (b.z - p.z) / max(d, 1e-6)
                cross = abs(vx * uz - vz * ux)
                omega = math.degrees(cross / max(d, 1.0))
                rel += rng.gauss(0.0, 1.5 + 0.04 * omega)
            turn = aim_hint(rel)
            to_me = math.degrees(math.atan2(p.x - b.x, -(p.z - b.z)))
            aiming = abs(((to_me - b.yaw + 540.0) % 360.0) - 180.0) < 12.0
            state = ", crouched" if b.crouching else ""
            lines.append(f"enemy {e.name}: {turn} ({rel:+.0f}) {d:.0f}m, visible, hp {int(round(b.health, -1))}"
                         f"{state}{', aiming at you' if aiming else ''}")
            if i == 0:
                feats.update(enemy="visible", rel=rel, dist=d, aiming=aiming)
                hint_keys = aim_keys(rel)[:MAX_PRESSES]
        elif e.id in memory:
            mx, mz, ts = memory[e.id]
            rel, turn = _bearing(p, mx, mz)
            dm = math.hypot(mx - p.x, mz - p.z)
            lines.append(f"enemy {e.name}: not visible, last seen {turn} {dm:.0f}m {t - ts:.0f}s ago")
            if i == 0:
                feats.update(enemy="last_seen", rel=rel, dist=dm)
                hint_keys = aim_keys(rel)[:MAX_PRESSES]
        else:
            heard = d < 30 and (not o.parity or t - last_shot.get(e.id, -99.0) <= o.hear_s)
            if heard:
                lines.append(f"enemy {e.name}: not visible, heard to the {compass(b.x - p.x, b.z - p.z)}")
                if i == 0:
                    feats["enemy"] = "heard"
            else:
                lines.append(f"enemy {e.name}: position unknown")
    inc = _incoming_lab(view, me, visible_ids if o.parity else None)
    if inc is not None:
        lines.append(f"bullet incoming from {inc}")
        feats["incoming"] = True
    pk = sorted(view.pickups(), key=lambda k: math.hypot(k[1] - p.x, k[2] - p.z))[:2]
    if pk:
        lines.append("pickups: " + ", ".join(f"{k} {_bearing(p, x, z)[1]} {math.hypot(x - p.x, z - p.z):.0f}m"
                                             for k, x, z in pk))
        feats["health_pick"] = any(k == "health" for k, _x, _z in pk)
    lines.append(f"last 2s: dealt {sum(a for _, a in dealt):.0f}, took {sum(a for _, a in taken):.0f}")
    return "\n".join(lines), feats, hint_keys, visible_ids


def _incoming_lab(view, me, shooters_seen):
    """client.key_pilot._incoming; with parity only bullets from shooters the fighter can see."""
    p = me.body
    for bl in view.match.bullets:
        if bl.team == me.team or (shooters_seen is not None and bl.owner not in shooters_seen):
            continue
        rx, rz = p.x - bl.x, p.z - bl.z
        vv = bl.vx * bl.vx + bl.vz * bl.vz
        if vv < 1e-6:
            continue
        tc = (rx * bl.vx + rz * bl.vz) / vv
        if 0 < tc < 0.5:
            cx, cz = bl.x + bl.vx * tc - p.x, bl.z + bl.vz * tc - p.z
            if math.hypot(cx, cz) < 1.2:
                rel, _aim = _bearing(p, bl.x, bl.z)
                return "ahead" if abs(rel) < 45 else ("the right" if rel > 0 else "the left") if abs(rel) < 135 \
                    else "behind"
    return None


class LabKeyPilot:
    """One fighter driven by a model's key presses, with the lab switches (see the module docstring)."""

    def __init__(self, engine, opts: LabOptions, name: str = "AI", seed: int = 1, zone=(400.0, 300.0),
                 zone_radius: float = 70.0):
        self.name, self.o = name, opts
        self.rng = random.Random(seed * 7 + 3)
        n = max(1, int(opts.in_flight))
        self.workers = [KeyWorker(engine) for _ in range(n)]
        self.worker = self.workers[0]                    # for tools that look at .worker
        self.exec = KeyExecutor()
        self.tactic, self.reason, self.say, self.say_t, self.source = "KEYS", "", "", -99.0, "llm"
        self.history: list = []
        self.memory: dict = {}
        self.dealt: list = []
        self.taken: list = []
        self.urgent = False
        self.ema_first = 0.4
        self.ema_total = 0.6
        self.sent_t = -99.0
        self.last_send_wall = 0.0
        self.seq = 0                                     # requests sent (global over the workers)
        self.cur_seq = -1                                # the answer whose keys the executor holds
        self.worker_seq: dict[int, tuple] = {}           # worker index -> (seq, worker answer id)
        self.answers: dict[int, dict] = {}               # seq -> log record
        self.log: list[dict] = []
        self.steps = Counter()
        self.exec_from = "live"                          # what filled the executor: live | cache
        self.idle_since: float | None = None
        self.last_move = (0.0, 0.0)
        self.visible_since: dict = {}
        self.last_shot: dict = {}
        self.floor_until = -1.0
        self.floor_blocked = 0
        self.reactions: list[float] = []                 # enemy came into view -> first shot, seconds
        self._react_pending: dict = {}
        self.ages: list[float] = []                      # age of the situation behind each live key press
        self.cache_served = self.cache_missed = 0
        self.tokens, self.tok_t = 3.0, time.perf_counter()     # rate budget (bucket option)
        self.backoff_s, self.backoff_until, self.err_seen = 0.0, 0.0, 0
        self.sends = Counter()                           # why each request went out: event | routine
        self.standin = None
        if opts.gap == "standin":
            from client.pilot import Pilot
            self.standin = Pilot(None, seed=seed, name=name, zone=zone, zone_radius=zone_radius)
        self.workers[0].warm_up()

    # ------------------------------------------------------------ helpers
    @property
    def busy(self) -> bool:
        return any(w.busy for w in self.workers)

    def on_respawn(self) -> None:
        self.exec.clear()
        self.urgent = True
        self.visible_since.clear()
        if self.standin is not None:
            self.standin.on_respawn()

    def close(self) -> None:
        for w in self.workers:
            w.close()

    def _lead_s(self) -> float:
        return min(0.8, self.ema_first + 0.15) if self.o.delay_lead else 0.0

    def _situation(self, view, t):
        return situation_lab(view, t, self.memory, self.dealt, self.taken, self.o, self.last_shot,
                             self._lead_s(), self.rng)

    def _send(self, wi: int, view, t: float) -> None:
        text, feats, hint, _vis = self._situation(view, t)
        w = self.workers[wi]
        if not w.submit(few_shot_messages(text)):
            return
        self.seq += 1
        self.worker_seq[wi] = (self.seq, w.answer_id + 1)
        rec = {"seq": self.seq, "sent_t": round(t, 3), "sent_wall": time.perf_counter(), "keys": [],
               "first_s": None, "total_s": None, "worker": wi, "feats": feats, "hint": hint}
        if self.o.log_situations:
            rec["situation"] = text
        if self.o.cache is not None:
            rec["cache_key"] = self.o.cache.key(feats)
            if hasattr(self.o.cache, "predict"):         # shadow check: what the cache would have said
                rec["shadow"] = self.o.cache.predict(rec["cache_key"])
        rec["why"] = "event" if self.urgent else "routine"
        self.sends[rec["why"]] += 1
        self.answers[self.seq] = rec
        self.sent_t, self.urgent = t, False
        self.last_send_wall = time.perf_counter()
        if self.o.bucket:
            self.tokens -= 1.0

    def _drain(self, t: float) -> None:
        for wi, w in enumerate(self.workers):
            seq, aid = self.worker_seq.get(wi, (None, None))
            done = not w.busy            # read before draining: every key of a finished answer is queued by now
            while True:
                try:
                    _k, a, key, chord = w.out.get_nowait()
                except queue.Empty:
                    break
                if seq is None or a != aid:
                    continue
                rec = self.answers.get(seq)
                if rec is not None:
                    if rec["first_s"] is None:
                        rec["first_s"] = round(time.perf_counter() - rec["sent_wall"], 4)
                        rec["first_t"] = round(t, 3)
                    rec["keys"].append(("+" if chord else "") + key)
                if seq < self.cur_seq:
                    continue                                   # an older answer than the one playing
                if seq > self.cur_seq or self.exec_from != "live":
                    self.cur_seq = seq
                    self.exec_from = "live"
                    self.exec.answer_id = -1                   # force push() to replace the queue
                self.exec.push(seq, key, chord)
                self.history.append((round(t, 1), key, "llm"))
            if seq is not None and done and seq in self.answers and self.answers[seq]["total_s"] is None:
                rec = self.answers[seq]
                rec["total_s"] = round(time.perf_counter() - rec["sent_wall"], 4)
                rec["done_t"] = round(t, 3)
                self._finish_answer(rec)
                self.worker_seq.pop(wi, None)
        del self.history[:-400]

    def _finish_answer(self, rec: dict) -> None:
        if rec["first_s"] is not None:
            self.ema_first = 0.7 * self.ema_first + 0.3 * rec["first_s"]
            self.ema_total = 0.7 * self.ema_total + 0.3 * rec["total_s"]
        if rec["keys"]:
            self.backoff_s = 0.0                          # an answer came through: no more back-off
        if self.o.cache is not None and rec["keys"]:
            if hasattr(self.o.cache, "shadow"):
                rec["shadow_agree"] = self.o.cache.shadow(rec["cache_key"], rec.get("shadow"), rec["keys"])
            rec["cache_check"] = self.o.cache.observe(rec["cache_key"], rec["keys"], rec["hint"])
        rec.pop("sent_wall", None)
        self.log.append(rec)

    # --------------------------------------------------------------- loop
    def act(self, view, t: float, dt: float) -> PlayerInput:
        m, me, p = view.match, view.fighter, view.player
        for f in m.fighters:
            if f.team != me.team and any(ev["kind"] == "shot" for ev in f.events):
                self.last_shot[f.id] = t
        for ev in me.events:
            k = ev["kind"]
            if k == "damage_dealt":
                self.dealt.append((t, ev["amount"]))
            elif k == "damage_taken":
                self.taken.append((t, ev["amount"]))
                if t - self.sent_t > URGENT_GAP_S:
                    self.urgent = True
            elif k == "shot" and self._react_pending:
                for eid, t_on in list(self._react_pending.items()):
                    self.reactions.append(round(t - t_on, 3))
                    self._react_pending.pop(eid, None)
        self.dealt = [x for x in self.dealt if t - x[0] < 2.0]
        self.taken = [x for x in self.taken if t - x[0] < 2.0]
        self._perceive(view, t)
        self._drain(t)
        self._maybe_send(view, t)
        inp, src = self._control(view, t, dt)
        if inp.fire and self.o.floor_s is not None and t < self.floor_until:
            inp.fire = False
            self.floor_blocked += 1
        _manage_weapons(p, inp)
        if src == "live" and self.cur_seq in self.answers:
            self.ages.append(round(t - self.answers[self.cur_seq]["sent_t"], 3))
        self.steps[src] += 1
        self.reason = src
        return inp

    def _perceive(self, view, t: float) -> None:
        """Memory of where enemies were seen, and when each came into view (reaction floor, reaction
        times). Uses the same visibility as the situation (the view cone with parity)."""
        p = view.player
        now = set()
        for e in view.bots:
            d = math.hypot(e.x - p.x, e.z - p.z)
            if d < 110 and view.grid.los(p.x, p.z, e.x, e.z):
                if self.o.parity:
                    rel, _ = _bearing(p, e.x, e.z)
                    if not (d < 4.0 or abs(rel) <= self.o.fov_deg / 2.0):
                        continue
                now.add(e.id)
                self.memory[e.id] = (e.x, e.z, t)
        for eid in now:
            if eid not in self.visible_since:
                self.visible_since[eid] = t
                self._react_pending[eid] = t
                if self.o.events:
                    self.urgent = True                   # a new enemy in view: ask the model now
                if self.o.floor_s is not None:
                    self.floor_until = max(self.floor_until, t + self.o.floor_s + self.rng.uniform(-0.04, 0.04))
        for eid in list(self.visible_since):
            if eid not in now:
                self.visible_since.pop(eid, None)
                self._react_pending.pop(eid, None)

    def _maybe_send(self, view, t: float) -> None:
        if self.o.bucket and self.o.min_gap_s:
            now = time.perf_counter()
            self.tokens = min(3.0, self.tokens + (now - self.tok_t) / self.o.min_gap_s)
            self.tok_t = now
            errs = sum(w.errors for w in self.workers)
            if errs > self.err_seen:
                self.err_seen = errs
                if any("429" in w.last_error for w in self.workers):
                    self.backoff_s = min(30.0, max(2.0 * self.o.min_gap_s, self.backoff_s * 2.0))
                    self.backoff_until = now + self.backoff_s
            if now < self.backoff_until:
                return
            if self.tokens < (1.0 if self.urgent else 2.0):  # the last token is kept for events
                return
        elif self.o.min_gap_s and time.perf_counter() - self.last_send_wall < self.o.min_gap_s:
            return                                       # stay under the provider's requests-per-minute cap (wall clock)
        free = [i for i, w in enumerate(self.workers) if not w.busy and i not in self.worker_seq]
        if not free:
            if self.urgent and len(self.workers) == 1 and t - self.sent_t > URGENT_GAP_S and self.ema_first < 1.0:
                self.workers[0].cancel()
            return
        in_flight = len(self.workers) - len(free)
        lead = min(1.5, max(0.1, self.ema_first * 1.3))
        if in_flight == 0:
            if self.urgent or self.exec.remaining_s() <= lead:
                self._send(free[0], view, t)
        elif t - self.sent_t >= max(0.25, self.ema_total / len(self.workers)):
            self._send(free[0], view, t)                 # staggered: a fresh answer every total/n seconds

    def _has_keys(self) -> bool:
        return bool(self.exec.queue) or (self.exec.current is not None and self.exec.current.steps > 0)

    def _control(self, view, t: float, dt: float):
        fallback = self.standin.act(view, t, dt) if self.standin is not None else None
        if not self._has_keys() and self.o.cache is not None:
            out_for = 0.0 if self.idle_since is None else t - self.idle_since
            if out_for >= self.o.cache_after_s and (self.o.cache_after_s == 0.0 or self.idle_since is not None):
                self._serve_cache(view, t)
        if self._has_keys():
            self.idle_since = None
            inp = self.exec.step()
            if inp.forward or inp.strafe:
                self.last_move = (inp.forward, inp.strafe)
            elif self.exec.current is not None and self.exec.current.keys & {"S", "W", "K", "C"}:
                self.last_move = (0.0, 0.0)
            return inp, self.exec_from
        if self.idle_since is None:
            self.idle_since = t
        idle = t - self.idle_since
        if fallback is not None and idle >= STANDIN_AFTER_S:
            return fallback, "playbook"
        if self.o.gap in ("glide", "hybrid") and idle < 1.0 and self.last_move != (0.0, 0.0):
            fwd, strafe = self.last_move
            side = math.degrees(math.atan2(strafe, fwd))
            p = view.player
            if _free(view.grid, p.x, p.z, p.yaw + side) >= 2:
                inp = PlayerInput()
                inp.forward, inp.strafe = fwd, strafe
                return inp, "glide"
        return PlayerInput(), "idle"

    def _serve_cache(self, view, t: float) -> None:
        c = self.o.cache
        _text, feats, hint, _vis = self._situation(view, t)
        keys = c.serve(c.key(feats), hint)
        if not keys:
            self.cache_missed += 1                       # steps out of keys with no usable cache answer
            return
        self.cache_served += 1
        self.exec_from = "cache"
        self.exec.answer_id = -1
        for key, chord in keys:
            self.exec.push(-2, key, chord)

    # ------------------------------------------------------------ reports
    def stats(self) -> dict:
        firsts = sorted(r["first_s"] for r in self.log if r["first_s"] is not None)
        totals = sorted(r["total_s"] for r in self.log if r["total_s"] is not None and r["keys"])
        n = max(1, sum(self.steps.values()))

        def q(xs, f):
            return round(xs[min(len(xs) - 1, int(f * len(xs)))], 4) if xs else None
        return {"control": "keys", "arm": self.o.arm, "calls": len(self.log), "valid": sum(1 for r in self.log if r["keys"]),
                "errors": sum(w.errors for w in self.workers), "last_error": next((w.last_error for w in self.workers if w.last_error), ""),
                "first_key_p50_s": q(firsts, 0.5), "first_key_p95_s": q(firsts, 0.95),
                "answer_p50_s": q(totals, 0.5), "age_p50_s": q(sorted(self.ages), 0.5),
                "age_p95_s": q(sorted(self.ages), 0.95),
                "share": {s: round(self.steps[s] / n, 4) for s in SOURCES},
                "llm_share": round(self.steps["live"] / n, 4),
                "reaction_p50_s": q(sorted(self.reactions), 0.5), "reactions": len(self.reactions),
                "floor_blocked_steps": self.floor_blocked,
                "cache_served": self.cache_served, "cache_missed": self.cache_missed, "sends": dict(self.sends),
                "usage_prompt_tokens": None}
