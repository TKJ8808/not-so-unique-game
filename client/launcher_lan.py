# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-9ee503f71ef71bc66e67
"""LAN party screens of the main menu: host a game, find games on the network, the lobbies.

Mixed into client/launcher.py's Launcher. Screens:
- lan: your name, Host a game, the games found on this network, Join by address
- lan_host: your lobby (rules, fighters, add AIs to a team, Start)
- lan_client: the host's lobby as a guest (switch team, Leave)
"""
from __future__ import annotations

import json
import math
import os
import random

import pygame

from client import ai_profiles as aip
from client import lan_net as net
from client import ui
from client.ui import ACCENT, BAD, GOOD, MUTED, TEXT, WARN

PROFILE_FILE = os.path.join(aip.ROOT, "data", "lan_profile.json")
TEAM_LABELS = ["Blue", "Red"]
MODE_LABELS = {"ffa": "Free-for-all", "teams": "Blue vs Red"}


def _load_name() -> str:
    try:
        with open(PROFILE_FILE, "r", encoding="utf-8") as fh:
            return net.clean_name(json.load(fh).get("name", ""), "")
    except (OSError, ValueError, AttributeError):
        return ""


def _save_name(name: str) -> None:
    os.makedirs(os.path.dirname(PROFILE_FILE), exist_ok=True)
    with open(PROFILE_FILE, "w", encoding="utf-8") as fh:
        json.dump({"name": name}, fh)


class LanScreens:
    # ---------------------------------------------------------------- state
    def _lan_init(self) -> None:
        self.lan_host = None
        self.lan_client = None
        self.finder = None
        self.lan_last_mid = None
        self.pick_for = None                     # ("lan", team): the AI picker adds an AI to the lobby
        self.lan_name = ui.TextInput((0, 0, 10, 10), value=_load_name() or f"Player {random.randint(100, 999)}")
        self.join_in = ui.TextInput((0, 0, 10, 10), placeholder="192.168.1.20")
        self.opts.setdefault("lan_mode", 1)

    def _open_finder(self) -> None:
        if self.finder is None:
            self.finder = net.Finder()

    def _close_finder(self) -> None:
        if self.finder is not None:
            self.finder.close()
            self.finder = None

    def _my_name(self) -> str:
        name = net.clean_name(self.lan_name.value)
        self.lan_name.value = name
        _save_name(name)
        return name

    def _lan_close_all(self) -> None:
        self._close_finder()
        if self.lan_host is not None:
            self.lan_host.close()
            self.lan_host = None
        if self.lan_client is not None:
            self.lan_client.leave()
            self.lan_client = None

    def _lan_rules(self) -> None:
        from client.launcher import DIFFICULTY, KILLS, TIMES
        if self.lan_host is not None:
            o = self.opts
            self.lan_host.set_rules("teams" if o["lan_mode"] else "ffa", KILLS[o["kills"]], TIMES[o["time"]][0],
                                    DIFFICULTY[o["difficulty"]][1])

    # ---------------------------------------------------------------- ticks
    def _lan_tick(self) -> None:
        if self.finder is not None and self.screen == "lan":
            self.finder.tick()
        if self.lan_host is not None:
            self.lan_host.tick()
        c = self.lan_client
        if c is None:
            return
        c.tick()
        if c.state == "closed":
            self.note, self.note_col = c.error, BAD
            self.lan_client = None
            if self.screen == "lan_client":
                self.screen = "lan"
                self._open_finder()
        elif (c.start is not None and c.start.get("mid") != self.lan_last_mid and self.screen == "lan_client"
              and self.launch is None):
            self.launch = {"mode": "lan_client"}

    # --------------------------------------------------------------- events
    def _lan_event(self, ev) -> bool:
        """Text fields of the LAN screen. True when the event was used."""
        if self.screen != "lan":
            return False
        if self.lan_name.handle(ev):
            return True
        if self.join_in.handle(ev):
            self._lan_click("lan_join_addr")
            return True
        typing = self.lan_name.focus or self.join_in.focus
        return ev.type == pygame.KEYDOWN and typing and ev.key != pygame.K_ESCAPE

    def _lan_join(self, addr) -> None:
        from client.lan_client import LanClient
        try:
            self.lan_client = LanClient(addr, self._my_name())
        except OSError as exc:
            self.note, self.note_col = f"Could not reach {addr[0]}: {exc}", BAD
            return
        self.lan_last_mid = None
        self._close_finder()
        self.screen = "lan_client"

    def _lan_click(self, key: str) -> bool:
        kind, _, val = key.partition(":")
        h, c = self.lan_host, self.lan_client
        if key == "lan":
            self.screen = "lan"
            self._open_finder()
        elif key == "lan_host":
            from client.lan_host import LanHost
            try:
                self.lan_host = LanHost(self._my_name())
            except OSError as exc:
                self.note, self.note_col = f"Could not host: {exc}", BAD
                return True
            self._lan_rules()
            self._close_finder()
            self.screen = "lan_host"
        elif key == "lan_join_addr":
            addr = net.parse_address(self.join_in.value)
            if addr is None:
                self.note, self.note_col = "That does not look like an address, for example 192.168.1.20", BAD
            else:
                self._lan_join(addr)
        elif kind == "game" and self.finder is not None:
            games = self.finder.list()
            if int(val) < len(games):
                self._lan_join(games[int(val)]["addr"])
        elif kind == "lan_team" and h is not None:
            who, _, ident = val.partition(":")
            i = int(ident)
            if who == "ai":
                h.set_ai_team(i, 1 - h.ais[i]["team"])
            else:
                team = h.host_team if i == 0 else h.players[i].team
                h.set_team(i, 1 - team)
        elif kind == "lan_rm" and h is not None:
            h.remove_ai(int(val))
        elif kind == "lan_add_ai" and h is not None:
            self.pick_for, self.pick_slot = ("lan", int(val)), None
            self.pick_index, self.scroll = 0, 0
            self.screen = "pick"
        elif key == "lan_start" and h is not None:
            if h.can_start()[0]:
                self.launch = {"mode": "lan_host"}
        elif key == "lan_close":
            if h is not None:
                h.close()
                self.lan_host = None
            self.screen = "lan"
            self._open_finder()
        elif key == "lan_switch" and c is not None and c.lobby:
            mine = next((p for p in c.lobby.get("players", []) if p[0] == c.pid), None)
            if mine is not None:
                c.set_team(1 - int(mine[2]))
        elif key == "lan_leave":
            if c is not None:
                c.leave()
                self.lan_client = None
            self.screen = "lan"
            self._open_finder()
        else:
            return False
        return True

    def _lan_back(self) -> bool:
        if self.screen == "lan":
            self._close_finder()
            self.screen = "main"
        elif self.screen == "lan_host":
            self._lan_click("lan_close")
        elif self.screen == "lan_client":
            self._lan_click("lan_leave")
        elif self.screen == "pick" and self.pick_for is not None:
            self.pick_for = None
            self.screen = "lan_host"
        else:
            return False
        return True

    def _lan_pick(self, profile) -> None:
        """The AI picker's "Use this AI" while adding an AI to the lobby."""
        team = self.pick_for[1]
        self.pick_for = None
        if self.lan_host is not None:
            self.lan_host.add_ai(profile, team)
        self.screen = "lan_host"

    # -------------------------------------------------------------- drawing
    def _fighter_row(self, x, y, w, color, name, tag, tag_col=MUTED) -> None:
        s = self.surf
        ui.panel(s, (x, y, w, 40), (16, 20, 40, 200), None, radius=7)
        pygame.draw.rect(s, color, (x + 8, y + 7, 5, 26), border_radius=2)
        ui.text(s, ui.ellipsize(name, ui.font(16, bold=True), 230), (x + 22, y + 20), 16, TEXT, bold=True,
                anchor="midleft")
        ui.text(s, ui.ellipsize(tag, ui.font(13), w - 470), (x + 262, y + 20), 13, tag_col, anchor="midleft")

    def _draw_lan(self) -> None:
        s = self.surf
        self._title("LAN party", "Play with people on the same Wi-Fi or network. One PC hosts: it runs the match and "
                                 "every AI, and everyone else joins it. Free-for-all or Blue vs Red, any mix of people "
                                 "and AIs on each side.")
        lx, ly, lw, lh = 40, 140, 560, self.h - 140 - 104
        ui.panel(s, (lx, ly, lw, lh))
        ui.text(s, "Your name", (lx + 20, ly + 16), 14, MUTED, bold=True)
        self.lan_name.rect = pygame.Rect(lx + 20, ly + 38, lw - 40, 42)
        self.lan_name.draw(s)
        self._button("lan_host", (lx + 20, ly + 100, lw - 40, 72), "Host a game", "Your PC runs the match; others join it")
        tips = ["The first time you host, Windows asks whether Python may use the network: allow it on private "
                "networks.",
                "Everyone needs this game on their PC. Guest and public Wi-Fi often stop PCs from seeing each other; "
                "a home network or a phone hotspot works.",
                "Nothing from a LAN match is recorded or sent anywhere outside the PCs in it."]
        y = ly + 196
        for t in tips:
            for ln in ui.wrap(t, ui.font(14), lw - 40):
                ui.text(s, ln, (lx + 20, y), 14, MUTED)
                y += 20
            y += 10
        rx, rw = 630, self.w - 630 - 40
        ui.panel(s, (rx, ly, rw, lh))
        ui.text(s, "Games on this network", (rx + 20, ly + 16), 18, TEXT, bold=True)
        games = self.finder.list() if self.finder is not None else []
        y = ly + 52
        if not games:
            dots = "." * (1 + int(self.t * 2) % 3)
            ui.text(s, f"Looking for games{dots}", (rx + 20, y + 6), 15, MUTED)
        for i, g in enumerate(games[:5]):
            r = pygame.Rect(rx + 12, y, rw - 24, 54)
            self.rows[f"game:{i}"] = r
            hov = r.collidepoint(self.mouse)
            ui.panel(s, r, (28, 40, 76, 235) if hov else (16, 20, 40, 200), ACCENT if hov else None, radius=8)
            ui.text(s, ui.ellipsize(g["name"], ui.font(16, bold=True), rw - 60), (r.x + 14, r.y + 8), 16, TEXT, bold=True)
            where = "in a match, join when it ends" if g["state"] == "playing" else "in the lobby, click to join"
            sub = (f"{MODE_LABELS.get(g['mode'], g['mode'])} · {g['players']} of {g['max']} fighters · {where} · "
                   f"{g['addr'][0]}")
            ui.text(s, ui.ellipsize(sub, ui.font(13), rw - 60), (r.x + 14, r.y + 31), 13,
                    WARN if g["state"] == "playing" else MUTED)
            y += 60
        jy = ly + lh - 92
        ui.text(s, "Or join by address (the host's lobby shows it)", (rx + 20, jy), 14, MUTED, bold=True)
        self.join_in.rect = pygame.Rect(rx + 20, jy + 22, rw - 200, 42)
        self.join_in.draw(s)
        self._button("lan_join_addr", (rx + rw - 166, jy + 22, 146, 42), "Join", enabled=bool(self.join_in.value.strip()))
        self._button("back", (40, self.h - 88, 170, 50), "Back")

    def _draw_lan_host(self) -> None:
        from client.lan_net import MAX_FIGHTERS
        s, h = self.surf, self.lan_host
        if h is None:
            self.screen = "lan"
            return
        addrs = ", ".join(h.addresses())
        self._title(f"Your LAN game: {h.name}",
                    f"Others on this network see it under LAN party, or join at {addrs} (port {h.port}).")
        lx, ly, lw, lh = 40, 140, 700, self.h - 140 - 104
        ui.panel(s, (lx, ly, lw, lh))
        ui.text(s, f"Fighters  ·  {h.count()} of {MAX_FIGHTERS}", (lx + 20, ly + 14), 18, TEXT, bold=True)
        teams = h.mode == "teams"
        rows = [("host", 0, h.name, h.host_team, "you, the host")]
        rows += [("pl", p.pid, p.name, p.team, "joined from " + p.addr[0]) for p in
                 sorted(h.players.values(), key=lambda p: p.pid) if p.connected]
        y = ly + 48
        for i, (kind, ident, name, team, tag) in enumerate(rows):
            color = ui.TEAM_COLORS[team] if teams else ui.TEAM_COLORS[i % len(ui.TEAM_COLORS)]
            self._fighter_row(lx + 14, y, lw - 28, color, name, tag)
            if teams:
                self._button(f"lan_team:p:{ident}", (lx + lw - 124, y + 4, 96, 32), TEAM_LABELS[team])
            y += 44
        for i, a in enumerate(h.ais):
            n = len(rows) + i
            color = ui.TEAM_COLORS[a["team"]] if teams else ui.TEAM_COLORS[n % len(ui.TEAM_COLORS)]
            if a["error"]:
                tag, tcol = f"failed: {a['error']}", BAD
            elif not a["ready"]:
                tag, tcol = "loading the model...", ACCENT
            else:
                tag, tcol = f"AI · {a['profile'].label}", MUTED
            self._fighter_row(lx + 14, y, lw - 28, color, a["profile"].short, tag, tcol)
            self._button(f"lan_rm:{i}", (lx + lw - 124 - (104 if teams else 0), y + 4, 96, 32), "Remove")
            if teams:
                self._button(f"lan_team:ai:{i}", (lx + lw - 124, y + 4, 96, 32), TEAM_LABELS[a["team"]])
            y += 44
        room = h.count() < MAX_FIGHTERS
        if teams:
            self._button("lan_add_ai:0", (lx + 14, y + 6, 200, 40), "+ AI to Blue", enabled=room)
            self._button("lan_add_ai:1", (lx + 226, y + 6, 200, 40), "+ AI to Red", enabled=room)
        else:
            self._button("lan_add_ai:0", (lx + 14, y + 6, 200, 40), "+ Add an AI", enabled=room)
        rx, rw = 770, self.w - 770 - 40
        ui.panel(s, (rx, ly, rw, lh))
        ui.text(s, "Rules", (rx + 20, ly + 14), 18, TEXT, bold=True)
        from client.launcher import CAMERAS, DIFFICULTY, KILLS, RENDERERS, TIMES
        y = ly + 48
        for label, key, options in (("Game type", "lan_mode", ["Free-for-all", "Blue vs Red"]),
                                    ("First to", "kills", [f"{k} kills" for k in KILLS]),
                                    ("Time limit", "time", [t[1] for t in TIMES]),
                                    ("AI aim and reflexes", "difficulty", [d[0] for d in DIFFICULTY]),
                                    ("Your camera", "camera", [c[1] for c in CAMERAS]),
                                    ("Your graphics", "renderer", [r[1] for r in RENDERERS])):
            ui.text(s, label, (rx + 20, y), 14, MUTED, bold=True)
            self._seg(key, (rx + 20, y + 22, rw - 40, 36), options)
            y += 68
        ok, why = h.can_start()
        self._button("lan_close", (40, self.h - 88, 190, 50), "Close the game")
        start = self._button("lan_start", (self.w - 270, self.h - 88, 230, 50), "Start match", enabled=ok)
        hint = why or "Everyone in the lobby plays. People who join later wait for the next match."
        ui.text(s, ui.ellipsize(hint, ui.font(14), start.rect.x - 270), (250, self.h - 63), 14, WARN if why else MUTED,
                anchor="midleft")

    def _draw_lan_client(self) -> None:
        s, c = self.surf, self.lan_client
        cx = self.w // 2
        if c is None:
            self.screen = "lan"
            return
        if c.state == "joining" or c.lobby is None:
            self._title("Joining...", f"Asking {c.addr[0]} (port {c.addr[1]}) to let you in.")
            a = self.t * 4.0
            for k in range(10):
                ang = a + k * math.pi / 5
                pygame.draw.circle(s, ui.TEAM_COLORS[k % 3], (int(cx + math.cos(ang) * 34),
                                                             int(self.h // 2 + math.sin(ang) * 34)), int(3 + k * 0.6))
            self._button("lan_leave", (40, self.h - 88, 170, 50), "Cancel")
            return
        lob = c.lobby
        teams = lob.get("mode") == "teams"
        self._title(f"{lob.get('name', 'Host')}'s game", "Waiting for the host to start the match."
                    + (" You can switch team while you wait." if teams else ""))
        lx, ly, lw, lh = 40, 140, 700, self.h - 140 - 104
        ui.panel(s, (lx, ly, lw, lh))
        players, ais = lob.get("players", []), lob.get("ais", [])
        ui.text(s, f"Fighters  ·  {len(players) + len(ais)} of {lob.get('max', 8)}", (lx + 20, ly + 14), 18, TEXT,
                bold=True)
        y = ly + 48
        n = 0
        for pid, name, team, is_host in players:
            color = ui.TEAM_COLORS[int(team) % 2] if teams else ui.TEAM_COLORS[n % len(ui.TEAM_COLORS)]
            me = pid == c.pid
            tag = ("you" if me else ("host" if is_host else "player")) + (f" · {TEAM_LABELS[int(team) % 2]}" if teams else "")
            self._fighter_row(lx + 14, y, lw - 28, color, str(name), tag, ACCENT if me else MUTED)
            if me and teams:
                self._button("lan_switch", (lx + lw - 184, y + 4, 156, 32), f"Switch to {TEAM_LABELS[1 - int(team) % 2]}")
            y += 44
            n += 1
        for name, team, ready, label in ais:
            color = ui.TEAM_COLORS[int(team) % 2] if teams else ui.TEAM_COLORS[n % len(ui.TEAM_COLORS)]
            tag = f"AI · {label}" + (f" · {TEAM_LABELS[int(team) % 2]}" if teams else "") + ("" if ready else " · loading")
            self._fighter_row(lx + 14, y, lw - 28, color, str(name), tag)
            y += 44
            n += 1
        from client.launcher import CAMERAS, RENDERERS
        rx, rw = 770, self.w - 770 - 40
        ui.panel(s, (rx, ly, rw, lh))
        ui.text(s, "Rules", (rx + 20, ly + 14), 18, TEXT, bold=True)
        skill = lob.get("skill", 0.6)
        aim = "Easy" if skill < 0.5 else ("Hard" if skill > 0.7 else "Normal")
        y = ly + 50
        for k, v in (("Game type", MODE_LABELS.get(lob.get("mode"), "")), ("First to", f"{lob.get('kills', 5)} kills"),
                     ("Time limit", f"{int(lob.get('time', 180)) // 60} min"), ("AI aim and reflexes", aim)):
            ui.text(s, k, (rx + 20, y), 15, MUTED)
            ui.text(s, v, (rx + rw - 20, y), 15, TEXT, bold=True, anchor="topright")
            y += 30
        y += 14
        for label, key, options in (("Your camera", "camera", [c2[1] for c2 in CAMERAS]),
                                    ("Your graphics", "renderer", [r[1] for r in RENDERERS])):
            ui.text(s, label, (rx + 20, y), 14, MUTED, bold=True)
            self._seg(key, (rx + 20, y + 22, rw - 40, 36), options)
            y += 68
        self._button("lan_leave", (40, self.h - 88, 170, 50), "Leave")
        ui.text(s, "The match starts when the host presses Start.", (230, self.h - 63), 14, GOOD, anchor="midleft")

    # ----------------------------------------------------------------- play
    async def _lan_play(self, launch: dict) -> tuple[str, str]:
        """Run a LAN match. Returns (exit_to, the menu screen to show next)."""
        from client.arena_app import ArenaApp, ArenaConfig
        from client.launcher import CAMERAS, KILLS, RENDERERS, TIMES
        o = self.opts
        cfg = ArenaConfig(mode="lan", renderer=RENDERERS[o["renderer"]][0], camera=CAMERAS[o["camera"]][0],
                          kills=KILLS[o["kills"]], round_s=TIMES[o["time"]][0], width=self.w, height=self.h,
                          fullscreen=self.fullscreen, quit_pygame=False)
        if launch["mode"] == "lan_host":
            h = self.lan_host
            exit_to = "menu"
            try:
                app = ArenaApp(cfg, h.slots(), title=f"Adaptive Arena · LAN · {h.name}", net=h)
                await app.run()
                exit_to = app.exit_to
            finally:
                if h.state == "playing":           # the match screen failed to close normally
                    h.app_closed(None)
            return ("quit" if exit_to == "quit" else "menu"), "lan_host"
        from client.lan_client import LanClientApp
        c = self.lan_client
        self.lan_last_mid = c.start.get("mid")
        app = LanClientApp(cfg, c, title=f"Adaptive Arena · LAN · {c.name}")
        await app.run()
        self.lan_last_mid = app.mid
        if app.exit_to == "quit":
            return "quit", "lan"
        if app.exit_to == "lobby" and c.state != "closed":
            return "menu", "lan_client"
        self.note, self.note_col = (c.error or "You left the game."), (MUTED if app.exit_to == "leave" else BAD)
        self.lan_client = None
        self._open_finder()
        return "menu", "lan"
