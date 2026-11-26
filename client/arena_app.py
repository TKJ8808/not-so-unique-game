# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-4e4f2b38ba98d70422cf
"""Fighter arena: duel, free-for-all and team matches against AI fighters, or AI vs AI to watch.

Every fighter has the player's body (sim/fighters.py), so nobody gets better speed, health or
weapons. AI fighters are Pilots (client/pilot.py): a language model of your choice, or the
built-in playbook, calls a tactic every few seconds and scripted control carries it out with
human-like aim and reaction time. The loop works like client/app.py: fixed 20 Hz simulation
steps, rendering interpolated between steps, mouse look every frame, async for pygbag.

    python -m client.arena_app --ai none                          # duel against the playbook AI
    python -m client.arena_app --ai gguf:qwen2.5-1.5b-instruct-q4_k_m.gguf
    python -m client.arena_app --mode watch --ai <id> --ai <id> --ai none
    python -m client.arena_app --mode teams --team-size 2 --ai <id> --ai <id> --ai none
    python -m client.arena_app --control keys --ai gguf:qwen2.5-1.5b-instruct-q4_k_m.gguf   # the LLM presses keys

AI ids: python -m tools.ai_duel --list. The menu (python -m client) builds the same rosters.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
import random
import time
from collections import Counter
from dataclasses import asdict, dataclass

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame  # noqa: E402

from client import ui  # noqa: E402
from client.arena_hud import ArenaHud, clock, tactic_summary, tactic_time  # noqa: E402
from client.camera import Camera  # noqa: E402
from client.input_map import InputMapper  # noqa: E402
from client.key_pilot import KeyPilot  # noqa: E402
from client.pilot import DecisionWorker, Pilot  # noqa: E402
from settings import HEIGHT, WIDTH  # noqa: E402
from sim.fighters import FighterMatch  # noqa: E402
from sim.game import DT  # noqa: E402
from sim.inputs import PlayerInput  # noqa: E402

MAX_STEPS_PER_FRAME = 5
MODE_TITLES = {"duel": "Duel", "ffa": "Free-for-all", "teams": "Teams", "watch": "AI vs AI", "lan": "LAN match"}
TEAM_NAMES = {0: "Blue team", 1: "Red team"}
SKILLS = {"easy": 0.35, "normal": 0.6, "hard": 0.85}
SPECTATE_PITCH = 14.0


@dataclass
class Slot:
    """One fighter in the roster: the person at this PC (profile and remote None), an AI
    (profile), or a LAN player on another PC (remote = that player's id)."""
    name: str
    team: int
    profile: object | None = None
    engine: object | None = None
    skill: float = 0.6
    remote: int | None = None
    control: str = "tactics"           # AI with a model: "tactics" (calls plays) or "keys" (presses every key)

    @property
    def human(self) -> bool:
        return self.profile is None and self.remote is None


@dataclass
class ArenaConfig:
    mode: str = "duel"                 # duel | ffa | teams | watch
    renderer: str = "gl"               # gl | soft
    width: int = WIDTH
    height: int = HEIGHT
    fullscreen: bool = False
    camera: str = "FPS"
    kills: int = 5
    round_s: float = 180.0
    respawn_s: float = 3.0
    think_s: float = 2.5               # seconds between an AI's tactic calls
    control: str = "tactics"           # "keys": every AI with a model presses its own keys
    seed: int | None = None
    autoplay: bool = False             # the playbook plays the human slot (smoke tests, demos)
    countdown_s: float = 3.0
    frames: int = 0                    # stop after this many frames (0 = until quit)
    matches: int = 0                   # autoplay: stop after this many matches
    fps: int = 120
    report: str | None = None
    screenshot: str | None = None
    screenshot_frame: int = 300
    quit_pygame: bool = True           # False when the menu keeps the window afterwards


def make_slots(mode: str, profiles: list, skill: float = 0.6, team_size: int = 2, split: bool = False,
               load=None, control: str = "tactics") -> list[Slot]:
    """Roster for a mode. profiles: the AIs in order (teams: your teammates first, then the
    opponents). load(profile) returns the engine (default: client.ai_profiles.engine_for).
    control: "keys" lets every AI with a language model press its own keys (client/key_pilot.py);
    the built-in playbook always calls tactics."""
    if load is None:
        from client.ai_profiles import engine_for as load
    names: Counter = Counter()

    def ai(p, team):
        base = p.short
        names[base] += 1
        return Slot(base if names[base] == 1 else f"{base} #{names[base]}", team, p, load(p), skill,
                    control=control)

    if mode == "duel":
        return [Slot("You", 0), ai(profiles[0], 1)]
    if mode == "ffa":
        return [Slot("You", 0)] + [ai(p, i + 1) for i, p in enumerate(profiles)]
    if mode == "teams":
        mates, opps = profiles[:team_size - 1], profiles[team_size - 1:2 * team_size - 1]
        return [Slot("You", 0)] + [ai(p, 0) for p in mates] + [ai(p, 1) for p in opps]
    if mode == "watch":
        half = (len(profiles) + 1) // 2
        return [ai(p, (0 if i < half else 1) if split else i) for i, p in enumerate(profiles)]
    raise ValueError(f"unknown mode {mode!r}")


class ArenaApp:
    def __init__(self, cfg: ArenaConfig, slots: list[Slot], title: str = "Adaptive Arena", net=None):
        """net: a LAN host (client/lan_host.py) when people on other PCs play in this match."""
        if len(slots) < 2:
            raise ValueError("a match needs at least two fighters")
        self.cfg, self.slots, self.mode = cfg, slots, cfg.mode
        self.net = net
        self.online = net is not None          # in a LAN match the game goes on while you are paused
        pygame.init()
        if cfg.renderer == "gl":
            from client.scene_gl import GLScene as Scene
        else:
            from client.scene_soft import SoftScene as Scene
        flags = Scene.flags | (pygame.FULLSCREEN if cfg.fullscreen else 0)
        self.screen = pygame.display.set_mode((cfg.width, cfg.height), flags)
        pygame.display.set_caption(title)
        self.scene = Scene(cfg.width, cfg.height)
        self.overlay = pygame.Surface((cfg.width, cfg.height), pygame.SRCALPHA)
        self.hud = ArenaHud(cfg.width, cfg.height)
        self.camera = Camera(cfg.width, cfg.height)
        self.input = InputMapper(combat=True)
        self.clock = pygame.time.Clock()
        self.camera_mode = cfg.camera
        self.view_mode = cfg.camera
        self.running, self.paused = True, False
        self.exit_to = "menu"                    # what the menu should do next: menu | quit
        self.frames = self.steps = 0
        self.match_no = 0
        self.results: list[dict] = []
        self.last_result: dict | None = None
        self.match: FighterMatch | None = None
        self.t0 = time.perf_counter()
        self.human_idx = next((i for i, s in enumerate(slots) if s.human), None)
        self.autoplay = bool(cfg.autoplay and self.human_idx is not None)
        self._colors()
        self.matchup, self.subtitle = self._titles()
        self._new_match()

    # ---------------------------------------------------------------- setup
    def _colors(self) -> None:
        teams = sorted({s.team for s in self.slots})
        team_play = len(teams) < len(self.slots)
        self.team_names = {t: TEAM_NAMES.get(t, f"Team {t + 1}") for t in teams} if team_play else {}
        self.team_colors = {t: ui.TEAM_COLORS[i % len(ui.TEAM_COLORS)] for i, t in enumerate(teams)}
        self.colors = {}
        seen: Counter = Counter()
        for i, s in enumerate(self.slots):
            if team_play:
                base = self.team_colors[s.team]
                k = seen[s.team]
                seen[s.team] += 1
                self.colors[i] = tuple(int(c + (255 - c) * 0.22 * k) for c in base)
            else:
                self.colors[i] = ui.TEAM_COLORS[i % len(ui.TEAM_COLORS)]

    def _titles(self) -> tuple[str, str]:
        names = [s.name for s in self.slots]
        cfg = self.cfg
        if self.mode == "duel":
            matchup = f"{names[0]}  vs  {names[1]}"
        elif self.mode == "ffa":
            matchup = f"You  vs  {len(names) - 1} AI fighters"
        elif self.team_names:
            sides = []
            for t in sorted(self.team_names):
                sides.append(", ".join(s.name for s in self.slots if s.team == t))
            matchup = "  vs  ".join(sides)
        else:
            who = "AIs" if self.mode == "watch" else "fighters"
            matchup = "  vs  ".join(names) if len(names) <= 3 else f"{len(names)} {who}, everyone for themselves"
        sub = f"{MODE_TITLES.get(self.mode, self.mode)}   ·   first to {cfg.kills} kills   ·   {clock(cfg.round_s)}"
        return matchup, sub

    def _new_match(self) -> None:
        cfg = self.cfg
        self._close_pilots()
        seed = (cfg.seed + self.match_no) if cfg.seed is not None else random.randrange(1, 2 ** 31 - 1)
        specs = [{"name": s.name, "team": s.team, "info": self._slot_info(s)} for s in self.slots]
        m = FighterMatch(seed, specs, kills_to_win=cfg.kills, round_s=cfg.round_s, respawn_s=cfg.respawn_s)
        for i, (f, s) in enumerate(zip(m.fighters, self.slots)):
            if s.remote is not None:                 # a LAN player: their inputs arrive over the network
                f.controller = self.net.controller(s.remote, m)
                continue
            if s.human and not cfg.autoplay:
                f.controller = None
                continue
            eng = s.engine
            if eng is not None and (s.control == "keys" or cfg.control == "keys"):
                f.controller = KeyPilot(eng, name=f.name, seed=seed * 13 + i, zone=m.zone, zone_radius=m.zone_radius)
                continue
            f.controller = Pilot(engine=eng, skill=s.skill, seed=seed * 13 + i, think_s=cfg.think_s, name=f.name,
                                 zone=m.zone, zone_radius=m.zone_radius,
                                 worker=DecisionWorker(eng) if eng is not None else None)
        self.match, self.seed = m, seed
        self.human = m.fighters[self.human_idx] if self.human_idx is not None else None
        self.spec_id = 0 if self.human is None else self.human.id
        self.spec_yaw = m.fighters[self.spec_id].body.yaw
        self.state = "COUNTDOWN" if cfg.countdown_s > 0 else "PLAYING"
        self.count_left = cfg.countdown_s
        self.since_start = 99.0
        self.paused = False
        self.acc = 0.0
        self.prev = self._positions()
        self.draw_pos = dict(self.prev)
        self._last_draw: dict = {}
        self.walk: dict = {}
        self.fx = {"hit": 0.0, "damage": 0.0, "kill": 0.0}
        self.muzzle: dict = {}
        self.flash: dict = {}
        self.bubbles: dict = {}
        self.chat: list = []
        self.kill_feed: list = []
        self._said: dict = {}
        self.stats = {f.id: {"shots": 0, "hits": 0} for f in m.fighters}
        self.killed_by = None
        self.firing = False
        self._was_alive = True
        self.help_left = 8.0 if (self.match_no == 0 and self.human is not None and not self.autoplay) else 0.0
        self._prewarmed = False
        self.input.clear()
        self._grab(self.state in ("COUNTDOWN", "PLAYING") and self._human_playing())
        if self.net is not None:
            self.net.match_started(self)

    @staticmethod
    def _slot_info(s: Slot) -> str:
        if s.profile is not None:
            return s.profile.label
        return "LAN player" if s.remote is not None else "you"

    def _close_pilots(self) -> None:
        if self.match is None:
            return
        for f in self.match.fighters:
            w = getattr(f.controller, "worker", None)
            if w is not None:
                w.close()

    def _human_playing(self) -> bool:
        return self.human is not None and not self.autoplay

    def _grab(self, on: bool) -> None:
        pygame.event.set_grab(on)
        pygame.mouse.set_visible(not on)
        if on:
            pygame.mouse.get_rel()

    def _positions(self) -> dict:
        return {f.id: (f.body.x, f.body.y, f.body.z) for f in self.match.fighters}

    # ------------------------------------------------------------- per frame
    @property
    def focus(self):
        """The fighter the camera follows."""
        m, h = self.match, self.human
        if h is not None and not self.autoplay:
            if h.alive:
                return h
            k = m.fighters[self.killed_by] if self.killed_by is not None else None
            return k if (k is not None and k.alive) else h
        return m.fighters[self.spec_id]

    def _spectating(self) -> bool:
        return self.human is None or self.autoplay or not self.human.alive

    def _handle_events(self) -> None:
        m = self.match
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                self.running, self.exit_to = False, "quit"
                continue
            if self.state == "END":
                if ev.type == pygame.KEYDOWN:
                    if ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                        self._rematch()
                    elif ev.key == pygame.K_ESCAPE:
                        self.running = False
                continue
            if ev.type == pygame.WINDOWFOCUSLOST and self._human_playing() and not self.paused:
                self._set_paused(True)
                continue
            if ev.type == pygame.KEYDOWN:
                if ev.key == pygame.K_ESCAPE:
                    self._set_paused(not self.paused)
                    continue
                if self.paused:
                    if ev.key == pygame.K_q:
                        self._end_match("abort")
                    continue
                if ev.key == pygame.K_v and self._human_playing():
                    self.camera_mode = "TPS" if self.camera_mode == "FPS" else "FPS"
                elif ev.key == pygame.K_F1:
                    self.help_left = 8.0
                elif not self._human_playing():         # watching: pick who the camera follows
                    if ev.key == pygame.K_TAB:
                        self.spec_id = (self.spec_id + 1) % len(m.fighters)
                    elif pygame.K_1 <= ev.key <= pygame.K_9 and ev.key - pygame.K_1 < len(m.fighters):
                        self.spec_id = ev.key - pygame.K_1
            if ev.type == pygame.MOUSEBUTTONDOWN and self.paused:
                self._set_paused(False)
                continue
            if self._human_playing() and not self.paused and self.human.alive:
                self.input.handle_event(ev, m.t + self.acc)

    def _set_paused(self, on: bool) -> None:
        self.paused = on
        self._grab(not on and self._human_playing())
        if not on:
            self.input.clear()

    def _update(self, dt: float) -> None:
        m = self.match
        h = self.human
        dyaw, dpitch = self.input.take_look()
        if self._human_playing() and h.alive:
            h.body.yaw = (h.body.yaw + dyaw) % 360.0
            h.body.pitch = max(-65.0, min(65.0, h.body.pitch + dpitch))
        if self.state == "COUNTDOWN":
            self._prewarm()
            self.count_left -= dt
            if self.count_left <= 0:
                self.state, self.since_start = "PLAYING", 0.0
            return
        self.since_start += dt
        self.acc += dt
        n = 0
        while self.acc >= DT and n < MAX_STEPS_PER_FRAME and not m.outcome:
            self.prev = self._positions()
            inputs = {}
            for f in m.fighters:
                if not f.alive:
                    continue
                if f.controller is None:
                    inp = (PlayerInput() if self.paused else
                           self.input.build(pygame.key.get_pressed(), pygame.mouse.get_pressed()[0], m.t))
                else:
                    inp = f.controller.act(m.view(f), m.t, DT)
                if inp is None:                     # a LAN player's input is late: that fighter skips this step
                    continue
                inputs[f.id] = inp
                if f is self.focus:
                    self.firing = bool(inp.fire)
            m.step(inputs)
            self._effects()
            if self.net is not None:
                self.net.after_step(self)           # LAN: snapshot to every player
            self.acc -= DT
            n += 1
            self.steps += 1
        if n == MAX_STEPS_PER_FRAME:
            self.acc = min(self.acc, DT)            # after a stall, do not try to catch up
        for d in (self.fx, self.muzzle, self.flash):
            for k in d:
                d[k] = max(0.0, d[k] - dt)
        self.help_left = max(0.0, self.help_left - dt)
        if h is not None:
            if h.alive and not self._was_alive:
                self.input.clear()                  # respawned: drop keys pressed while dead
                self.killed_by = None
            self._was_alive = h.alive
        self._speech()
        if m.outcome:
            self._end_match()

    def _prewarm(self) -> None:
        """During the countdown, ask every model for its opening tactic so it is ready at the start."""
        if self._prewarmed:
            return
        self._prewarmed = True
        m = self.match
        for f in m.fighters:
            p = f.controller
            if getattr(p, "worker", None) is not None:
                p.worker.submit(p.report(m.view(f), 0.0))

    def _effects(self) -> None:
        m = self.match
        for f in m.fighters:
            for ev in f.events:
                k = ev["kind"]
                if k == "shot":
                    self.muzzle[f.id] = 0.07
                    self.stats[f.id]["shots"] += 1
                elif k == "hit":
                    self.stats[f.id]["hits"] += 1
                    if f is self.human:
                        self.fx["hit"] = 0.15
                elif k == "damage_taken":
                    self.flash[f.id] = 0.12
                    if f is self.human:
                        self.fx["damage"] = 0.4
                elif k == "kill":
                    self.kill_feed.append((m.t, f.id, ev["bot"]))
                    if f is self.human:
                        self.fx["kill"] = 1.2
                elif k == "death" and f is self.human:
                    self.killed_by = ev.get("source")
        self.kill_feed = self.kill_feed[-12:]

    def _speech(self) -> None:
        m = self.match
        for f in m.fighters:
            p = f.controller
            if not getattr(p, "say", "") or self._said.get(f.id) == p.say_t:
                continue
            self._said[f.id] = p.say_t
            self.bubbles[f.id] = (p.say, m.t)
            self.chat.append((m.t, f.id, p.say))
        self.chat = self.chat[-20:]

    # ------------------------------------------------------------ match end
    def _end_match(self, outcome: str | None = None) -> None:
        if self.state == "END":
            return
        res = self._result(outcome or self.match.outcome or "abort")
        self.results.append(res)
        self.last_result = res
        self.match_no += 1
        self.state = "END"
        self.paused = False
        self.end_t = time.perf_counter()
        self._close_pilots()
        self._grab(False)
        if self.net is not None:
            self.net.match_ended(self)

    def _result(self, outcome: str) -> dict:
        m = self.match
        tk = m.team_kills()
        best = max(tk, key=lambda t: (tk[t], -t)) if tk else None
        if outcome in ("draw", "abort") or best is None:
            winner = None
        elif self.team_names:
            winner = self.team_names[best]
        else:
            winner = next(f.name for f in m.fighters if f.team == best)
        rows = []
        for f in m.fighters:
            st = self.stats[f.id]
            row = {"id": f.id, "name": f.name, "ai": f.info, "team": f.team, "kills": f.kills, "deaths": f.deaths,
                   "damage": round(f.damage), "shots": st["shots"], "hits": st["hits"],
                   "accuracy": round(st["hits"] / st["shots"], 3) if st["shots"] else 0.0}
            p = f.controller
            if p is None:
                row.update({"tactics_text": "-", "answers_text": "you", "last_line": ""})
            elif isinstance(p, KeyPilot):
                s = p.stats()
                row.update(s)
                row["tactics_text"] = "keys: " + p.summary()
                row["answers_text"] = ("no answers yet" if s["calls"] == 0 else
                                       f"{s['valid']} of {s['calls']} had keys · first key "
                                       f"{(s['first_key_p50_s'] or 0):.2f} s · model drove {s['llm_share']:.0%}")
                row["model_failing"] = bool(s["valid"] == 0 and s["errors"] > 0)
                row["last_line"] = ""
            elif not isinstance(p, Pilot):                # a LAN player on another PC
                row.update({"tactics_text": "-", "last_line": "",
                            "answers_text": "LAN player" if p.player.connected else "LAN player (left)"})
            else:
                s = p.stats()
                row.update(s)
                row["tactic_seconds"] = {k: round(v, 1) for k, v in tactic_time(p.history, m.t).items()}
                row["tactics_text"] = tactic_summary(p.history, m.t)
                if p.worker is None:
                    row["answers_text"] = "playbook, no model"
                elif s["calls"] == 0:
                    row["answers_text"] = "no answers yet"
                else:
                    row["answers_text"] = f"{s['valid']} of {s['calls']} used · {s['p50_s']} s each"
                row["model_failing"] = bool(p.worker is not None and s["valid"] == 0 and s["errors"] > 0)
                row["last_line"] = p.say
            rows.append(row)
        return {"match": self.match_no, "mode": self.mode, "seed": self.seed, "outcome": outcome, "winner": winner,
                "winner_team": best if winner else None, "duration_s": round(m.t, 1), "fighters": rows}

    def end_title(self) -> tuple[str, tuple]:
        res = self.last_result or {}
        if res.get("outcome") == "abort":
            return "Match left", ui.MUTED
        if not res.get("winner"):
            return "Draw", ui.WARN
        if self._human_playing():
            if res["winner_team"] == self.human.team:
                return ("Your team wins!" if self.team_names else "You win!"), ui.GOOD
            return f"{res['winner']} wins", ui.BAD
        return f"{res['winner']} wins", ui.ACCENT

    def end_footer(self) -> str:
        if self.autoplay:
            return "Next match starting..."
        if self.net is not None:
            return "Enter: play again        Esc: back to the lobby"
        return "Enter: play again        Esc: back to the menu"

    def _rematch(self) -> None:
        if self.cfg.matches and self.match_no >= self.cfg.matches:
            self.running = False
            return
        self._new_match()

    def _end_tick(self) -> None:
        """Scripted runs (autoplay, or watching with a frame limit) start the next match by themselves."""
        if (self.autoplay or (self.human is None and self.cfg.frames)) and time.perf_counter() - self.end_t > 2.0:
            self._rematch()

    # ---------------------------------------------------------------- render
    def _interpolate(self) -> None:
        m = self.match
        a = min(1.0, self.acc / DT) if (self.state == "PLAYING" and not self.paused) else 1.0
        for f in m.fighters:
            b = f.body
            cur = (b.x, b.y, b.z)
            p0 = self.prev.get(f.id, cur)
            if abs(cur[0] - p0[0]) + abs(cur[2] - p0[2]) > 6.0:      # respawned: no sliding across the map
                p0 = cur
            pos = (p0[0] + (cur[0] - p0[0]) * a, p0[1] + (cur[1] - p0[1]) * a, p0[2] + (cur[2] - p0[2]) * a)
            last = self._last_draw.get(f.id)
            if last is not None:
                d = math.hypot(pos[0] - last[0], pos[2] - last[2])
                w = self.walk.get(f.id, 0.0)
                if 0.002 < d < 2.0:
                    self.walk[f.id] = w + d * 2.8
                elif d <= 0.002:
                    self.walk[f.id] = round(w / math.pi) * math.pi       # standing: legs together
            self._last_draw[f.id] = pos
            self.draw_pos[f.id] = pos

    def _camera_view(self, dt: float):
        f = self.focus
        pos = self.draw_pos[f.id]
        if f is self.human and f.alive:
            self.spec_yaw = f.body.yaw
            if getattr(f.body, "crouching", False) and self.camera_mode == "FPS":
                pos = (pos[0], pos[1] - 0.55, pos[2])          # crouched: the eye is lower
            return pos, f.body.yaw, f.body.pitch, self.camera_mode
        diff = ((f.body.yaw - self.spec_yaw + 540.0) % 360.0) - 180.0
        self.spec_yaw = (self.spec_yaw + diff * min(1.0, dt * 4.0)) % 360.0
        return pos, self.spec_yaw, SPECTATE_PITCH, "TPS"

    def _render(self, dt: float) -> None:
        m = self.match
        self._interpolate()
        pos, yaw, pitch, mode = self._camera_view(dt)
        self.view_mode = mode
        self.camera.look(pos, yaw, pitch, mode)
        focus = self.focus
        actors = []
        for f in m.fighters:
            if not f.alive or (f is focus and mode == "FPS"):
                continue
            b = f.body
            actors.append({"kind": "fighter", "pos": self.draw_pos[f.id], "yaw": b.yaw, "color": self.colors[f.id],
                           "flash": self.flash.get(f.id, 0.0), "shield": b.shield_timer,
                           "muzzle": self.muzzle.get(f.id, 0.0), "walk": self.walk.get(f.id, 0.0),
                           "crouch": bool(getattr(b, "crouching", False)),
                           "parry": float(getattr(b, "parry_timer", 0.0))})
        bullets = self._bullets()
        self.overlay.fill((0, 0, 0, 0))
        self.hud.draw(self.overlay, self)
        gun = None
        if mode == "FPS" and focus.alive:
            gun = (focus.body.fire_timer, self.firing)
        self.scene.draw_world(m.arena, actors, bullets, {"pos": pos, "yaw": yaw, "pitch": pitch}, self.overlay, mode,
                              gun=gun, dt=dt)

    def _bullet_color(self, owner: int):
        c = self.colors.get(owner, ui.WARN)
        return tuple(int(v + (255 - v) * 0.45) for v in c)

    def _bullets(self) -> list:
        """(position, colour, velocity) of every bullet, moved on to the time being drawn."""
        a = (min(1.0, self.acc / DT) if (self.state == "PLAYING" and not self.paused) else 1.0) * DT
        return [((bl.x + bl.vx * a, bl.y + bl.vy * a, bl.z + bl.vz * a), self._bullet_color(bl.owner),
                 (bl.vx, bl.vy, bl.vz)) for bl in self.match.bullets]

    def _network(self) -> None:
        """Once per frame. LAN host: players' inputs in, joins and leaves handled."""
        if self.net is not None:
            self.net.tick(self)

    def _report_extra(self) -> dict:
        return self.net.report() if self.net is not None and hasattr(self.net, "report") else {}

    # ------------------------------------------------------------------ loop
    async def run(self) -> dict:
        try:
            while self.running:
                dt = min(0.25, self.clock.tick(self.cfg.fps) / 1000.0)
                self._handle_events()
                self._network()
                # a LAN match never pauses for everyone: the pause screen only stops your own fighter
                if self.state in ("COUNTDOWN", "PLAYING") and (not self.paused or self.online):
                    self._update(dt)
                elif self.state == "END":
                    self._end_tick()
                if self.running:
                    self._render(dt)
                    if self.cfg.screenshot and self.frames == self.cfg.screenshot_frame:
                        self._save_screenshot(self.cfg.screenshot)
                self.frames += 1
                if self.cfg.frames and self.frames >= self.cfg.frames:
                    self.running = False
                await asyncio.sleep(0)
        finally:
            report = self._shutdown()
        return report

    def _save_screenshot(self, path: str) -> None:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        if self.cfg.renderer == "gl":
            from OpenGL.GL import GL_RGB, GL_UNSIGNED_BYTE, glReadPixels
            data = glReadPixels(0, 0, self.cfg.width, self.cfg.height, GL_RGB, GL_UNSIGNED_BYTE)
            img = pygame.image.fromstring(bytes(data), (self.cfg.width, self.cfg.height), "RGB", True)
        else:
            img = pygame.display.get_surface().copy()
        pygame.image.save(img, path)

    def _shutdown(self) -> dict:
        if self.state != "END" and self.match is not None:
            self._end_match("abort")
        self._close_pilots()
        if self.net is not None:
            self.net.app_closed(self)
        wall = time.perf_counter() - self.t0
        report = {"config": asdict(self.cfg), "roster": [{"name": s.name, "team": s.team, "ai": self._slot_info(s)}
                                                         for s in self.slots],
                  "frames": self.frames, "wall_s": round(wall, 2), "fps": round(self.frames / max(wall, 1e-6), 1),
                  "sim_steps": self.steps, "matches": self.results}
        report.update(self._report_extra())
        try:
            self._grab(False)
        except pygame.error:
            pass
        if self.cfg.quit_pygame:
            pygame.quit()
        if self.cfg.report:
            os.makedirs(os.path.dirname(os.path.abspath(self.cfg.report)), exist_ok=True)
            with open(self.cfg.report, "w", encoding="utf-8") as fh:
                json.dump(report, fh, indent=2, default=str)
        return report


# ---------------------------------------------------------------------- CLI
def main(argv=None) -> None:
    from client.ai_profiles import NONE_PROFILE, discover
    d = ArenaConfig()
    ap = argparse.ArgumentParser(prog="python -m client.arena_app", description="Fighter arena against any AI")
    ap.add_argument("--mode", choices=list(MODE_TITLES), default=d.mode)
    ap.add_argument("--ai", action="append", default=[], help="AI id (python -m tools.ai_duel --list); repeat")
    ap.add_argument("--team-size", type=int, choices=[2, 3], default=2)
    ap.add_argument("--split", action="store_true", help="watch mode: two teams instead of free-for-all")
    ap.add_argument("--difficulty", choices=list(SKILLS), default="normal")
    ap.add_argument("--kills", type=int, default=d.kills)
    ap.add_argument("--round-s", type=float, default=d.round_s)
    ap.add_argument("--think-s", type=float, default=d.think_s)
    ap.add_argument("--control", choices=["tactics", "keys"], default=d.control,
                    help="keys: every AI with a language model presses its own keys (client/key_pilot.py)")
    ap.add_argument("--renderer", choices=["gl", "soft"], default=d.renderer)
    ap.add_argument("--camera", choices=["FPS", "TPS"], default=d.camera)
    ap.add_argument("--width", type=int, default=d.width)
    ap.add_argument("--height", type=int, default=d.height)
    ap.add_argument("--fullscreen", action="store_true")
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--autoplay", action="store_true", help="the playbook plays your slot")
    ap.add_argument("--countdown-s", type=float, default=d.countdown_s)
    ap.add_argument("--frames", type=int, default=0)
    ap.add_argument("--matches", type=int, default=0)
    ap.add_argument("--fps", type=int, default=d.fps)
    ap.add_argument("--report", default=None)
    ap.add_argument("--screenshot", default=None)
    ap.add_argument("--screenshot-frame", type=int, default=d.screenshot_frame)
    a = ap.parse_args(argv)
    found = {p.id: p for p in discover()}
    need = {"duel": 1, "ffa": 1, "teams": 2 * a.team_size - 1, "watch": 2}[a.mode]
    ids = list(a.ai) or ["none"]
    while len(ids) < need:
        ids.append("none")
    missing = [i for i in ids if i != "none" and i not in found]
    if missing:
        raise SystemExit(f"unknown AI id(s): {missing}; see python -m tools.ai_duel --list")
    profiles = [found.get(i, NONE_PROFILE) if i != "none" else NONE_PROFILE for i in ids]
    print("loading:", ", ".join(p.label for p in profiles), flush=True)
    slots = make_slots(a.mode, profiles, SKILLS[a.difficulty], a.team_size, a.split, control=a.control)
    cfg = ArenaConfig(mode=a.mode, renderer=a.renderer, width=a.width, height=a.height, fullscreen=a.fullscreen,
                      camera=a.camera, kills=a.kills, round_s=a.round_s, think_s=a.think_s, seed=a.seed,
                      autoplay=a.autoplay, countdown_s=a.countdown_s, frames=a.frames, matches=a.matches, fps=a.fps,
                      report=a.report, screenshot=a.screenshot, screenshot_frame=a.screenshot_frame)
    report = asyncio.run(ArenaApp(cfg, slots, title=f"Adaptive Arena · {MODE_TITLES[a.mode]}").run())
    if a.autoplay or a.frames:
        print(json.dumps({k: v for k, v in report.items() if k != "config"}, indent=2, default=str))


if __name__ == "__main__":
    main()
