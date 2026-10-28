"""Simulate the UE5 game against the brain server: centimeters, Z up.

    python -m tools.mock_ue_client --mode v1        # protocol v1, role ue5, API key
    python -m tools.mock_ue_client --mode legacy    # current NeuralAIComponent format on ws://127.0.0.1:8000/ws

Prints the order targets the server sent (in UE cm) so you can check scale and axes.
"""
from __future__ import annotations

import argparse
import json
import math

from websockets.sync.client import connect

from brain.coords import UE5
from tools.sim_client import SimClient, read_key


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--mode", default="v1", choices=["v1", "legacy"])
    ap.add_argument("--agent", default="CAMPER")
    ap.add_argument("--seed", type=int, default=21)
    ap.add_argument("--realtime", type=float, default=4.0,
                    help="speed-up vs real time; the ue5 role is rate limited to 300 messages/s")
    a = ap.parse_args()
    if a.mode == "v1":
        url = f"ws://{a.host}:{a.port}/v1/ws"
    else:
        url = f"ws://{a.host}:{a.port}/ws"
    with connect(url, max_size=2 ** 20) as ws:
        if a.mode == "v1":
            ws.send(json.dumps({"type": "hello", "protocol": 1, "role": "ue5", "api_key": read_key("ue5_api_key"),
                                "client_version": "mock-ue5", "world": {"units_per_meter": 100.0, "up_axis": "z"}}))
            print("welcome:", ws.recv(timeout=10))
        c = SimClient(ws, UE5, a.mode, seed=a.seed, archetype=a.agent, realtime=a.realtime)
        r = c.play()
    print(json.dumps({k: v for k, v in r.items()}, indent=2))
    p = c.sim.player
    print("\nlast 8 order targets (UE cm, Z up):")
    for bot_id, action, tp in c.targets_client[-8:]:
        bx, bz = UE5.ground_to_brain(tp)
        print(f"  bot {bot_id} {action:<11} target=({tp[0]:9.1f}, {tp[1]:9.1f}, {tp[2]:7.1f}) cm "
              f"= {math.hypot(bx - p.x, bz - p.z):5.1f} m from the player's final position")


if __name__ == "__main__":
    main()
