# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-79e747ea5266d0ef3b8f
"""Smoke test of the main menu without a person at the keyboard.

Draws every menu screen to a PNG, tests an AI from the menu (the same Test button a player
uses), then starts one short duel and one short commander match through the menu's own start
path, with the playbook playing your slot. Prints a JSON summary; screenshots and match
reports go to --out.

    python -m tools.menu_smoke                       # opponent: the first model file found
    python -m tools.menu_smoke --ai none --renderer soft
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import shutil
import time
from dataclasses import dataclass

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _shot(L, out: str, name: str) -> str:
    import pygame
    L.mouse = (-1, -1)
    L._draw()
    pygame.display.flip()
    path = os.path.join(out, f"{name}.png")
    pygame.image.save(L.surf, path)
    return path


def _wait(L, cond, timeout: float) -> bool:
    import pygame
    t0 = time.perf_counter()
    while not cond():
        if time.perf_counter() - t0 > timeout:
            return False
        pygame.event.pump()
        L.t += 0.05
        L._tick()
        L._draw()
        pygame.display.flip()
        time.sleep(0.05)
    return True


async def run(a) -> dict:
    from client import app as client_app
    from client import arena_app, local_brain
    from client.launcher import Launcher
    out = os.path.abspath(a.out)
    os.makedirs(out, exist_ok=True)
    summary: dict = {"screens": []}
    L = Launcher()
    _wait(L, lambda: not L.discovering, 20)
    summary["profiles"] = [p.id for p in L.profiles]
    ai = a.ai or next((p.id for p in L.profiles if p.kind == "gguf"), "none")
    summary["ai"] = ai
    summary["screens"].append(_shot(L, out, "01_main"))

    L._click("mode:duel")
    L.opts["renderer"] = 0 if a.renderer == "gl" else 1
    summary["screens"].append(_shot(L, out, "02_setup_duel"))
    L._click("slot:0")
    ids = [p.id for p in L.profiles]
    L.pick_index = ids.index(ai)
    summary["screens"].append(_shot(L, out, "03_pick"))
    L._click("test")
    _wait(L, lambda: L.tests.get(ai) != "running", 240)
    summary["test"] = L.tests.get(ai)
    summary["screens"].append(_shot(L, out, "04_pick_tested"))
    L._click("add_cloud")
    L._click("preset:gemini")
    summary["screens"].append(_shot(L, out, "05_cloud"))
    L._click("back")
    L._click("add_file")
    summary["screens"].append(_shot(L, out, "06_file"))
    L._click("back")
    L._click("use")
    for mode in ("ffa", "teams", "watch"):
        L.mode = mode
        summary["screens"].append(_shot(L, out, f"07_setup_{mode}"))
    L.mode = "duel"

    n_frames = a.frames

    @dataclass
    class QuickArena(arena_app.ArenaConfig):
        autoplay: bool = True
        countdown_s: float = 1.0
        frames: int = n_frames
        screenshot: str | None = os.path.join(out, "08_duel_match.png")
        screenshot_frame: int = n_frames - 30
        report: str | None = os.path.join(out, "duel_report.json")

    @dataclass
    class QuickClient(client_app.ClientConfig):
        autoplay: str | None = "RUSHER"
        frames: int = n_frames
        screenshot: str | None = os.path.join(out, "10_commander_match.png")
        screenshot_frame: int = n_frames - 30
        report: str | None = os.path.join(out, "commander_report.json")

    arena_app.ArenaConfig = QuickArena
    client_app.ClientConfig = QuickClient
    scratch = os.path.join(out, "local_play")              # the commander's brain data for this test only
    local_brain.LocalBrain.__init__.__defaults__ = (None, scratch)

    for mode, report in (("duel", "duel_report.json"), ("commander", "commander_report.json")):
        if mode == "commander":
            L.mode = "commander"
            L._set_choice(0, ai)
        L._click("start")
        ok = _wait(L, lambda: L.launch is not None or (L.loading or {}).get("error"), 240)
        if not ok or L.launch is None:
            summary[mode] = {"error": (L.loading or {}).get("error", "timeout")}
            L._back()
            continue
        launch, L.launch = L.launch, None
        await L._play(launch)
        with open(os.path.join(out, report), "r", encoding="utf-8") as fh:
            rep = json.load(fh)
        m = (rep.get("matches") or [{}])[-1]
        summary[mode] = {"fps": rep.get("fps"), "frames": rep.get("frames"), "outcome": m.get("outcome"),
                         "order_sources": m.get("order_sources"),
                         "fighters": [{k: f.get(k) for k in ("name", "kills", "deaths", "calls", "valid", "p50_s",
                                                             "last_line")} for f in m.get("fighters", [])]}
        summary["screens"].append(_shot(L, out, f"09_back_after_{mode}"))
    L.running = False
    import pygame
    pygame.quit()
    shutil.rmtree(scratch, ignore_errors=True)
    return summary


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(ROOT, "data", "menu_smoke"))
    ap.add_argument("--ai", default=None, help="profile id (default: the first model file found)")
    ap.add_argument("--frames", type=int, default=700)
    ap.add_argument("--renderer", choices=["gl", "soft"], default="gl")
    a = ap.parse_args()
    print(json.dumps(asyncio.run(run(a)), indent=2, default=str))


if __name__ == "__main__":
    main()
