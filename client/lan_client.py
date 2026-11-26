# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-bb3203c0057baf098765
"""LAN client: join a game hosted on another PC on the same network, and play in it.

The host runs the match. This side:
- sends its inputs 20 times a second, each packet repeating the last 5 (a lost packet costs
  nothing);
- moves its own fighter at once with the same movement code as the host (prediction), and when
  a snapshot says where the host has it, starts from there and replays the inputs the host has
  not used yet (reconciliation). Small differences are smoothed out over a few frames;
- draws everyone else 100 ms in the past, between the two snapshots around that time, so they
  move smoothly even when a packet is late.

    python -m client.lan_client --join 192.168.1.20            # join from the command line
    python -m client.lan_client --join 127.0.0.1 --autoplay --frames 1500   # tests on one PC

The menu (python -m client, "LAN party") is the normal way to join.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import math
import random
import secrets
import socket
import time
from collections import deque

import pygame

from client import lan_net as net
from client import ui
from client.arena_app import MAX_STEPS_PER_FRAME, ArenaApp, ArenaConfig, Slot
from client.lan_net import PROTOCOL
from sim.game import DT
from sim.inputs import PlayerInput

INTERP_DELAY = 0.1          # others are drawn this far in the past (two snapshots)
HOST_TIMEOUT = 6.0          # no packet from the host for this long: the connection is lost
REDUNDANCY = 5              # inputs repeated in every packet


# ------------------------------------------------------------- connection
class LanClient:
    def __init__(self, addr: tuple, name: str):
        host, port = addr
        self.addr = (socket.gethostbyname(host), int(port))
        self.name = net.clean_name(name)
        self.ep = net.Endpoint(None)
        self.nonce = secrets.token_hex(6)
        self.token: str | None = None
        self.pid: int | None = None
        self.state = "joining"                 # joining | lobby | closed
        self.error = ""
        self.lobby: dict | None = None
        self.start: dict | None = None
        self.snaps: deque = deque(maxlen=64)
        self.t0 = self.last_recv = time.monotonic()
        self.next_join = self.next_ping = 0.0
        self.seq = 0                           # input sequence, across matches

    def tick(self) -> None:
        if self.state == "closed":
            return
        now = time.monotonic()
        if self.state == "joining":
            if now - self.t0 > 8.0:
                self._close("No answer from that address. Check it, and that the host allowed Python "
                            "through the Windows firewall.")
                return
            if now >= self.next_join:
                self.next_join = now + 0.5
                self.ep.send({"t": "join", "v": PROTOCOL, "name": self.name, "nonce": self.nonce}, self.addr)
        elif now >= self.next_ping:
            self.next_ping = now + 1.0
            self.send({"t": "hello"})
        for m, addr in self.ep.recv():
            if addr[0] != self.addr[0]:
                continue
            self.last_recv = now
            self._on(m)
        if self.state == "lobby" and now - self.last_recv > HOST_TIMEOUT:
            self._close("Lost the connection to the host.")

    def _on(self, m: dict) -> None:
        t = m.get("t")
        if t == "welcome" and m.get("nonce") == self.nonce and self.state == "joining":
            self.token, self.pid, self.state = str(m.get("tok")), m.get("pid"), "lobby"
        elif t == "reject" and m.get("nonce") == self.nonce:
            self._close(f"The host said: {str(m.get('why', 'no'))[:80]}.")
        elif self.token is None:
            return
        elif t == "lobby":
            self.lobby = m
        elif t == "start":
            if self.start is None or m.get("mid") != self.start.get("mid"):
                self.start = m
        elif t == "snap":
            self.snaps.append(m)
        elif t == "bye":
            self._close("The host closed the game.")

    def _close(self, why: str) -> None:
        self.state, self.error = "closed", why
        self.ep.close()

    def send(self, msg: dict) -> None:
        if self.token is not None and self.state != "closed":
            msg["tok"] = self.token
            self.ep.send(msg, self.addr)

    def set_team(self, team: int) -> None:
        self.send({"t": "team", "team": int(team)})

    def leave(self) -> None:
        for _ in range(3):
            self.send({"t": "leave"})
        if self.state != "closed":
            self._close("You left the game.")


# ------------------------------------------------- the match, as seen here
class RBody:
    """Another fighter's body as the last snapshots describe it (what renderers and HUD read)."""

    def __init__(self, fid: int):
        self.id = fid
        self.x = self.y = self.z = self.yaw = self.pitch = self.vx = self.vz = 0.0
        self.health = self.max_health = 100.0
        self.alive = False
        self.shield_timer = self.speed_timer = self.triple_shot_timer = self.fire_timer = 0.0
        self.weapons: list = []
        self.active_weapon_idx = 0
        self.melee_stamina = 0.0


class RWorker:
    def __init__(self):
        self.busy, self.calls, self.valid, self.errors = False, 0, 0, 0
        self.latencies: list = []
        self.last_error = ""

    def close(self) -> None:
        pass


class RPilot:
    """An AI fighter's state, as the host reports it (tactic, reason, line, model answers)."""

    def __init__(self):
        self.tactic, self.reason, self.say, self.say_t, self.source = "ADVANCE", "", "", -99.0, "rules"
        self.worker: RWorker | None = None

    def update(self, info: list) -> None:
        try:
            (self.tactic, self.reason, self.say, self.say_t, self.source, busy, calls, valid, errors, p50, err,
             has_model) = info[:12]
        except (TypeError, ValueError):
            return
        if has_model:
            w = self.worker or RWorker()
            w.busy, w.calls, w.valid, w.errors, w.last_error = bool(busy), calls, valid, errors, err
            w.latencies = [p50] if calls else []
            self.worker = w
        else:
            self.worker = None


class RFighter:
    def __init__(self, fid: int, name: str, team: int, kind: str, info: str):
        self.id, self.name, self.team, self.kind, self.info = fid, name, team, kind, info
        self.kills = self.deaths = 0
        self.damage = 0.0
        self.body = RBody(fid)
        self.controller = RPilot() if kind == "ai" else None
        self.respawn_at: float | None = None
        self.events: list = []

    @property
    def alive(self) -> bool:
        return self.body.alive


class RBullet:
    __slots__ = ("x", "y", "z", "vx", "vy", "vz", "owner")

    def __init__(self, x, y, z, vx, vy, vz, owner):
        self.x, self.y, self.z, self.vx, self.vy, self.vz, self.owner = x, y, z, vx, vy, vz, owner


class RemoteMatch:
    """The host's match rebuilt here: the same arena (same seed), fighters filled by snapshots."""

    def __init__(self, start: dict):
        from arena import Arena
        from sim.fighters import FighterGrid
        from sim.grid import GridIndex
        random.seed(int(start["seed"]))          # the arena is generated from the seed, as on the host
        self.arena = Arena()
        self.grid = GridIndex(self.arena)
        self.sight_grid = FighterGrid(self.grid)
        self.arena.pickups_3d = []
        self.signature_ok = net.arena_signature(self.arena) == start.get("sig")
        rules = start.get("rules", {})
        self.kills_to_win = int(rules.get("kills", 5))
        self.round_s = float(rules.get("round_s", 180.0))
        self.respawn_s = float(rules.get("respawn_s", 3.0))
        self.zone = tuple(start.get("zone", (400.0, 300.0)))
        self.zone_radius = float(start.get("zr", 50.0))
        self.fighters = [RFighter(int(r[0]), net.clean_name(r[1]), int(r[2]), str(r[3]), str(r[5])[:40])
                         for r in start.get("roster", [])]
        self.t = 0.0
        self.bullets: list = []
        self._pickups: list = []
        self.outcome = self.winner = None

    def team_kills(self) -> dict:
        out: dict = {}
        for f in self.fighters:
            out[f.team] = out.get(f.team, 0) + f.kills
        return out

    def pickups(self) -> list:
        return list(self._pickups)

    def view(self, f):
        from sim.fighters import FighterView
        return FighterView(self, f)


def _apply(body, rec, arena) -> None:
    """One step of this player's own movement, exactly as the host runs it."""
    _seq, fw, st, yaw, pitch, flags, slot = rec
    body.yaw, body.pitch = yaw, pitch
    body.apply_input(PlayerInput(forward=fw, strafe=st, fire=bool(flags & 1), jump=bool(flags & 2),
                                 dash=bool(flags & 4), crouch=bool(flags & 8), parry=bool(flags & 16),
                                 weapon_slot=slot if slot >= 0 else None), DT, arena)
    body.update(DT)


def _restore(body, s: list) -> None:
    """Put the host's state of this player's fighter into the local body (not the view angles)."""
    (x, y, z, vy, grounded, dashing, dash_timer, ddx, ddz, speed_t, triple_t, shield_t, stamina, melee_cd,
     fire_timer, active, weapons, hp) = s[:18]
    body.x, body.y, body.z, body.vy = x, y, z, vy
    body.grounded, body.dashing, body.dash_timer, body.dash_dir = bool(grounded), bool(dashing), dash_timer, (ddx, ddz)
    body.speed_timer, body.triple_shot_timer, body.shield_timer = speed_t, triple_t, shield_t
    body.melee_stamina, body.melee_cooldown, body.fire_timer = stamina, melee_cd, fire_timer
    body.active_weapon_idx, body.health = int(active), hp
    for w, (cur, total, reloading, reload_t, cooldown) in zip(body.weapons, weapons):
        if hasattr(w, "current_ammo"):
            w.current_ammo, w.total_ammo, w.is_reloading, w.reload_timer = int(cur), int(total), bool(reloading), reload_t
        w.cooldown = cooldown


def _lerp_angle(a: float, b: float, t: float) -> float:
    return (a + (((b - a + 540.0) % 360.0) - 180.0) * t) % 360.0


# -------------------------------------------------------------- the game
class LanClientApp(ArenaApp):
    """ArenaApp driven by the host's snapshots instead of a local simulation."""

    def __init__(self, cfg: ArenaConfig, client: LanClient, title: str = "Adaptive Arena · LAN"):
        self.client = client
        self._start = client.start
        you = int(self._start["you"])
        slots = []
        for fid, name, team, kind, pid, info in self._start["roster"]:
            if kind == "ai":
                slots.append(Slot(net.clean_name(name), int(team), profile=_Label(str(info))))
            else:
                slots.append(Slot(net.clean_name(name), int(team), remote=None if fid == you else int(pid)))
        self.stats_net = {"snapshots": 0, "inputs_sent": 0, "corrections": 0, "corr_sum": 0.0, "corr_max": 0.0,
                          "late_or_lost": 0}
        super().__init__(cfg, slots, title)
        self.online = True
        # why this screen closes: leave (you left), lobby (the host went back to it), lost, error, quit
        if self.exit_to == "menu":
            self.exit_to = "leave"

    # ------------------------------------------------------------ match
    def _new_match(self) -> None:
        st = self._start
        self.match = m = RemoteMatch(st)
        self.mid, self.seed = int(st["mid"]), int(st["seed"])
        from sim.sim_player import SimPlayer
        self.human = m.fighters[int(st["you"])]
        self.me = SimPlayer((m.zone[0], 0.0, m.zone[1]))
        self.me.id = self.human.id
        self.me.alive = False                      # until the first snapshot places it
        self.human.body = self.me
        self.me_life = -1
        self.spec_id, self.spec_yaw = self.human.id, 0.0
        self.state, self.count_left = "COUNTDOWN", float(st.get("rules", {}).get("countdown_s", 3.0))
        self.since_start, self.paused, self.acc = 99.0, False, 0.0
        self.prev = {f.id: (f.body.x, f.body.y, f.body.z) for f in m.fighters}
        self.draw_pos = dict(self.prev)
        self._last_draw, self.walk = {}, {}
        self.fx = {"hit": 0.0, "damage": 0.0, "kill": 0.0}
        self.muzzle, self.flash, self.bubbles = {}, {}, {}
        self.chat, self.kill_feed = [], []
        self._said, self._sys_seen = {}, set()
        self.stats = {f.id: {"shots": 0, "hits": 0} for f in m.fighters}
        self.killed_by, self.firing, self._was_alive = None, False, False
        self.help_left = 8.0 if (self.match_no == 0 and not self.autoplay) else 0.0
        self.pending: list = []                    # inputs the host has not used yet
        self.sent: deque = deque(maxlen=REDUNDANCY)
        self.snap_buf: deque = deque(maxlen=40)     # (host time, {fid: (x, y, z, yaw)})
        self.clock_offset: float | None = None      # host time minus local time
        self.last_snap_k = -1
        self.got_snapshot = False
        self.corr = [0.0, 0.0, 0.0]                 # visual offset after a correction, fades out
        self.prev_me = (self.me.x, self.me.y, self.me.z)
        self.my_hits = self.my_dmg = None
        self.my_kills = 0
        self.bullet_t = 0.0
        self.last_result = None
        self._need_t = 0.0
        self.bot = None
        if self.autoplay:
            from client.pilot import Pilot
            self.bot = Pilot(None, skill=0.6, seed=self.mid * 31 + self.human.id, name=self.human.name, zone=m.zone,
                             zone_radius=m.zone_radius)
        self.input.clear()
        self._grab(self._human_playing())
        if not m.signature_ok:
            self.client.leave()
            self.client.error = ("This PC built a different arena from the host's. Both PCs need the same "
                                 "version of the game.")
            self.exit_to, self.running = "error", False

    def _rematch(self) -> None:                     # only the host starts the next match
        pass

    def _end_tick(self) -> None:
        pass

    def end_footer(self) -> str:
        return "Waiting for the host to start the next match        Esc: leave the game"

    def _end_match(self, outcome: str | None = None) -> None:
        if outcome == "abort" and self.running:     # Q in the pause screen: leave the game
            self.running = False

    # ---------------------------------------------------------- network
    def _network(self) -> None:
        c = self.client
        c.tick()
        if c.state == "closed":
            if self.running and self.exit_to not in ("error", "quit"):
                self.exit_to = "lost"
            self.running = False
            return
        if time.monotonic() - c.last_recv > HOST_TIMEOUT:
            c._close("Lost the connection to the host.")
            return
        if c.lobby and c.lobby.get("state") == "lobby" and c.lobby.get("rev", 0) > self._start.get("rev", 0):
            self.exit_to, self.running = "lobby", False       # the host went back to the lobby
            return
        if c.start is not None and c.start.get("mid") != self.mid:
            self._start = c.start                  # the host started the next match
            self._new_match()
        while c.snaps:
            s = c.snaps.popleft()
            mid = s.get("mid")
            if mid == self.mid:
                self._on_snapshot(s)
            elif isinstance(mid, int) and mid > self.mid and time.monotonic() > self._need_t:
                self._need_t = time.monotonic() + 0.5
                c.send({"t": "need", "mid": mid})

    def _on_snapshot(self, s: dict) -> None:
        k = s.get("k", 0)
        if k < self.last_snap_k:                   # out of order: an older snapshot, skip it
            return
        if self.last_snap_k >= 0 and k > self.last_snap_k + 1 and s.get("st") == "PLAYING":
            self.stats_net["late_or_lost"] += k - self.last_snap_k - 1
        self.last_snap_k = k
        self.stats_net["snapshots"] += 1
        m = self.match
        now = time.monotonic()
        ht = float(s.get("time", 0.0))
        off = ht - now
        self.clock_offset = off if self.clock_offset is None else max(off, self.clock_offset * 0.9 + off * 0.1)
        m.t = ht
        self.got_snapshot = True
        st = s.get("st")
        if st == "COUNTDOWN":
            self.state, self.count_left = "COUNTDOWN", float(s.get("cd", 0.0))
        elif st == "PLAYING" and self.state == "COUNTDOWN":
            self.state, self.since_start = "PLAYING", 0.0
        elif st == "END" and self.state != "END" and s.get("res"):
            self.last_result = s["res"]
            self.results.append(s["res"])
            self.match_no += 1
            self.state, self.end_t = "END", time.perf_counter()
            self._grab(False)
        you = self.human.id
        pose = {}
        for row in s.get("f", []):
            try:
                (fid, x, y, z, yaw, pitch, hp, alive, kills, deaths, shield, life, shot, wpn, left, vx, vz) = row[:17]
                f = m.fighters[int(fid)]
            except (ValueError, IndexError, TypeError):
                continue
            f.kills, f.deaths = int(kills), int(deaths)
            f.respawn_at = None if alive else m.t + float(left)
            if shot:
                self.muzzle[f.id] = 0.07
            if f.id == you:
                self._own(s.get("me"), bool(alive), int(life))
                continue
            b = f.body
            if alive and b.alive and hp < b.health - 0.5:
                self.flash[f.id] = 0.12
            b.health, b.alive, b.shield_timer, b.vx, b.vz = float(hp), bool(alive), float(shield), float(vx), float(vz)
            b.active_weapon_idx = int(wpn)
            b.pitch = float(pitch)
            b.crouching = bool(row[17]) if len(row) > 17 else False      # older hosts send 17 fields
            b.parry_timer = float(row[18]) if len(row) > 18 else 0.0
            pose[f.id] = (float(x), float(y), float(z), float(yaw), int(life))
        self.snap_buf.append((ht, pose))
        self.bullet_t = ht
        m.bullets = [RBullet(*b[:7]) for b in s.get("b", []) if len(b) >= 7]
        m._pickups = [(str(p[0]), float(p[1]), float(p[2])) for p in s.get("p", []) if len(p) >= 3]
        m.arena.pickups_3d = [{"type": kind, "x": x, "y": 0.5, "z": z, "alive": True} for kind, x, z in m._pickups]
        self.kill_feed = [(float(t), int(a), int(b)) for t, a, b in s.get("kf", [])]
        for t, text in s.get("sys", []):
            if (t, text) not in self._sys_seen:
                self._sys_seen.add((t, text))
                self.chat.append((m.t, None, str(text)[:90]))
        for fid, info in (s.get("ai") or {}).items():
            try:
                f = m.fighters[int(fid)]
            except (ValueError, IndexError):
                continue
            if isinstance(f.controller, RPilot):
                f.controller.update(info)

    def _own(self, me: dict | None, alive: bool, life: int) -> None:
        h = self.human
        if not me:
            return
        if self.my_hits is not None:
            if me.get("hits", 0) > self.my_hits:
                self.fx["hit"] = 0.15
            if me.get("dmg", 0.0) > self.my_dmg + 0.5:
                self.fx["damage"] = 0.4
                h.events.append({"kind": "damage_taken", "amount": me["dmg"] - self.my_dmg, "source": -1})
        self.my_hits, self.my_dmg = me.get("hits", 0), me.get("dmg", 0.0)
        if h.kills > self.my_kills:
            self.fx["kill"] = 1.2
        self.my_kills = h.kills
        if not alive:
            if self.me.alive:
                self.me.alive = False
                self.pending.clear()
            kb = me.get("kb", -1)
            self.killed_by = kb if isinstance(kb, int) and kb >= 0 else None
            return
        if life != self.me_life or not self.me.alive:      # first snapshot or a respawn: start from the host's body
            from sim.sim_player import SimPlayer
            s = me["s"]
            body = SimPlayer((s[0], s[1], s[2]))
            body.id = h.id
            _restore(body, s)
            body.yaw, body.pitch = self._face_zone(body), 0.0       # the host spawns everyone facing the zone
            self.me = h.body = body
            self.me_life = life
            self.pending.clear()
            self.sent.clear()                          # do not resend inputs from the last life
            self.corr = [0.0, 0.0, 0.0]
            self.prev_me = (body.x, body.y, body.z)
            self.killed_by = None
            self.input.clear()
            if self.bot is not None:
                self.bot.on_respawn()
            return
        self._reconcile(me["s"], int(me.get("ack", -1)))

    def _face_zone(self, body) -> float:
        zx, zz = self.match.zone
        return math.degrees(math.atan2(zx - body.x, -(zz - body.z))) % 360.0

    def _reconcile(self, s: list, ack: int) -> None:
        b = self.me
        before = (b.x + self.corr[0], b.y + self.corr[1], b.z + self.corr[2])
        yaw, pitch = b.yaw, b.pitch
        _restore(b, s)
        self.pending = [p for p in self.pending if p[0] > ack]
        for p in self.pending:
            _apply(b, p, self.match.arena)
        b.yaw, b.pitch = yaw, pitch
        err = math.dist(before, (b.x, b.y, b.z))
        n = self.stats_net
        if err > 0.02:
            n["corrections"] += 1
            n["corr_sum"] += err
            n["corr_max"] = max(n["corr_max"], err)
        # keep what you see continuous: the difference fades out instead of jumping (not for big ones)
        self.corr = [before[0] - b.x, before[1] - b.y, before[2] - b.z] if err < 2.0 else [0.0, 0.0, 0.0]
        self.prev_me = (b.x, b.y, b.z)

    # ------------------------------------------------------------ update
    def _update(self, dt: float) -> None:
        me, h = self.me, self.human
        dyaw, dpitch = self.input.take_look()
        alive = me.alive and self.me_life >= 0
        if alive and self._human_playing() and not self.paused:
            me.yaw = (me.yaw + dyaw) % 360.0
            me.pitch = max(-65.0, min(65.0, me.pitch + dpitch))
        k = math.exp(-dt / 0.08)
        self.corr = [c * k for c in self.corr]
        for d in (self.fx, self.muzzle, self.flash):
            for key in d:
                d[key] = max(0.0, d[key] - dt)
        self.help_left = max(0.0, self.help_left - dt)
        self._speech()
        if self.state != "PLAYING":
            return
        self.since_start += dt
        self.acc += dt
        n = 0
        while self.acc >= DT and n < MAX_STEPS_PER_FRAME:
            if alive:
                self.prev_me = (me.x, me.y, me.z)
                if self.bot is not None:
                    inp = self.bot.act(self.match.view(h), self.match.t, DT)
                    h.events = []
                    me.yaw = (me.yaw + inp.yaw_delta) % 360.0
                    me.pitch = max(-65.0, min(65.0, me.pitch + inp.pitch_delta))
                elif self.paused:
                    inp = PlayerInput()
                else:
                    inp = self.input.build(pygame.key.get_pressed(), pygame.mouse.get_pressed()[0], self.match.t)
                self.firing = bool(inp.fire)
                flags = ((1 if inp.fire else 0) | (2 if inp.jump else 0) | (4 if inp.dash else 0) |
                         (8 if inp.crouch else 0) | (16 if inp.parry else 0))
                rec = (self.client.seq, inp.forward, inp.strafe, round(me.yaw, 3), round(me.pitch, 3), flags,
                       inp.weapon_slot if inp.weapon_slot is not None else -1)
                self.client.seq += 1
                _apply(me, rec, self.match.arena)
                self.pending = (self.pending + [rec])[-60:]
                self.sent.append(rec)
                self.client.send({"t": "in", "mid": self.mid, "life": self.me_life, "in": [list(r) for r in self.sent]})
                self.stats_net["inputs_sent"] += 1
            self.acc -= DT
            n += 1
            self.steps += 1
        if n == MAX_STEPS_PER_FRAME:
            self.acc = min(self.acc, DT)
        if h.alive and not self._was_alive:
            self.input.clear()
        self._was_alive = h.alive

    # ------------------------------------------------------------ render
    def _host_now(self) -> float:
        return time.monotonic() + (self.clock_offset or 0.0)

    def _interpolate(self) -> None:
        m = self.match
        rt = self._host_now() - INTERP_DELAY
        buf = list(self.snap_buf)
        a = b = None
        for i in range(len(buf) - 1, -1, -1):
            if buf[i][0] <= rt:
                a = buf[i]
                b = buf[i + 1] if i + 1 < len(buf) else None
                break
        if a is None and buf:
            a = buf[0]
        for f in m.fighters:
            if f is self.human:
                me = self.me
                w = min(1.0, self.acc / DT) if self.state == "PLAYING" else 1.0
                p0 = self.prev_me
                pos = (p0[0] + (me.x - p0[0]) * w + self.corr[0], p0[1] + (me.y - p0[1]) * w + self.corr[1],
                       p0[2] + (me.z - p0[2]) * w + self.corr[2])
            else:
                pa = a[1].get(f.id) if a else None
                pb = b[1].get(f.id) if b else None
                if pa is None and pb is None:
                    pos = self.draw_pos.get(f.id, (f.body.x, f.body.y, f.body.z))
                elif pb is None or pa is None or pa[4] != pb[4]:      # missing one, or a respawn in between
                    p = pb or pa
                    pos, f.body.yaw = p[:3], p[3]
                else:
                    t = max(0.0, min(1.0, (rt - a[0]) / max(1e-6, b[0] - a[0])))
                    pos = tuple(pa[i] + (pb[i] - pa[i]) * t for i in range(3))
                    f.body.yaw = _lerp_angle(pa[3], pb[3], t)
                f.body.x, f.body.y, f.body.z = pos
            last = self._last_draw.get(f.id)
            if last is not None:
                d = math.hypot(pos[0] - last[0], pos[2] - last[2])
                wv = self.walk.get(f.id, 0.0)
                if 0.002 < d < 2.0:
                    self.walk[f.id] = wv + d * 2.8
                elif d <= 0.002:
                    self.walk[f.id] = round(wv / math.pi) * math.pi
            self._last_draw[f.id] = pos
            self.draw_pos[f.id] = pos

    def _bullets(self) -> list:
        dt = max(0.0, min(0.2, self._host_now() - INTERP_DELAY - self.bullet_t + 0.05))
        return [((bl.x + bl.vx * dt, bl.y + bl.vy * dt, bl.z + bl.vz * dt), self._bullet_color(bl.owner),
                 (bl.vx, bl.vy, bl.vz)) for bl in self.match.bullets]

    def _render(self, dt: float) -> None:
        if not self.got_snapshot:
            self.overlay.fill((0, 0, 0, 0))
            ui.text(self.overlay, "Waiting for the host...", (self.cfg.width // 2, self.cfg.height // 2), 28, ui.ACCENT,
                    bold=True, anchor="center")
            zx, zz = self.match.zone
            self.scene.draw_world(self.match.arena, [], [], {"pos": (zx, 0.0, zz), "yaw": 0.0, "pitch": 0.0},
                                  self.overlay, "TPS", dt=dt)
            return
        super()._render(dt)

    def _report_extra(self) -> dict:
        n = dict(self.stats_net)
        n["corr_mean"] = round(n["corr_sum"] / n["corrections"], 4) if n["corrections"] else 0.0
        n["corr_max"] = round(n["corr_max"], 4)
        n.pop("corr_sum")
        m = self.match
        return {"lan": {"role": "client", "mid": self.mid, "last_step": self.last_snap_k,
                        "signature_ok": m.signature_ok, "you": self.human.id,
                        "scores": {f.id: [f.kills, f.deaths] for f in m.fighters}, **n}}

    def _shutdown(self) -> dict:
        report = super()._shutdown()
        if self.exit_to in ("leave", "quit"):
            self.client.leave()
        return report


class _Label:
    """Stands in for an AI profile on this PC (only the label is known here)."""

    kind = "remote-ai"

    def __init__(self, label: str):
        self.label = label
        self.short = label[:28]


# ---------------------------------------------------------------------- CLI
def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="python -m client.lan_client", description="Join a LAN match")
    ap.add_argument("--join", default=None, help="host address, e.g. 192.168.1.20 or 192.168.1.20:47800")
    ap.add_argument("--find", default=None, help="look for games (this address only, no broadcast) and join the first")
    ap.add_argument("--name", default="Player")
    ap.add_argument("--team", type=int, choices=[0, 1], default=None, help="0 Blue, 1 Red")
    ap.add_argument("--renderer", choices=["gl", "soft"], default="gl")
    ap.add_argument("--width", type=int, default=1280)
    ap.add_argument("--height", type=int, default=720)
    ap.add_argument("--autoplay", action="store_true")
    ap.add_argument("--frames", type=int, default=0)
    ap.add_argument("--wait-s", type=float, default=60.0)
    ap.add_argument("--report", default=None)
    ap.add_argument("--screenshot", default=None)
    ap.add_argument("--screenshot-frame", type=int, default=300)
    a = ap.parse_args(argv)
    if a.find:
        finder = net.Finder(broadcast=False, extra=[a.find])
        t_end = time.monotonic() + min(10.0, a.wait_s)
        games = []
        while time.monotonic() < t_end and not games:
            finder.tick()
            games = finder.list()
            time.sleep(0.05)
        finder.close()
        print("games found:", [(g["name"], g["addr"], g["mode"], g["players"]) for g in games], flush=True)
        if not games:
            raise SystemExit("no game found")
        addr = games[0]["addr"]
    else:
        addr = net.parse_address(a.join or "")
        if addr is None:
            raise SystemExit(f"not an address: {a.join}")
    c = LanClient(addr, a.name)
    t0 = time.monotonic()
    team_sent = False
    while c.state != "closed" and c.start is None and time.monotonic() - t0 < a.wait_s:
        c.tick()
        if c.state == "lobby" and a.team is not None and not team_sent:
            c.set_team(a.team)
            team_sent = True
        time.sleep(0.02)
    if c.start is None:
        raise SystemExit(c.error or "the host did not start a match")
    print(f"joined as player {c.pid}; match {c.start['mid']} starting", flush=True)
    cfg = ArenaConfig(mode="lan", renderer=a.renderer, width=a.width, height=a.height, autoplay=a.autoplay,
                      frames=a.frames, report=a.report, screenshot=a.screenshot, screenshot_frame=a.screenshot_frame)
    app = LanClientApp(cfg, c, title=f"Adaptive Arena · LAN · {c.name}")
    report = asyncio.run(app.run())
    if c.state != "closed":
        c.leave()
    if a.autoplay or a.frames:
        print(json.dumps({k: v for k, v in report.items() if k != "config"}, indent=2, default=str))


if __name__ == "__main__":
    main()
