# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-6e4b7ec16601ac2f1ca6
"""Browser entry point (pygbag). Built by `python -m tools.build_web`; see docs/deployment.md.

Runs the same client as the desktop (client/app.py) with the software renderer, the page's
WebSocket, a consent screen, and no local learning brain. Progress and any Python error are
also written to the browser console (prefix "aa:") so they show up in developer tools.
"""
import asyncio
import json
import sys
import traceback

# pygbag scans main.py's top-level imports to fetch packages before the script runs; pygame-ce
# must be imported here, or the modules imported later see a placeholder module without K_* keys.
import pygame  # noqa: F401


def log(msg: str, error: bool = False) -> None:
    print("aa:", msg)
    try:
        from platform import window
        (window.console.error if error else window.console.log)("aa: " + msg)
    except Exception:  # noqa: BLE001 - logging must never break the game
        pass


def server_url() -> str:
    """config.json "server_url", else the page's own host (wss for https pages)."""
    try:
        with open("config.json", "r", encoding="utf-8") as fh:
            url = json.load(fh).get("server_url", "")
    except (OSError, ValueError):
        url = ""
    if url:
        return url
    from client import transport_js
    origin = transport_js.page_origin()                 # e.g. https://game.example.org
    scheme = "wss" if origin.startswith("https") else "ws"
    return scheme + origin[origin.index(":"):] + "/v1/ws"


async def main():
    try:
        log(f"python {sys.version.split()[0]}, starting")
        from client.app import ClientApp, ClientConfig
        url = server_url()
        log(f"imports done; server {url}")
        cfg = ClientConfig(mode="server", role="web", renderer="soft", platform="web", url=url,
                           width=1024, height=576, fps=60, movement="bfs")
        app = ClientApp(cfg)
        log("app ready")
        await app.run()
        log("app stopped")
    except BaseException:  # noqa: BLE001 - report everything, including SystemExit
        log(traceback.format_exc(), error=True)
        raise


asyncio.run(main())
