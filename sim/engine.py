# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-b5e8b045b2b5dc7d42a4
"""Match, session and career runners connecting GameSim, agents and MatchBrain."""
from __future__ import annotations

import random
import time

from brain.archetypes import ARCHETYPES, ArchetypeModel
from brain.features import CONTEXT_DIM, FeatureStats
from brain.match_brain import BrainConfig, MatchBrain, SessionState
from brain.plans import PLAN_NAMES
from brain.policy import make_policy
from brain.priors import designer_theta_prior
from brain.reward import linear_band
from sim.agents import make_agent
from sim.game import DT, SAMPLE_EVERY, GameSim


def run_match(seed: int, level: int, archetype: str, skill: float, policy, stats: FeatureStats,
              archetypes: ArchetypeModel, brain_cfg: BrainConfig, session: SessionState,
              movement: str = "astar", match_id: str = "m0", meta: dict | None = None,
              trace: bool = False):
    sim = GameSim(seed, level=level, movement=movement)
    agent = make_agent(archetype, skill, seed + 1)
    meta = dict(meta or {})
    meta.update({"archetype_true": archetype, "skill": round(skill, 3), "level": level, "seed": seed})
    brain = MatchBrain(policy, stats, archetypes, brain_cfg, session, match_id=match_id, meta=meta)
    res = brain.start_match(0.0, level, sim.round_duration, sim.grid.cover_points, sim.contested)
    brain.on_state(sim.state_sample())
    brain.set_pickups(sim.pickups())
    trace_rows = []
    wall0 = time.perf_counter()

    def apply(res):
        if "plan" in res:
            pl = res["plan"]
            sim.plan_params = {"aim_noise": pl["aim_noise"], "fire_mult": pl["fire_mult"], "lead": pl["lead"]}
        if "orders" in res:
            sim.apply_orders(res["orders"])

    apply(res)
    while True:
        t = sim.t
        apply(brain.tick(t))
        inp = agent.act(sim, t, DT)
        events = sim.step(inp)
        agent.notice_events(events, sim.t)
        for ev in events:
            brain.on_event(ev)
        if sim.step_i % SAMPLE_EVERY == 0:
            brain.on_state(sim.state_sample())
            brain.set_pickups(sim.pickups())
            if trace and sim.step_i % 20 == 0:
                trace_rows.append({"t": round(sim.t, 2), "plan": brain.plan,
                                   "player": (round(sim.player.x, 1), round(sim.player.z, 1)),
                                   "bots": [(b.id, round(b.x, 1), round(b.z, 1), b.alive) for b in sim.bots]})
        if sim.outcome:
            break
    brain.end_match(sim.t, sim.outcome)

    move_t = sum(b.move_time for b in sim.bots)
    stuck_t = sum(b.stuck_time for b in sim.bots)
    non_idle = [r for r in brain.records if not r["idle"]]
    dealt = sum(r["dealt"] for r in brain.records)
    taken = sum(r["taken"] for r in brain.records)
    pool = sum(b.max_health for b in sim.bots)
    p_frac, b_frac = dealt / pool, taken / sim.player.max_health
    match_adv = p_frac / (p_frac + b_frac) if (p_frac + b_frac) > 0 else 0.5
    # Engagement: a match where little damage is exchanged is boredom, not flow.
    # Full credit once half a health pool has been removed in total (both sides).
    combat_volume = p_frac + b_frac
    engagement = min(1.0, combat_volume / 0.5)
    match_flow = engagement * linear_band(match_adv)
    match_in_band = (0.40 <= match_adv <= 0.50) and combat_volume >= 0.25
    summary = {
        "match_id": match_id, "seed": seed, "level": level, "archetype": archetype, "skill": round(skill, 3),
        "movement": movement, "outcome": sim.outcome, "duration": round(sim.t, 2),
        "player_hp_end": sim.player.health, "kills": sum(r["kills"] for r in brain.records),
        "dealt": sum(r["dealt"] for r in brain.records), "taken": sum(r["taken"] for r in brain.records),
        "shots": sim.player.shots_fired, "hits": sim.player.shots_hit,
        "bot_stuck_frac": (stuck_t / move_t) if move_t > 0 else 0.0,
        "bot_distance": sum(b.distance_moved for b in sim.bots),
        "windows": len(brain.records), "non_idle_windows": len(non_idle),
        "band_windows": sum(1 for r in non_idle if r["in_band"]),
        "mean_reward": sum(r["reward"] for r in brain.records) / max(1, len(brain.records)),
        "plan_switches": brain.plan_switches, "wall_s": round(time.perf_counter() - wall0, 3),
        "match_adv": match_adv, "combat_volume": combat_volume, "engagement": engagement,
        "match_flow": match_flow, "match_in_band": match_in_band,
    }
    if trace:
        summary["trace"] = trace_rows
    return summary, brain.records


def build_policy(cfg: dict, seed: int, archetypes: ArchetypeModel):
    kind = cfg.get("policy", "linucb")
    if kind == "oracle":
        return make_policy("oracle", PLAN_NAMES, CONTEXT_DIM, table=cfg["oracle_table"])
    if kind != "linucb":
        return make_policy(kind, PLAN_NAMES, CONTEXT_DIM, seed=seed)
    from brain.policy.linucb import LinUCBPolicy
    warm = cfg.get("warm_start", "priors")
    params = {k: cfg[k] for k in ("alpha", "lam", "gamma", "tau") if k in cfg}
    if warm in ("sim", "both") and cfg.get("pretrained_path"):
        return LinUCBPolicy.load(cfg["pretrained_path"], seed=seed, **params)
    prior = designer_theta_prior(archetypes) if warm in ("priors", "both") else None
    return LinUCBPolicy(PLAN_NAMES, CONTEXT_DIM, theta_prior=prior, seed=seed, **params)


def run_career(cfg: dict, seed: int, stats: FeatureStats | None = None,
               archetypes: ArchetypeModel | None = None, policy=None):
    """A career = `sessions` simulated players x `levels` matches each, one persistent policy."""
    stats = stats or FeatureStats.load()
    archetypes = archetypes or ArchetypeModel.load()
    rng = random.Random(seed)
    policy = policy or build_policy(cfg, seed, archetypes)
    brain_cfg = BrainConfig(window_s=cfg.get("window_s", 20.0), reward=cfg.get("reward", "linear"),
                            learn=cfg.get("learn", True), context=cfg.get("context", "full"),
                            ema_alpha=cfg.get("ema_alpha", 0.5), idle_reward=cfg.get("idle_reward", 0.5))
    population = cfg.get("population", ARCHETYPES)
    summaries, windows = [], []
    for s in range(cfg.get("sessions", 10)):
        arch = rng.choice(population)
        skill = rng.uniform(cfg.get("skill_lo", 0.2), cfg.get("skill_hi", 0.9))
        session = SessionState()
        for lvl in range(1, cfg.get("levels", 3) + 1):
            mseed = rng.randrange(1, 2 ** 31 - 1)
            mid = f"c{seed}_s{s}_l{lvl}"
            summ, recs = run_match(mseed, lvl, arch, skill, policy, stats, archetypes, brain_cfg, session,
                                   movement=cfg.get("movement", "astar"), match_id=mid,
                                   meta={"session": s, "career_seed": seed})
            summ["session"] = s
            summaries.append(summ)
            windows.extend(recs)
    return summaries, windows, policy
