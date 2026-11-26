# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-34126391199baea142b6
"""Adaptive Arena desktop client.

    python -m client                                  # main menu: every mode, pick any AI
    python -m client --menu --fullscreen              # the menu, full screen
    python -m client --mode offline                   # commander mode straight away, brain in this process
    python -m client --mode server                    # brain server at ws://127.0.0.1:8000/v1/ws (client key)
    python -m client --mode server --role web         # consent screen and token, like the browser build
    python -m client --mode server --ai cloud:openai:<model>   # the server commands your bots with your key
    python -m client --autoplay RUSHER --matches 1    # a scripted agent plays (smoke test / demo)

Fighter modes from the command line: python -m client.arena_app --help

Controls: WASD move, mouse aim, left button fire, Space jump, Shift dash, 1-7 weapons,
V camera, TAB commander panel, F3 commander view, ESC pause.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

from client.app import ClientApp, ClientConfig  # noqa: E402


def main(argv=None) -> None:
    args = sys.argv[1:] if argv is None else list(argv)
    if not args or "--menu" in args:
        mp = argparse.ArgumentParser(prog="python -m client", description="Adaptive Arena main menu")
        mp.add_argument("--menu", action="store_true")
        mp.add_argument("--fullscreen", action="store_true")
        mp.add_argument("--width", type=int, default=ClientConfig().width)
        mp.add_argument("--height", type=int, default=ClientConfig().height)
        m = mp.parse_args(args)
        from client.launcher import main as menu
        menu(fullscreen=m.fullscreen, width=m.width, height=m.height)
        return
    d = ClientConfig()
    ap = argparse.ArgumentParser(prog="python -m client", description="Adaptive Arena desktop client")
    ap.add_argument("--mode", choices=["offline", "server"], default=d.mode)
    ap.add_argument("--url", default=d.url, help="brain server WebSocket URL (server mode)")
    ap.add_argument("--role", choices=["desktop", "web"], default=d.role,
                    help="desktop: the server's key from data/client_api_key; web: consent screen and token")
    ap.add_argument("--ai", default=None,
                    help="server mode: your cloud AI profile id (added in the menu); its key is sent to the "
                         "server for this session only")
    ap.add_argument("--renderer", choices=["gl", "soft"], default=d.renderer)
    ap.add_argument("--movement", choices=["bfs", "astar", "straight"], default=d.movement)
    ap.add_argument("--window-s", type=float, default=d.window_s, help="decision window in seconds")
    ap.add_argument("--width", type=int, default=d.width)
    ap.add_argument("--height", type=int, default=d.height)
    ap.add_argument("--fullscreen", action="store_true")
    ap.add_argument("--camera", choices=["FPS", "TPS"], default=d.camera)
    ap.add_argument("--level", type=int, choices=[1, 2, 3], default=d.level)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--round-s", type=float, default=d.round_s)
    ap.add_argument("--autoplay", default=None, help="archetype for a scripted player, e.g. RUSHER")
    ap.add_argument("--skill", type=float, default=d.skill)
    ap.add_argument("--frames", type=int, default=0, help="quit after N frames")
    ap.add_argument("--matches", type=int, default=0, help="quit after N matches")
    ap.add_argument("--fps", type=int, default=d.fps)
    ap.add_argument("--no-learn", action="store_true", help="offline mode: do not update or save the policy")
    ap.add_argument("--report", default=None, help="write a JSON run summary to this path")
    ap.add_argument("--screenshot", default=None, help="save one frame as PNG")
    ap.add_argument("--screenshot-frame", type=int, default=300)
    a = ap.parse_args(args)
    cfg = ClientConfig(mode=a.mode, url=a.url, role=a.role, ai=a.ai, renderer=a.renderer, movement=a.movement,
                       window_s=a.window_s, width=a.width, height=a.height, fullscreen=a.fullscreen,
                       camera=a.camera, level=a.level, seed=a.seed, round_s=a.round_s,
                       autoplay=a.autoplay.upper() if a.autoplay else None, skill=a.skill, frames=a.frames,
                       matches=a.matches, fps=a.fps, learn=not a.no_learn, report=a.report,
                       screenshot=a.screenshot, screenshot_frame=a.screenshot_frame)
    report = asyncio.run(ClientApp(cfg).run())
    if cfg.autoplay or cfg.frames:
        print(json.dumps({k: v for k, v in report.items() if k != "config"}, indent=2, default=str))


if __name__ == "__main__":
    main()
