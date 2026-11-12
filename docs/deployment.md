# Deployment: Browser Build and Hosting

> **The game is now the Godot client (`godot/`, Elder Mind).** Section 0 describes hosting it.
> Sections 1–5 describe the older Pygame browser build (pygbag). That build is superseded as a game
> but is still the only client with the consent flow (role `web`).

## 0. Hosting Elder Mind (Godot) — status 2026-10-29, nothing deployed

The game runs as three parts:

| Part | Where | Needs |
|---|---|---|
| Godot game | A Windows download (itch.io, GitHub Releases) | No server. Export presets must be created first (`godot/export_presets.cfg` does not exist yet) |
| AI service, public part (`/v1/*`: Commander brain, data, shared learning) | One small Linux VM or container with a persistent disk for `data/` | 2 vCPU, 2–4 GB RAM, 20 GB SSD, Python 3.11, `requirements.txt`; **exactly one** uvicorn process; HTTPS/WSS through Caddy, nginx or a Cloudflare Tunnel |
| Colyseus relay (online fights) | The same VM | Node 22+ (`server/colyseus/package.json`), 1 vCPU / 1 GB is plenty, port 2567 behind the same TLS proxy |

- **No GPU** is needed while players bring their own API keys (the server only waits on network
  calls). Only the server's own local model needs one: the 1.5B GGUF uses about 2 GB of VRAM;
  the load test measured p95 4.1 s with one GPU as the bottleneck (`docs/report/server_load_test.md`).
- **One process only:** sessions and the learning policy live in memory and the data is SQLite, so
  replicas or several workers would split sessions. A plain VM (or one Fly.io machine with a
  volume) fits.
- **The `/local/*` routes cannot be hosted:** they serve the fighter AIs, model downloads and the
  keys in the system credential store, and only answer loopback with the local key. They must run
  on each player's PC.

**To fix before a public release:**
1. The game starts the AI service from `.venv\Scripts\python.exe` in the repo
   (`godot/scripts/session.gd`). A downloaded game needs the service shipped with it (for example a
   PyInstaller build).
2. The game logs in with the shared `data/client_api_key`, which must never ship publicly. Godot
   needs the consent-token login (role `web`).
3. Hosting a multiplayer fight always starts Colyseus on the host's own PC (`godot/scripts/lan.gd`
   `host()`); using a remote server needs a code change.
4. The Colyseus relay has no login, rate limits or message checks.
5. `server/security.py::client_ip` trusts only Cloudflare's `cf-connecting-ip`; behind another proxy
   every player shares one IP for the consent rate limit.
6. A browser (web) export is not practical now: the Forward+ renderer is not available on the web,
   the Colyseus GDExtension has only Windows binaries, and the game starts other processes.

**Status (Pygame browser build, 2026-10-23, 22:55):**
- **Tested end to end in headless Chrome** (`tools/web_smoke.py`), against a separate test server: consent, connection, a full match, pause.
- **Results:** the page starts in about 8 s. It plays at about 55–60 FPS at 1024x576 with the software renderer (15–17 ms per frame). The server stored the `web` matches and their decision windows.
- **Not published:** no tunnel has been opened. Both need the project owner's approval, and real-player data collection also needs ethics approval.

## 1. Renderer decision (Task 2 spike)

| Option | Result |
|---|---|
| Reuse `renderer_3d.py` (PyOpenGL) | Not possible in the browser: it uses fixed-function OpenGL (`glBegin`, display lists), which WebGL does not have. |
| ZenGL under pygbag (WebGL2) | Would need the renderer rewritten with shaders and could not be tested here (it only runs inside a browser). Not attempted. |
| **Software renderer** (`client/scene_soft.py`), chosen | Plain pygame drawing, so it runs wherever pygame runs, including pygame-ce in pygbag. Tested on the desktop: 117 FPS at 1280x720 (`python -m client --renderer soft`). It draws walls, platforms, logs, bots, pickups and bullets as shaded boxes with back-face culling, near-plane clipping, painter's ordering and distance fog (95 m). Grass is not drawn. |

Measured in headless Chrome on this laptop: about 55–60 FPS at 1024x576 (15–17 ms per frame), with the simulation step under 1 ms. On slower machines, lower the resolution in `web/main.py` (for example 800x450) or the view distance in `SoftScene`.

## 2. What the browser build contains

`python -m tools.build_web` copies only pure-Python modules into `.dist/web_src/` and packages them with pygbag 0.9.3 (Python 3.12 in WebAssembly, pygame-ce):

- the match code (`sim/game.py`, `grid.py`, `sim_bot.py`, `sim_player.py`, `inputs.py`) with the game's `arena.py`, `player.py`, `bullet.py`, `settings.py` and `weapons/`;
- the client (`client/`) with the software renderer, the consent screen and the browser transport (`client/transport_js.py`: the page's WebSocket and `fetch`, driven from Python through a small `window.brainNet` helper);
- three brain modules: coordinate frames, the reward band, and plan templates.

No numpy, OpenGL, LLM or learning code is shipped. The learning brain runs on the server. Output: `.dist/web_src/build/web/` (`index.html`, `web_src.apk` of about 60 KB). The page loads the Python runtime from the pygbag CDN, so players need internet access.

Player flow:

1. **Consent screen** (text in `client/consent.py`).
2. **Y**: the browser posts `/v1/consent`, keeps the random ID and token in `localStorage`, and connects to `/v1/ws` as role `web`.
3. **K** (optional, before Y): the player types their own AI provider, model and API key in the browser's text boxes. The key stays in the tab's memory, is sent to the server in `hello.llm` and used for that session only (`docs/llm_providers.md`). Not yet tried in a real browser.
4. **N**: local bots only. A random counter plan per window with template orders (`client/links.py::TemplateLink`); nothing is sent or stored.
5. **Pause menu** (ESC): **D** deletes the player's stored data.
6. **Connection drops**: the local template bots take over until the client reconnects.

## 3. Test it locally

```powershell
# 1. brain server (allowed_origins includes http://127.0.0.1:8666)
.\.venv\Scripts\python.exe -m uvicorn server.app:app --host 127.0.0.1 --port 8000
# 2. build pointing at the local server, and serve it on 127.0.0.1:8666
.\.venv\Scripts\python.exe -m tools.build_web --server-url ws://127.0.0.1:8000/v1/ws --serve
# 3. open http://127.0.0.1:8666/ (not "localhost", see below) in Chrome or Firefox and click to start
```

**Open the page as 127.0.0.1, not localhost.** On `localhost`, pygbag's page fetches its packages (pygame-ce) from a local test-server path on port 8000. That port is the brain server's, so the fetch fails. On `127.0.0.1` it uses the public CDN.

Check, in order:

1. The consent screen appears.
2. **Y** connects: the commander panel says "SERVER connected" and shows a plan.
3. The admin dashboard (http://127.0.0.1:8000/admin) counts a `web` match.
4. Click in the game: mouse look starts (pointer lock is requested on that first click).
5. **N** gives local bots.
6. ESC, then D, deletes the data.

Problems show in the browser console (F12, lines start with `aa:`; a status line every 10 s and any Python error) and in `data/logs/server.jsonl`.

### 3.1 Automated tests

| Tool | What it does |
|---|---|
| `python -m tools.web_smoke --url http://127.0.0.1:8666/` | Headless Chrome through the DevTools protocol: loads the page, waits for the app, presses keys, takes screenshots, and records the console and page state into `data/web_smoke/` |
| `python -m tools.web_emulate --url ws://127.0.0.1:8000/v1/ws` | Runs the browser build's Python code on the desktop with a stand-in for the page's JavaScript bridge, so logic errors show as normal tracebacks |
| `python -m tools.build_web --no-click-to-start` | Build variant without the "click to start" screen, for automated runs |

For tests that should not touch the real data, run a second server with `$env:BRAIN_DATA_DIR = "<folder>"` on another port, and build with `--server-url` pointing at it.

### 3.2 Problems found and fixed in the browser test

| Problem | Cause | Fix |
|---|---|---|
| Blank grey page | pygbag only installs packages that `main.py` imports at the top level; `pygame` was imported later | `import pygame` at the top of `web/main.py` |
| Package download blocked | Page opened as `localhost` uses a local CDN path on port 8000 | Open the page as `127.0.0.1`; `tools.build_web --serve` serves on 127.0.0.1 |
| Consent request blocked | The server sent no CORS headers | CORS for `/v1/consent`, `/v1/data/delete` and `/v1/health`, only for allowed origins (`server/app.py`, test in `tests/test_server.py`) |
| Page froze right after consent | `pygame.event.set_grab(True)` without a user gesture blocks under pygbag | In the browser, pointer lock is requested on the first click in the game |
| (precaution, not a confirmed cause) Large first message | 4,000 cover points, about 100 KB, through the JavaScript bridge | The browser build sends at most 600 cover points, rounded to 0.1 m |

## 4. Hosting on this PC with a Cloudflare Tunnel (not done; needs approval)

1. Install `cloudflared` (pin the version) and create a named tunnel to `http://127.0.0.1:8000`.
2. Expose only `/v1/*`. The server already refuses `/admin` for any request that is not a direct loopback connection, including tunnelled ones.
3. Host the static build (`.dist/web_src/build/web/`), for example on GitHub Pages. Rebuild it with `--server-url wss://<tunnel-host>/v1/ws`.
4. Put the page's origin in `allowed_origins` in `data/server_config.json`, for example `["https://<user>.github.io"]`, then restart the server.

## 5. Checklist before real players

- [ ] Ethics approval for data collection.
- [x] Reset the live policy to `policy_v001`. Done on 2026-10-23: the test-trained policy (v17) was moved to `data/policies/archive/live_20261023_test_runs/`, after a full backup in `data/backups/20261023_225430/`. To undo, stop the server and move that folder back to `data/policies/live/`.
- [ ] Back up: `python -m tools.backup`.
- [ ] Decide whether learning is on (`POST /admin/policy/freeze` to collect data without updates).
- [ ] Set `allowed_origins` and the build's `server_url`.
- [x] Test the browser build end to end (section 3). Done in headless Chrome on 2026-10-23; also try it by hand in the browsers players will use, including mouse look after the first click.
- [ ] Keep the secrets in `data/` private; never commit them.
