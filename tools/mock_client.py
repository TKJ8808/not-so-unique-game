# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-dd2a3fb01e810dbfaf79
"""Play a simulated match against the live brain server (protocol v1).

    python -m tools.mock_client --agent RUSHER                 # role "sim" (key from data/client_api_key)
    python -m tools.mock_client --role web --agent CAMPER      # goes through /v1/consent like the browser
    python -m tools.mock_client --clients 6 --matches 2        # load test with 6 parallel clients
    python -m tools.mock_client --llm openai:<model>           # bots commanded with your own key (asked, hidden)
"""
from __future__ import annotations

import argparse
import getpass
import json
import threading
import time

from websockets.sync.client import connect

from brain.coords import PYGAME
from tools.sim_client import SimClient, get_consent_token, read_key


def run_one(args, idx: int, results: list) -> None:
    base_http = f"http://{args.host}:{args.port}"
    hello = {"type": "hello", "protocol": 1, "role": args.role, "client_version": "mock-1",
             "world": {"units_per_meter": 1.0, "up_axis": "y"}}
    if args.role == "web":
        _anon, token = get_consent_token(base_http)
        hello["token"] = token
    else:
        hello["api_key"] = read_key("client_api_key")
    if args.llm_choice:
        hello["llm"] = args.llm_choice
    headers = {"Origin": "http://localhost:8000"} if args.role == "web" else None
    with connect(f"ws://{args.host}:{args.port}/v1/ws", additional_headers=headers, max_size=2 ** 20) as ws:
        ws.send(json.dumps(hello))
        welcome = json.loads(ws.recv(timeout=10))
        if welcome.get("type") != "welcome":
            raise SystemExit(f"rejected: {welcome}")
        if args.clients == 1:
            print(f"welcome: llm={welcome.get('llm')} source={welcome.get('llm_source')} "
                  f"{welcome.get('llm_error') or ''}")
        for m in range(args.matches):
            c = SimClient(ws, PYGAME, seed=args.seed + idx * 1000 + m, archetype=args.agent,
                          skill=args.skill, level=min(3, m + 1), realtime=args.realtime,
                          verbose=(args.clients == 1))
            r = c.play()
            r["client"] = idx
            results.append(r)
            if args.clients == 1:
                print(json.dumps(r, indent=2))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--role", default="sim", choices=["sim", "web"])
    ap.add_argument("--agent", default="RUSHER")
    ap.add_argument("--skill", type=float, default=0.6)
    ap.add_argument("--seed", type=int, default=11)
    ap.add_argument("--matches", type=int, default=1)
    ap.add_argument("--clients", type=int, default=1)
    ap.add_argument("--realtime", type=float, default=0.0, help="1.0 = real time; 0 = as fast as possible")
    ap.add_argument("--llm", default=None, help="PRESET:MODEL of your own cloud model; the key is asked (hidden)")
    args = ap.parse_args()
    args.llm_choice = None
    if args.llm:
        preset, _, model = args.llm.partition(":")
        if not model:
            ap.error("--llm must be PRESET:MODEL, for example openai:<model-name>")
        args.llm_choice = {"preset": preset, "model": model,
                           "api_key": getpass.getpass(f"{preset} API key (input hidden): ").strip()}
    results: list = []
    t0 = time.time()
    threads = [threading.Thread(target=run_one, args=(args, i, results)) for i in range(args.clients)]
    for th in threads:
        th.start()
    for th in threads:
        th.join()
    if args.clients > 1:
        print(json.dumps({"clients": args.clients, "matches": len(results), "wall_s": round(time.time() - t0, 1),
                          "outcomes": [r["outcome"] for r in results],
                          "plans": sum(r["counts"]["plan"] for r in results),
                          "order_messages": sum(r["counts"]["orders"] for r in results),
                          "broadcasts": sum(r["counts"]["broadcast"] for r in results),
                          "errors": sum(r["counts"]["error"] for r in results)}, indent=2))


if __name__ == "__main__":
    main()
