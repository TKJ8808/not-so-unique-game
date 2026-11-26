# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-1bf12a36c099a9b1d968
"""LAN multiplayer smoke test on this PC only (127.0.0.1: nothing goes out on the network).

Starts a host and two players as separate programs, each with its own window and the playbook
at the controls: the host and one AI on Blue against the two players on Red. Player 1 finds the
game through discovery, player 2 joins by address. --netsim adds packet loss and delay to every
program, like a busy Wi-Fi. Then checks:
- both players rebuilt the host's arena (signature);
- the kills each player saw at its last snapshot match the host's record at that step;
- how often and how far each player's own movement had to be corrected.

    python -m tools.lan_smoke
    python -m tools.lan_smoke --frames 3600 --ai gguf:qwen2.5-1.5b-instruct-q4_k_m.gguf
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(ROOT, "data", "lan_smoke"))
    ap.add_argument("--frames", type=int, default=2400, help="host frames (about 20 s at 120 FPS)")
    ap.add_argument("--port", type=int, default=47900)
    ap.add_argument("--ai", default="none", help="AI id for the AI fighter on the host")
    ap.add_argument("--renderer", choices=["soft", "gl"], default="soft")
    ap.add_argument("--netsim", default="", help='bad Wi-Fi for every program, e.g. "loss=0.05,delay=25,jitter=15"')
    ap.add_argument("--mode", choices=["teams", "ffa"], default="teams")
    a = ap.parse_args()
    out = os.path.abspath(a.out)
    os.makedirs(out, exist_ok=True)
    py = sys.executable
    env = dict(os.environ, ADAPTIVE_ARENA_NETSIM=a.netsim) if a.netsim else None
    common = ["--renderer", a.renderer, "--autoplay"]
    host = [py, "-m", "client.lan_host", "--name", "Host", "--bind", "127.0.0.1", "--port", str(a.port), "--mode",
            a.mode, "--ai-blue", a.ai, "--wait", "2", "--wait-s", "60", "--countdown-s", "1", "--seed", "5",
            "--frames", str(a.frames), "--width", "800", "--height", "450", "--report", os.path.join(out, "host.json"),
            "--screenshot", os.path.join(out, "host.png"), "--screenshot-frame", str(a.frames - 120)] + common
    procs = {"host": subprocess.Popen(host, cwd=ROOT, env=env, stdout=open(os.path.join(out, "host.log"), "w"),
                                      stderr=subprocess.STDOUT)}
    time.sleep(4.0)                                    # let the host open its port
    for i, how in ((1, ["--find", "127.0.0.1"]), (2, ["--join", f"127.0.0.1:{a.port}"])):
        cmd = [py, "-m", "client.lan_client", *how, "--name", f"Guest{i}", "--team", "1", "--wait-s", "60",
               "--frames", str(a.frames + 2400), "--width", "640", "--height", "360",
               "--report", os.path.join(out, f"guest{i}.json"), "--screenshot", os.path.join(out, f"guest{i}.png"),
               "--screenshot-frame", str(a.frames - 240)] + common
        procs[f"guest{i}"] = subprocess.Popen(cmd, cwd=ROOT, env=env,
                                              stdout=open(os.path.join(out, f"guest{i}.log"), "w"),
                                              stderr=subprocess.STDOUT)
        time.sleep(1.0)
    deadline = time.time() + 240
    for name, p in procs.items():
        try:
            p.wait(timeout=max(1.0, deadline - time.time()))
        except subprocess.TimeoutExpired:
            p.kill()
    summary = {"netsim": a.netsim or "none", "exit_codes": {n: p.returncode for n, p in procs.items()}}
    reports = {}
    for n in procs:
        try:
            with open(os.path.join(out, f"{n}.json"), "r", encoding="utf-8") as fh:
                reports[n] = json.load(fh)
        except (OSError, ValueError):
            reports[n] = None
    h = reports.get("host") or {}
    hl = h.get("lan", {})
    summary["host"] = {"fps": h.get("fps"), "players": hl.get("players"), "packets_out": hl.get("packets_out"),
                       "packets_in": hl.get("packets_in"), "kb_out": hl.get("kb_out"),
                       "fighters": [(f["name"], f["team"], f["kills"], f["deaths"], f.get("answers_text"))
                                    for f in (h.get("matches") or [{}])[-1].get("fighters", [])]}
    kill_log = hl.get("kill_log", [])
    for n in ("guest1", "guest2"):
        g = reports.get(n)
        if not g:
            summary[n] = "no report"
            continue
        gl = g.get("lan", {})
        mid, step = gl.get("mid"), gl.get("last_step", -1)
        host_kills: dict = {}
        for m, k, killer in kill_log:
            if m == mid and k <= step:
                host_kills[str(killer)] = host_kills.get(str(killer), 0) + 1
        seen = {fid: v[0] for fid, v in gl.get("scores", {}).items() if v[0]}
        summary[n] = {"fps": g.get("fps"), "signature_ok": gl.get("signature_ok"), "snapshots": gl.get("snapshots"),
                      "late_or_lost": gl.get("late_or_lost"), "inputs_sent": gl.get("inputs_sent"),
                      "corrections": gl.get("corrections"), "corr_mean_m": gl.get("corr_mean"),
                      "corr_max_m": gl.get("corr_max"), "last_step": step,
                      "kills_seen": seen, "kills_host_at_that_step": host_kills, "kills_match": seen == host_kills}
    print(json.dumps(summary, indent=2))
    with open(os.path.join(out, "summary.json"), "w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=2)


if __name__ == "__main__":
    main()
