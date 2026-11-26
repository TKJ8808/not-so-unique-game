# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-3f0cf76c8f4f33ee9ee9
"""Totals over tools.ai_duel result files: wins, kills, usable answers, answer times, tactic mix.

    python -m tools.duel_stats data\\ai_duels\\<file>.json [<file> ...]

Fighter 0 is the first --ai of the run (usually the model) and fighter 1 the second (usually the
playbook, --ai none). The binomial test asks whether the win split could come from a 50/50 chance
(draws are left out). Tactic counts come from each fighter's history: a model has one entry per
answer, the playbook one entry per change of tactic, so the two are not directly comparable.
"""
from __future__ import annotations

import json
import math
import sys
from collections import Counter


def binom_two_sided(k: int, n: int) -> float:
    """Two-sided exact binomial test against p = 0.5."""
    lo = min(k, n - k)
    tail = sum(math.comb(n, i) for i in range(lo + 1)) / 2 ** n
    return min(1.0, 2 * tail)


def main(paths: list[str]) -> None:
    if not paths:
        raise SystemExit(__doc__)
    wins = [0, 0]
    kills = [0, 0]
    draws = calls = valid = errors = 0
    p50s, per_min, shares = [], [], []
    tactics = [Counter(), Counter()]
    for path in paths:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        print(f"== {path}  pace={data.get('pace')}  ais={data.get('ais')}")
        for r in data["results"]:
            f0, f1 = r["fighters"][0], r["fighters"][1]
            if r["winner"] == f0["name"]:
                wins[0] += 1
            elif r["winner"] == f1["name"]:
                wins[1] += 1
            else:
                draws += 1
            kills[0] += f0["kills"]
            kills[1] += f1["kills"]
            calls += f0["calls"]
            valid += f0["valid"]
            errors += f0["errors"]
            if f0["p50_s"] is not None:
                p50s.append(f0["p50_s"])
            if f0["calls"]:
                per_min.append(60.0 * f0["calls"] / max(1.0, r["duration_s"]))
                shares.append(f0["llm_share"])
            tactics[0].update(f0["tactics"])
            tactics[1].update(f1["tactics"])
            print(f"  seed {r['seed']}: {r['outcome']:<7} winner {r['winner']!s:<16} {f0['kills']}-{f1['kills']} "
                  f"{r['duration_s']:>6.1f} s | {f0['name']}: {f0['valid']}/{f0['calls']} usable, median "
                  f"{f0['p50_s']} s, model share {f0['llm_share']} | {f0['last_error']}")
    n = wins[0] + wins[1]
    print(f"\nDuels {n + draws}: fighter 0 won {wins[0]}, fighter 1 won {wins[1]}, draws {draws}"
          + (f"; two-sided binomial p = {binom_two_sided(wins[0], n):.2f}" if n else ""))
    print(f"Kills: fighter 0 {kills[0]}, fighter 1 {kills[1]}")
    if calls:
        print(f"Fighter 0 answers usable {valid}/{calls} ({100 * valid / calls:.1f}%), errors {errors}; "
              f"median per duel {min(p50s, default=0)}-{max(p50s, default=0)} s; questions per game minute "
              f"{min(per_min):.1f}-{max(per_min):.1f} (mean {sum(per_min) / len(per_min):.1f}); "
              f"lowest model share {min(shares)}")
    for who, c in (("fighter 0", tactics[0]), ("fighter 1", tactics[1])):
        total = sum(c.values())
        if total:
            print(f"{who} tactics ({total}): " + ", ".join(f"{k} {v} ({100 * v / total:.0f}%)" for k, v in c.most_common()))


if __name__ == "__main__":
    main(sys.argv[1:])
