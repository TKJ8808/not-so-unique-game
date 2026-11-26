# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-795e1e22a5638701c7e1
"""Stage and package the browser build with pygbag (Task 14).

    python -m tools.build_web                                   # build -> .dist/web_src/build/web/
    python -m tools.build_web --server-url ws://127.0.0.1:8000/v1/ws
    python -m tools.build_web --serve                           # build and serve on http://localhost:8666

pygbag packages one folder, so the modules the browser needs are copied into .dist/web_src
first. Only pure-Python modules are included: the simulator's match code, the client with the
software renderer and the JS transport, and three small brain modules (coordinate frames,
reward band, plan templates). No numpy, OpenGL or LLM code is shipped.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STAGE = os.path.join(ROOT, ".dist", "web_src")
FILES = ["settings.py", "arena.py", "player.py", "bullet.py"]
PACKAGES = {
    "weapons": None,                                   # every .py file
    "sim": ["__init__.py", "game.py", "grid.py", "inputs.py", "sim_bot.py", "sim_player.py"],
    "client": ["__init__.py", "app.py", "camera.py", "chatter.py", "consent.py", "hud_panel.py", "input_map.py",
               "links.py", "messages.py", "metrics.py", "models.py", "scene_soft.py", "transport_js.py", "ui.py"],
    "brain": ["__init__.py", "coords.py", "reward.py", "plans.py"],
}


def stage(server_url: str) -> None:
    if os.path.exists(STAGE):
        shutil.rmtree(STAGE)
    os.makedirs(STAGE)
    for f in FILES:
        shutil.copy2(os.path.join(ROOT, f), os.path.join(STAGE, f))
    for pkg, names in PACKAGES.items():
        src = os.path.join(ROOT, pkg)
        os.makedirs(os.path.join(STAGE, pkg))
        names = names or sorted(n for n in os.listdir(src) if n.endswith(".py"))
        for n in names:
            shutil.copy2(os.path.join(src, n), os.path.join(STAGE, pkg, n))
    shutil.copytree(os.path.join(ROOT, "client", "assets"), os.path.join(STAGE, "client", "assets"))  # fonts
    shutil.copy2(os.path.join(ROOT, "web", "main.py"), os.path.join(STAGE, "main.py"))
    with open(os.path.join(STAGE, "config.json"), "w", encoding="utf-8") as fh:
        json.dump({"server_url": server_url}, fh)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--server-url", default="", help="brain server WebSocket URL; empty = the page's own host")
    ap.add_argument("--serve", action="store_true",
                    help="after building, serve it at http://127.0.0.1:<port>/ (Ctrl+C to stop)")
    ap.add_argument("--port", type=int, default=8666, help="must be in the server's allowed_origins")
    ap.add_argument("--no-click-to-start", action="store_true",
                    help="start without the 'click to start' screen (automated tests)")
    a = ap.parse_args()
    stage(a.server_url)
    cmd = [sys.executable, "-m", "pygbag", "--title", "Adaptive Arena", "--build"]
    if a.no_click_to_start:
        cmd += ["--ume_block", "0"]
    cmd.append(STAGE)
    print("staged", STAGE, "\nrunning:", " ".join(cmd), flush=True)
    rc = subprocess.call(cmd, cwd=ROOT)
    if rc != 0 or not a.serve:
        raise SystemExit(rc)
    # A plain static server on 127.0.0.1. Opened as "localhost", pygbag's page fetches its
    # packages from a local test-server path on port 8000 (the brain server's port) and fails;
    # opened as 127.0.0.1 it uses the public CDN. See docs/deployment.md.
    web = os.path.join(STAGE, "build", "web")
    print(f"serving {web}\nopen http://127.0.0.1:{a.port}/  (Ctrl+C to stop)", flush=True)
    raise SystemExit(subprocess.call([sys.executable, "-m", "http.server", str(a.port), "--bind", "127.0.0.1",
                                      "--directory", web], cwd=ROOT))


if __name__ == "__main__":
    main()
