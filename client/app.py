# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-7385efc5b596f17a13ac
"""Desktop client main loop.

Fixed 20 Hz simulation (sim.game.DT) with rendering interpolated between steps; mouse look is
applied every frame for smooth aiming. The loop is async (await asyncio.sleep(0) per frame) so
the same code can run under pygbag in a browser.
"""
from __future__ import annotations

import asyncio
import json
import os
import random
import time
from dataclasses import asdict, dataclass

import pygame

from client import consent
from client.camera import Camera
from client.hud_panel import HudPanel
from client.input_map import InputMapper
from client.metrics import match_numbers
from settings import HEIGHT, WIDTH
from sim.game import DT, GameSim

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAX_STEPS_PER_FRAME = 5


@dataclass
class ClientConfig:
    mode: str = "offline"            # offline | server
    url: str = "ws://127.0.0.1:8000/v1/ws"
    role: str = "desktop"            # desktop (data/client_api_key) | web (consent screen + token)
    ai: str | None = None            # server mode: id of one of your cloud AI profiles; its key goes with hello
    renderer: str = "gl"             # gl (Renderer3D) | soft (software renderer)
    movement: str = "bfs"            # bot movement: bfs (the game's own) | astar | straight
    window_s: float = 20.0           # decision window, same default as the server
    width: int = WIDTH
    height: int = HEIGHT
    fullscreen: bool = False
    camera: str = "FPS"
    level: int = 1
    seed: int | None = None
    round_s: float = 180.0
    autoplay: str | None = None      # archetype name: a scripted agent plays (smoke tests, demos)
    skill: float = 0.6
    frames: int = 0                  # stop after this many frames (0 = until quit)
    matches: int = 0                 # stop after this many matches (0 = until quit)
    fps: int = 120
    learn: bool = True               # offline mode: update and save the local policy
    report: str | None = None        # write a JSON run summary here on exit
    screenshot: str | None = None    # save one frame as PNG (frame number below)
    screenshot_frame: int = 300
    platform: str = "desktop"        # desktop | web (pygbag: JS WebSocket, localStorage, no local brain)
    quit_pygame: bool = True         # False when the menu keeps the window afterwards


def read_key(name: str) -> str:
    with open(os.path.join(ROOT, "data", name), "r", encoding="utf-8") as fh:
        return fh.read().strip()


# Cloud providers a browser player can pick for their own key (the server checks it again).
WEB_PRESETS = ("openai", "gemini", "anthropic", "groq", "openrouter", "together", "deepseek", "mistral", "xai")


class ClientApp:
    def __init__(self, cfg: ClientConfig, link_factory=None, title: str = "Adaptive Arena"):
        """link_factory: optional callable returning a brain link (the menu passes one that runs the
        brain in this process with the AI you picked)."""
        self.cfg = cfg
        self.link_factory = link_factory
        self.title = title
        if cfg.autoplay and cfg.mode == "server" and cfg.role == "web":
            raise SystemExit("scripted play must not use the consent path; use --role desktop")
        pygame.init()
        if cfg.renderer == "gl":
            from client.scene_gl import GLScene as Scene
        else:
            from client.scene_soft import SoftScene as Scene
        flags = Scene.flags | (pygame.FULLSCREEN if cfg.fullscreen else 0)
        self.screen = pygame.display.set_mode((cfg.width, cfg.height), flags)
        pygame.display.set_caption(self.title)
        self.scene = Scene(cfg.width, cfg.height)
        self.overlay = pygame.Surface((cfg.width, cfg.height), pygame.SRCALPHA)
        self.hud = HudPanel(cfg.width, cfg.height)
        self.camera = Camera(cfg.width, cfg.height)
        self.input = InputMapper()
        self.clock = pygame.time.Clock()
        self.camera_mode = cfg.camera
        self.show_panel, self.show_all = True, False
        self.running, self.paused = True, False
        self.exit_to = "menu"                 # for the menu: back to the menu, or quit (window closed)
        self.level, self.match_no = cfg.level, 0
        self.frames = self.steps = 0
        self.t0 = time.perf_counter()
        self.note = ""
        self.link = None
        self.results: list[dict] = []
        self.web = cfg.platform == "web"
        self.id_path = consent.identity_path(ROOT)
        self.identity = self._load_identity()
        self.pending: tuple | None = None    # browser HTTP request in flight: (kind, started)
        self.agent = None
        self.help_left = 0.0
        # Browser: the player's own model, typed on the consent screen (K). Memory only: never saved,
        # never in cfg (cfg goes into run reports).
        self.player_llm: dict | None = None
        # The first match's world doubles as the backdrop of the consent screen (built once; slow in a browser)
        self._first_seed = cfg.seed if cfg.seed is not None else random.randrange(1, 2 ** 31 - 1)
        self.sim = GameSim(self._first_seed, level=self.level, movement=cfg.movement, round_duration=cfg.round_s)
        self._backdrop_fresh = True
        self._reset_match_state()
        self.state = "INIT"
        if cfg.mode == "server" and cfg.role == "web":
            self.state = "CONSENT"
        else:
            self._make_link()
            self._start_match()

    # ---------------------------------------------------------------- setup
    def _load_identity(self) -> dict:
        if not self.web:
            return consent.load_identity(self.id_path)
        from client import transport_js
        try:
            raw = transport_js.storage_get(consent.STORAGE_KEY)
            data = json.loads(raw) if raw else {}
            return data if isinstance(data, dict) and data.get("anon_id") else {}
        except Exception:  # noqa: BLE001 - unreadable storage means a new identity
            return {}

    def _save_identity(self, ident: dict) -> None:
        if not self.web:
            consent.save_identity(self.id_path, ident)
            return
        from client import transport_js
        transport_js.storage_set(consent.STORAGE_KEY, json.dumps(ident))

    def _make_link(self, offline: bool = False) -> None:
        cfg = self.cfg
        if self.link_factory is not None and not offline:
            self.link = self.link_factory()
            return
        if cfg.mode == "offline" or offline:
            if self.web:                       # no numpy in the browser: local template bots
                from client.links import TemplateLink
                self.link = TemplateLink(window_s=cfg.window_s)
                return
            from client.links import OfflineLink
            self.link = OfflineLink(window_s=cfg.window_s, learn=cfg.learn, seed=cfg.seed)
        else:
            from client.links import ServerLink
            llm = self._player_llm()
            if self.web:
                from client.transport_js import JsTransport
                self.link = ServerLink(cfg.url, "web", token=self.identity["token"], window_s=cfg.window_s,
                                       transport_factory=JsTransport, client_version="web-1", fallback=False,
                                       max_cover=600, llm=llm)
            elif cfg.role == "web":
                self.link = ServerLink(cfg.url, "web", token=self.identity["token"], window_s=cfg.window_s, llm=llm)
            else:
                # a scripted player is labelled "sim" on the server so its data is never taken for a human's
                role = "sim" if cfg.autoplay else cfg.role
                self.link = ServerLink(cfg.url, role, api_key=read_key("client_api_key"), window_s=cfg.window_s,
                                       llm=llm)

    def _player_llm(self) -> dict | None:
        """The player's own model for the server: typed in the browser, or a desktop cloud profile."""
        if self.web:
            return self.player_llm
        if not self.cfg.ai:
            return None
        from client import ai_profiles as aip
        p = next((x for x in aip.saved_profiles() if x.id == self.cfg.ai), None)
        if p is None or p.kind != "cloud" or p.preset == "custom":
            names = ", ".join(x.id for x in aip.saved_profiles() if x.kind == "cloud" and x.preset != "custom")
            raise SystemExit(f"--ai must be one of your cloud AI profiles (add one in the menu): {names or 'none yet'}")
        key = aip.get_key(p.preset)
        if not key:
            raise SystemExit(f"no saved key for {p.preset}: add it in the menu under AI models")
        return {"preset": p.preset, "model": p.model, "api_key": key}

    def _ask_player_llm(self) -> None:
        """Browser, consent screen: ask for the player's provider, model and key (window.prompt)."""
        from client import transport_js
        preset = transport_js.ask(f"Your AI provider ({', '.join(WEB_PRESETS)}):", "openai")
        if preset is None:
            return
        preset = preset.strip().lower()
        if preset not in WEB_PRESETS:
            self.note = f"unknown provider '{preset[:20]}'; press K to try again"
            return
        model = (transport_js.ask(f"Model name, as {preset} lists it:", "") or "").strip()
        key = (transport_js.ask(f"Your {preset} API key (kept only in this tab, for this session):", "") or "").strip()
        if not model or not key:
            self.note = "no model or key entered; press K to try again"
            return
        self.player_llm = {"preset": preset, "model": model[:200], "api_key": key[:400]}
        self.note = (f"your AI: {preset} · {model[:40]} (key ...{key[-4:]}). The server uses it for this "
                     f"session only and sends match summaries to {preset}. Now press Y or N.")

    def _reset_match_state(self) -> None:
        self.acc = 0.0
        self.prev = self._positions()
        self.fx = {"hit": 0.0, "damage": 0.0}
        self.totals = {"dealt": 0.0, "taken": 0.0, "kills": 0}
        self.sources: set = set()
        self.numbers = None
        self.round_end_t = 0.0

    def _start_match(self) -> None:
        cfg = self.cfg
        if self.match_no == 0 and self._backdrop_fresh:
            seed = self._first_seed                     # reuse the untouched backdrop world
        else:
            seed = (cfg.seed + self.match_no) if cfg.seed is not None else random.randrange(1, 2 ** 31 - 1)
            self.sim = GameSim(seed, level=self.level, movement=cfg.movement, round_duration=cfg.round_s)
        self._backdrop_fresh = False
        self.agent = None
        if cfg.autoplay:
            from sim.agents import make_agent
            self.agent = make_agent(cfg.autoplay, cfg.skill, seed + 1)
        self._reset_match_state()
        self.help_left = 8.0 if (self.match_no == 0 and not cfg.autoplay) else 0.0
        self.input.clear()
        self.link.start_match(self.sim, f"desk-{seed}-l{self.level}")
        self.state, self.paused = "PLAYING", False
        self._grab(not cfg.autoplay)

    def _grab(self, on: bool) -> None:
        if self.web:
            # Browsers only grant pointer lock from a user gesture: wait for a click in the game.
            self._want_grab = on
            if on:
                return
        pygame.event.set_grab(on)
        pygame.mouse.set_visible(not on)
        if on:
            pygame.mouse.get_rel()        # discard motion that happened while released

    # ------------------------------------------------------------- per frame
    def _positions(self):
        p = self.sim.player
        return (p.x, p.y, p.z), [(b.x, b.z) for b in self.sim.bots]

    def _view(self) -> dict:
        sim = self.sim
        a = min(1.0, self.acc / DT) if (self.state == "PLAYING" and not self.paused) else 1.0
        (px0, py0, pz0), bots0 = self.prev
        p = sim.player
        pos = (px0 + (p.x - px0) * a, py0 + (p.y - py0) * a, pz0 + (p.z - pz0) * a)
        bots = []
        for b, (bx0, bz0) in zip(sim.bots, bots0):
            fx, fz = (b.vx, b.vz) if (b.vx * b.vx + b.vz * b.vz) > 0.25 else (p.x - b.x, p.z - b.z)
            bots.append((bx0 + (b.x - bx0) * a, bz0 + (b.z - bz0) * a, fx, fz))
        return {"player": pos, "yaw": p.yaw, "pitch": p.pitch, "bots": bots, "alpha": a}

    def _handle_events(self) -> None:
        sim_now = self.sim.t + self.acc
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                self.running, self.exit_to = False, "quit"
            elif self.state == "CONSENT":
                if ev.type == pygame.KEYDOWN:
                    self._consent_key(ev.key)
            elif self.state == "ROUND_END":
                if ev.type == pygame.KEYDOWN and ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                    self._next_match()
                elif ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
                    self.running = False
            elif self.state == "PLAYING":
                if ev.type == pygame.WINDOWFOCUSLOST and not self.agent and not self.paused:
                    self._set_paused(True)
                    continue
                if ev.type == pygame.KEYDOWN:
                    if ev.key == pygame.K_ESCAPE:
                        self._set_paused(not self.paused)
                        continue
                    if self.paused:
                        if ev.key == pygame.K_q:
                            self._end_match("abort")
                            self.running = False
                        elif ev.key == pygame.K_d and self._can_delete():
                            self._delete_data()
                        continue
                    if ev.key == pygame.K_TAB:
                        self.show_panel = not self.show_panel
                    elif ev.key == pygame.K_v:
                        self.camera_mode = "TPS" if self.camera_mode == "FPS" else "FPS"
                    elif ev.key == pygame.K_F3:
                        self.show_all = not self.show_all
                    elif ev.key == pygame.K_F1:
                        self.help_left = 8.0
                if ev.type == pygame.MOUSEBUTTONDOWN and self.paused:
                    self._set_paused(False)
                    continue
                if ev.type == pygame.MOUSEBUTTONDOWN and self.web and getattr(self, "_want_grab", False):
                    self._want_grab = False           # first click in the browser: lock the pointer now
                    pygame.event.set_grab(True)
                    pygame.mouse.set_visible(False)
                    pygame.mouse.get_rel()
                if not self.paused and not self.agent:
                    self.input.handle_event(ev, sim_now)

    def _set_paused(self, on: bool) -> None:
        self.paused = on
        self.note = ""
        self._grab(not on and not self.agent)
        if not on:
            self.input.clear()

    def _update(self, dt: float) -> None:
        sim = self.sim
        if not self.agent:
            dyaw, dpitch = self.input.take_look()
            sim.player.yaw = (sim.player.yaw + dyaw) % 360.0
            sim.player.pitch = max(-65.0, min(65.0, sim.player.pitch + dpitch))
        self.acc += dt
        n = 0
        while self.acc >= DT and n < MAX_STEPS_PER_FRAME and not sim.outcome:
            self.prev = self._positions()
            self.link.pre_step(sim)
            if self.agent:
                inp = self.agent.act(sim, sim.t, DT)
            else:
                inp = self.input.build(pygame.key.get_pressed(), pygame.mouse.get_pressed()[0], sim.t)
            events = sim.step(inp)
            if self.agent:
                self.agent.notice_events(events, sim.t)
            self.link.post_step(sim, events)
            self._effects(events)
            self.sources.add(self.link.status.order_source)
            self.acc -= DT
            n += 1
            self.steps += 1
        if n == MAX_STEPS_PER_FRAME:
            self.acc = min(self.acc, DT)       # after a stall, do not try to catch up
        for k in self.fx:
            self.fx[k] = max(0.0, self.fx[k] - dt)
        self.help_left = max(0.0, self.help_left - dt)
        if sim.outcome:
            self._end_match()

    def _effects(self, events: list[dict]) -> None:
        for ev in events:
            k = ev["kind"]
            if k == "hit":
                self.fx["hit"] = 0.15
            elif k == "damage_dealt":
                self.totals["dealt"] += ev["amount"]
            elif k == "damage_taken":
                self.totals["taken"] += ev["amount"]
                self.fx["damage"] = 0.4
            elif k == "kill":
                self.totals["kills"] += 1

    # ------------------------------------------------------------ match end
    def _end_match(self, outcome: str | None = None) -> None:
        if self.state != "PLAYING":
            return
        sim = self.sim
        self.link.end_match(sim, outcome)
        self.numbers = match_numbers(self.totals, sim)
        st = self.link.status
        self.results.append({"match": self.match_no, "level": sim.level, "seed": sim.seed,
                             "outcome": outcome or sim.outcome, "duration_s": round(sim.t, 1),
                             "numbers": {k: round(v, 3) if isinstance(v, float) else v for k, v in self.numbers.items()},
                             "plans": [p for _t, p, _a in st.plan_history], "archetype_read": st.archetype,
                             "order_sources": sorted(self.sources), "policy_version": st.policy_version})
        self.match_no += 1
        self.state = "ROUND_END"
        self.round_end_t = time.perf_counter()
        self._grab(False)

    def _round_end_tick(self) -> None:
        self.link.idle(self.sim)
        if self.results:
            self.results[-1]["brain_summary"] = self.link.status.summary
        if self.agent is not None or self.cfg.autoplay:
            waited = time.perf_counter() - self.round_end_t
            have_summary = self.link.status.summary is not None or self.link.mode == "offline"
            if waited > 1.5 and (have_summary or waited > 4.0):
                if self.cfg.matches and self.match_no >= self.cfg.matches:
                    self.running = False
                else:
                    self._next_match()

    def _next_match(self) -> None:
        if self.cfg.matches and self.match_no >= self.cfg.matches:
            self.running = False
            return
        self.level = self.level % 3 + 1
        self._start_match()

    # --------------------------------------------------------------- consent
    def _consent_key(self, key: int) -> None:
        if self.pending:
            return
        if key == pygame.K_y:
            ident = dict(self.identity or {})
            if "anon_id" not in ident:
                import uuid
                ident = {"anon_id": str(uuid.uuid4())}
            self._new_identity = ident
            base = consent.http_base(self.cfg.url)
            if self.web:
                from client import transport_js
                transport_js.post_json("consentResult", f"{base}/v1/consent",
                                       {"anon_id": ident["anon_id"], "consent_version": consent.CONSENT_VERSION})
                self.pending = ("consent", time.perf_counter())
                self.note = "contacting the server..."
                return
            try:
                self._consented(consent.request_token(base, ident["anon_id"]))
            except Exception as exc:  # noqa: BLE001 - show any failure, offer offline play
                self.note = f"could not reach the server ({type(exc).__name__}); press N to play offline"
        elif key == pygame.K_k and self.web:
            self._ask_player_llm()
        elif key in (pygame.K_n, pygame.K_ESCAPE):
            self.player_llm = None                 # local bots only: the key is not needed
            self._make_link(offline=True)
            self._start_match()

    def _consented(self, token: str) -> None:
        ident = self._new_identity
        ident["token"] = token
        ident["consent_version"] = consent.CONSENT_VERSION
        self._save_identity(ident)
        self.identity = ident
        self._make_link()
        self._start_match()

    def _poll_pending(self) -> None:
        """Browser only: finish an HTTP request started through fetch()."""
        from client import transport_js
        kind, started = self.pending
        res = transport_js.take_result("consentResult" if kind == "consent" else "deleteResult")
        if res is None:
            if time.perf_counter() - started > 15.0:
                self.pending = None
                self.note = "the server did not answer" + ("; press N to play with local bots" if kind == "consent" else "")
            return
        self.pending = None
        if kind == "consent":
            if res.get("status") == 200:
                self._consented(json.loads(res["body"])["token"])
            else:
                self.note = f"the server refused ({res.get('status')}); press N to play with local bots"
        else:
            self.note = ("your stored data was deleted" if res.get("status") == 200
                         else f"delete failed ({res.get('status')})")

    def _can_delete(self) -> bool:
        return self.cfg.mode == "server" and self.cfg.role == "web" and bool(self.identity.get("token"))

    def _delete_data(self) -> None:
        if self.web:
            if not self.pending:
                from client import transport_js
                transport_js.post_json("deleteResult", f"{consent.http_base(self.cfg.url)}/v1/data/delete",
                                       {"token": self.identity["token"]})
                self.pending = ("delete", time.perf_counter())
                self.note = "deleting..."
            return
        try:
            res = consent.delete_data(consent.http_base(self.cfg.url), self.identity["token"])
            self.note = f"deleted: {res.get('deleted')}. {res.get('note', '')}"[:110]
        except Exception as exc:  # noqa: BLE001
            self.note = f"delete failed: {type(exc).__name__}"

    # ---------------------------------------------------------------- render
    def _render(self, dt: float) -> None:
        sim = self.sim
        view = self._view()
        self.camera.look(view["player"], view["yaw"], view["pitch"], self.camera_mode)
        self.overlay.fill((0, 0, 0, 0))
        if self.state == "PLAYING":
            self.hud.draw_playing(self.overlay, sim, self.link.status, self.fx, self.camera, self.show_panel,
                                  self.show_all, self.help_left)
            if self.paused:
                self.hud.draw_pause(self.overlay, self._can_delete(), self.note)
        elif self.state == "ROUND_END":
            self.hud.draw_round_end(self.overlay, sim, self.link.status, self.numbers, bool(self.cfg.autoplay))
        elif self.state == "CONSENT":
            prompt = consent.CONSENT_PROMPT + ("        K  use my own AI key" if self.web else "")
            self.hud.draw_consent(self.overlay, consent.CONSENT_LINES, prompt, self.note)
        fire = bool(pygame.mouse.get_pressed()[0]) if not self.agent else False
        self.scene.draw(sim, view, self.overlay, self.camera_mode, fire, dt)

    # ------------------------------------------------------------------ loop
    def _web_log(self, msg: str) -> None:
        """Browser builds: progress lines in the developer console (prefix "aa:")."""
        try:
            from platform import window
            window.console.log("aa: " + msg)
        except Exception:  # noqa: BLE001 - logging must never break the game
            pass

    async def run(self) -> dict:
        last_log, upd_s, ren_s, upd_n = time.perf_counter(), 0.0, 0.0, 0
        try:
            while self.running:
                dt = min(0.25, self.clock.tick(self.cfg.fps) / 1000.0)
                self._handle_events()
                if self.pending:
                    self._poll_pending()
                t_a = time.perf_counter()
                if self.state == "PLAYING" and not self.paused:
                    self._update(dt)
                elif self.state == "ROUND_END":
                    self._round_end_tick()
                t_b = time.perf_counter()
                if self.running:
                    self._render(dt)
                    if self.cfg.screenshot and self.frames == self.cfg.screenshot_frame:
                        self._save_screenshot(self.cfg.screenshot)
                upd_s += t_b - t_a
                ren_s += time.perf_counter() - t_b
                upd_n += 1
                if self.web and time.perf_counter() - last_log > 10.0:       # browser console status line
                    st = self.link.status if self.link is not None else None
                    self._web_log(f"state {self.state} frames {self.frames} sim_t {self.sim.t:.1f} "
                                  f"update {1000 * upd_s / upd_n:.0f} ms render {1000 * ren_s / upd_n:.0f} ms "
                                  f"link {'-' if st is None else (st.connected, st.order_source, st.plan_id)}")
                    last_log, upd_s, ren_s, upd_n = time.perf_counter(), 0.0, 0.0, 0
                self.frames += 1
                if self.cfg.frames and self.frames >= self.cfg.frames:
                    self.running = False
                await asyncio.sleep(0)
        except BaseException:
            if self.web:                       # report before shutdown: the page may stop after it
                import traceback
                self._web_log("error: " + traceback.format_exc())
            raise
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
        if self.state == "PLAYING" and self.link is not None:
            self._end_match("abort")
        if self.link is not None:
            self.link.idle(self.sim)
            if self.results:
                self.results[-1]["brain_summary"] = self.link.status.summary
        wall = time.perf_counter() - self.t0
        st = self.link.status if self.link is not None else None
        report = {"config": asdict(self.cfg), "frames": self.frames, "wall_s": round(wall, 2),
                  "fps": round(self.frames / max(wall, 1e-6), 1), "sim_steps": self.steps,
                  "sim_seconds": round(self.steps * DT, 1), "matches": self.results,
                  "link": None if st is None else {"mode": st.mode, "connected": st.connected, "detail": st.detail,
                                                   "llm": st.llm, "policy_version": st.policy_version}}
        if self.link is not None:
            self.link.close()
        if not self.web:                       # in the browser pygbag owns the display's lifetime
            if self.cfg.quit_pygame:
                pygame.quit()
            else:
                pygame.event.set_grab(False)
                pygame.mouse.set_visible(True)
        if self.cfg.report:
            os.makedirs(os.path.dirname(os.path.abspath(self.cfg.report)), exist_ok=True)
            with open(self.cfg.report, "w", encoding="utf-8") as fh:
                json.dump(report, fh, indent=2, default=str)
        return report
