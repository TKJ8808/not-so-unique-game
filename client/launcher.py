# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-91b21c233afef221dd9b
"""Main menu: choose a mode and the AIs you play against, then play.

Any AI works: a GGUF model file on this PC (models/ or LM Studio, GPT4All, Jan and Hugging Face
folders), a local server (Ollama, LM Studio, llama.cpp, vLLM), any OpenAI-compatible URL, or a
cloud model with your own API key (OpenAI, Gemini, Anthropic, Groq, OpenRouter, Together,
DeepSeek, Mistral, xAI). Every AI can be tested from the menu before a match.

Modes: Duel 1 vs 1, Commander (an AI directs a squad of bots), Free-for-all, Teams, and
Watch AI vs AI. Desktop only: python -m client
"""
from __future__ import annotations

import asyncio
import math
import os
import threading
import time
import traceback

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame  # noqa: E402

from client import ai_profiles as aip  # noqa: E402
from client import ui  # noqa: E402
from client.launcher_lan import LanScreens  # noqa: E402
from client.ui import ACCENT, BAD, GOOD, MUTED, PINK, TEXT, WARN  # noqa: E402
from settings import HEIGHT, WIDTH  # noqa: E402

MODES = {
    "duel": ("Duel 1 vs 1", "You against one AI fighter",
             "One AI fighter with exactly your body, speed and weapons: only the thinking differs."),
    "commander": ("Commander", "An AI commander directs a squad of bots",
                  "A commander reads how you play and sends its squad of bots after you (four at level 1, "
                  "five at levels 2 and 3). "
                  "The AI you pick writes the bots' orders and the callouts."),
    "ffa": ("Free-for-all", "You and up to five AI fighters",
            "Everyone for themselves. Mix models to see which one hunts best."),
    "teams": ("Teams", "2 vs 2 or 3 vs 3 with AI teammates",
              "You and AI teammates against an AI team. Teammates pick their own tactics."),
    "watch": ("Watch AI vs AI", "Pick 2 to 6 AIs and watch them fight",
              "Spectate a match between models of your choice: free-for-all or two teams."),
}
MAIN_ORDER = ["duel", "commander", "ffa", "watch", "teams"]
DIFFICULTY = [("Easy", 0.35), ("Normal", 0.6), ("Hard", 0.85)]
KILLS = [3, 5, 10]
TIMES = [(120.0, "2 min"), (180.0, "3 min"), (300.0, "5 min")]
RENDERERS = [("gl", "OpenGL"), ("soft", "Software")]
CAMERAS = [("FPS", "First person"), ("TPS", "Third person")]
CONTROLS = [("tactics", "Calls tactics"), ("keys", "Presses every key")]
KIND = {"none": ("BUILT-IN", MUTED, "Built-in playbook: no language model, instant, works offline."),
        "gguf": ("ON THIS PC", GOOD, "Model file: runs inside the game with llama.cpp (on the GPU when there is one)."),
        "server": ("LOCAL SERVER", ACCENT, "A model served by a program running on this PC."),
        "cloud": ("CLOUD", PINK, "A hosted model, called with your API key.")}
CLOUD_ORDER = ["openai", "gemini", "anthropic", "groq", "openrouter", "together", "deepseek", "mistral", "xai", "custom"]


def _thread(fn, *args):
    t = threading.Thread(target=fn, args=args, daemon=True)
    t.start()
    return t


class Launcher(LanScreens):
    def __init__(self, width: int = WIDTH, height: int = HEIGHT, fullscreen: bool = False):
        self.w, self.h, self.fullscreen = width, height, fullscreen
        pygame.init()
        self._window()
        self.clock = pygame.time.Clock()
        self.running = True
        self.screen = "main"
        self.buttons: dict = {}
        self.segs: dict = {}
        self.rows: dict = {}
        self.mouse = (0, 0)
        self.t = 0.0
        self.profiles = [aip.NONE_PROFILE]
        self.discovering = False
        self.tests: dict = {}            # profile id -> "running" | result dict
        self.note, self.note_col = "", MUTED
        self.mode = "duel"
        self.n_ai = {"ffa": 3, "watch": 2}
        self.choices: dict = {}          # "mode:slot" -> profile id
        self.opts = {"difficulty": 1, "kills": 1, "time": 1, "renderer": 0, "camera": 0, "team_size": 0,
                     "split": 0, "level": 0, "control": 0}
        self.pick_slot: int | None = None
        self.pick_index = 0
        self.scroll = 0
        self.loading: dict | None = None
        self.launch: dict | None = None
        self.cloud: dict | None = None
        self.file_in = ui.TextInput((0, 0, 10, 10), placeholder="C:\\path\\to\\model.gguf")
        self._lan_init()
        self._discover()

    # ---------------------------------------------------------------- window
    def _window(self) -> None:
        self.surf = pygame.display.set_mode((self.w, self.h), pygame.FULLSCREEN if self.fullscreen else 0)
        pygame.display.set_caption("Adaptive Arena")
        pygame.key.set_repeat(400, 35)
        self.bg = self._background()

    def _background(self) -> pygame.Surface:
        w, h = self.w, self.h
        s = pygame.Surface((w, h))
        for y in range(h):
            k = y / h
            s.fill((int(6 + 14 * k), int(8 + 10 * k), int(20 + 30 * k)), (0, y, w, 1))
        hz = int(h * 0.62)                      # a neon floor grid toward the horizon
        for i in range(-24, 25):
            pygame.draw.line(s, (36, 44, 92), (w // 2 + i * 26, hz), (w // 2 + i * 190, h), 1)
        y, gap = hz, 6.0
        while y < h:
            pygame.draw.line(s, (36, 44, 92), (0, int(y)), (w, int(y)), 1)
            y += gap
            gap *= 1.28
        glow = pygame.Surface((w, 140), pygame.SRCALPHA)
        for i in range(140):
            pygame.draw.line(glow, (120, 60, 200, int(70 * (1 - abs(i - 70) / 70) ** 2)), (0, i), (w, i))
        s.blit(glow, (0, hz - 70))
        return s

    # ------------------------------------------------------------- profiles
    def _discover(self) -> None:
        if self.discovering:
            return
        self.discovering = True

        def run():
            try:
                found = aip.discover()
            except Exception:  # noqa: BLE001 - a broken source must not break the menu
                found = [aip.NONE_PROFILE]
            self.profiles = found
            self.discovering = False
        _thread(run)

    def _profile(self, pid: str | None):
        return next((p for p in self.profiles if p.id == pid), None)

    def _default_ai(self) -> str:
        g = next((p for p in self.profiles if p.kind == "gguf"), None)
        return g.id if g is not None else "none"

    def _slot_labels(self) -> list[str]:
        m = self.mode
        if m == "duel":
            return ["Opponent"]
        if m == "commander":
            return ["Commander"]
        if m in ("ffa", "watch"):
            return [f"AI {i + 1}" for i in range(self.n_ai[m])]
        n = 2 + self.opts["team_size"]
        mates = ["Teammate"] if n == 2 else [f"Teammate {i + 1}" for i in range(n - 1)]
        return mates + [f"Opponent {i + 1}" for i in range(n)]

    def _choice(self, i: int) -> str:
        key = f"{self.mode}:{i}"
        if key not in self.choices:
            self.choices[key] = aip.last_choice(key) or self._default_ai()
        return self.choices[key]

    def _set_choice(self, i: int, pid: str) -> None:
        key = f"{self.mode}:{i}"
        self.choices[key] = pid
        aip.remember_choice(key, pid)

    # -------------------------------------------------------------- drawing
    def _button(self, key, rect, label, sub="", enabled=True, selected=False) -> ui.Button:
        b = ui.Button(rect, label, sub, enabled=enabled)
        self.buttons[key] = b
        b.draw(self.surf, enabled and b.rect.collidepoint(self.mouse), selected)
        return b

    def _seg(self, key, rect, options) -> None:
        sg = ui.Segmented(rect, options, self.opts[key])
        self.segs[key] = sg
        sg.draw(self.surf, self.mouse)

    def _title(self, title: str, sub: str = "") -> None:
        ui.text(self.surf, title, (60, 34), 32, ACCENT, bold=True)
        if sub:
            for i, ln in enumerate(ui.wrap(sub, ui.font(16), self.w - 120)[:2]):
                ui.text(self.surf, ln, (60, 80 + 22 * i), 16, MUTED)

    def _draw(self) -> None:
        self.buttons, self.segs, self.rows = {}, {}, {}
        self.surf.blit(self.bg, (0, 0))
        getattr(self, f"_draw_{self.screen}")()
        if self.note:
            ui.text(self.surf, ui.ellipsize(self.note, ui.font(15), self.w - 120), (self.w // 2, self.h - 22), 15,
                    self.note_col, anchor="midbottom")

    def _draw_main(self) -> None:
        s, cx = self.surf, self.w // 2
        ui.text(s, "ADAPTIVE ARENA", (cx, 54), 56, ACCENT, bold=True, anchor="midtop")
        sub = ("Play against any AI: a model file on this PC, a local server such as Ollama or LM Studio, "
               "or a cloud model with your own API key.")
        for i, ln in enumerate(ui.wrap(sub, ui.font(17), 900)):
            ui.text(s, ln, (cx, 128 + 24 * i), 17, MUTED, anchor="midtop")
        bw, bh, gap = 520, 72, 12
        x0 = cx - bw - gap // 2
        for i, mode in enumerate(MAIN_ORDER + ["lan", "models"]):
            x = x0 + (i % 2) * (bw + gap)
            y = 186 + (i // 2) * (bh + gap)
            if mode == "models":
                self._button("models", (x, y, bw, bh), "AI models", "Find models, add API keys, test any model")
            elif mode == "lan":
                self._button("lan", (x, y, bw, bh), "LAN party", "Play with people on the same Wi-Fi, with or against AIs")
            else:
                self._button(f"mode:{mode}", (x, y, bw, bh), MODES[mode][0], MODES[mode][1])
        self._button("quit", (x0 + bw + gap, 186 + 3 * (bh + gap), bw, bh), "Quit")
        counts = {k: sum(1 for p in self.profiles if p.kind == k) for k in ("gguf", "server", "cloud")}
        found = (f"AIs ready: {counts['gguf']} model file{'s' * (counts['gguf'] != 1)} on this PC · "
                 f"{counts['server']} from local servers · {counts['cloud']} cloud")
        ui.text(s, "Looking for AIs on this PC..." if self.discovering else found, (cx, 186 + 4 * (bh + gap) + 10), 15,
                ACCENT if self.discovering else TEXT, anchor="midtop")

    def _draw_setup(self) -> None:
        s = self.surf
        title, _short, desc = MODES[self.mode]
        self._title(title, desc)
        lx, ly, lw, lh = 40, 140, 700, self.h - 140 - 104
        ui.panel(s, (lx, ly, lw, lh))
        ui.text(s, "Fighters" if self.mode != "commander" else "Who commands the bots", (lx + 20, ly + 14), 18,
                TEXT, bold=True)
        y = ly + 50
        labels = self._slot_labels()
        problems = []
        cloud = set()
        if self.mode != "watch":
            if self.mode == "teams":
                ui.text(s, "Blue team", (lx + 20, y), 14, ui.TEAM_COLORS[0], bold=True)
                y += 24
            pygame.draw.rect(s, ui.TEAM_COLORS[0], (lx + 20, y + 8, 6, 34), border_radius=3)
            ui.text(s, "You", (lx + 36, y + 25), 17, TEXT, bold=True, anchor="midleft")
            ui.text(s, "keyboard and mouse" if self.mode != "commander" else "against 4 or 5 bots, levels 1 to 3",
                    (lx + 180, y + 25), 15, MUTED, anchor="midleft")
            y += 58
        for i, label in enumerate(labels):
            if self.mode == "teams" and label.startswith("Opponent 1"):
                ui.text(s, "Red team", (lx + 20, y), 14, ui.TEAM_COLORS[1], bold=True)
                y += 24
            pid = self._choice(i)
            p = self._profile(pid)
            col = self._slot_color(i)
            pygame.draw.rect(s, col, (lx + 20, y + 8, 6, 34), border_radius=3)
            ui.text(s, label, (lx + 36, y + 25), 16, TEXT, bold=True, anchor="midleft")
            if p is None:
                name, sub = (pid.split(":", 1)[-1] if pid else "?"), ("looking..." if self.discovering
                                                                       else "not available right now: pick another")
                if not self.discovering:
                    problems.append(label)
            else:
                name, sub = p.label, p.note
                if p.kind == "cloud":
                    cloud.add(p.label.split(" · ")[0])
            self._button(f"slot:{i}", (lx + 180, y, lw - 200, 50), ui.ellipsize(name, ui.font(19, bold=True), lw - 240),
                         ui.ellipsize(sub, ui.font(14), lw - 240))
            y += 58
        if self.mode in ("ffa", "watch"):
            lo, hi = (1, 5) if self.mode == "ffa" else (2, 6)
            n = self.n_ai[self.mode]
            self._button("add_ai", (lx + 180, y + 4, 150, 40), "+ Add an AI", enabled=n < hi)
            self._button("remove_ai", (lx + 344, y + 4, 150, 40), "- Remove one", enabled=n > lo)

        rx, rw = 770, self.w - 770 - 40
        ui.panel(s, (rx, ly, rw, lh))
        ui.text(s, "Rules", (rx + 20, ly + 14), 18, TEXT, bold=True)
        y = ly + 50
        rows = []
        if self.mode == "commander":
            rows.append(("Start at level", "level", ["Level 1", "Level 2", "Level 3"]))
        else:
            rows.append(("AI aim and reflexes", "difficulty", [d[0] for d in DIFFICULTY]))
            rows.append(("First to", "kills", [f"{k} kills" for k in KILLS]))
        if self.mode != "commander":
            rows.append(("How AIs with a model play", "control", [c[1] for c in CONTROLS]))
        rows.append(("Time limit", "time", [t[1] for t in TIMES]))
        if self.mode == "teams":
            rows.append(("Team size", "team_size", ["2 vs 2", "3 vs 3"]))
        if self.mode == "watch":
            rows.append(("Format", "split", ["Everyone for themselves", "Two teams"]))
        if self.mode != "watch":
            rows.append(("Camera", "camera", [c[1] for c in CAMERAS]))
        rows.append(("Graphics", "renderer", [r[1] for r in RENDERERS]))
        step = max(56, min(72, (lh - 60) // max(1, len(rows))))      # fit every rule in the panel
        for label, key, options in rows:
            ui.text(s, label, (rx + 20, y), 14, MUTED, bold=True)
            self._seg(key, (rx + 20, y + 22, rw - 40, min(38, step - 26)), options)
            y += step
        self._button("back", (40, self.h - 88, 170, 50), "Back")
        start = self._button("start", (self.w - 270, self.h - 88, 230, 50), "Start match",
                             enabled=not problems and not self.discovering)
        if problems:
            hint, hcol = f"Choose another AI for: {', '.join(problems)}", BAD
        elif cloud:
            hint, hcol = (f"While you play, short text summaries of the match are sent to {', '.join(sorted(cloud))}."
                          " Nothing about you personally."), WARN
        else:
            hint, hcol = "Everything runs on this PC.", MUTED
        ui.text(s, ui.ellipsize(hint, ui.font(14), start.rect.x - 250), (230, self.h - 63), 14, hcol, anchor="midleft")

    def _slot_color(self, i: int):
        if self.mode == "teams":
            n = 2 + self.opts["team_size"]
            return ui.TEAM_COLORS[0] if i < n - 1 else ui.TEAM_COLORS[1]
        if self.mode == "watch":
            if self.opts["split"]:
                return ui.TEAM_COLORS[0] if i < (self.n_ai["watch"] + 1) // 2 else ui.TEAM_COLORS[1]
            return ui.TEAM_COLORS[i % len(ui.TEAM_COLORS)]
        return ui.TEAM_COLORS[(i + 1) % len(ui.TEAM_COLORS)]

    def _draw_pick(self) -> None:
        s = self.surf
        if self.pick_for is not None:
            team = ["Blue", "Red"][self.pick_for[1]]
            mode = self.lan_host.mode if self.lan_host is not None else "teams"
            self._title(f"Choose an AI for the {team} team" if mode == "teams" else "Choose an AI to add",
                        "It runs on this PC, the host, for everyone in the match.")
        elif self.pick_slot is None:
            self._title("AI models", "Everything the game can use right now. Pick one to see details or test it.")
        else:
            self._title(f"Choose the AI for: {self._slot_labels()[self.pick_slot]}",
                        "Model files and local servers run on this PC. Cloud AIs use your API key.")
        lx, ly, lw, lh = 40, 130, 760, self.h - 130 - 104
        ui.panel(s, (lx, ly, lw, lh))
        rh = 56
        visible = (lh - 16) // rh
        self.scroll = max(0, min(self.scroll, len(self.profiles) - visible))
        self.pick_index = max(0, min(self.pick_index, len(self.profiles) - 1))
        for k, p in enumerate(self.profiles[self.scroll:self.scroll + visible]):
            i = self.scroll + k
            r = pygame.Rect(lx + 8, ly + 8 + k * rh, lw - 16, rh - 6)
            self.rows[f"row:{i}"] = r
            sel, hov = i == self.pick_index, r.collidepoint(self.mouse)
            ui.panel(s, r, (28, 40, 76, 235) if sel else ((20, 26, 50, 220) if hov else (14, 18, 36, 160)),
                     ACCENT if sel else None, radius=8)
            badge, bcol, _desc = KIND.get(p.kind, ("", MUTED, ""))
            ui.text(s, ui.ellipsize(p.label, ui.font(16, bold=True), lw - 200), (r.x + 14, r.y + 7), 16, TEXT, bold=True)
            ui.text(s, ui.ellipsize(p.note, ui.font(13), lw - 200), (r.x + 14, r.y + 29), 13, MUTED)
            ui.text(s, badge, (r.right - 14, r.centery), 12, bcol, bold=True, anchor="midright")
        if len(self.profiles) > visible:
            ui.text(s, f"scroll for more ({len(self.profiles)} in total)", (lx + lw - 12, ly + lh + 6), 13, MUTED,
                    anchor="topright")
        if self.discovering:
            ui.text(s, "Looking for AIs...", (lx + 12, ly + lh + 6), 13, ACCENT)

        rx, rw = 830, self.w - 830 - 40
        ui.panel(s, (rx, ly, rw, lh))
        p = self.profiles[self.pick_index]
        badge, bcol, desc = KIND.get(p.kind, ("", MUTED, ""))
        y = ly + 16
        for ln in ui.wrap(p.label, ui.font(19, bold=True), rw - 40)[:2]:
            ui.text(s, ln, (rx + 20, y), 19, TEXT, bold=True)
            y += 26
        ui.text(s, badge, (rx + 20, y + 2), 12, bcol, bold=True)
        y += 24
        for ln in ui.wrap(desc, ui.font(14), rw - 40):
            ui.text(s, ln, (rx + 20, y), 14, MUTED)
            y += 20
        if p.kind == "cloud":
            for ln in ui.wrap("While you play, a short text summary of the match is sent to this provider every "
                              "few seconds.", ui.font(13), rw - 40):
                ui.text(s, ln, (rx + 20, y), 13, WARN)
                y += 18
        y += 8
        y = self._draw_test(p, rx + 20, y, rw - 40)
        by = ly + lh - 58
        if self.pick_slot is not None or self.pick_for is not None:
            self._button("use", (rx + 20, by, rw - 40, 46), "Use this AI" if self.pick_for is None else "Add this AI")
            by -= 54
        bw = (rw - 52) // 2
        self._button("test", (rx + 20, by, bw, 44), "Test it", enabled=self.tests.get(p.id) != "running")
        self._button("remove_profile", (rx + 32 + bw, by, bw, 44), "Remove",
                     enabled=p.kind == "cloud" or (p.kind == "gguf" and p.note.endswith("added by you")))
        self._button("back", (40, self.h - 88, 170, 50), "Back")
        self._button("refresh", (226, self.h - 88, 200, 50), "Refresh list", enabled=not self.discovering)
        self._button("add_cloud", (442, self.h - 88, 230, 50), "Add a cloud AI")
        self._button("add_file", (688, self.h - 88, 230, 50), "Add a model file")

    def _draw_test(self, p, x: int, y: int, w: int) -> int:
        s = self.surf
        res = self.tests.get(p.id)
        if res is None:
            if p.kind != "none":
                for ln in ui.wrap("Test it: a few real game situations, to check the answers and the speed.",
                                  ui.font(13), w):
                    ui.text(s, ln, (x, y), 13, MUTED)
                    y += 18
            return y
        if res == "running":
            dots = "." * (1 + int(self.t * 3) % 3)
            msg = "Testing" + dots + ("  (the first test loads the model)" if p.kind == "gguf" else "")
            ui.text(s, msg, (x, y), 15, ACCENT, bold=True)
            return y + 24
        if res.get("error"):
            for ln in ui.wrap(f"Test failed: {res['error']}", ui.font(14), w)[:4]:
                ui.text(s, ln, (x, y), 14, BAD)
                y += 20
            return y
        if res.get("note"):
            ui.text(s, res["note"], (x, y), 14, GOOD)
            return y + 22
        for title, r in (("As a fighter", res.get("pilot") or {}), ("As a commander", res.get("commander") or {})):
            ok = r.get("valid", 0)
            col = GOOD if ok == r.get("states") else (WARN if ok else BAD)
            line = f"{title}: {ok} of {r.get('states', '?')} answers usable"
            if r.get("p50_s") is not None:
                line += f", {r['p50_s']:.1f} s each"
            for ln in ui.wrap(line, ui.font(14, bold=True), w):
                ui.text(s, ln, (x, y), 14, col, bold=True)
                y += 21
            err = r.get("first_error") or (r.get("first_invalid") if ok < r.get("states", 0) else "")
            if err:
                for ln in ui.wrap(err, ui.font(13), w)[:4]:
                    ui.text(s, ln, (x, y), 13, MUTED)
                    y += 18
            if r.get("note"):
                for ln in ui.wrap(r["note"], ui.font(13), w)[:3]:
                    ui.text(s, ln, (x, y), 13, WARN)
                    y += 18
        say = (res.get("pilot") or {}).get("sample_say")
        if say:
            for ln in ui.wrap(f"It said: “{say}”", ui.font(14), w)[:2]:
                ui.text(s, ln, (x, y + 4), 14, (255, 190, 120))
                y += 20
        return y + 6

    def _draw_cloud(self) -> None:
        s = self.surf
        c = self.cloud
        self._title("Add a cloud AI", "Pick the provider, paste your API key, then choose a model. "
                                      "\"List models\" shows what your key can use.")
        bw, bh = (self.w - 80 - 4 * 10) // 5, 44
        for i, preset in enumerate(CLOUD_ORDER):
            x = 40 + (i % 5) * (bw + 10)
            y = 128 + (i // 5) * (bh + 10)
            name = aip.CLOUD_NAMES.get(preset, preset) if preset != "custom" else "Other server (URL)"
            self._button(f"preset:{preset}", (x, y, bw, bh), name, selected=c["preset"] == preset)
        y = 250
        fx, fw = 40, 640
        if c["preset"] == "custom":
            ui.text(s, "Server URL (OpenAI-compatible, ends in /v1)", (fx, y), 14, MUTED, bold=True)
            c["url"].rect = pygame.Rect(fx, y + 22, fw, 42)
            c["url"].draw(s)
            y += 80
        kn = aip.key_name(c["preset"], c["url"].value)
        if kn not in c["saved"]:                     # read the key file once per provider, not every frame
            c["saved"][kn] = aip.masked_key(kn)
        saved = c["saved"][kn]
        ui.text(s, "API key" + ("" if c["preset"] != "custom" else " (if the server needs one)"), (fx, y), 14, MUTED,
                bold=True)
        c["key"].placeholder = (f"{saved}: leave empty to keep it" if saved != "no key" else "paste your key (Ctrl+V)")
        c["key"].rect = pygame.Rect(fx, y + 22, fw, 42)
        c["key"].draw(s)
        y += 80
        ui.text(s, "Model", (fx, y), 14, MUTED, bold=True)
        c["model"].rect = pygame.Rect(fx, y + 22, fw - 190, 42)
        c["model"].draw(s)
        self._button("list_models", (fx + fw - 178, y + 22, 178, 42), "List models", enabled=not c["listing"])
        y += 84
        notes = [f"Your key is saved in this PC's credential store (not in a file) and sent only to "
                 f"{aip.CLOUD_NAMES.get(c['preset'], 'that server')}.",
                 "While you play, a short text summary of the match (positions, health, score) is sent every few "
                 "seconds. Nothing about you personally is sent."]
        for n in notes:
            for ln in ui.wrap(n, ui.font(14), fw):
                ui.text(s, ln, (fx, y), 14, WARN if "summary" in n else MUTED)
                y += 20
            y += 6
        # model list from the provider, filtered by what is typed
        lx, lw = 720, self.w - 720 - 40
        ly, lh = 250, self.h - 250 - 104
        ui.panel(s, (lx, ly, lw, lh))
        if c["listing"]:
            ui.text(s, "Asking the provider...", (lx + 16, ly + 14), 15, ACCENT)
        elif c["models"]:
            q = c["model"].value.strip().lower()
            shown = [m for m in c["models"] if q in m.lower()] if q and q not in c["models"] else list(c["models"])
            ui.text(s, f"{len(shown)} of {len(c['models'])} models" + (" (filtered by what you typed)" if q else ""),
                    (lx + 16, ly + 12), 13, MUTED)
            rows = (lh - 44) // 30
            c["mscroll"] = max(0, min(c["mscroll"], max(0, len(shown) - rows)))
            for k, m in enumerate(shown[c["mscroll"]:c["mscroll"] + rows]):
                r = pygame.Rect(lx + 8, ly + 36 + k * 30, lw - 16, 28)
                self.rows[f"model:{m}"] = r
                if r.collidepoint(self.mouse) or m == c["model"].value:
                    ui.panel(s, r, (28, 40, 76, 230), None, radius=6)
                ui.text(s, ui.ellipsize(m, ui.font(14), lw - 40), (r.x + 10, r.centery), 14, TEXT, anchor="midleft")
        else:
            for ln in ui.wrap("Press \"List models\" after entering your key to see the models you can use, or type "
                              "a model name yourself.", ui.font(14), lw - 32):
                ui.text(s, ln, (lx + 16, ly + 14), 14, MUTED)
                ly += 20
        if c["status"]:
            ui.text(s, ui.ellipsize(c["status"], ui.font(14), self.w - 700), (230, self.h - 63), 14, c["status_col"],
                    anchor="midleft")
        self._button("back", (40, self.h - 88, 170, 50), "Back")
        ready = bool(c["model"].value.strip()) and (c["preset"] != "custom" or c["url"].value.strip())
        self._button("save_test", (self.w - 270, self.h - 88, 230, 50), "Save and test", enabled=ready)

    def _draw_file(self) -> None:
        s = self.surf
        self._title("Add a model file", "Any chat model in GGUF format, for example one you downloaded with LM Studio "
                                        "or from Hugging Face. Files in the models folder are found automatically.")
        ui.text(s, "Full path to the .gguf file", (40, 150), 14, MUTED, bold=True)
        self.file_in.rect = pygame.Rect(40, 172, self.w - 80, 44)
        self.file_in.draw(s)
        tips = ["Tip: in Windows Explorer, Shift + right-click the file and choose \"Copy as path\", then press Ctrl+V here.",
                "Small models (1-4 billion parameters, Q4 quantization) answer fastest. A model needs enough GPU or "
                "system memory: about its file size plus 1 GB."]
        y = 236
        for t in tips:
            for ln in ui.wrap(t, ui.font(14), self.w - 80):
                ui.text(s, ln, (40, y), 14, MUTED)
                y += 20
            y += 8
        self._button("back", (40, self.h - 88, 170, 50), "Back")
        self._button("save_file", (self.w - 270, self.h - 88, 230, 50), "Add the file",
                     enabled=bool(self.file_in.value.strip()))

    def _draw_loading(self) -> None:
        s, cx, cy = self.surf, self.w // 2, self.h // 2
        ld = self.loading
        ui.text(s, "Getting the match ready", (cx, cy - 150), 30, ACCENT, bold=True, anchor="midtop")
        for i, ln in enumerate(ld["lines"][:6]):
            ui.text(s, ln, (cx, cy - 92 + 24 * i), 16, TEXT, anchor="midtop")
        if ld.get("error"):
            for i, ln in enumerate(ui.wrap(ld["error"], ui.font(15), 900)[:5]):
                ui.text(s, ln, (cx, cy + 70 + 22 * i), 15, BAD, anchor="midtop")
            self._button("back", (cx - 85, self.h - 110, 170, 50), "Back")
            return
        a = self.t * 4.0
        for k in range(10):
            ang = a + k * math.pi / 5
            col = ui.TEAM_COLORS[k % 3]
            r = 3 + k * 0.6
            pygame.draw.circle(s, col, (int(cx + math.cos(ang) * 34), int(cy + 40 + math.sin(ang) * 34)), int(r))
        ui.text(s, f"{time.perf_counter() - ld['t0']:.0f} s", (cx, cy + 92), 14, MUTED, anchor="midtop")

    # --------------------------------------------------------------- events
    def _event(self, ev) -> None:
        if ev.type == pygame.QUIT:
            self.running = False
            return
        if self._lan_event(ev):
            return
        if self.screen == "cloud":
            c = self.cloud
            fields = [c["key"], c["model"]] + ([c["url"]] if c["preset"] == "custom" else [])
            for f in fields:
                if f.handle(ev):                    # Enter: list models after the key, save after the model
                    if f is c["model"]:
                        b = self.buttons.get("save_test")
                        if b is not None and b.enabled:
                            self._save_cloud()
                    else:
                        self._list_models()
                    return
            if ev.type == pygame.KEYDOWN and any(f.focus for f in fields) and ev.key != pygame.K_ESCAPE:
                return
        if self.screen == "file":
            if self.file_in.handle(ev):
                self._click("save_file")
                return
            if ev.type == pygame.KEYDOWN and self.file_in.focus and ev.key != pygame.K_ESCAPE:
                return
        if ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
            self._click("back")
            return
        if ev.type == pygame.MOUSEWHEEL:
            if self.screen == "pick":
                self.scroll = max(0, self.scroll - ev.y)
            elif self.screen == "cloud":
                self.cloud["mscroll"] = max(0, self.cloud["mscroll"] - ev.y * 3)
            return
        if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            for key, sg in self.segs.items():
                if sg.handle(ev):
                    self.opts[key] = sg.index
                    if self.screen == "lan_host":
                        self._lan_rules()
                    return
            for key, b in self.buttons.items():
                if b.hit(ev.pos):
                    self._click(key)
                    return
            for key, r in self.rows.items():
                if r.collidepoint(ev.pos):
                    self._row(key)
                    return

    def _row(self, key: str) -> None:
        kind, _, val = key.partition(":")
        if kind == "row":
            i = int(val)
            if (self.pick_index == i and self._last_row_click(i)
                    and (self.pick_slot is not None or self.pick_for is not None)):
                self._click("use")                           # second click on the same row: use it
                return
            self.pick_index = i
        elif kind == "model":
            self.cloud["model"].value = val

    def _last_row_click(self, i: int) -> bool:
        now = time.perf_counter()
        prev = getattr(self, "_row_click", (None, 0.0))
        self._row_click = (i, now)
        return prev[0] == i and now - prev[1] < 0.45

    def _click(self, key: str) -> None:
        self.note = ""
        if key != "back" and self._lan_click(key):
            return
        kind, _, val = key.partition(":")
        if kind == "mode":
            self.mode, self.screen = val, "setup"
        elif key == "models":
            self.pick_slot, self.screen = None, "pick"
        elif key == "quit":
            self.running = False
        elif key == "back":
            self._back()
        elif kind == "slot":
            self.pick_slot = int(val)
            ids = [p.id for p in self.profiles]
            cur = self._choice(self.pick_slot)
            self.pick_index = ids.index(cur) if cur in ids else 0
            self.scroll = max(0, self.pick_index - 3)
            self.screen = "pick"
        elif key == "add_ai":
            self.n_ai[self.mode] += 1
        elif key == "remove_ai":
            self.n_ai[self.mode] -= 1
        elif key == "start":
            self._start()
        elif key == "use":
            p = self.profiles[self.pick_index]
            if self.pick_for is not None:
                self._lan_pick(p)
                return
            self._set_choice(self.pick_slot, p.id)
            self.screen = "setup"
        elif key == "test":
            self._test(self.profiles[self.pick_index])
        elif key == "refresh":
            self._discover()
        elif key == "remove_profile":
            p = self.profiles[self.pick_index]
            aip.remove_profile(p.id)
            aip.forget_engine(p.id)
            self.note, self.note_col = f"Removed {p.label} (its saved key stays in the system credential store)", MUTED
            self._discover()
        elif key == "add_cloud":
            self._open_cloud()
        elif key == "add_file":
            self.screen = "file"
            self.file_in.focus = True
        elif key == "save_file":
            try:
                p = aip.add_file_profile(self.file_in.value)
            except ValueError as exc:
                self.note, self.note_col = f"Could not add it: {exc}", BAD
                return
            self.file_in.value = ""
            self.note, self.note_col = f"Added {p.label}", GOOD
            self._after_add(p.id)
        elif kind == "preset":
            self.cloud["preset"] = val
            self.cloud["models"], self.cloud["status"] = [], ""
        elif key == "list_models":
            self._list_models()
        elif key == "save_test":
            self._save_cloud()

    def _back(self) -> None:
        if self._lan_back():
            return
        if self.screen in ("cloud", "file"):
            self.screen = "pick"
        elif self.screen == "pick":
            self.screen = "setup" if self.pick_slot is not None else "main"
        elif self.screen == "loading":
            if self.loading and self.loading.get("error"):
                self.loading, self.screen = None, "setup"
        else:
            self.screen = "main"

    # ---------------------------------------------------------- cloud form
    def _open_cloud(self) -> None:
        self.cloud = {"preset": "openai", "key": ui.TextInput((0, 0, 10, 10), secret=True),
                      "model": ui.TextInput((0, 0, 10, 10), placeholder="model name, e.g. from \"List models\""),
                      "url": ui.TextInput((0, 0, 10, 10), placeholder="http://192.168.1.20:8000/v1"),
                      "models": [], "listing": False, "mscroll": 0, "status": "", "status_col": MUTED, "saved": {}}
        self.cloud["key"].focus = True
        self.screen = "cloud"

    def _typed_key(self) -> str | None:
        c = self.cloud
        return c["key"].value.strip() or aip.get_key(aip.key_name(c["preset"], c["url"].value))

    def _list_models(self) -> None:
        c = self.cloud
        if c["listing"]:
            return
        key = self._typed_key()
        if not key and c["preset"] != "custom":
            c["status"], c["status_col"] = "Enter your API key first.", WARN
            return
        c["listing"], c["status"] = True, ""
        preset, url = c["preset"], (c["url"].value.strip() or None)

        def run():
            try:
                c["models"] = aip.list_models(preset, key, url if preset == "custom" else None)
                c["status"], c["status_col"] = f"{len(c['models'])} models available. Click one to choose it.", GOOD
            except Exception as exc:  # noqa: BLE001 - show any provider error
                c["models"] = []
                c["status"], c["status_col"] = f"Could not list models: {exc}"[:200], BAD
            c["listing"] = False
        _thread(run)

    def _save_cloud(self) -> None:
        c = self.cloud
        preset, model = c["preset"], c["model"].value.strip()
        url = c["url"].value.strip().rstrip("/") if preset == "custom" else None
        if preset == "custom" and not url.startswith(("http://", "https://")):
            c["status"], c["status_col"] = "The server URL must start with http:// or https://", BAD
            return
        if c["key"].value.strip():
            try:
                aip.set_key(aip.key_name(preset, url), c["key"].value.strip())
            except RuntimeError as exc:
                c["status"], c["status_col"] = str(exc), BAD
                return
            c["key"].value = ""
        elif preset != "custom" and not aip.get_key(preset):
            c["status"], c["status_col"] = "Enter your API key first.", WARN
            return
        p = aip.add_cloud_profile(preset, model, url)
        aip.forget_engine(p.id)
        self.note, self.note_col = f"Saved {p.label}. Testing it now...", GOOD
        self._after_add(p.id, test=True)

    def _after_add(self, pid: str, test: bool = False) -> None:
        """Back to the list with the new AI selected (and tested) once the list is refreshed."""
        self.screen = "pick"

        def run():
            found = aip.discover()
            self.profiles = found
            ids = [p.id for p in found]
            if pid in ids:
                self.pick_index = ids.index(pid)
                self.scroll = max(0, self.pick_index - 3)
                if test:
                    self._test(found[self.pick_index])
        _thread(run)

    def _test(self, p) -> None:
        if self.tests.get(p.id) == "running":
            return
        self.tests[p.id] = "running"

        def run():
            try:
                res = aip.test_profile(p, states=3)
            except Exception as exc:  # noqa: BLE001 - shown in the menu
                res = {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:240]}
            self.tests[p.id] = res
        _thread(run)

    # ---------------------------------------------------------------- start
    def _start(self) -> None:
        mode = self.mode
        profiles = [self._profile(self._choice(i)) for i in range(len(self._slot_labels()))]
        if any(p is None for p in profiles):
            return
        lines = [f"{MODES[mode][0]}"] + [f"{lab}: {p.label}" for lab, p in zip(self._slot_labels(), profiles)]
        if any(p.kind == "gguf" for p in profiles):
            lines.append("Loading model files into memory (a few seconds the first time)...")
        self.loading = {"lines": lines, "t0": time.perf_counter(), "error": None}
        self.screen = "loading"
        ld = self.loading

        def run():
            try:
                if mode == "commander":
                    from client.local_brain import LocalBrain
                    engine = aip.engine_for(profiles[0])
                    ld["result"] = {"mode": mode, "brain": LocalBrain(engine), "profile": profiles[0]}
                else:
                    from client.arena_app import make_slots
                    slots = make_slots(mode, profiles, DIFFICULTY[self.opts["difficulty"]][1],
                                       2 + self.opts["team_size"], bool(self.opts["split"]),
                                       control=CONTROLS[self.opts["control"]][0])
                    ld["result"] = {"mode": mode, "slots": slots}
            except Exception as exc:  # noqa: BLE001 - e.g. no key, model too big for memory
                ld["error"] = f"Could not load: {type(exc).__name__}: {exc}"[:400]
        _thread(run)

    def _tick(self) -> None:
        ld = self.loading
        if self.screen == "loading" and ld and ld.get("result") and self.launch is None:
            self.launch = ld.pop("result")
        self._lan_tick()

    async def _play(self, launch: dict) -> None:
        pygame.key.set_repeat()                     # games read single key presses
        o = self.opts
        exit_to = "menu"
        brain = launch.get("brain")
        back = "setup"
        lan = launch["mode"] in ("lan_host", "lan_client")
        if lan:
            back = "lan_host" if launch["mode"] == "lan_host" else "lan"
        try:
            if lan:
                exit_to, back = await self._lan_play(launch)
                app = None
            elif launch["mode"] == "commander":
                from client.app import ClientApp, ClientConfig
                from client.links import ServerLink
                p = launch["profile"]
                cfg = ClientConfig(mode="server", role="desktop", renderer=RENDERERS[o["renderer"]][0],
                                   camera=CAMERAS[o["camera"]][0], level=1 + o["level"], round_s=TIMES[o["time"]][0],
                                   width=self.w, height=self.h, fullscreen=self.fullscreen, quit_pygame=False)
                app = ClientApp(cfg, title=f"Adaptive Arena · Commander: {p.short}",
                                link_factory=lambda: ServerLink("in-process", "desktop", window_s=cfg.window_s,
                                                                transport_factory=brain.transport_factory))
            else:
                from client.arena_app import MODE_TITLES, ArenaApp, ArenaConfig
                cfg = ArenaConfig(mode=launch["mode"], renderer=RENDERERS[o["renderer"]][0],
                                  camera=CAMERAS[o["camera"]][0], kills=KILLS[o["kills"]], round_s=TIMES[o["time"]][0],
                                  width=self.w, height=self.h, fullscreen=self.fullscreen, quit_pygame=False)
                app = ArenaApp(cfg, launch["slots"], title=f"Adaptive Arena · {MODE_TITLES[launch['mode']]}")
            if app is not None:
                await app.run()
                exit_to = app.exit_to
        except Exception as exc:  # noqa: BLE001 - back to the menu with the reason
            traceback.print_exc()
            self.note, self.note_col = f"The match stopped: {type(exc).__name__}: {exc}"[:200], BAD
            if lan and launch["mode"] == "lan_client" and self.lan_client is not None:
                self.lan_client.leave()
                self.lan_client = None
                back = "lan"
        finally:
            if brain is not None:
                brain.close()
        self.loading = None
        if exit_to == "quit":
            self.running = False
            return
        pygame.display.quit()                       # a fresh 2D window after the OpenGL one
        pygame.display.init()
        self._window()
        self.screen = back
        if back == "lan":
            self._open_finder()

    # ------------------------------------------------------------------ loop
    async def run(self) -> None:
        try:
            while self.running:
                dt = self.clock.tick(60) / 1000.0
                self.t += dt
                self.mouse = pygame.mouse.get_pos()
                for ev in pygame.event.get():
                    self._event(ev)
                self._tick()
                if not self.running:
                    break
                self._draw()
                pygame.display.flip()
                await asyncio.sleep(0)
                if self.launch is not None:
                    launch, self.launch = self.launch, None
                    await self._play(launch)
        finally:
            self._lan_close_all()                   # tell the other PCs we are gone
            pygame.quit()


def main(fullscreen: bool = False, width: int = WIDTH, height: int = HEIGHT) -> None:
    asyncio.run(Launcher(width, height, fullscreen).run())


if __name__ == "__main__":
    main()
