# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-97390aae909e07cd3d8c
"""Run the browser build's code path on the desktop, with a fake browser bridge.

    python -m tools.web_emulate --url ws://127.0.0.1:8010/v1/ws --seconds 30

pygbag gives Python a `platform.window` object (the page's JavaScript window). This tool
installs a stand-in with the same `brainNet` helper (WebSocket, fetch), `localStorage` and
`console`, then runs ClientApp exactly as web/main.py does (software renderer, role web,
consent accepted automatically). It reproduces browser-only logic bugs with normal Python
tracebacks; a stack dump is printed if the loop stops making progress. It does not reproduce
WebAssembly speed or browser APIs such as pointer lock.
"""
from __future__ import annotations

import argparse
import asyncio
import faulthandler
import json
import os
import queue
import sys
import threading
import time

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")


class FakeBrainNet:
    def __init__(self):
        self.inbox: "queue.Queue[str]" = queue.Queue()
        self.ws = None
        self._out: "queue.Queue[str | None]" = queue.Queue()
        self.results: dict = {}

    def open(self, url, hello):
        from websockets.sync.client import connect

        def run():
            try:
                with connect(url, open_timeout=5, additional_headers={"Origin": "http://127.0.0.1:8666"}) as ws:
                    self.ws = ws
                    ws.send(hello)
                    while True:
                        try:
                            while True:
                                m = self._out.get_nowait()
                                if m is None:
                                    return
                                ws.send(m)
                        except queue.Empty:
                            pass
                        try:
                            self.inbox.put(ws.recv(timeout=0.01))
                        except TimeoutError:
                            pass
            except Exception as exc:  # noqa: BLE001 - mirror the page: report a close event
                self.inbox.put(json.dumps({"type": "_closed", "code": 0, "reason": str(exc)}))
            finally:
                self.ws = None
        threading.Thread(target=run, daemon=True).start()
        return "1"

    def send(self, text):
        if self.ws is None:
            return "0"
        self._out.put(text)
        return "1"

    def poll(self):
        items = []
        while True:
            try:
                items.append(self.inbox.get_nowait())
            except queue.Empty:
                break
        return json.dumps(items) if items else ""

    def close(self):
        self._out.put(None)
        return "1"

    def post(self, slot, url, body):
        import httpx

        def run():
            try:
                r = httpx.post(url, content=body, headers={"Content-Type": "application/json",
                                                             "Origin": "http://127.0.0.1:8666"}, timeout=10)
                self.results[slot] = json.dumps({"status": r.status_code, "body": r.text})
            except Exception as exc:  # noqa: BLE001
                self.results[slot] = json.dumps({"status": 0, "body": str(exc)})
        threading.Thread(target=run, daemon=True).start()
        return "1"

    def take(self, slot):
        return self.results.pop(slot, "")

    def location(self):
        return "http://127.0.0.1:8666"


class FakeStorage(dict):
    def getItem(self, k):  # noqa: N802 - JavaScript API names
        return self.get(k)

    def setItem(self, k, v):  # noqa: N802
        self[k] = v


class FakeConsole:
    def log(self, *a):
        print("console.log:", *a, flush=True)

    def error(self, *a):
        print("console.error:", *a, flush=True)


class FakeWindow:
    def __init__(self):
        self.brainNet = FakeBrainNet()
        self.localStorage = FakeStorage()
        self.console = FakeConsole()

    def eval(self, code):
        return None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="ws://127.0.0.1:8010/v1/ws")
    ap.add_argument("--seconds", type=float, default=30.0)
    a = ap.parse_args()
    import platform
    platform.window = FakeWindow()          # what pygbag provides in the browser
    faulthandler.dump_traceback_later(20, repeat=True)
    import pygame
    from client.app import ClientApp, ClientConfig
    cfg = ClientConfig(mode="server", role="web", renderer="soft", platform="web", url=a.url,
                       width=1024, height=576, fps=60, movement="bfs")
    app = ClientApp(cfg)
    t0 = time.perf_counter()
    app._consent_key(pygame.K_y)                       # accept the consent screen
    orig = app._handle_events

    def handle_events():
        orig()
        if time.perf_counter() - t0 > a.seconds:
            app.running = False
    app._handle_events = handle_events
    asyncio.run(app.run())
    faulthandler.cancel_dump_traceback_later()
    st = app.link.status if app.link else None
    print(json.dumps({"frames": app.frames, "sim_steps": app.steps, "state": app.state,
                      "link": None if st is None else {"mode": st.mode, "connected": st.connected,
                                                       "order_source": st.order_source, "plan": st.plan_id,
                                                       "detail": st.detail}}, indent=2))


if __name__ == "__main__":
    sys.exit(main())
