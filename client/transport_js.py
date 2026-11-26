# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-87b0d7d6b8f69a28a883
"""Browser transport (pygbag): the page's own WebSocket and fetch, driven from Python.

Python only calls JavaScript functions with strings and reads strings back (the same pattern
as pygbag's documented localStorage use), so no JS-to-Python callbacks are needed. A small
helper object `window.brainNet` is installed once with window.eval.

Same interface as client.transport.WsTransport: start, send, poll, close, connected, connects,
session_id, error, fatal.
"""
from __future__ import annotations

import json
import time

FATAL_CODES = {"auth", "origin", "world", "hello_required"}

HELPER_JS = r"""
if (!window.brainNet) { window.brainNet = {
  ws: null, inbox: [], consentResult: "", deleteResult: "",
  open: function (url, hello) {
    var self = this;
    try { if (self.ws) { self.ws.onclose = null; self.ws.close(); } } catch (e) {}
    var ws;
    try { ws = new WebSocket(url); } catch (e) {
      self.inbox.push(JSON.stringify({type: "_closed", code: 0, reason: String(e)})); return "0"; }
    self.ws = ws;
    ws.onopen = function () { ws.send(hello); };
    ws.onmessage = function (ev) { self.inbox.push(String(ev.data)); };
    ws.onclose = function (ev) { if (self.ws === ws) { self.ws = null; }
      self.inbox.push(JSON.stringify({type: "_closed", code: ev.code})); };
    return "1";
  },
  send: function (text) { if (this.ws && this.ws.readyState === 1) { this.ws.send(text); return "1"; } return "0"; },
  poll: function () { if (!this.inbox.length) { return ""; } var out = JSON.stringify(this.inbox); this.inbox = []; return out; },
  close: function () { try { if (this.ws) { this.ws.close(); } } catch (e) {} return "1"; },
  post: function (slot, url, body) {
    var self = this; self[slot] = "";
    fetch(url, {method: "POST", headers: {"Content-Type": "application/json"}, body: body})
      .then(function (r) { return r.text().then(function (t) { self[slot] = JSON.stringify({status: r.status, body: t}); }); })
      .catch(function (e) { self[slot] = JSON.stringify({status: 0, body: String(e)}); });
    return "1";
  },
  take: function (slot) { var v = this[slot]; this[slot] = ""; return v; },
  location: function () { return String(window.location.protocol) + "//" + String(window.location.host); }
}; }
"""


def window():
    from platform import window as w   # pygbag's JS window proxy
    return w


def install() -> None:
    window().eval(HELPER_JS)


def page_origin() -> str:
    install()
    return str(window().brainNet.location())


def post_json(slot: str, url: str, body: dict) -> None:
    install()
    window().brainNet.post(slot, url, json.dumps(body))


def take_result(slot: str) -> dict | None:
    """{'status': int, 'body': str} once the request finished, else None."""
    raw = window().brainNet.take(slot)
    if raw is None:
        return None
    raw = str(raw)
    if not raw or raw in ("undefined", "null"):
        return None
    return json.loads(raw)


def ask(message: str, default: str = "") -> str | None:
    """The browser's own text box (window.prompt). None if the player cancels."""
    v = window().prompt(message, default)
    return None if v is None or str(v) in ("null", "undefined") else str(v)


def storage_get(key: str) -> str | None:
    v = window().localStorage.getItem(key)
    return None if v is None or str(v) in ("null", "undefined") else str(v)


def storage_set(key: str, value: str) -> None:
    window().localStorage.setItem(key, value)


class JsTransport:
    def __init__(self, url: str, hello: dict):
        self.url = url
        self.hello = dict(hello)
        self.connected = False
        self.connects = 0
        self.session_id: str | None = None
        self.error = ""
        self.fatal = False
        self._opening = False
        self._backoff = 1.0
        self._retry_at = 0.0

    def start(self) -> None:
        install()
        self._open()

    def _open(self) -> None:
        hello = dict(self.hello)
        if self.session_id:
            hello["resume_session"] = self.session_id
        self._opening = True
        window().brainNet.open(self.url, json.dumps(hello))

    def send(self, msg: dict) -> bool:
        if not self.connected:
            return False
        return str(window().brainNet.send(json.dumps(msg, separators=(",", ":")))) == "1"

    def poll(self) -> list[dict]:
        out: list[dict] = []
        raw = window().brainNet.poll()
        raw = "" if raw is None else str(raw)
        for text in (json.loads(raw) if raw and raw not in ("undefined", "null") else []):
            try:
                m = json.loads(text)
            except ValueError:
                continue
            t = m.get("type")
            if t == "welcome":
                self.connected, self._opening = True, False
                self.connects += 1
                self.session_id = m.get("session_id")
                self.error, self._backoff = "", 1.0
            elif t == "error" and not self.connected and m.get("code") in FATAL_CODES:
                self.fatal = True
                self.error = f"{m.get('code')}: {m.get('message', '')}"
            elif t == "_closed":
                was = self.connected
                self.connected, self._opening = False, False
                if not self.error:
                    self.error = f"connection closed ({m.get('code')})"
                self._retry_at = time.time() + self._backoff
                self._backoff = min(10.0, self._backoff * 2)
                if was:
                    out.append({"type": "_disconnected"})
                continue
            out.append(m)
        if not self.connected and not self._opening and not self.fatal and time.time() >= self._retry_at:
            self._open()
        return out

    def close(self, wait: float = 0.0) -> None:
        try:
            window().brainNet.close()
        except Exception:  # noqa: BLE001 - closing a dead page connection must not crash shutdown
            pass
        self.connected = False
