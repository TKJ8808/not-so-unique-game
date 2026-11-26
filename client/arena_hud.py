# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-23660db97bba2d5d9cb2
"""2D overlay for the fighter arena (duel, free-for-all, teams, AI vs AI).

Reads everything from the ArenaApp passed to draw(): the match, the fighters' colours, the
camera (for name tags above fighters), speech bubbles, the kill feed and the chat log.
"""
from __future__ import annotations

import math
from collections import Counter

import pygame

from client import ui
from client.pilot import TACTIC_LABELS
from client.ui import ACCENT, BAD, GOOD, MUTED, PINK, TEXT, WARN

CONTROLS = [("WASD", "move"), ("Mouse", "aim"), ("Left click", "fire"), ("Space", "jump"), ("Shift", "dash"),
            ("C", "crouch"), ("K", "parry"), ("1-7", "weapons"), ("V", "camera"), ("Esc", "pause")]
TACTIC_SHORT = {"RUSH": "rush", "FLANK": "flank", "HOLD_COVER": "hold cover", "SNIPE": "snipe",
                "ADVANCE": "advance", "RETREAT": "fall back", "GRAB_PICKUP": "pickups"}
BUBBLE_S = 4.5
CHAT_S = 14.0
FEED_S = 8.0


def clock(seconds: float, up: bool = True) -> str:
    """m:ss; rounds up for time left (0:01 until it is really over), down for time played."""
    s = max(0, int(math.ceil(seconds - 1e-6) if up else int(seconds)))
    return f"{s // 60}:{s % 60:02d}"


class ArenaHud:
    def __init__(self, width: int, height: int):
        pygame.font.init()
        self.w, self.h = width, height

    def draw(self, surf, app) -> None:
        if app.state == "END":
            self._end(surf, app)
            return
        self._tags(surf, app)
        human = app.human if not app.autoplay else None
        if human is not None and human.alive and app.state == "PLAYING":
            self._crosshair(surf, app)
        self._scoreboard(surf, app)
        self._ai_cards(surf, app)
        self._feed(surf, app)
        self._chat(surf, app, bottom=self.h - (90 if app.human is not None else 52))
        if app.human is not None and app.human.alive:
            self._player(surf, app.human.body)
        elif app.human is not None and app.state == "PLAYING":
            self._respawn(surf, app)
        if app.human is None or app.autoplay:
            self._watch_hint(surf, app)
        if app.state == "COUNTDOWN":
            self._countdown(surf, app)
        elif app.since_start < 0.9:
            k = 1.0 - app.since_start / 0.9
            ui.text(surf, "FIGHT!", (self.w // 2, self.h // 2 - 120), 64, _fade(WARN, k), bold=True, anchor="center")
        if app.help_left > 0 and human is not None and not app.paused:
            self._controls(surf, self.h // 2 + 150)
        if app.paused:
            self._pause(surf, app)

    # ----------------------------------------------------------- top strip
    def _scoreboard(self, surf, app) -> None:
        m = app.match
        chips = []
        if app.team_names:                       # any team game: duel-style chips would hide the team score
            tk = m.team_kills()
            for team in sorted(tk):
                mine = app.human is not None and team == app.human.team
                chips.append((app.team_names.get(team, f"Team {team + 1}"), tk[team], app.team_colors[team], mine))
        else:
            for f in sorted(m.fighters, key=lambda f: (-f.kills, f.id)):
                chips.append((f.name, f.kills, app.colors[f.id], f is app.human))
        fnt = ui.font(13, bold=True)
        max_name = 160 if len(chips) <= 4 else 108
        names = [ui.ellipsize(c[0], fnt, max_name) for c in chips]
        widths = [fnt.size(n)[0] + 58 for n in names]
        total = sum(widths) + 8 * (len(chips) - 1) + 20
        x = self.w // 2 - total // 2
        ui.panel(surf, (x, 8, total, 46))
        cx = x + 10
        for (name, kills, color, mine), short, w in zip(chips, names, widths):
            if mine:
                ui.panel(surf, (cx - 4, 12, w + 8, 38), (30, 44, 80, 200), ACCENT, radius=7)
            pygame.draw.rect(surf, color, (cx + 2, 18, 5, 26), border_radius=2)
            ui.text(surf, short, (cx + 14, 31), 13, TEXT, bold=True, anchor="midleft")
            ui.text(surf, str(kills), (cx + w - 8, 31), 22, color, bold=True, anchor="midright")
            cx += w + 8
        left = max(0.0, m.round_s - m.t)
        ui.text(surf, f"{clock(left)}   ·   first to {m.kills_to_win} kills", (self.w // 2, 60), 14,
                WARN if left < 30 else MUTED, bold=left < 30, anchor="midtop")

    # ------------------------------------------------------------ AI cards
    def _ai_cards(self, surf, app) -> None:
        cards = [f for f in app.match.fighters if hasattr(f.controller, "tactic") and (f is not app.human or app.autoplay)]
        if not cards:
            return
        compact = len(cards) > 4
        y = 12
        w = 300
        for f in cards:
            p = f.controller
            color = app.colors[f.id]
            if hasattr(p, "exec"):                       # a key pilot: show its keyboard
                y = self._key_card(surf, f, p, color, y, w, compact)
                continue
            hgt = 70 if compact else 88
            ui.panel(surf, (12, y, w, hgt))
            pygame.draw.rect(surf, color, (12, y + 8, 4, hgt - 16), border_radius=2)
            fnt = ui.font(15, bold=True)
            ui.text(surf, ui.ellipsize(f.name, fnt, 190), (26, y + 8), 15, TEXT, bold=True)
            badge, bcol = self._source_badge(p)
            ui.text(surf, badge, (w, y + 10), 12, bcol, bold=True, anchor="topright")
            if not f.alive:
                ui.text(surf, "down, respawning...", (26, y + 30), 15, MUTED, bold=True)
            else:
                ui.text(surf, TACTIC_LABELS.get(p.tactic, p.tactic), (26, y + 30), 15, WARN, bold=True)
                if p.reason:
                    rf = ui.font(13)
                    ui.text(surf, ui.ellipsize(p.reason, rf, w - 28), (26, y + 50), 13, TEXT)
            if not compact:
                info, icol = self._model_line(f, p)
                ui.text(surf, ui.ellipsize(info, ui.font(12), w - 28), (26, y + 68), 12, icol)
            y += hgt + 6

    def _key_card(self, surf, f, p, color, y: int, w: int, compact: bool) -> int:
        """A key pilot's card: the AI's keyboard with the keys it holds right now lit up, the keys
        it pressed lately, and how fast its first key arrives."""
        from client.key_pilot import KEYBOARD, KEYS
        hgt = 84 if compact else 112
        ui.panel(surf, (12, y, w, hgt))
        pygame.draw.rect(surf, color, (12, y + 8, 4, hgt - 16), border_radius=2)
        fnt = ui.font(15, bold=True)
        ui.text(surf, ui.ellipsize(f.name, fnt, 180), (26, y + 8), 15, TEXT, bold=True)
        badge, bcol = ("PRESSING…", ACCENT) if p.worker.busy else ("KEYS", GOOD)
        ui.text(surf, badge, (w, y + 10), 12, bcol, bold=True, anchor="topright")
        held = p.exec.pressed if f.alive else set()
        kx, ky = 26, y + 32
        short = {"SPACE": "␣", "SHIFT": "⇧"}
        for k in KEYBOARD:
            label = short.get(KEYS[k][0], KEYS[k][0])
            kw = 19
            on = k in held
            pygame.draw.rect(surf, (*color, 230) if on else (40, 44, 70, 200), (kx, ky, kw, 22), border_radius=4)
            pygame.draw.rect(surf, (*TEXT, 120), (kx, ky, kw, 22), 1, border_radius=4)
            ui.text(surf, label, (kx + kw // 2, ky + 3), 12, (10, 10, 20) if on else TEXT, bold=True, anchor="midtop")
            kx += kw + 2
        if not f.alive:
            ui.text(surf, "down, respawning...", (26, y + 60), 13, MUTED, bold=True)
        else:
            ui.text(surf, ui.ellipsize(p.reason, ui.font(13), w - 28), (26, y + 60), 13, WARN)
        if not compact:
            info, failing = p.model_line()
            ui.text(surf, ui.ellipsize(info, ui.font(12), w - 28), (26, y + 84), 12, BAD if failing else MUTED)
        return y + hgt + 6

    @staticmethod
    def _source_badge(p):
        w = p.worker
        if w is None:
            return "PLAYBOOK", MUTED
        if w.busy:
            return "THINKING…", ACCENT
        if p.source == "llm":
            return "LLM", GOOD
        return "RULES", WARN

    @staticmethod
    def _model_line(f, p):
        w = p.worker
        if w is None:
            return "built-in playbook, no language model", MUTED
        if w.calls == 0:
            return "waiting for the first answer...", MUTED
        if w.errors and w.valid == 0:
            if w.last_error.startswith("slow"):
                return w.last_error, WARN
            return f"model failing: {w.last_error}", BAD
        lat = sorted(w.latencies[-20:])
        p50 = lat[len(lat) // 2] if lat else 0.0
        return f"{p50:.1f} s per answer · {w.valid} of {w.calls} answers used", MUTED

    # ----------------------------------------------------- tags and bubbles
    def _tags(self, surf, app) -> None:
        m, cam = app.match, app.camera
        human = app.human
        mine = human.team if (human is not None and human.alive and not app.autoplay) else None
        for f in m.fighters:
            if not f.alive or (f is app.focus and (f is human or app.view_mode == "FPS")):
                continue                       # your own fighter needs no tag
            x, y, z = app.draw_pos.get(f.id, (f.body.x, f.body.y, f.body.z))
            pr = cam.project(x, y + 2.1, z)
            if pr is None or pr[2] > 85.0:
                continue
            sx, sy, depth = pr
            if not (-60 <= sx <= self.w + 60 and -40 <= sy <= self.h + 40):
                continue
            if mine is not None and f.team != mine and not m.sight_grid.los(human.body.x, human.body.z,
                                                                             f.body.x, f.body.z):
                continue                       # no wallhack: enemies behind walls get no tag
            color = app.colors[f.id]
            sx, sy = int(sx), int(sy)
            if f is not app.focus:             # the fighter being followed: only its speech bubble
                ui.text(surf, f.name, (sx, sy - 9), 13, color, bold=True, anchor="midbottom")
                bw = 56
                ui.bar(surf, sx - bw // 2, sy - 6, bw, 5, f.body.health / f.body.max_health,
                       GOOD if f.body.health > 35 else BAD)
            said = app.bubbles.get(f.id)
            if said and m.t - said[1] < BUBBLE_S:
                self._bubble(surf, said[0], sx, sy - 30, color, 1.0 - max(0.0, (m.t - said[1]) - (BUBBLE_S - 0.6)) / 0.6)

    def _bubble(self, surf, s: str, cx: int, bottom: int, color, alpha: float) -> None:
        fnt = ui.font(14)
        lines = ui.wrap(s, fnt, 230)[:2]
        if not lines:
            return
        w = max(fnt.size(ln)[0] for ln in lines) + 22
        h = 10 + 19 * len(lines)
        x = max(4, min(self.w - w - 4, cx - w // 2))
        y = bottom - h
        a = int(225 * max(0.0, min(1.0, alpha)))
        ui.panel(surf, (x, y, w, h), (250, 250, 255, a), color, radius=9)
        tail_x = max(x + 12, min(x + w - 12, cx))
        pygame.draw.polygon(surf, (250, 250, 255, a), [(tail_x - 7, y + h - 1), (tail_x + 7, y + h - 1), (tail_x, y + h + 8)])
        for i, ln in enumerate(lines):
            ui.text(surf, ln, (x + 11, y + 5 + 19 * i), 14, (20, 22, 36), shadow=False)

    # ------------------------------------------------------- feed and chat
    def _feed(self, surf, app) -> None:
        m = app.match
        rows = [r for r in app.kill_feed if m.t - r[0] < FEED_S][-5:]
        y = 86                                   # below the scoreboard, which can span the top edge
        for _t, killer, victim in rows:
            kf, vf = m.fighters[killer], m.fighters[victim]
            parts = [(kf.name, app.colors[killer], True), ("  took down  ", MUTED, False), (vf.name, app.colors[victim], True)]
            widths = [ui.font(14, bold=b).size(s)[0] for s, _c, b in parts]
            total = sum(widths) + 20
            x = self.w - 12 - total
            ui.panel(surf, (x, y, total, 26), radius=7)
            cx = x + 10
            for (s, c, b), wd in zip(parts, widths):
                ui.text(surf, s, (cx, y + 13), 14, c, bold=b, anchor="midleft")
                cx += wd
            y += 30

    def _chat(self, surf, app, bottom: int) -> None:
        m = app.match
        rows = [r for r in app.chat if m.t - r[0] < CHAT_S][-4:]
        if not rows:
            return
        fnt = ui.font(14)
        lines = []
        for _t, fid, s in rows:
            if fid is None:                      # a game message (someone joined, left, came back)
                head, color = "» ", WARN
            else:
                head, color = f"{m.fighters[fid].name}: ", app.colors[fid]
            hw = ui.font(14, bold=True).size(head)[0]
            body = ui.wrap(s, fnt, 470 - hw)[:2]
            lines.append((head, color, body, hw))
        n = sum(len(b) for _h, _c, b, _w in lines)
        hgt = 12 + 20 * n
        y = bottom - hgt
        ui.panel(surf, (12, y, 500, hgt), (10, 12, 26, 170), None)
        y += 6
        for head, color, body, hw in lines:
            ui.text(surf, head, (22, y), 14, color, bold=True)
            for i, ln in enumerate(body):
                ui.text(surf, ln, (22 + hw, y), 14, TEXT)
                y += 20

    # -------------------------------------------------------------- player
    def _crosshair(self, surf, app) -> None:
        cx, cy = self.w // 2, self.h // 2
        fx = app.fx
        if fx.get("damage", 0.0) > 0:
            a = int(120 * min(1.0, fx["damage"] / 0.4))
            pygame.draw.rect(surf, (255, 30, 30, a), (0, 0, self.w, self.h), 22)
        hit = fx.get("hit", 0.0) > 0
        col = PINK if hit else ACCENT
        for dx, dy, ex, ey in ((-16, 0, -6, 0), (6, 0, 16, 0), (0, -16, 0, -6), (0, 6, 0, 16)):
            pygame.draw.line(surf, col, (cx + dx, cy + dy), (cx + ex, cy + ey), 2)
        pygame.draw.circle(surf, col, (cx, cy), 2)
        if hit:
            for sx, sy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
                pygame.draw.line(surf, TEXT, (cx + 7 * sx, cy + 7 * sy), (cx + 13 * sx, cy + 13 * sy), 2)
        if fx.get("kill", 0.0) > 0:
            k = min(1.0, fx["kill"] / 0.4)
            ui.text(surf, "TAKEDOWN", (cx, cy + 44), 22, _fade(GOOD, k), bold=True, anchor="midtop")

    def _player(self, surf, p) -> None:
        h = self.h
        ui.panel(surf, (12, h - 74, 330, 62))
        r = ui.text(surf, f"{max(0, int(p.health))}", (24, h - 52), 26, TEXT, bold=True, anchor="midleft")
        ui.text(surf, "HP", (r.right + 5, h - 49), 13, MUTED, anchor="midleft")
        ui.bar(surf, 104, h - 58, 222, 12, p.health / p.max_health, GOOD if p.health > 35 else BAD)
        x = 104
        for label, color, v in (("Shield", ACCENT, p.shield_timer), ("Speed", WARN, p.speed_timer),
                                ("Triple shot", PINK, p.triple_shot_timer)):
            if v > 0:
                x = ui.text(surf, f"{label} {v:.0f}s", (x, h - 34), 13, color).right + 12
        if p.weapons:
            wpn = p.weapons[p.active_weapon_idx]
            ui.panel(surf, (self.w - 262, h - 74, 250, 62))
            ui.text(surf, wpn.name, (self.w - 24, h - 68), 14, MUTED, anchor="topright")
            if hasattr(wpn, "current_ammo"):
                s = "Reloading..." if wpn.is_reloading else f"{wpn.current_ammo} / {wpn.total_ammo}"
                ui.text(surf, s, (self.w - 24, h - 47), 22, WARN, bold=True, anchor="topright")
            else:
                ui.text(surf, f"Stamina {int(p.melee_stamina)}", (self.w - 24, h - 45), 18, TEXT, anchor="topright")

    def _respawn(self, surf, app) -> None:
        m = app.match
        f = app.human
        cx, cy = self.w // 2, self.h // 2
        killer = m.fighters[app.killed_by].name if app.killed_by is not None else "the arena"
        left = max(0.0, (f.respawn_at or m.t) - m.t)
        ui.panel(surf, (cx - 230, cy - 120, 460, 104))
        ui.text(surf, f"Taken down by {killer}", (cx, cy - 104), 24, BAD, bold=True, anchor="midtop")
        ui.text(surf, f"Back in {left:.1f} s", (cx, cy - 68), 18, TEXT, anchor="midtop")
        if app.focus is not None and app.focus is not f:
            ui.text(surf, f"Watching {app.focus.name}", (cx, cy - 42), 13, MUTED, anchor="midtop")

    def _watch_hint(self, surf, app) -> None:
        if app.focus is None:
            return
        s = f"Following {app.focus.name}   ·   Tab or 1-{min(9, len(app.match.fighters))}: switch fighter   ·   Esc: pause"
        ui.text(surf, s, (self.w // 2, self.h - 26), 14, MUTED, anchor="midbottom")

    def _controls(self, surf, y: int) -> None:
        line = "   ·   ".join(f"{k} {v}" for k, v in CONTROLS)
        w = ui.font(14).size(line)[0] + 40
        ui.panel(surf, (self.w // 2 - w // 2, y, w, 36))
        ui.text(surf, line, (self.w // 2, y + 18), 14, TEXT, anchor="center")

    # ------------------------------------------------------------- screens
    def _dim(self, surf, alpha: int = 170) -> None:
        shade = pygame.Surface((self.w, self.h), pygame.SRCALPHA)
        shade.fill((4, 6, 14, alpha))
        surf.blit(shade, (0, 0))

    def _countdown(self, surf, app) -> None:
        cx, cy = self.w // 2, self.h // 2
        ui.panel(surf, (cx - 330, cy - 190, 660, 110))
        ui.text(surf, app.matchup, (cx, cy - 176), 26, TEXT, bold=True, anchor="midtop")
        ui.text(surf, app.subtitle, (cx, cy - 132), 16, MUTED, anchor="midtop")
        n = max(1, int(math.ceil(app.count_left)))
        ui.text(surf, str(n), (cx, cy + 10), 96, ACCENT, bold=True, anchor="center")

    def _pause(self, surf, app) -> None:
        self._dim(surf)
        cx, cy = self.w // 2, self.h // 2
        ui.text(surf, "Paused", (cx, cy - 110), 44, ACCENT, bold=True, anchor="center")
        if app.human is not None and not app.autoplay:
            self._controls(surf, cy - 60)
        ui.text(surf, "Esc or click: resume        Q: leave the match", (cx, cy + 10), 18, WARN, bold=True, anchor="center")
        if getattr(app, "online", False):
            ui.text(surf, "LAN match: the game goes on while this screen is open, and your fighter stands still.",
                    (cx, cy + 44), 14, MUTED, anchor="center")

    def _end(self, surf, app) -> None:
        self._dim(surf, 205)
        m = app.match
        res = app.last_result or {}
        cx = self.w // 2
        title, col = app.end_title()
        ui.text(surf, title, (cx, 54), 42, col, bold=True, anchor="midtop")
        sub = {"timeout": "Time ran out: most kills wins", "draw": "Time ran out with the score level",
               "win": f"First to {m.kills_to_win} kills", "abort": "Match left early"}.get(res.get("outcome"), "")
        ui.text(surf, f"{sub}   ·   {clock(m.t, up=False)} played", (cx, 108), 16, MUTED, anchor="midtop")
        cols = [("Fighter", 0), ("Kills", 250), ("Deaths", 320), ("Damage", 400), ("Accuracy", 490),
                ("Main tactics", 590), ("Model answers", 820)]
        pw = 1040 if self.w >= 1100 else self.w - 40
        x0 = cx - pw // 2
        rows = sorted(res.get("fighters", []), key=lambda r: (-r["kills"], r["deaths"]))
        ph = 64 + 34 * len(rows)
        ui.panel(surf, (x0, 146, pw, ph))
        for label, dx in cols:
            ui.text(surf, label, (x0 + 22 + dx, 160), 13, MUTED, bold=True)
        y = 190
        for r in rows:
            color = app.colors.get(r["id"], TEXT)
            pygame.draw.rect(surf, color, (x0 + 12, y + 2, 4, 20), border_radius=2)
            ui.text(surf, ui.ellipsize(r["name"], ui.font(15, bold=True), 236), (x0 + 22, y), 15, TEXT, bold=True)
            ui.text(surf, str(r["kills"]), (x0 + 22 + 250, y), 15, TEXT, bold=True)
            ui.text(surf, str(r["deaths"]), (x0 + 22 + 320, y), 15, TEXT)
            ui.text(surf, str(r["damage"]), (x0 + 22 + 400, y), 15, TEXT)
            ui.text(surf, f"{r['accuracy']:.0%}" if r["shots"] else "-", (x0 + 22 + 490, y), 15, TEXT)
            ui.text(surf, ui.ellipsize(r["tactics_text"], ui.font(14), 220), (x0 + 22 + 590, y + 1), 14, TEXT)
            ui.text(surf, ui.ellipsize(r["answers_text"], ui.font(14), pw - 22 - 820 - 16), (x0 + 22 + 820, y + 1), 14,
                    BAD if r.get("model_failing") else MUTED)
            y += 34
        lines = [r for r in rows if r.get("last_line")]
        y = 146 + ph + 18
        for r in lines[:3]:
            s = f"{r['name']}: “{r['last_line']}”"
            ui.text(surf, ui.ellipsize(s, ui.font(15), pw), (cx, y), 15, (255, 190, 120), anchor="midtop")
            y += 24
        ui.text(surf, app.end_footer(), (cx, self.h - 60), 18, WARN, bold=True, anchor="midtop")


def _fade(color, k: float):
    k = max(0.0, min(1.0, k))
    return (int(color[0] * k), int(color[1] * k), int(color[2] * k))


def tactic_time(history, t_end: float, start: str = "ADVANCE") -> Counter:
    """Seconds spent in each tactic. history: (t, tactic, source) entries; pilots start in ADVANCE."""
    spans: Counter = Counter()
    cur, t0 = start, 0.0
    for t, tac, _src in history:
        if t > t0:
            spans[cur] += t - t0
        cur, t0 = tac, max(t0, t)
    if t_end > t0:
        spans[cur] += t_end - t0
    return spans


def tactic_summary(history, t_end: float) -> str:
    spans = tactic_time(history, t_end)
    total = sum(spans.values()) or 1.0
    return ", ".join(f"{TACTIC_SHORT.get(k, k.lower())} {v / total:.0%}" for k, v in spans.most_common(3)) or "-"
