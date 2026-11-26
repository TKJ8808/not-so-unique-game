# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-b9d8370cfc038299b832
import math
import os

import numpy as np
import pytest

from brain.archetypes import ArchetypeModel
from brain.features import FEATURE_NAMES, FeatureStats, WindowAccumulator, compute_features
from brain.plans import (DESIGNER_TABLE, PLAN_NAMES, CoverIndex, PlanState, TacticalView, flank_side,
                         generate_orders)
from brain.policy.linucb import LinUCBPolicy
from brain.priors import designer_theta_prior
from brain.reward import asymmetric_band, in_band, linear_band


# ------------------------------------------------------------------ features
def _sample(t, pos, vel, yaw=0.0, cover=False, bots=None, hp=100):
    return {"t": t, "pos": pos, "vel": vel, "yaw": yaw, "hp": hp, "near_cover": cover,
            "bots": bots or [(0, 50.0, 0.0, 80, True)]}


def test_move_and_stationary_features():
    acc = WindowAccumulator(0.0)
    for i in range(100):
        t = i * 0.1
        moving = i < 50
        acc.add_sample(_sample(t, (i * 0.6 if moving else 30.0, 0.0), (6.0, 0.0) if moving else (0.0, 0.0)))
    f = compute_features(acc, 10.0)
    assert f["move_fraction"] == pytest.approx(0.5)
    assert f["stationary_streak"] == pytest.approx(0.49, abs=0.02)
    assert f["speed_norm"] == pytest.approx(0.25, abs=0.01)


def test_strafe_ratio_and_heading():
    acc = WindowAccumulator(0.0)
    # yaw 0 -> right vector is +x; moving along +x is pure strafe
    for i in range(20):
        acc.add_sample(_sample(i * 0.1, (i * 1.2, 0.0), (12.0, 0.0), yaw=0.0))
    f = compute_features(acc, 2.0)
    assert f["strafe_ratio"] == pytest.approx(1.0)
    assert f["heading_change_rate"] == pytest.approx(0.0, abs=1e-9)


def test_key_features():
    acc = WindowAccumulator(0.0)
    times = [0.0, 0.05, 0.10, 1.0, 2.0, 3.0]
    cats = ["MOVE_F", "FIRE", "OTHER", "MOVE_L", "JUMP", "DASH"]
    for t, c in zip(times, cats):
        acc.add_event({"t": t, "kind": "key", "cat": c})
    f = compute_features(acc, 6.0)
    assert f["apm"] == pytest.approx(60.0)
    assert f["burstiness"] == pytest.approx(2 / 5)
    assert f["off_task_rate"] == pytest.approx(1 / 6)
    assert f["jump_rate"] == pytest.approx(1 / 6)
    assert 0.0 < f["input_entropy"] <= 1.0


def test_accuracy_prior_and_reaction():
    acc = WindowAccumulator(0.0)
    for i in range(10):
        acc.add_event({"t": 1.0 + i, "kind": "shot"})
    for i in range(5):
        acc.add_event({"t": 1.0 + i, "kind": "hit", "dist": 10, "amount": 18})
    acc.add_event({"t": 0.5, "kind": "damage_taken", "amount": 8, "source": 0})
    for i in range(30):
        acc.add_sample(_sample(i * 0.1, (0.0, 0.0), (0.0, 0.0)))
    f = compute_features(acc, 20.0)
    assert f["accuracy"] == pytest.approx((5 + 0.9) / (10 + 3))
    assert f["reaction_time"] == pytest.approx(0.5)


def test_advantage_is_an_hp_race():
    acc = WindowAccumulator(0.0)
    acc.add_event({"t": 1, "kind": "damage_dealt", "amount": 120.0})
    acc.add_event({"t": 1, "kind": "damage_taken", "amount": 30.0, "source": 0})
    # 120/400 of the bots' pool vs 30/100 of the player's: an even race
    assert acc.advantage(400.0, 100.0) == pytest.approx(0.5, abs=1e-6)
    # the original damage-share definition calls the same fight 0.8
    assert acc.damage_share() == pytest.approx(0.8, abs=1e-6)
    assert WindowAccumulator(0.0).advantage() == 0.5


def test_normalization_clips_and_fills_nan():
    st = FeatureStats({n: 0.0 for n in FEATURE_NAMES}, {n: 1.0 for n in FEATURE_NAMES})
    raw = {n: 10.0 for n in FEATURE_NAMES}
    raw["accuracy"] = math.nan
    z = st.normalize(raw)
    assert max(z) == 3.0
    assert z[FEATURE_NAMES.index("accuracy")] == 0.0


# ------------------------------------------------------------------- reward
def test_reward_table():
    assert linear_band(0.45) == 1.0
    assert linear_band(0.40) == 1.0 and linear_band(0.50) == 1.0
    assert linear_band(0.30) == pytest.approx(0.75)
    assert linear_band(0.90) == pytest.approx(0.0)
    assert asymmetric_band(0.30) < linear_band(0.30)
    assert in_band(0.42) and not in_band(0.6)


# ------------------------------------------------------------------- policy
def test_linucb_recovers_linear_reward():
    rng = np.random.default_rng(0)
    d, k = 5, 3
    true = rng.normal(size=(k, d))
    pol = LinUCBPolicy(["a", "b", "c"], d, alpha=0.3, gamma=1.0, tau=0.05, seed=1)
    for _ in range(3000):
        x = rng.normal(size=d)
        a, p, probs, ucb = pol.select(x)
        assert abs(sum(probs) - 1.0) < 1e-9
        pol.update(a, x, float(true[a] @ x + rng.normal(scale=0.1)))
    test = rng.normal(size=(200, d))
    agree = sum(int(np.argmax(pol.theta() @ x) == np.argmax(true @ x)) for x in test)
    assert agree / 200 > 0.85


def test_prior_takes_effect():
    prior = designer_theta_prior()
    assert prior.shape == (len(PLAN_NAMES), len(FEATURE_NAMES) + 7)
    pol = LinUCBPolicy(PLAN_NAMES, prior.shape[1], theta_prior=prior, alpha=0.0, tau=0.01)
    model = ArchetypeModel.load()
    for arch, plan in DESIGNER_TABLE.items():
        x = np.asarray(list(model.prototypes[arch]) + [0.0] * 6 + [1.0])
        scores = pol.scores(x)
        assert PLAN_NAMES[int(np.argmax(scores))] == plan, arch


def test_discount_forgets():
    pol = LinUCBPolicy(["a", "b"], 2, gamma=0.9, lam=1.0)
    x = np.array([1.0, 0.0])
    for _ in range(50):
        pol.update(0, x, 1.0)
    before = pol.theta()[0][0]
    for _ in range(100):
        pol.update(1, x, 0.0)
    assert pol.theta()[0][0] < before * 0.1


def test_persistence_roundtrip_and_freeze(tmp_path):
    pol = LinUCBPolicy(PLAN_NAMES, 4, seed=3)
    pol.update(2, np.ones(4), 0.7)
    pol.version = 5
    path = str(tmp_path / "p")
    pol.save(path)
    loaded = LinUCBPolicy.load(path)
    assert np.allclose(loaded.A, pol.A) and np.allclose(loaded.b, pol.b)
    assert loaded.version == 5
    loaded.frozen = True
    A0 = loaded.A.copy()
    loaded.update(0, np.ones(4), 1.0)
    assert np.allclose(loaded.A, A0)


# -------------------------------------------------------------------- plans
def _view(n=4):
    bots = [{"id": i, "x": 100.0 + 5 * i, "z": 100.0, "hp": 80, "alive": True} for i in range(n)]
    cover = CoverIndex([(x, z) for x in range(60, 160, 6) for z in range(60, 160, 6)])
    return TacticalView(t=0.0, player_pos=(130.0, 140.0), player_vel=(0.0, -3.0), player_hp=100,
                        bots=bots, cover=cover, pickups=[("health", 120.0, 120.0)], contested=[(110.0, 110.0)])


@pytest.mark.parametrize("plan", PLAN_NAMES)
def test_one_order_per_living_bot(plan):
    v = _view()
    orders = generate_orders(plan, v, PlanState(plan))
    assert sorted(o.bot_id for o in orders) == [0, 1, 2, 3]
    for o in orders:
        assert 0 <= o.target[0] <= 800 and 0 <= o.target[1] <= 600


def test_pincer_targets_on_opposite_sides():
    v = _view()
    orders = generate_orders("PINCER_PUSH", v, PlanState("PINCER_PUSH"))
    px, pz = v.player_pos
    angles = [math.atan2(o.target[1] - pz, o.target[0] - px) for o in orders]
    spread = max(abs((a - b + math.pi) % (2 * math.pi) - math.pi) for a in angles for b in angles)
    assert spread > math.radians(120)


def test_relief_moves_away():
    v = _view()
    orders = generate_orders("PRESSURE_RELIEF", v, PlanState("PRESSURE_RELIEF"))
    px, pz = v.player_pos
    for o, b in zip(sorted(orders, key=lambda o: o.bot_id), v.bots):
        assert math.hypot(o.target[0] - px, o.target[1] - pz) > math.hypot(b["x"] - px, b["z"] - pz)


def test_zone_denial_without_zones_stays_near_player():
    v = _view()
    v.pickups, v.contested = [], []
    v.bots = [{"id": i, "x": 600.0 + 5 * i, "z": 500.0, "hp": 80, "alive": True} for i in range(4)]
    orders = generate_orders("ZONE_DENIAL", v, PlanState("ZONE_DENIAL"))
    px, pz = v.player_pos
    for o in orders:
        assert math.hypot(o.target[0] - px, o.target[1] - pz) < 40.0


def test_flank_side_is_stable():
    assert [flank_side(i) for i in range(6)] == [flank_side(i) for i in range(6)]
    assert flank_side("bot_7") == flank_side("bot_7")
