# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-ad4d8f6f6011f770f8f9
"""LAN host: the lobby and the authoritative match for players on the same network.

The host PC runs everything that decides the match: the simulation, every AI fighter (any
model the host picked), hits, kills and pickups. Players who join send inputs and get
snapshots (client/lan_net.py). The host plays too, from its own keyboard and mouse.

Lobby: free-for-all or two teams (Blue, Red), up to 8 fighters in total, any mix of people and
AIs on either team. Players can switch team; the host can move anyone and add or remove AIs.

    python -m client.lan_host --ai none                       # host from the command line
    python -m client.lan_host --bind 127.0.0.1 --wait 1 --autoplay --frames 1500   # tests on one PC

The menu (python -m client, "LAN party") is the normal way to host.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import secrets
import threading
import time
from collections import Counter

from client import lan_net as net
from client.lan_net import MAX_FIGHTERS, PROTOCOL
from sim.inputs import PlayerInput

LOBBY_EVERY = 0.5
LOBBY_TIMEOUT = 6.0          # a lobby player silent this long is dropped
MATCH_TIMEOUT = 4.0          # a player silent this long in a match is replaced by the playbook
QUEUE_MAX = 6                # inputs waiting on the host; beyond this the oldest are skipped


def _num(v, lo, hi, default=0.0) -> float:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return default
    return default if f != f else max(lo, min(hi, f))      # NaN -> default


class LanPlayer:
    def __init__(self, pid: int, name: str, addr, token: str, team: int, nonce: str = ""):
        self.pid, self.name, self.addr, self.token, self.team, self.nonce = pid, name, addr, token, team, nonce
        self.last_seen = time.monotonic()
        self.connected = True
        self.inputs: dict = {}
        self.ack = -1
        self.mid = -1                # match this player's inputs are for (start acknowledged)
        self.fid: int | None = None
        self.starved = self.caught_up = self.skipped = 0     # steps with no input, double steps, inputs dropped

    def add_inputs(self, items) -> None:
        for it in items[:12]:
            try:
                seq = int(it[0])
                rec = (seq, _num(it[1], -1, 1), _num(it[2], -1, 1), _num(it[3], -1e4, 1e4) % 360.0,
                       _num(it[4], -65, 65), int(it[5]) & 7, int(it[6]))
            except (TypeError, ValueError, IndexError):
                continue
            if seq > self.ack and seq not in self.inputs:
                self.inputs[seq] = rec
        if len(self.inputs) > QUEUE_MAX:          # far behind after a stall: skip the oldest, keep latency low
            for s in sorted(self.inputs)[:-3]:
                del self.inputs[s]
                self.skipped += 1

    def take_input(self):
        if not self.inputs:
            return None
        return self.inputs.pop(min(self.inputs))


class RemoteController:
    """Controller of a LAN player's fighter on the host: that player's inputs, one per step, in
    order. If the player drops out, the built-in playbook keeps the fighter going."""

    def __init__(self, host: "LanHost", player: LanPlayer, zone, zone_radius: float):
        self.host, self.player = host, player
        self.zone, self.zone_radius = zone, zone_radius
        self.fallback = None

    def act(self, view, t, dt):
        pl = self.player
        if not pl.connected:
            if self.fallback is None:
                from client.pilot import Pilot
                self.fallback = Pilot(None, skill=0.5, seed=pl.pid * 7 + 3, name=pl.name, zone=self.zone,
                                      zone_radius=self.zone_radius)
            return self.fallback.act(view, t, dt)
        b = view.player
        rec = pl.take_input()
        if rec is None:
            # Nothing arrived for this step: the fighter skips it entirely (no movement, no timers),
            # so the host and the player's PC still apply the same inputs in the same order.
            pl.starved += 1
            return None
        if len(pl.inputs) >= 2:          # behind after a late burst: use this input now, the next one in the step
            view.match.extra_step(view.fighter, self._input(rec, b))
            pl.ack, pl.caught_up = rec[0], pl.caught_up + 1
            rec = pl.take_input()
        pl.ack = rec[0]
        return self._input(rec, b)

    @staticmethod
    def _input(rec, b) -> PlayerInput:
        _seq, fw, st, yaw, pitch, flags, slot = rec
        return PlayerInput(forward=fw, strafe=st, yaw_delta=((yaw - b.yaw + 540.0) % 360.0) - 180.0,
                           pitch_delta=pitch - b.pitch, fire=bool(flags & 1), jump=bool(flags & 2),
                           dash=bool(flags & 4), crouch=bool(flags & 8), parry=bool(flags & 16),
                           weapon_slot=slot if 0 <= slot < len(b.weapons) else None)

    def on_respawn(self):
        if self.fallback is not None:
            self.fallback.on_respawn()


class LanHost:
    def __init__(self, name: str = "Host", bind: str = "0.0.0.0", port: int = net.GAME_PORT,
                 discovery: bool = True):
        self.name = net.clean_name(name, "Host")
        self.ep = None
        for p in range(port, port + 10):           # another host on this PC: take the next port
            try:
                self.ep = net.Endpoint((bind, p))
                break
            except OSError:
                continue
        if self.ep is None:
            raise OSError(f"no free UDP port in {port}-{port + 9}")
        self.port = self.ep.port
        self.bind = bind
        self.responder = net.Responder(self.info, bind, net.DISCOVERY_PORT) if discovery else None
        self.mode = "teams"
        self.kills, self.round_s, self.skill = 5, 180.0, 0.6
        self.host_team = 0
        self.players: dict[int, LanPlayer] = {}
        self.ais: list[dict] = []
        self.state = "lobby"                       # lobby | playing
        self.rev = 0
        self.next_pid = 1
        self.next_lobby = 0.0
        self.mid = 0
        self.sys: list = []                        # (t, text) lines shown in everyone's chat
        self.app = None
        self.closed = False
        self._start_msgs: dict = {}
        self._next_start = 0.0
        self._next_idle_snap = 0.0
        self._ai_sig: dict = {}
        self._step_n = 0
        self.kill_log: list = []                   # (match id, step, killer) for tests

    # ---------------------------------------------------------------- lobby
    def info(self) -> dict:
        return {"t": "game", "v": PROTOCOL, "name": self.name, "mode": self.mode, "players": self.count(),
                "max": MAX_FIGHTERS, "state": self.state, "port": self.port}

    def count(self) -> int:
        return 1 + sum(1 for p in self.players.values() if p.connected) + len(self.ais)

    def addresses(self) -> list[str]:
        return ["127.0.0.1"] if self.bind.startswith("127.") else (net.local_ips() or [net.primary_ip()])

    def _changed(self) -> None:
        self.rev += 1
        self.next_lobby = 0.0

    def set_rules(self, mode: str | None = None, kills: int | None = None, round_s: float | None = None,
                  skill: float | None = None) -> None:
        if mode in ("ffa", "teams"):
            self.mode = mode
        if kills:
            self.kills = int(kills)
        if round_s:
            self.round_s = float(round_s)
        if skill is not None:
            self.skill = float(skill)
        self._changed()

    def team_sizes(self) -> list[int]:
        n = [0, 0]
        n[self.host_team] += 1
        for p in self.players.values():
            n[p.team] += 1
        for a in self.ais:
            n[a["team"]] += 1
        return n

    def set_team(self, pid: int, team: int) -> None:
        team = 1 if team else 0
        if pid == 0:
            self.host_team = team
        elif pid in self.players:
            self.players[pid].team = team
        self._changed()

    def add_ai(self, profile, team: int) -> None:
        if self.count() >= MAX_FIGHTERS:
            return
        ai = {"profile": profile, "team": 1 if team else 0, "engine": None, "ready": profile.kind == "none",
              "error": ""}
        self.ais.append(ai)
        if not ai["ready"]:
            def load():
                try:
                    from client.ai_profiles import engine_for
                    ai["engine"] = engine_for(profile)
                    ai["ready"] = True
                except Exception as exc:  # noqa: BLE001 - shown in the lobby
                    ai["error"] = f"{type(exc).__name__}: {exc}"[:120]
                self._changed()
            threading.Thread(target=load, daemon=True).start()
        self._changed()

    def remove_ai(self, i: int) -> None:
        if 0 <= i < len(self.ais):
            self.ais.pop(i)
            self._changed()

    def set_ai_team(self, i: int, team: int) -> None:
        if 0 <= i < len(self.ais):
            self.ais[i]["team"] = 1 if team else 0
            self._changed()

    def can_start(self) -> tuple[bool, str]:
        if self.count() < 2:
            return False, "Add an AI or wait for someone to join"
        if any(a["error"] for a in self.ais):
            return False, "Remove the AI that failed to load"
        if not all(a["ready"] for a in self.ais):
            return False, "Loading AI models..."
        if self.mode == "teams" and 0 in self.team_sizes():
            return False, "Both teams need at least one fighter"
        return True, ""

    def _ai_name(self, names: Counter, profile) -> str:
        base = profile.short
        names[base] += 1
        return base if names[base] == 1 else f"{base} #{names[base]}"

    def slots(self) -> list:
        """The roster for ArenaApp: you (fighter 0), then the players who joined, then the AIs."""
        from client.arena_app import Slot
        used: Counter = Counter()

        def unique(n):
            used[n] += 1
            return n if used[n] == 1 else f"{n} ({used[n]})"
        out = [Slot(unique(self.name), self.host_team)]
        for p in sorted(self.players.values(), key=lambda p: p.pid):
            if p.connected:
                out.append(Slot(unique(p.name), p.team, remote=p.pid))
        names: Counter = Counter()
        for a in self.ais:
            out.append(Slot(unique(self._ai_name(names, a["profile"])), a["team"], a["profile"], a["engine"], self.skill))
        if self.mode == "ffa":
            for i, s in enumerate(out):
                s.team = i
        return out

    def _lobby_msg(self, pid: int) -> dict:
        players = [[0, self.name, self.host_team, 1]] + [[p.pid, p.name, p.team, 0] for p in
                                                          sorted(self.players.values(), key=lambda p: p.pid)
                                                          if p.connected]
        names: Counter = Counter()
        ais = [[self._ai_name(names, a["profile"]), a["team"], int(a["ready"]), a["profile"].label[:40]] for a in self.ais]
        return {"t": "lobby", "rev": self.rev, "name": self.name, "mode": self.mode, "kills": self.kills,
                "time": self.round_s, "skill": self.skill, "players": players, "ais": ais, "state": self.state,
                "you": pid, "max": MAX_FIGHTERS}

    # ------------------------------------------------------------- packets
    def tick(self, app=None) -> None:
        """Every frame, in the lobby (app None) and during a match (app = the ArenaApp)."""
        if self.closed:
            return
        if self.responder is not None:
            self.responder.tick()
        now = time.monotonic()
        for m, addr in self.ep.recv():
            self._handle(m, addr, now)
        timeout = MATCH_TIMEOUT if self.state == "playing" else LOBBY_TIMEOUT
        for p in list(self.players.values()):
            if p.connected and now - p.last_seen > timeout:
                p.connected = False
                self._system(f"{p.name} lost the connection" + ("; the playbook took over" if self.state == "playing"
                                                                 else ""))
                if self.state != "playing":
                    self.players.pop(p.pid, None)
                self._changed()
        if self.state == "lobby" and now >= self.next_lobby:
            self.next_lobby = now + LOBBY_EVERY
            for p in self.players.values():
                if p.connected:
                    self.ep.send(self._lobby_msg(p.pid), p.addr)
        if self.state == "playing" and app is not None:
            if now >= self._next_start:            # repeat the start message until each player answers
                self._next_start = now + 0.5
                for p in self.players.values():
                    if p.connected and p.mid != self.mid and p.pid in self._start_msgs:
                        self.ep.send(self._start_msgs[p.pid], p.addr)
            if app.state != "PLAYING" and now >= self._next_idle_snap:      # countdown, end screen
                self._next_idle_snap = now + 0.05
                self._send_snapshots(app)

    def _handle(self, m: dict, addr, now: float) -> None:
        t = m.get("t")
        if t == "join":
            self._join(m, addr)
            return
        p = next((x for x in self.players.values() if x.token == m.get("tok")), None)
        if p is None:
            return
        if p.addr != addr:                         # same player, new address (Wi-Fi roam): follow it
            p.addr = addr
        p.last_seen = now
        if not p.connected and self.state == "playing":
            p.connected = True
            self._system(f"{p.name} is back")
        if t == "in":
            if m.get("mid") == self.mid and self.state == "playing":
                p.mid = self.mid
                # inputs from a life that is over (sent before the player saw their death) are ignored
                if isinstance(m.get("in"), list) and p.fid is not None and m.get("life") == self._life[p.fid]:
                    p.add_inputs(m["in"])
        elif t == "team" and self.state == "lobby" and self.mode == "teams":
            self.set_team(p.pid, int(m.get("team", 0)) if str(m.get("team", 0)).isdigit() else 0)
        elif t == "need" and p.pid in self._start_msgs:
            self.ep.send(self._start_msgs[p.pid], p.addr)
        elif t == "leave":
            p.connected = False
            if self.state == "lobby":
                self.players.pop(p.pid, None)
            self._system(f"{p.name} left" + ("; the playbook took over" if self.state == "playing" else ""))
            self._changed()

    def _join(self, m: dict, addr) -> None:
        nonce = str(m.get("nonce", ""))[:32]
        old = next((x for x in self.players.values() if x.nonce == nonce and x.addr == addr), None)
        if old is not None:                        # our welcome was lost: send it again
            self.ep.send({"t": "welcome", "v": PROTOCOL, "nonce": nonce, "tok": old.token, "pid": old.pid}, addr)
            return
        why = ""
        if m.get("v") != PROTOCOL:
            why = "a different game version"
        elif self.state != "lobby":
            why = "a match is in progress; try again when it ends"
        elif self.count() >= MAX_FIGHTERS:
            why = "the game is full"
        if why:
            self.ep.send({"t": "reject", "nonce": nonce, "why": why}, addr)
            return
        sizes = self.team_sizes()
        p = LanPlayer(self.next_pid, net.clean_name(m.get("name")), addr, secrets.token_hex(8),
                      0 if sizes[0] <= sizes[1] else 1, nonce)
        self.next_pid += 1
        self.players[p.pid] = p
        self.ep.send({"t": "welcome", "v": PROTOCOL, "nonce": nonce, "tok": p.token, "pid": p.pid}, addr)
        self._system(f"{p.name} joined")
        self._changed()

    def _system(self, text: str) -> None:
        t = self.app.match.t if (self.app is not None and self.app.match is not None) else 0.0
        self.sys = (self.sys + [(round(t, 2), text[:90])])[-6:]
        if self.app is not None:
            self.app.chat.append((t, None, text[:90]))

    # ------------------------------------------------------- match bridge
    def controller(self, pid: int, match):
        return RemoteController(self, self.players[pid], match.zone, match.zone_radius)

    def match_started(self, app) -> None:
        """Called by ArenaApp after it builds each match (first match and rematches)."""
        self.app, self.state = app, "playing"
        self.mid += 1
        self._step_n = 0
        self._ai_sig = {}
        self._killed_by: dict = {}
        self._hits = Counter()
        self._dmg = Counter()
        self._life = Counter()
        self._bodies: dict = {}
        m = app.match
        roster = []
        fid_of = {}
        for f, s in zip(m.fighters, app.slots):
            if s.remote is not None:
                kind, pid = "lan", s.remote
                fid_of[pid] = f.id
            elif s.profile is None:
                kind, pid = "host", 0
            else:
                kind, pid = "ai", -1
            roster.append([f.id, f.name, f.team, kind, pid, (f.info or "")[:40]])
            self._bodies[f.id] = f.body
        cfg = app.cfg
        base = {"t": "start", "mid": self.mid, "rev": self.rev + 1, "seed": app.seed, "sig": net.arena_signature(m.arena),
                "zone": [round(m.zone[0], 3), round(m.zone[1], 3)], "zr": m.zone_radius,
                "rules": {"kills": m.kills_to_win, "round_s": m.round_s, "respawn_s": m.respawn_s,
                          "countdown_s": cfg.countdown_s, "mode": self.mode}, "roster": roster}
        self._start_msgs = {}
        for p in self.players.values():
            p.inputs.clear()
            p.fid = fid_of.get(p.pid)
            if p.fid is not None:
                self._start_msgs[p.pid] = dict(base, you=p.fid)
        self._next_start = 0.0
        self._changed()

    def after_step(self, app) -> None:
        """Called by ArenaApp after every simulation step: record what happened, send snapshots."""
        m = app.match
        self._step_n += 1
        by_fid = {p.fid: p for p in self.players.values() if p.fid is not None}
        for f in m.fighters:
            if f.body is not self._bodies.get(f.id):
                self._bodies[f.id] = f.body
                self._life[f.id] += 1
                self._killed_by.pop(f.id, None)
                if f.id in by_fid:
                    by_fid[f.id].inputs.clear()        # a new life starts with the inputs sent for it
            for ev in f.events:
                k = ev["kind"]
                if k == "hit":
                    self._hits[f.id] += 1
                elif k == "damage_taken":
                    self._dmg[f.id] += ev["amount"]
                elif k == "death":
                    self._killed_by[f.id] = ev.get("source", -1)
                elif k == "kill":
                    self.kill_log.append((self.mid, self._step_n, f.id))
        self._send_snapshots(app)

    def report(self) -> dict:
        """Added to ArenaApp's run report."""
        return {"lan": {"role": "host", "port": self.port, "mid": self.mid, "kill_log": self.kill_log[-200:],
                        "players": [{"pid": p.pid, "name": p.name, "team": p.team, "connected": p.connected,
                                     "ack": p.ack, "steps_without_input": p.starved, "double_steps": p.caught_up,
                                     "inputs_dropped": p.skipped} for p in self.players.values()],
                        "packets_out": self.ep.sent, "packets_in": self.ep.received, "kb_out": self.ep.bytes_out // 1024}}

    def match_ended(self, app) -> None:
        self._send_snapshots(app)

    def app_closed(self, app) -> None:
        """The host left the match screen: everyone goes back to the lobby."""
        self.state, self.app = "lobby", None
        for p in list(self.players.values()):
            if not p.connected:
                self.players.pop(p.pid, None)
        self._changed()

    def _ai_info(self, f) -> list | None:
        p = f.controller
        if not hasattr(p, "tactic"):
            return None
        w = p.worker
        lat = sorted(w.latencies[-20:]) if w is not None else []
        return [p.tactic, p.reason[:70], p.say[:80], round(p.say_t, 2), p.source, int(bool(w and w.busy)),
                w.calls if w else 0, w.valid if w else 0, w.errors if w else 0,
                round(lat[len(lat) // 2], 2) if lat else 0.0, (w.last_error[:80] if w else ""), int(w is not None)]

    def _send_snapshots(self, app) -> None:
        if not any(p.connected and p.fid is not None for p in self.players.values()):
            return
        m = app.match
        r = round
        fighters = []
        for f in m.fighters:
            b = f.body
            shot = any(e["kind"] == "shot" for e in f.events) if app.state == "PLAYING" else False
            left = max(0.0, (f.respawn_at or m.t) - m.t) if not f.alive else 0.0
            fighters.append([f.id, r(b.x, 3), r(b.y, 3), r(b.z, 3), r(b.yaw, 1), r(b.pitch, 1), r(b.health, 1),
                             int(f.alive), f.kills, f.deaths, r(b.shield_timer, 1), self._life[f.id], int(shot),
                             b.active_weapon_idx, r(left, 1), r(b.vx, 2), r(b.vz, 2),
                             int(getattr(b, "crouching", False)), r(getattr(b, "parry_timer", 0.0), 2)])
        snap = {"t": "snap", "mid": self.mid, "st": app.state, "cd": r(max(0.0, app.count_left), 2),
                "time": r(m.t, 3), "k": self._step_n, "f": fighters,
                "b": [[r(bl.x, 2), r(bl.y, 2), r(bl.z, 2), r(bl.vx, 1), r(bl.vy, 1), r(bl.vz, 1), bl.owner]
                      for bl in m.bullets[:60]],
                "p": [[k, r(x, 2), r(z, 2)] for k, x, z in m.pickups()],
                "kf": [[r(t, 2), a, b] for t, a, b in app.kill_feed[-6:]], "sys": self.sys[-4:]}
        ai = {}
        for f in m.fighters:
            info = self._ai_info(f)
            if info is None:
                continue
            sig = (info[0], info[1], info[2], info[5], info[6])
            if self._step_n % 10 == 0 or self._ai_sig.get(f.id) != sig:
                ai[str(f.id)] = info
                self._ai_sig[f.id] = sig
        if ai:
            snap["ai"] = ai
        if app.state == "END" and app.last_result:
            snap["res"] = app.last_result
        for p in self.players.values():
            if not p.connected or p.fid is None:
                continue
            f = m.fighters[p.fid]
            b = f.body
            weapons = [[getattr(w, "current_ammo", -1), getattr(w, "total_ammo", -1), int(getattr(w, "is_reloading", False)),
                        r(getattr(w, "reload_timer", 0.0), 3), r(getattr(w, "cooldown", 0.0), 3)] for w in b.weapons]
            dd = getattr(b, "dash_dir", (0.0, 0.0))
            s = [r(b.x, 4), r(b.y, 4), r(b.z, 4), r(b.vy, 4), int(b.grounded), int(b.dashing), r(b.dash_timer, 4),
                 r(dd[0], 4), r(dd[1], 4), r(b.speed_timer, 3), r(b.triple_shot_timer, 3), r(b.shield_timer, 3),
                 r(b.melee_stamina, 2), r(b.melee_cooldown, 3), r(b.fire_timer, 3), b.active_weapon_idx, weapons,
                 r(b.health, 1)]
            snap["me"] = {"fid": p.fid, "ack": p.ack, "s": s, "hits": self._hits[p.fid], "dmg": r(self._dmg[p.fid], 1),
                          "kb": self._killed_by.get(p.fid, -1), "life": self._life[p.fid]}
            self.ep.send(snap, p.addr)

    def close(self) -> None:
        if self.closed:
            return
        for _ in range(3):
            for p in self.players.values():
                self.ep.send({"t": "bye"}, p.addr)
        self.closed = True
        self.ep.close()
        if self.responder is not None:
            self.responder.close()


# ---------------------------------------------------------------------- CLI
def main(argv=None) -> None:
    from client.ai_profiles import NONE_PROFILE, discover
    from client.arena_app import ArenaApp, ArenaConfig
    ap = argparse.ArgumentParser(prog="python -m client.lan_host", description="Host a LAN match")
    ap.add_argument("--name", default="Host")
    ap.add_argument("--bind", default="0.0.0.0", help="127.0.0.1: only this PC (tests)")
    ap.add_argument("--port", type=int, default=net.GAME_PORT)
    ap.add_argument("--mode", choices=["ffa", "teams"], default="teams")
    ap.add_argument("--ai", action="append", default=[], help="AI id for the Red team (repeat); ai_duel --list")
    ap.add_argument("--ai-blue", action="append", default=[], help="AI id for your (Blue) team")
    ap.add_argument("--wait", type=int, default=0, help="wait for this many players before starting")
    ap.add_argument("--wait-s", type=float, default=60.0)
    ap.add_argument("--kills", type=int, default=5)
    ap.add_argument("--round-s", type=float, default=180.0)
    ap.add_argument("--renderer", choices=["gl", "soft"], default="gl")
    ap.add_argument("--width", type=int, default=1280)
    ap.add_argument("--height", type=int, default=720)
    ap.add_argument("--autoplay", action="store_true")
    ap.add_argument("--countdown-s", type=float, default=3.0)
    ap.add_argument("--frames", type=int, default=0)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--report", default=None)
    ap.add_argument("--screenshot", default=None)
    ap.add_argument("--screenshot-frame", type=int, default=300)
    a = ap.parse_args(argv)
    found = {p.id: p for p in discover()}
    host = LanHost(a.name, a.bind, a.port)
    host.set_rules(a.mode, a.kills, a.round_s)
    for team, ids in ((1, a.ai), (0, a.ai_blue)):
        for i in ids:
            host.add_ai(found.get(i, NONE_PROFILE), team)
    print(f"hosting '{host.name}' on {', '.join(host.addresses())} port {host.port}", flush=True)
    t0 = time.monotonic()
    while time.monotonic() - t0 < a.wait_s:
        host.tick()
        ok, _why = host.can_start()
        if sum(1 for p in host.players.values() if p.connected) >= a.wait and ok:
            break
        time.sleep(0.02)
    print("players:", [p.name for p in host.players.values()], flush=True)
    cfg = ArenaConfig(mode="lan", renderer=a.renderer, width=a.width, height=a.height, kills=a.kills,
                      round_s=a.round_s, autoplay=a.autoplay, countdown_s=a.countdown_s, frames=a.frames,
                      seed=a.seed, report=a.report, screenshot=a.screenshot, screenshot_frame=a.screenshot_frame)
    try:
        report = asyncio.run(ArenaApp(cfg, host.slots(), title=f"Adaptive Arena · LAN host · {host.name}",
                                      net=host).run())
    finally:
        host.close()
    if a.autoplay or a.frames:
        print(json.dumps({k: v for k, v in report.items() if k != "config"}, indent=2, default=str))


if __name__ == "__main__":
    main()
