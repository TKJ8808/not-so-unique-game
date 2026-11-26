# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-81f026094b824149c7db
"""Print per-cell progress and interim match flow for every experiment stage.

    python -m tools.stage_status            # all stages
    python -m tools.stage_status halving    # one experiment name
"""
import sqlite3
import sys

from tools.experiments.db import DB_PATH


def main():
    name = sys.argv[1] if len(sys.argv) > 1 else None
    con = sqlite3.connect(DB_PATH)
    q = ("SELECT e.name, e.stage, r.cell, COUNT(*), AVG(r.match_flow), SUM(r.n_matches) FROM runs r "
         "JOIN experiments e ON e.id=r.experiment_id {} GROUP BY e.id, r.cell ORDER BY e.id, AVG(r.match_flow) DESC")
    rows = con.execute(q.format("WHERE e.name=?" if name else ""), (name,) if name else ()).fetchall()
    cur = None
    for exp, stage, cell, n, flow, matches in rows:
        if (exp, stage) != cur:
            cur = (exp, stage)
            print(f"\n== {exp}/{stage}")
        print(f"  {cell[:100]:<100} careers={n:4d} matches={matches:6d} flow={flow:.3f}")
    print("\ntotal matches:", con.execute("SELECT SUM(n_matches) FROM runs").fetchone()[0])


if __name__ == "__main__":
    main()
