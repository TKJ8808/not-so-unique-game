# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-f37dedc050a668caefe3
import hashlib
import math
import random

from arena import Arena
from brain.archetypes import ArchetypeModel
from brain.features import CONTEXT_DIM, FeatureStats
from brain.match_brain import BrainConfig, SessionState
from brain.plans import PLAN_NAMES
from brain.policy import make_policy
from sim.agents import make_agent
from sim.engine import run_match
from sim.game import DT, GameSim
from sim.grid import GridIndex


def _state_hash(sim: GameSim) -> str:
    h = hashlib.sha1()
    p = sim.player
    h.update(f"{p.x:.6f},{p.z:.6f},{p.health}".encode())
    for b in sim.bots:
        h.update(f"{b.id},{b.x:.6f},{b.z:.6f},{b.health}".encode())
    return h.hexdigest()


def _play(seed: int, steps: int = 600) -> str:
    sim = GameSim(seed, level=1)
    agent = make_agent("RUSHER", 0.6, seed)
    for _ in range(steps):
        inp = agent.act(sim, sim.t, DT)
        ev = sim.step(inp)
        agent.notice_events(ev, sim.t)
        if sim.outcome:
            break
    return _state_hash(sim)


def test_deterministic_replay():
    assert _play(42) == _play(42)
    assert _play(42) != _play(43)


def test_astar_paths_are_walkable():
    random.seed(5)
    arena = Arena()
    g = GridIndex(arena)
    rng = random.Random(1)
    found = 0
    for _ in range(30):
        a = arena.find_open_3d_position(radius=0.6)
        b = arena.find_open_3d_position(radius=0.6)
        pts = g.astar((a[0], a[2]), (b[0], b[2]))
        if pts is None:
            continue
        found += 1
        pulled = g.string_pull((a[0], a[2]), pts, 0.5)
        cur = (a[0], a[2])
        for wp in pulled[:-1]:
            assert g.walkable_segment(cur[0], cur[1], wp[0], wp[1], 0.4)
            cur = wp
        assert len(pulled) <= len(pts)
    assert found >= 20


def test_fast_bfs_matches_game_bfs_exactly():
    rng = random.Random(42)
    checked = nonempty = 0
    for seed in (1, 2, 3):
        random.seed(seed)
        arena = Arena()
        g = GridIndex(arena)
        for _ in range(60):
            if rng.random() < 0.7:
                a = arena.find_open_3d_position(radius=0.6)
                b = arena.find_open_3d_position(radius=0.6)
            else:  # arbitrary points, including walls, platforms and out-of-range values
                a = (rng.uniform(-20, 820), 0.0, rng.uniform(-20, 620))
                b = (rng.uniform(-20, 820), 0.0, rng.uniform(-20, 620))
            want = arena.find_bfs_path_3d(a, b)
            got = g.bfs_path(a, b)
            assert got == want
            checked += 1
            nonempty += bool(want)
    assert checked == 180 and nonempty > 100


def test_los_blocked_by_wall():
    random.seed(3)
    arena = Arena()
    g = GridIndex(arena)
    for r in range(g.rows):
        for c in range(1, g.cols - 1):
            if g.block[r][c] and not g.block[r][c - 1] and not g.block[r][c + 1]:
                x0, z = g.center_of(c - 1, r)
                x1, _ = g.center_of(c + 1, r)
                assert not g.los(x0, z, x1, z)
                return
    raise AssertionError("no isolated wall cell found")


def test_movement_modes_reduce_stuck():
    stats, arch = FeatureStats.load(), ArchetypeModel.load()
    stuck = {}
    for mv in ("straight", "astar"):
        vals = []
        for seed in (11, 12, 13):
            pol = make_policy("fixed:PINCER_PUSH", PLAN_NAMES, CONTEXT_DIM)
            s, _ = run_match(seed, 1, "CAMPER", 0.5, pol, stats, arch, BrainConfig(learn=False),
                             SessionState(), movement=mv)
            vals.append(s["bot_stuck_frac"])
        stuck[mv] = sum(vals) / len(vals)
    assert stuck["astar"] < stuck["straight"]


def test_match_records_have_required_fields():
    stats, arch = FeatureStats.load(), ArchetypeModel.load()
    pol = make_policy("random", PLAN_NAMES, CONTEXT_DIM, seed=1)
    s, recs = run_match(9, 1, "FLANKER", 0.5, pol, stats, arch, BrainConfig(), SessionState())
    assert recs, "no windows recorded"
    for r in recs:
        for k in ("plan", "propensity", "advantage", "reward", "idle", "in_band", "x", "schema_version"):
            assert k in r
        assert 0.0 <= r["reward"] <= 1.0
        assert len(r["x"]) == CONTEXT_DIM
    assert s["outcome"] in ("win", "loss", "timeout")


def test_ammo_pickup_refills_weapon_reserve():
    sim = GameSim(3)
    w = sim.player.weapons[0]
    before = w.total_ammo
    sim.player.add_ammo(30)
    assert w.total_ammo == before + 30
