# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-3d79d0a8d23ab25972f1
"""WebSocket transport for the desktop client: a background thread, never blocks the game loop.

The thread connects, sends hello, waits for welcome, then pumps two queues. On a drop it
reconnects with exponential backoff and asks the server to resume the session
(hello.resume_session). Authentication failures stop the retries.
"""
from __future__ import annotations

import json
import queue
import threading
import time

FATAL_CODES = {"auth", "origin", "world", "hello_required", "protocol"}


class WsTransport:
    def __init__(self, url: str, hello: dict, headers: dict | None = None, connect_timeout: float = 5.0):
        self.url = url
        self.hello = dict(hello)
        self.headers = headers
        self.connect_timeout = connect_timeout
        self.inbox: "queue.Queue[dict]" = queue.Queue()
        self.outbox: "queue.Queue[dict]" = queue.Queue(maxsize=2000)
        self.connected = False
        self.connects = 0
        self.session_id: str | None = None
        self.error = ""
        self.fatal = False
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="brain-ws", daemon=True)

    # ------------------------------------------------------------- game side
    def start(self) -> None:
        self._thread.start()

    def send(self, msg: dict) -> bool:
        """Queue a message. Dropped (False) while disconnected, so stale state is never replayed."""
        if not self.connected:
            return False
        try:
            self.outbox.put_nowait(msg)
            return True
        except queue.Full:
            self.error = "send queue full"
            return False

    def poll(self) -> list[dict]:
        out = []
        while True:
            try:
                out.append(self.inbox.get_nowait())
            except queue.Empty:
                return out

    def close(self, wait: float = 2.0) -> None:
        deadline = time.time() + wait
        while self.connected and not self.outbox.empty() and time.time() < deadline:
            time.sleep(0.02)            # let match_end go out
        self._stop.set()
        self._thread.join(timeout=wait)

    # ------------------------------------------------------------ thread side
    def _run(self) -> None:
        from websockets.sync.client import connect
        backoff = 1.0
        while not self._stop.is_set():
            try:
                with connect(self.url, additional_headers=self.headers, open_timeout=self.connect_timeout,
                             max_size=2 ** 20) as ws:
                    hello = dict(self.hello)
                    if self.session_id:
                        hello["resume_session"] = self.session_id
                    ws.send(json.dumps(hello))
                    welcome = json.loads(ws.recv(timeout=10))
                    if welcome.get("type") != "welcome":
                        self.error = f"{welcome.get('code', 'rejected')}: {welcome.get('message', '')}"
                        self.inbox.put(welcome)
                        if welcome.get("code") in FATAL_CODES:
                            self.fatal = True
                            return
                        raise ConnectionError(self.error)
                    self.session_id = welcome.get("session_id")
                    while not self.outbox.empty():      # anything queued before this connection is stale
                        self.outbox.get_nowait()
                    self.connected = True
                    self.connects += 1
                    self.error = ""
                    self.inbox.put(welcome)
                    backoff = 1.0
                    while not self._stop.is_set():
                        while True:
                            try:
                                m = self.outbox.get_nowait()
                            except queue.Empty:
                                break
                            ws.send(json.dumps(m))
                        try:
                            raw = ws.recv(timeout=0.01)
                        except TimeoutError:
                            continue
                        self.inbox.put(json.loads(raw))
            except Exception as exc:  # noqa: BLE001 - any network error means reconnect
                if not self.error or self.connected:
                    self.error = f"{type(exc).__name__}: {exc}"[:160]
            finally:
                if self.connected:
                    self.inbox.put({"type": "_disconnected"})
                self.connected = False
            if self._stop.wait(backoff):
                return
            backoff = min(10.0, backoff * 2)
