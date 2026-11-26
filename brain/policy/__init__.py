# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-f108b79ea3ba24636829
from brain.policy.linucb import LinUCBPolicy
from brain.policy.baselines import DesignerTablePolicy, RandomPolicy, LegacyBanditPolicy, FixedPlanPolicy

__all__ = ["LinUCBPolicy", "DesignerTablePolicy", "RandomPolicy", "LegacyBanditPolicy",
           "FixedPlanPolicy", "make_policy"]


def make_policy(kind: str, arms: list[str], d: int, seed: int = 0, **kw):
    if kind == "linucb":
        return LinUCBPolicy(arms, d, seed=seed, **kw)
    if kind == "designer":
        return DesignerTablePolicy(arms)
    if kind == "random":
        return RandomPolicy(arms, seed=seed)
    if kind == "legacy":
        return LegacyBanditPolicy(arms, seed=seed)
    if kind.startswith("fixed:"):
        return FixedPlanPolicy(arms, kind.split(":", 1)[1])
    if kind == "oracle":
        from brain.policy.baselines import OracleTablePolicy
        return OracleTablePolicy(arms, kw["table"])
    raise ValueError(f"unknown policy kind {kind}")
