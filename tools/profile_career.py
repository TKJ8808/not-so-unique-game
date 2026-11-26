# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-082b9192ee041697779a
"""Profile one simulated career to find hot spots.

    python -m tools.profile_career                 # A* movement
    python -m tools.profile_career bfs 2           # movement, sessions
"""
import cProfile
import pstats
import sys
import time

from brain.archetypes import ArchetypeModel
from brain.features import FeatureStats
from sim.engine import run_career

if __name__ == "__main__":
    movement = sys.argv[1] if len(sys.argv) > 1 else "astar"
    sessions = int(sys.argv[2]) if len(sys.argv) > 2 else 2
    cfg = {"policy": "linucb", "sessions": sessions, "reward": "linear", "movement": movement}
    stats, arch = FeatureStats.load(), ArchetypeModel.load()
    t0 = time.perf_counter()
    pr = cProfile.Profile()
    pr.enable()
    summ, wins, _ = run_career(cfg, 12345, stats, arch)
    pr.disable()
    el = time.perf_counter() - t0
    print(f"{len(summ)} matches, {len(wins)} windows in {el:.1f}s ({el / max(1, len(summ)):.2f}s/match)")
    print([(s["archetype"], s["outcome"], s["duration"], s["wall_s"]) for s in summ])
    pstats.Stats(pr).sort_stats("tottime").print_stats(12)
