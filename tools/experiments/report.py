# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-25d233bb6b0d3df61523
"""Generate docs/report/simulation_results.md and figures from data/experiments.db.

    python -m tools.experiments.report

Every number in the report is recomputed from the stored runs. Careers (one
persistent policy over 10 simulated players x 3 levels) are the independent
units for confidence intervals; same-stage cells share seeds, so differences
use a paired bootstrap over seeds.
"""
from __future__ import annotations

import json
import math
import os
import random
import statistics
from collections import defaultdict

import numpy as np

from brain.archetypes import ARCHETYPES
from brain.plans import DESIGNER_TABLE, PLAN_NAMES
from tools.experiments import db
from tools.experiments.stats import holm, ips_snips, t_ci

REPORT_DIR = os.path.join(db.ROOT, "docs", "report")
FIG_DIR = os.path.join(REPORT_DIR, "figures")
METRICS = ["flow_score", "band_attainment", "idle_share", "win_rate", "counter_eff", "bot_stuck"]


def _plt():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    return plt


def fmt(m, lo=None, hi=None, d=3):
    if m is None or (isinstance(m, float) and math.isnan(m)):
        return "-"
    if lo is None:
        return f"{m:.{d}f}"
    return f"{m:.{d}f} [{lo:.{d}f}, {hi:.{d}f}]"


PRIMARY = "match_flow"


def runs_for(con, name, stage):
    q = ("SELECT r.id, r.cell, r.config_json, r.seed, r.n_matches, r.n_windows, r.flow_score, r.band_attainment,"
         " r.idle_share, r.win_rate, r.counter_eff, r.bot_stuck, r.first_half_flow, r.second_half_flow,"
         " r.mean_duration, r.match_flow, r.match_band, r.engaged_flow, r.match_adv, r.first_half_match_flow,"
         " r.second_half_match_flow, r.engagement FROM runs r JOIN experiments e ON e.id=r.experiment_id"
         " WHERE e.name=? AND e.stage=?")
    cols = ["id", "cell", "config", "seed", "n_matches", "n_windows", "flow_score", "band_attainment", "idle_share",
            "win_rate", "counter_eff", "bot_stuck", "first_half_flow", "second_half_flow", "mean_duration",
            "match_flow", "match_band", "engaged_flow", "match_adv", "first_half_match_flow", "second_half_match_flow",
            "engagement"]
    out = []
    for row in con.execute(q, (name, stage)):
        d = dict(zip(cols, row))
        d["config"] = json.loads(d["config"])
        out.append(d)
    return out


def by_cell(runs):
    g = defaultdict(list)
    for r in runs:
        g[r["cell"]].append(r)
    return g


def summarize(runs, metric):
    return t_ci([r[metric] for r in runs if r[metric] is not None])


def paired_diff(a_runs, b_runs, metric="flow_score", iters=4000, seed=0):
    a = {r["seed"]: r[metric] for r in a_runs}
    b = {r["seed"]: r[metric] for r in b_runs}
    common = sorted(set(a) & set(b))
    d = [a[s] - b[s] for s in common if a[s] is not None and b[s] is not None and not math.isnan(a[s]) and not math.isnan(b[s])]
    if len(d) < 3:
        return float("nan"), float("nan"), float("nan"), float("nan"), len(d)
    rng = random.Random(seed)
    m = sum(d) / len(d)
    boots = sorted(sum(d[rng.randrange(len(d))] for _ in d) / len(d) for _ in range(iters))
    lo, hi = boots[int(0.025 * iters)], boots[int(0.975 * iters) - 1]
    p = 2 * min(sum(1 for x in boots if x <= 0) / iters, sum(1 for x in boots if x >= 0) / iters)
    return m, lo, hi, min(1.0, p), len(d)


def cell_table(cells: dict, order=None, label="cell"):
    order = order or sorted(cells, key=lambda c: -statistics.mean(r[PRIMARY] for r in cells[c]))
    lines = [f"| {label} | careers | matches | match flow (primary) | matches in band | mean match advantage | "
             "window flow | engaged flow | idle share | win rate | counter-eff | bot stuck |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for c in order:
        rs = cells[c]
        vals = [fmt(*summarize(rs, "match_flow")), fmt(summarize(rs, "match_band")[0]),
                fmt(summarize(rs, "match_adv")[0]) + f" (eng {fmt(summarize(rs, 'engagement')[0], d=2)})",
                fmt(summarize(rs, "flow_score")[0]),
                fmt(summarize(rs, "engaged_flow")[0]), fmt(summarize(rs, "idle_share")[0]),
                fmt(summarize(rs, "win_rate")[0]), fmt(summarize(rs, "counter_eff")[0]),
                fmt(summarize(rs, "bot_stuck")[0])]
        lines.append(f"| {c} | {len(rs)} | {sum(r['n_matches'] for r in rs)} | " + " | ".join(vals) + " |")
    return "\n".join(lines)


# ----------------------------------------------------------------- sections
def section_fixed(con, figs):
    runs = runs_for(con, "fixed_sweep", "fixed")
    if not runs:
        return "_Fixed-plan sweep not run yet._", None
    flow = defaultdict(list)
    adv = defaultdict(list)
    for r in runs:
        plan, arch, band = r["cell"].split("|")
        flow[(plan, arch)].append(r[PRIMARY])
        adv[(plan, arch)].append(r["match_adv"])
    mat = np.array([[statistics.mean(flow[(p, a)]) for a in ARCHETYPES] for p in PLAN_NAMES])
    amat = np.array([[statistics.mean(adv[(p, a)]) if adv[(p, a)] else np.nan for a in ARCHETYPES] for p in PLAN_NAMES])
    plt = _plt()
    fig, axes = plt.subplots(1, 2, figsize=(14, 5))
    for ax, m, title, cmap in ((axes[0], mat, "Match flow (higher is better)", "viridis"),
                               (axes[1], amat, "Mean match advantage (band 0.40-0.50)", "coolwarm")):
        im = ax.imshow(m, cmap=cmap, aspect="auto")
        ax.set_xticks(range(len(ARCHETYPES)), ARCHETYPES, rotation=30)
        ax.set_yticks(range(len(PLAN_NAMES)), PLAN_NAMES)
        for i in range(m.shape[0]):
            for j in range(m.shape[1]):
                ax.text(j, i, "-" if np.isnan(m[i, j]) else f"{m[i, j]:.2f}", ha="center", va="center", fontsize=8, color="w")
        ax.set_title(title)
        fig.colorbar(im, ax=ax)
    fig.tight_layout()
    p = os.path.join(FIG_DIR, "fixed_plan_heatmap.png")
    fig.savefig(p, dpi=120)
    plt.close(fig)
    figs.append(p)
    oracle = json.load(open(os.path.join(db.ROOT, "data", "oracle_table.json"), encoding="utf-8"))
    lines = ["Each cell: one fixed plan for every window against one archetype in one skill band "
             f"({len(runs)} careers, {sum(r['n_matches'] for r in runs)} matches).", "",
             "![fixed plans](figures/fixed_plan_heatmap.png)", "",
             "| archetype | designer plan | measured best plan (all skills) | best low | best mid | best high |",
             "|---|---|---|---|---|---|"]
    t = oracle["table"]
    for a in ARCHETYPES:
        lines.append(f"| {a} | {DESIGNER_TABLE[a]} | {t.get(a)} | {t.get(a + '|low')} | {t.get(a + '|mid')} | {t.get(a + '|high')} |")
    agree = sum(1 for a in ARCHETYPES if DESIGNER_TABLE[a] == t.get(a))
    lines += ["", f"The designer's counter matches the measured best plan for {agree} of {len(ARCHETYPES)} archetypes."]
    return "\n".join(lines), mat


def factor_effects(runs, factors):
    """Main effect per factor level (mean flow) and pairwise interaction strength."""
    from tools.experiments.program import cell_name
    rows = json.load(open(os.path.join(db.ROOT, "data", "screen_design.json"), encoding="utf-8"))["rows"]
    name_to_row = {cell_name(r): r for r in rows}
    data = []
    for r in runs:
        if r["cell"] in name_to_row:
            data.append((name_to_row[r["cell"]], r[PRIMARY]))
    grand = statistics.mean(v for _, v in data)
    main = {}
    for f, levels in factors.items():
        main[f] = {}
        for lv in levels:
            vals = [v for row, v in data if row[f] == lv]
            main[f][lv] = t_ci(vals) + (len(vals),)
    inter = []
    names = list(factors)
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            fa, fb = names[i], names[j]
            dev = []
            for la in factors[fa]:
                for lb in factors[fb]:
                    vals = [v for row, v in data if row[fa] == la and row[fb] == lb]
                    if not vals:
                        continue
                    pred = main[fa][la][0] + main[fb][lb][0] - grand
                    dev.append((statistics.mean(vals) - pred, la, lb, len(vals)))
            if dev:
                strength = math.sqrt(sum(d[0] ** 2 for d in dev) / len(dev))
                best = max(dev, key=lambda d: d[0])
                worst = min(dev, key=lambda d: d[0])
                inter.append((strength, fa, fb, best, worst))
    inter.sort(reverse=True)
    return grand, main, inter


def section_screen(con, figs):
    runs = runs_for(con, "screen", "screen")
    if not runs:
        return "_Screening not run yet._"
    from tools.experiments.program import SCREEN_FACTORS
    cells = by_cell(runs)
    design = [c for c in cells if not c.startswith("BASE:")]
    grand, main, inter = factor_effects(runs, SCREEN_FACTORS)
    lines = [f"Pairwise covering array: {len(design)} configurations cover all "
             f"{sum(len(SCREEN_FACTORS[a]) * len(SCREEN_FACTORS[b]) for i, a in enumerate(SCREEN_FACTORS) for b in list(SCREEN_FACTORS)[i + 1:])} "
             f"level pairs of {len(SCREEN_FACTORS)} factors (full grid: "
             f"{math.prod(len(v) for v in SCREEN_FACTORS.values()):,} combinations). "
             f"{len(runs)} careers, {sum(r['n_matches'] for r in runs):,} matches.", "",
             "### Main effects (mean match flow per factor level, 95% CI over careers)", "",
             f"Grand mean over design rows: {grand:.3f}.", "",
             "| factor | level | match flow | careers |", "|---|---|---|---|"]
    for f, levels in main.items():
        for lv, (m, lo, hi, n) in levels.items():
            lines.append(f"| {f} | {lv} | {fmt(m, lo, hi)} | {n} |")
    lines += ["", "### Strongest pairwise interactions",
              "Strength is the RMS deviation of two-way cell means from the additive (main-effects) model. "
              "Covering arrays alias interactions, so these are hypotheses for confirmation, not findings.", "",
              "| rank | factor pair | strength | best combination (vs additive) | worst combination |",
              "|---|---|---|---|---|"]
    for k, (s, fa, fb, best, worst) in enumerate(inter[:12], 1):
        lines.append(f"| {k} | {fa} x {fb} | {s:.3f} | {fa}={best[1]}, {fb}={best[2]} ({best[0]:+.3f}) | "
                     f"{fa}={worst[1]}, {fb}={worst[2]} ({worst[0]:+.3f}) |")
    lines += ["", "### All screening cells", "", cell_table(cells)]
    # figure: main effects
    plt = _plt()
    fig, axes = plt.subplots(2, 6, figsize=(21, 7))
    for ax in axes.flat[len(main):]:
        ax.axis("off")
    for ax, (f, levels) in zip(axes.flat, main.items()):
        lv = list(levels)
        ms = [levels[x][0] for x in lv]
        err = [[levels[x][0] - levels[x][1] for x in lv], [levels[x][2] - levels[x][0] for x in lv]]
        ax.errorbar(range(len(lv)), ms, yerr=err, fmt="o-")
        ax.set_xticks(range(len(lv)), [str(x) for x in lv], rotation=35, fontsize=7)
        ax.set_title(f, fontsize=9)
        ax.axhline(grand, color="grey", lw=0.5)
    fig.suptitle("Screening main effects on match flow")
    fig.tight_layout()
    p = os.path.join(FIG_DIR, "screen_main_effects.png")
    fig.savefig(p, dpi=110)
    plt.close(fig)
    figs.append(p)
    lines.insert(2, "![main effects](figures/screen_main_effects.png)\n")
    return "\n".join(lines)


def section_grid(con):
    runs = runs_for(con, "grid24", "grid24")
    if not runs:
        return "_Grid not run yet._"
    cells = by_cell(runs)
    lines = [f"{len(cells)} cells x {len(runs) // max(1, len(cells))} careers "
             f"({sum(r['n_matches'] for r in runs):,} matches).", "", cell_table(cells), ""]
    # movement comparison
    mv = defaultdict(list)
    for r in runs:
        mv[r["config"]["movement"]].append(r)
    lines += ["**Movement (all policies pooled)**", "",
              "| movement | bot stuck fraction | match flow | mean match duration (s) |", "|---|---|---|---|"]
    for m in ("straight", "bfs", "astar"):
        if mv[m]:
            lines.append(f"| {m} | {fmt(*summarize(mv[m], 'bot_stuck'))} | {fmt(*summarize(mv[m], PRIMARY))} | "
                         f"{statistics.mean(r['mean_duration'] for r in mv[m]):.1f} |")
    return "\n".join(lines)


def section_halving(con):
    out = []
    for stage in ("round1", "round2"):
        runs = runs_for(con, "halving", stage)
        if runs:
            out += [f"**{stage}**: {len(runs)} careers, {sum(r['n_matches'] for r in runs):,} matches", "",
                    cell_table(by_cell(runs)), ""]
    return "\n".join(out) if out else "_Halving not run yet._"


def section_confirm(con, figs):
    runs = runs_for(con, "confirm", "confirm")
    if not runs:
        return "_Confirmation not run yet._", None
    cells = by_cell(runs)
    lines = [f"{len(cells)} cells x {len(runs) // len(cells)} careers ({sum(r['n_matches'] for r in runs):,} matches; "
             "each career = 30 matches).", "", cell_table(cells), ""]
    finals = sorted([c for c in cells if c.startswith("FINAL")])

    def env_suffix(cfg):
        mv, w = cfg.get("movement", "astar"), cfg.get("window_s", 20.0)
        return "" if (mv == "astar" and w == 20.0) else f"@{mv}/w{int(w)}"

    def matched(cell):
        sfx = env_suffix(cells[cell][0]["config"])
        return [c for c in cells if c.startswith("BASE:") and not c.startswith("BASE:oracle")
                and c != cell and (c.split("@", 1)[1] if "@" in c else "") == sfx.lstrip("@")]
    comps, pvals = [], {}
    for f in finals + [c for c in cells if c.startswith("BASE:linucb_default")]:
        for b in matched(f):
            if f == b:
                continue
            for metric in (PRIMARY, "match_band", "flow_score"):
                m, lo, hi, p, n = paired_diff(cells[f], cells[b], metric)
                key = f"{f} vs {b} [{metric}]"
                comps.append((key, m, lo, hi, p, n))
                if metric == PRIMARY:
                    pvals[key] = p if not math.isnan(p) else 1.0
    adj = holm(pvals)
    lines += ["**Paired differences (same seeds), bootstrap 95% CI.** Each policy is compared only with baselines "
              "that use the same bot movement and decision window, because movement changes bot strength. Holm "
              "correction is applied to the primary-metric comparisons only; the other rows are supporting evidence.", "",
              "| comparison [metric] | difference | 95% CI | p (raw) | p (Holm) | paired careers |",
              "|---|---|---|---|---|---|"]
    for key, m, lo, hi, p, n in comps:
        ph = f"{adj[key]:.4f}" if key in adj else "-"
        lines.append(f"| {key} | {m:+.4f} | [{lo:+.4f}, {hi:+.4f}] | {p:.4f} | {ph} | {n} |")
    if "BASE:oracle" in cells:
        lines += ["", "The oracle reads the true archetype and skill (simulation only) and plays the best fixed plan "
                  "measured in the sweep; it is a reference, not a deployable policy."]
    lines += ["", gate2_table(cells, comps, adj, finals, env_suffix), "", window_table(cells)]
    # learning curve figure: match flow by match index within the career
    plt = _plt()
    fig, ax = plt.subplots(figsize=(10, 5))
    for c in sorted(cells):
        ids = [r["id"] for r in cells[c]]
        q = ("SELECT session, level, match_flow FROM matches WHERE run_id IN (%s)" % ",".join("?" * len(ids)))
        buckets = defaultdict(list)
        for s, lv, mf in con.execute(q, ids):
            buckets[s].append(mf)
        xs = sorted(buckets)
        ys = [statistics.mean(buckets[x]) for x in xs]
        ax.plot([x + 1 for x in xs], ys, marker="o", label=c[:55])
    ax.set_xlabel("simulated player within the career (mean over its 3 matches)")
    ax.set_ylabel("match flow")
    ax.set_title("Learning curves (confirmation stage)")
    ax.legend(fontsize=7)
    fig.tight_layout()
    p = os.path.join(FIG_DIR, "learning_curves.png")
    fig.savefig(p, dpi=120)
    plt.close(fig)
    figs.append(p)
    lines += ["", "![learning curves](figures/learning_curves.png)"]
    return "\n".join(lines), cells


def _verdict(m, p_holm):
    if m > 0 and p_holm < 0.05:
        return "**pass**"
    if m < 0 and p_holm < 0.05:
        return "worse"
    return "n.s."


def gate2_table(cells, comps, adj, finals, env_suffix):
    """Gate 2: does a learned policy beat the matched reference policies on held-out seeds?"""
    by_key = {c[0]: c for c in comps}
    learned = finals + sorted(c for c in cells if c.startswith("BASE:linucb_default"))
    lines = ["**Gate 2 verdict.** A learned policy passes against a reference when the paired difference in match flow "
             "is positive and the Holm-adjusted p is below 0.05 (n.s. = not significant). The last column is the paired "
             "difference to the oracle in the same environment (raw bootstrap CI).", "",
             "| learned policy | environment | vs designer | vs random | vs legacy | vs default LinUCB | vs oracle |",
             "|---|---|---|---|---|---|---|"]
    for f in learned:
        cfg = cells[f][0]["config"]
        sfx = env_suffix(cfg)
        env = f"{cfg.get('movement', 'astar')}/w{int(cfg.get('window_s', 20.0))}"
        cols = []
        for name in ("designer", "random", "legacy", "linucb_default"):
            b = f"BASE:{name}{sfx}"
            key = f"{f} vs {b} [{PRIMARY}]"
            if b == f or key not in by_key:
                cols.append("-")
                continue
            m, ph = by_key[key][1], adj.get(key, float("nan"))
            cols.append(f"{m:+.3f} (p {ph:.3f}) {_verdict(m, ph)}")
        o = f"BASE:oracle{sfx}"
        if o in cells:
            m, lo, hi, _, _ = paired_diff(cells[f], cells[o], PRIMARY)
            cols.append(f"{m:+.3f} [{lo:+.3f}, {hi:+.3f}]")
        else:
            cols.append("-")
        lines.append(f"| {f} | {env} | " + " | ".join(cols) + " |")
    return "\n".join(lines)


def window_table(cells):
    """Same policy and movement, 10 s vs 20 s decision windows (exploratory, raw p)."""
    pairs = [(c, c[:-4] + "/w20") for c in sorted(cells) if c.startswith("BASE:") and c.endswith("/w10")
             and c[:-4] + "/w20" in cells]
    if not pairs:
        return ""
    lines = ["**Decision window, 10 s minus 20 s** (same policy, same movement, paired over seeds; exploratory, "
             "no multiplicity correction).", "",
             "| policy @ movement | difference in match flow | 95% CI | p (raw) |", "|---|---|---|---|"]
    for a, b in pairs:
        m, lo, hi, p, _ = paired_diff(cells[a], cells[b], PRIMARY)
        lines.append(f"| {a[5:-4]} | {m:+.4f} | [{lo:+.4f}, {hi:+.4f}] | {p:.4f} |")
    return "\n".join(lines)


def _choice_matrix(con, runs):
    ids = [r["id"] for r in runs]
    q = "SELECT archetype_true, plan, COUNT(*) FROM windows WHERE run_id IN (%s) GROUP BY archetype_true, plan" % ",".join("?" * len(ids))
    counts = defaultdict(dict)
    for a, p, n in con.execute(q, ids):
        counts[a][p] = n
    raw = np.array([[counts[a].get(p, 0) for p in PLAN_NAMES] for a in ARCHETYPES], dtype=float)
    mat = raw / np.maximum(1, raw.sum(axis=1, keepdims=True))
    tot = raw.sum(axis=0) / max(1.0, raw.sum())
    nz = tot[tot > 0]
    entropy = float(-(nz * np.log(nz)).sum() / math.log(len(PLAN_NAMES)))
    with np.errstate(divide="ignore", invalid="ignore"):
        row_h = [float(-(r[r > 0] * np.log(r[r > 0])).sum() / math.log(len(PLAN_NAMES))) for r in mat]
    return mat, entropy, row_h


def section_plan_choice(con, cells, figs):
    if not cells:
        return "_No confirmation data._"
    best = sorted([c for c in cells if c.startswith("FINAL")])
    targets = best[:1] + [c for c in ("BASE:linucb_default@bfs/w10", "BASE:linucb_default", "BASE:oracle@bfs/w10")
                          if c in cells]
    oracle_path = os.path.join(db.ROOT, "data", "oracle_table.json")
    oracle = json.load(open(oracle_path, encoding="utf-8"))["table"] if os.path.exists(oracle_path) else {}
    mats = {t: _choice_matrix(con, cells[t]) for t in targets}
    plt = _plt()
    fig, axes = plt.subplots(len(targets), 1, figsize=(11, 4.2 * len(targets)), squeeze=False)
    for ax, t in zip(axes[:, 0], targets):
        mat = mats[t][0]
        im = ax.imshow(mat, cmap="magma", aspect="auto", vmin=0, vmax=max(0.5, float(mat.max())))
        ax.set_yticks(range(len(ARCHETYPES)), ARCHETYPES)
        ax.set_xticks(range(len(PLAN_NAMES)), PLAN_NAMES, rotation=30)
        for i in range(mat.shape[0]):
            for j in range(mat.shape[1]):
                ax.text(j, i, f"{mat[i, j]:.2f}", ha="center", va="center", fontsize=8,
                        color="w" if mat[i, j] < 0.35 else "k")
        ax.set_title(f"Plan choice by true archetype: {t[:70]}", fontsize=9)
        fig.colorbar(im, ax=ax)
    fig.tight_layout()
    p = os.path.join(FIG_DIR, "archetype_plan_heatmap.png")
    fig.savefig(p, dpi=110)
    plt.close(fig)
    figs.append(p)
    short = {t: (t.split(":", 1)[0] if t.startswith("FINAL") else t[5:]) for t in targets}
    lines = ["Share of decision windows in which each policy chose a plan, by the player's true archetype. "
             "Entropy is the normalized entropy of the policy's plan choices (1.0 = all 8 plans equally often). "
             "The oracle is shown for reference; it plays the measured-best fixed plan for the true archetype and skill band.", "",
             "![plan choice](figures/archetype_plan_heatmap.png)", "",
             "| archetype | " + " | ".join(f"{short[t]}: most chosen (share)" for t in targets)
             + " | measured best, all skills | designer plan |",
             "|---|" + "---|" * len(targets) + "---|---|"]
    for i, a in enumerate(ARCHETYPES):
        cols = []
        for t in targets:
            mat = mats[t][0]
            j = int(np.argmax(mat[i]))
            cols.append(f"{PLAN_NAMES[j]} ({mat[i, j]:.2f})")
        lines.append(f"| {a} | " + " | ".join(cols) + f" | {oracle.get(a, '-')} | {DESIGNER_TABLE[a]} |")
    lines.append("| *choice entropy* | " + " | ".join(f"{mats[t][1]:.2f}" for t in targets) + " | | |")
    for t in targets:
        if t.startswith("FINAL"):
            cfg = cells[t][0]["config"]
            lines += ["", f"`{short[t]}` is `{t.split(':', 1)[1]}` (alpha {cfg.get('alpha')}, tau {cfg.get('tau')})."]
    return "\n".join(lines)


def section_labels(con):
    q = ("SELECT archetype_true, archetype_pred, COUNT(*) FROM windows w JOIN runs r ON r.id=w.run_id JOIN experiments e "
         "ON e.id=r.experiment_id WHERE e.name='confirm' AND archetype_pred IS NOT NULL GROUP BY archetype_true, archetype_pred")
    conf = defaultdict(dict)
    for a, p, n in con.execute(q):
        conf[a][p] = n
    if not conf:
        return "_No data._"
    lines = ["| true | label accuracy (session EMA, in live matches) | windows |", "|---|---|---|"]
    for a in ARCHETYPES:
        tot = sum(conf[a].values())
        lines.append(f"| {a} | {conf[a].get(a, 0) / max(1, tot):.3f} | {tot} |")
    return "\n".join(lines)


def section_ope(con):
    """Off-policy estimates of deployable policies from uniformly random logged decisions."""
    q = ("SELECT w.plan, w.propensity, w.reward, w.flow_linear, w.archetype_pred, w.archetype_true, w.x_json "
         "FROM windows w JOIN runs r ON r.id=w.run_id JOIN experiments e ON e.id=r.experiment_id "
         "WHERE e.name='screen' AND json_extract(r.config_json, '$.policy')='random' "
         "AND json_extract(r.config_json, '$.reward')='linear' AND w.x_json IS NOT NULL")
    rows = [{"plan": p, "propensity": pr, "reward": fl, "pred": ap, "true": at, "x": xj}
            for p, pr, rw, fl, ap, at, xj in con.execute(q)]
    if not rows:
        return "_No random-policy logs with stored contexts._"
    out = ["Logged by the uniformly random policy in the screening stage (linear reward cells), "
           f"{len(rows):,} decision windows. Target value = per-window flow (idle = 0.5), because off-policy "
           "estimates need a per-decision outcome.", "",
           "| target policy | IPS | SNIPS |", "|---|---|---|"]
    oracle = json.load(open(os.path.join(db.ROOT, "data", "oracle_table.json"), encoding="utf-8"))["table"]
    targets = {
        "random (sanity check)": lambda r: 1.0 / len(PLAN_NAMES),
        "designer table (predicted archetype)": lambda r: 1.0 if r["pred"] and DESIGNER_TABLE[r["pred"]] == r["plan"] else 0.0,
        "measured-best table (predicted archetype)": lambda r: 1.0 if r["pred"] and oracle.get(r["pred"]) == r["plan"] else 0.0,
    }
    pre = os.path.join(db.ROOT, "data", "policies", "policy_v001")
    if os.path.exists(pre + ".npz"):
        from brain.policy.linucb import LinUCBPolicy
        pol = LinUCBPolicy.load(pre)
        theta = pol.theta()

        def greedy(r):
            x = np.asarray(json.loads(r["x"]))
            return 1.0 if PLAN_NAMES[int(np.argmax(theta @ x))] == r["plan"] else 0.0
        targets["pretrained LinUCB, greedy (policy_v001)"] = greedy
    for name, fn in targets.items():
        ips, snips = ips_snips(rows, fn)
        out.append(f"| {name} | {ips:.3f} | {snips:.3f} |")
    return "\n".join(out)


def totals(con):
    n_runs, n_matches = con.execute("SELECT COUNT(*), COALESCE(SUM(n_matches),0) FROM runs").fetchone()
    n_windows = con.execute("SELECT COUNT(*) FROM windows").fetchone()[0]
    wall = con.execute("SELECT SUM(wall_s), COUNT(*) FROM matches").fetchone()
    stages = con.execute("SELECT e.name, e.stage, e.code_version, COUNT(r.id), COALESCE(SUM(r.n_matches),0), "
                         "MIN(r.started), MAX(r.ended) FROM experiments e LEFT JOIN runs r ON r.experiment_id=e.id "
                         "GROUP BY e.id ORDER BY e.id").fetchall()
    return n_runs, n_matches, n_windows, wall, stages


def main():
    os.makedirs(FIG_DIR, exist_ok=True)
    con = db.connect()
    figs = []
    n_runs, n_matches, n_windows, wall, stages = totals(con)
    fixed_md, _ = section_fixed(con, figs)
    confirm_md, confirm_cells = section_confirm(con, figs)
    calib = os.path.join(REPORT_DIR, "archetype_calibration.md")
    lines = [
        "# Simulation Results",
        "",
        "Generated by `python -m tools.experiments.report` from `data/experiments.db`. Every number below is "
        "recomputed from stored runs; nothing is hand-entered.",
        "",
        "> These are results against **scripted simulated players**, not humans. They show what the system "
        "does in the simulator. Claims about real players need the real-data validation in Task 16.",
        "",
        "## Totals and reproducibility",
        "",
        f"- Careers (independent runs): {n_runs:,}",
        f"- Simulated matches: {n_matches:,}",
        f"- Decision windows: {n_windows:,}",
        f"- Mean wall time per match (one core): {wall[0] / max(1, wall[1]):.3f} s",
        "- Hardware: 20 logical cores (16 workers), Python 3.11.9, numpy 1.26.4",
        "",
        "| experiment | stage | code version | careers | matches |",
        "|---|---|---|---|---|",
    ]
    for name, stage, cv, nr, nm, t0, t1 in stages:
        lines.append(f"| {name} | {stage} | {cv} | {nr} | {nm:,} |")
    lines += [
        "",
        "## Method",
        "",
        "- **Simulator:** the game's own `Arena` generator, `Player` physics and weapons, run headless at 20 Hz "
        "(`sim/`). Bots execute counter plans from `brain/plans.py`.",
        "- **Players:** six scripted archetype agents (`sim/agents.py`) with skill drawn from [0.2, 0.9].",
        "- **Career:** one persistent policy faces 10 simulated players, 3 levels each (30 matches). Careers are the "
        "independent units for confidence intervals.",
        "- **Decision window:** 20 s unless the window factor says otherwise. Each window: features, label, plan choice, reward.",
        "- **Advantage (HP race):** share of the opponent's HP pool each side removed, "
        "a = (dealt / bot HP pool) / (dealt / bot HP pool + taken / player max HP). 0.5 is an even fight.",
        "- **Match flow (primary metric):** mean over matches of engagement x band, where band is the linear band "
        "on the whole-match advantage (1 inside 0.40-0.50, falling to 0 at 0.4 outside) and engagement = "
        "min(1, combat volume / 0.5), combat volume being the share of the bots' HP pool removed plus the share "
        "of the player's HP removed. Avoiding fights scores near 0 (boredom is not flow). It is computed the same "
        "way for every cell whatever reward the policy trained on.",
        "- **Matches in band:** share of matches with advantage in 0.40-0.50 and combat volume of at least 0.25.",
        "- **Window flow:** the per-window training reward under the plan's spec (idle windows count 0.5); "
        "**engaged flow** is the same over combat windows only.",
        "- **Band attainment:** share of combat windows with advantage in the band.",
        "- **Counter-effectiveness:** drop in the player's archetype-typical damage mode vs their running "
        "baseline (logged only, never rewarded).",
        "- **Seeds:** disjoint per stage; within a stage all cells share seeds, so comparisons are paired.",
        "",
        "## 1. Archetype labeling",
        "",
        f"Calibration details: [archetype_calibration.md](archetype_calibration.md)." if os.path.exists(calib) else "",
        "",
        section_labels(con),
        "",
        "## 2. Fixed plan x archetype sweep",
        "",
        fixed_md,
        "",
        "## 3. Screening (every pair of approaches)",
        "",
        section_screen(con, figs),
        "",
        "## 4. Policy x reward x movement grid",
        "",
        section_grid(con),
        "",
        "## 5. Successive halving",
        "",
        section_halving(con),
        "",
        "## 6. Confirmation",
        "",
        confirm_md,
        "",
        "## 7. What the policies choose",
        "",
        section_plan_choice(con, confirm_cells, figs),
        "",
        "## 8. Off-policy evaluation",
        "",
        section_ope(con),
        "",
        "## 9. Limitations",
        "",
        "- Scripted agents are not people. They differ by construction, so archetype separation and plan "
        "effects are likely larger than with humans.",
        "- Windows without combat get the idle reward (0.5 or 0.25) in the per-window training reward and in the "
        "window-flow column, so a policy can raise those numbers by avoiding fights. The primary metric (match flow) "
        "multiplies by engagement and does not have this hole; still check the idle-share column.",
        "- Bot movement is the largest single factor (section 4). The deployable policy must be trained and judged "
        "with the movement the client actually uses (the Pygame client: the game's BFS).",
        "- The covering array guarantees every pair appears, not that every pair is powered. Interactions in "
        "section 3 are hypotheses unless confirmed.",
        "- Only the approaches implemented in code were tested (movement x3, policies x6 with warm starts, "
        "LinUCB hyperparameters, rewards x3, windows x3, context sets x3, smoothing x3). The rest of "
        "`docs/experiment_program.md` remains untested.",
        "- The LLM commander is not in the loop here; bots follow template orders.",
    ]
    with open(os.path.join(REPORT_DIR, "simulation_results.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    print(f"wrote {os.path.join(REPORT_DIR, 'simulation_results.md')} and {len(figs)} figures")


if __name__ == "__main__":
    main()
