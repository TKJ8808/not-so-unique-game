# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-ad0b9775c849f48a8de9
"""Browser smoke test for the pygbag build, driven through headless Chrome (DevTools Protocol).

    python -m tools.web_smoke --url http://localhost:8666/ --out data/web_smoke

Opens the page, waits for the game to start, takes screenshots, presses keys (for example Y on
the consent screen), records console messages and page errors, and reads the page-side network
state (window.brainNet). Writes PNGs and summary.json into --out. Starts and stops its own
headless Chrome with a throwaway profile.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import shutil
import subprocess
import tempfile
import time
import urllib.request

CHROME_PATHS = [r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"]
KEYS = {"y": ("y", "KeyY", 89), "n": ("n", "KeyN", 78), "w": ("w", "KeyW", 87), "esc": ("Escape", "Escape", 27),
        "enter": ("Enter", "Enter", 13), "tab": ("Tab", "Tab", 9)}


class CDP:
    def __init__(self, ws_url: str):
        from websockets.sync.client import connect
        self.ws = connect(ws_url, max_size=2 ** 26, open_timeout=10)
        self.next_id = 0
        self.events: list[dict] = []

    def call(self, method: str, params: dict | None = None, timeout: float = 30.0) -> dict:
        self.next_id += 1
        mid = self.next_id
        self.ws.send(json.dumps({"id": mid, "method": method, "params": params or {}}))
        deadline = time.time() + timeout
        while time.time() < deadline:
            msg = json.loads(self.ws.recv(timeout=max(0.05, deadline - time.time())))
            if msg.get("id") == mid:
                if "error" in msg:
                    raise RuntimeError(f"{method}: {msg['error']}")
                return msg.get("result", {})
            self.events.append(msg)
        raise TimeoutError(method)

    def pump(self, seconds: float) -> None:
        deadline = time.time() + seconds
        while time.time() < deadline:
            try:
                self.events.append(json.loads(self.ws.recv(timeout=max(0.05, deadline - time.time()))))
            except TimeoutError:
                return

    def wait_console(self, needle: str, timeout: float) -> bool:
        """Pump events until a console message contains `needle`."""
        def seen():
            return any(needle in ln for ln in console_lines(self.events))
        deadline = time.time() + timeout
        while time.time() < deadline and not seen():
            self.pump(1.0)
        return seen()

    def screenshot(self, path: str) -> None:
        # the page's main thread runs Python; a long frame delays the capture, so allow time
        data = self.call("Page.captureScreenshot", {"format": "png"}, timeout=120.0)["data"]
        with open(path, "wb") as fh:
            fh.write(base64.b64decode(data))

    def eval(self, expr: str):
        r = self.call("Runtime.evaluate", {"expression": expr, "returnByValue": True})
        return r.get("result", {}).get("value")

    def click(self, x: int, y: int) -> None:
        for t in ("mousePressed", "mouseReleased"):
            self.call("Input.dispatchMouseEvent", {"type": t, "x": x, "y": y, "button": "left", "clickCount": 1})

    def key(self, name: str) -> None:
        key, code, vk = KEYS[name]
        base = {"key": key, "code": code, "windowsVirtualKeyCode": vk, "nativeVirtualKeyCode": vk}
        down = dict(base, type="keyDown")
        if len(key) == 1:
            down["text"] = key
        self.call("Input.dispatchKeyEvent", down)
        time.sleep(0.08)
        self.call("Input.dispatchKeyEvent", dict(base, type="keyUp"))


def console_lines(events: list[dict]) -> list[str]:
    out = []
    for e in events:
        m, p = e.get("method"), e.get("params", {})
        if m == "Runtime.consoleAPICalled":
            out.append(f"console.{p.get('type')}: " + " ".join(str(a.get("value", a.get("description", "")))
                                                         for a in p.get("args", []))[:2000])
        elif m == "Runtime.exceptionThrown":
            d = p.get("exceptionDetails", {})
            out.append("EXCEPTION: " + str(d.get("exception", {}).get("description") or d.get("text"))[:2000])
        elif m == "Log.entryAdded":
            en = p.get("entry", {})
            out.append(f"log.{en.get('level')}: {en.get('text', '')}"[:400])
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://localhost:8666/")
    ap.add_argument("--out", default=os.path.join("data", "web_smoke"))
    ap.add_argument("--devtools", type=int, default=9334, help="Chrome remote-debugging port")
    ap.add_argument("--load-wait", type=float, default=60.0, help="seconds to wait for Python and the game to start")
    ap.add_argument("--steps", default="shot:consent,key:y,wait:12,shot:after_consent,key:w:6,shot:playing,wait:20,shot:later",
                    help="comma list: shot:<name>, key:<y|n|w|esc|enter|tab>[:<repeat>], wait:<s>, click")
    ap.add_argument("--size", default="1100,700")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    chrome = next((p for p in CHROME_PATHS if os.path.exists(p)), None)
    if chrome is None:
        raise SystemExit("Chrome or Edge not found")
    profile = tempfile.mkdtemp(prefix="aa_chrome_")
    proc = subprocess.Popen([chrome, "--headless=new", f"--remote-debugging-port={a.devtools}", f"--user-data-dir={profile}",
                             f"--window-size={a.size}", "--no-first-run", "--no-default-browser-check", "about:blank"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    summary: dict = {"url": a.url, "shots": [], "brainNet": [], "errors": []}
    try:
        targets = None
        for _ in range(60):
            try:
                targets = json.load(urllib.request.urlopen(f"http://127.0.0.1:{a.devtools}/json", timeout=2))
                if any(t.get("type") == "page" for t in targets):
                    break
            except OSError:
                pass
            time.sleep(0.5)
        page = next(t for t in targets if t.get("type") == "page")
        cdp = CDP(page["webSocketDebuggerUrl"])
        for m in ("Runtime.enable", "Log.enable", "Page.enable"):
            cdp.call(m)
        t0 = time.time()
        cdp.call("Page.navigate", {"url": a.url})
        summary["app_ready"] = cdp.wait_console("aa: app ready", a.load_wait)
        summary["app_ready_s"] = round(time.time() - t0, 1)
        print("app ready:", summary["app_ready"], summary["app_ready_s"], "s", flush=True)
        w, h = (int(v) for v in a.size.split(","))
        try:
            for step in a.steps.split(","):
                kind, _, arg = step.partition(":")
                print(f"t={time.time() - t0:6.1f}s step {step}", flush=True)
                if kind == "shot":
                    path = os.path.join(a.out, f"{len(summary['shots']):02d}_{arg}.png")
                    cdp.screenshot(path)
                    summary["shots"].append(path)
                    summary["brainNet"].append({"at": arg, "t": round(time.time() - t0, 1), "state": cdp.eval(
                        "window.brainNet ? JSON.stringify({ws: !!window.brainNet.ws, "
                        "ready: window.brainNet.ws ? window.brainNet.ws.readyState : -1, "
                        "inbox: window.brainNet.inbox.length}) : 'no brainNet'")})
                elif kind == "key":
                    name, _, rep = arg.partition(":")
                    for _ in range(int(rep or 1)):
                        cdp.key(name)
                        cdp.pump(0.3)
                elif kind == "wait":
                    cdp.pump(float(arg))
                elif kind == "click":
                    cdp.click(w // 2, h // 2)
            cdp.pump(1.0)
        except Exception as exc:  # noqa: BLE001 - keep the console log for diagnosis
            summary["failed"] = f"{type(exc).__name__}: {exc}"
            print("FAILED:", summary["failed"], flush=True)
        summary["console"] = console_lines(cdp.events)
        summary["errors"] = [ln for ln in summary["console"] if ln.startswith("EXCEPTION") or "Error" in ln
                             or "Traceback" in ln]
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
        shutil.rmtree(profile, ignore_errors=True)
    with open(os.path.join(a.out, "summary.json"), "w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=2)
    print(json.dumps({k: v for k, v in summary.items() if k != "console"}, indent=2))
    print(f"{len(summary.get('console', []))} console lines in {os.path.join(a.out, 'summary.json')}")


if __name__ == "__main__":
    main()
