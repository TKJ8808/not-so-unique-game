# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-32d3a0f4daa032f97ddf
"""2D overlay for the commander mode: player HUD, AI commander panel, bot markers, screens.

Draws onto a transparent pygame surface; the OpenGL scene uploads it as a texture
(Renderer3D.render_2d_overlay) and the software renderer blits it.
"""
from __future__ import annotations

import pygame

from client import ui
from client.ui import ACCENT, BAD, GOOD, MUTED, PINK, TEXT, WARN

CONTROLS = [
    ("WASD", "move"), ("Mouse", "aim"), ("Left click", "fire"), ("Space", "jump"), ("Shift", "dash"),
    ("1-7", "weapons"), ("V", "camera"), ("Tab", "AI panel"), ("F3", "show all bots"), ("Esc", "pause"),
]


class HudPanel:
    def __init__(self, width: int, height: int):
        pygame.font.init()
        self.w, self.h = width, height

    # ------------------------------------------------------------- playing
    def draw_playing(self, surf, sim, status, fx: dict, camera, show_panel: bool, show_all_bots: bool,
                     help_left: float) -> None:
        p = sim.player
        cx, cy = self.w // 2, self.h // 2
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

        self._bot_markers(surf, sim, status, camera, show_all_bots)

        # top-left: match strip
        left = max(0.0, sim.round_duration - sim.t)
        alive = sum(1 for b in sim.bots if b.alive)
        ui.panel(surf, (12, 10, 330, 40))
        ui.text(surf, f"Level {sim.level}", (24, 30), 17, TEXT, bold=True, anchor="midleft")
        ui.text(surf, f"{int(left) // 60}:{int(left) % 60:02d}", (130, 30), 17, WARN if left < 30 else TEXT,
                bold=True, anchor="midleft")
        ui.text(surf, f"Bots {alive}/{len(sim.bots)}", (200, 30), 17, BAD if alive else GOOD, bold=True, anchor="midleft")

        # bottom-left: health and timers
        ui.panel(surf, (12, self.h - 74, 330, 62))
        r = ui.text(surf, f"{max(0, int(p.health))}", (24, self.h - 52), 26, TEXT, bold=True, anchor="midleft")
        ui.text(surf, "HP", (r.right + 5, self.h - 49), 13, MUTED, anchor="midleft")
        ui.bar(surf, 104, self.h - 58, 222, 12, p.health / p.max_health, GOOD if p.health > 35 else BAD)
        x = 104
        for label, color, v in (("Shield", ACCENT, p.shield_timer), ("Speed", WARN, p.speed_timer),
                                ("Triple shot", PINK, p.triple_shot_timer)):
            if v > 0:
                x = ui.text(surf, f"{label} {v:.0f}s", (x, self.h - 34), 13, color).right + 12

        # bottom-right: weapon
        if p.weapons:
            wpn = p.weapons[p.active_weapon_idx]
            ui.panel(surf, (self.w - 262, self.h - 74, 250, 62))
            ui.text(surf, wpn.name, (self.w - 24, self.h - 68), 14, MUTED, anchor="topright")
            if hasattr(wpn, "current_ammo"):
                s = "Reloading..." if wpn.is_reloading else f"{wpn.current_ammo} / {wpn.total_ammo}"
                ui.text(surf, s, (self.w - 24, self.h - 47), 22, WARN, bold=True, anchor="topright")
            else:
                ui.text(surf, f"Stamina {int(p.melee_stamina)}", (self.w - 24, self.h - 45), 18, TEXT, anchor="topright")

        if show_panel:
            self._commander(surf, sim, status)
        if help_left > 0:
            self._controls(surf, cy + 150)

    def _controls(self, surf, y: int) -> None:
        items = [f"{k} {v}" for k, v in CONTROLS]
        line1, line2 = "   ·   ".join(items[:5]), "   ·   ".join(items[5:])
        w = max(ui.font(14).size(line1)[0], ui.font(14).size(line2)[0]) + 40
        ui.panel(surf, (self.w // 2 - w // 2, y, w, 58))
        ui.text(surf, line1, (self.w // 2, y + 18), 14, TEXT, anchor="center")
        ui.text(surf, line2, (self.w // 2, y + 40), 14, TEXT, anchor="center")

    def _bot_markers(self, surf, sim, status, camera, show_all: bool) -> None:
        for b in sim.bots:
            if not b.alive or not (show_all or getattr(b, "can_see", False)):
                continue
            pr = camera.project(b.x, 2.1, b.z)
            if pr is None:
                continue
            sx, sy, depth = pr
            if not (0 <= sx <= self.w and 0 <= sy <= self.h) or depth > 140:
                continue
            w = max(28, int(70 * 12 / max(12.0, depth)))
            ui.bar(surf, int(sx - w / 2), int(sy), w, 5, b.health / b.max_health, BAD)
            label = ui.order_label(status.roles.get(str(b.id)), status.actions.get(str(b.id)))
            if label:
                ui.text(surf, label, (int(sx), int(sy) - 4), 13, WARN, anchor="midbottom")

    def _commander(self, surf, sim, st) -> None:
        x0, w = self.w - 372, 360
        inner = w - 28
        rows: list[tuple] = []          # (text, size, color, bold)
        if st.mode == "offline":
            badge, bcol = "Offline · AI runs on this PC", ACCENT
        elif st.mode == "local":
            badge, bcol = "Local bots · nothing is recorded", ACCENT
        elif not st.connected or st.order_source == "local fallback":
            badge, bcol = "Server unreachable · local AI in control", BAD
        else:
            badge, bcol = "Connected" + (" · LLM on" if st.llm else ""), GOOD
        rows.append(("AI COMMANDER", 15, PINK, True))
        rows.append((badge, 13, bcol, False))
        rows.append(("", 6, TEXT, False))
        rows.append(("Plan", 12, MUTED, False))
        rows.append((ui.plan_label(st.plan_id), 19, WARN, True))
        if st.rationale:
            for ln in ui.wrap(st.rationale, ui.font(14), inner)[:2]:
                rows.append((ln, 14, TEXT, False))
        rows.append(("", 6, TEXT, False))
        rows.append(("It thinks you play like", 12, MUTED, False))
        rows.append((ui.archetype_label(st.archetype), 19, TEXT, True))
        phrases = [ui.signal_phrase(s) for s in st.signals[:3]]
        if phrases:
            for ln in ui.wrap(", ".join(phrases), ui.font(13), inner)[:2]:
                rows.append((ln, 13, MUTED, False))
        src = {"llm": "written by the language model", "template": "from the plan's playbook",
               "local fallback": "local backup (server unreachable)"}.get(st.order_source, st.order_source)
        rows.append(("", 6, TEXT, False))
        rows.append((f"Orders {src}", 13, ACCENT, False))
        if st.broadcast and sim.t - st.broadcast_t < 10.0:
            rows.append(("", 4, TEXT, False))
            for ln in ui.wrap(f"“{st.broadcast}”", ui.font(15, bold=True), inner)[:3]:
                rows.append((ln, 15, (255, 170, 90), True))
        if st.policy_version is not None:
            rows.append(("", 4, TEXT, False))
            rows.append((f"policy v{st.policy_version} · decision {st.window_id + 1}", 12, MUTED, False))
        hgt = 18 + sum(r[1] + 6 for r in rows)
        ui.panel(surf, (x0, 10, w, hgt))
        y = 20
        for s, size, color, bold in rows:
            if s:
                ui.text(surf, s, (x0 + 14, y), size, color, bold=bold)
            y += size + 6

    # -------------------------------------------------------------- screens
    def _dim(self, surf, alpha=170):
        shade = pygame.Surface((self.w, self.h), pygame.SRCALPHA)
        shade.fill((4, 6, 14, alpha))
        surf.blit(shade, (0, 0))

    def draw_pause(self, surf, can_delete: bool, note: str = "") -> None:
        self._dim(surf)
        cx, cy = self.w // 2, self.h // 2
        ui.text(surf, "Paused", (cx, cy - 130), 44, ACCENT, bold=True, anchor="center")
        self._controls(surf, cy - 80)
        opts = "Esc or click: resume     Q: quit" + ("     D: delete my data on the server" if can_delete else "")
        ui.text(surf, opts, (cx, cy + 20), 17, WARN, bold=True, anchor="center")
        if note:
            ui.text(surf, note, (cx, cy + 56), 14, MUTED, anchor="center")

    def draw_round_end(self, surf, sim, status, numbers: dict, auto_next: bool) -> None:
        self._dim(surf, 200)
        cx = self.w // 2
        title, col = {"win": ("You won the round", GOOD), "loss": ("You were defeated", BAD),
                      "timeout": ("Time is up", WARN)}.get(sim.outcome, ("Match over", TEXT))
        ui.text(surf, title, (cx, 80), 42, col, bold=True, anchor="midtop")
        pw = 620
        ui.panel(surf, (cx - pw // 2, 150, pw, 300))
        y = 170
        rows = [("Level", f"{sim.level}"), ("Time", f"{sim.t:.0f} s"), ("Bots down", f"{numbers['kills']} of {len(sim.bots)}"),
                ("Damage dealt / taken", f"{numbers['dealt']:.0f} / {numbers['taken']:.0f}"),
                ("Fight balance", f"{numbers['advantage']:.2f}  (the AI aims for 0.40-0.50)"),
                ("Closeness score", f"{numbers['flow']:.2f}")]
        for k, v in rows:
            ui.text(surf, k, (cx - pw // 2 + 24, y), 16, MUTED)
            ui.text(surf, v, (cx + pw // 2 - 24, y), 16, TEXT, bold=True, anchor="topright")
            y += 28
        hist = []
        for _t, plan, _a in status.plan_history:
            if plan and (not hist or hist[-1] != plan):
                hist.append(plan)
        y += 6
        if hist:
            ui.text(surf, "Plans the AI used:", (cx - pw // 2 + 24, y), 14, MUTED)
            y += 20
            for ln in ui.wrap("  →  ".join(ui.plan_label(h) for h in hist), ui.font(14), pw - 48)[:2]:
                ui.text(surf, ln, (cx - pw // 2 + 24, y), 14, TEXT)
                y += 20
        if status.archetype:
            ui.text(surf, f"It read you as: {ui.archetype_label(status.archetype)}", (cx - pw // 2 + 24, y + 4), 14, ACCENT)
        s = status.summary
        foot = ""
        if s and "windows" in s:
            foot = f"{s.get('windows_used_for_update', 0)} of {s['windows']} decisions were used to learn · policy v{s.get('policy_version', '-')}"
        elif s and "note" in s:
            foot = s["note"]
        elif status.mode == "server":
            foot = "waiting for the server's summary..."
        if foot:
            ui.text(surf, foot, (cx, 470), 13, MUTED, anchor="midtop")
        ui.text(surf, "Next level starting..." if auto_next else "Enter: next level      Esc: back",
                (cx, self.h - 70), 18, WARN, bold=True, anchor="midtop")

    def draw_consent(self, surf, lines: list[str], prompt: str, note: str = "") -> None:
        self._dim(surf, 225)
        w = min(self.w - 80, 860)
        x0 = (self.w - w) // 2
        body = [ln for ln in lines[1:]]
        y = 54
        ui.text(surf, lines[0], (x0, y), 26, ACCENT, bold=True)
        y += 48
        for ln in body:
            if not ln:
                y += 10
                continue
            bullet = ln.startswith("  - ")
            txt = ln[4:] if bullet else ln
            xx = x0 + (22 if bullet else 0)
            wrapped = ui.wrap(txt, ui.font(16), w - (xx - x0))
            for i, part in enumerate(wrapped):
                if bullet and i == 0:
                    ui.text(surf, "•", (x0 + 6, y), 16, ACCENT)
                ui.text(surf, part, (xx, y), 16, TEXT)
                y += 23
        y += 16
        ui.text(surf, prompt, (x0, y), 20, WARN, bold=True)
        if note:
            ui.text(surf, note, (x0, y + 36), 15, BAD)
