# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-4236ca78eea64167ec16
"""Figures for the research paper (docs/research_paper/figures/), sized for an IEEE two-column page.

Every number is copied from a generated results file (named next to each array):
  docs/report/arch_compare/r3/findings.md   (run r3: who drove the fighter, 5 gap strategies)
  docs/report/arch_compare/r1/report.md     (slot benchmark: first-key latency, Qwen2.5-1.5B)

    .tools\\reportenv\\Scripts\\python.exe tools\\report\\paper_figures.py
"""
from __future__ import annotations

import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "docs", "research_paper", "figures")
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5, "pdf.fonttype": 42,
                     "axes.spines.top": False, "axes.spines.right": False})
COL = 3.45                                   # one IEEE column, inches


def save(fig, name):
    os.makedirs(OUT, exist_ok=True)
    fig.savefig(os.path.join(OUT, name + ".pdf"), bbox_inches="tight", pad_inches=0.02)
    fig.savefig(os.path.join(OUT, name + ".png"), dpi=300, bbox_inches="tight", pad_inches=0.02)
    plt.close(fig)


def control_share():
    # r3/findings.md, table "Who drove the fighter" (means over 3 seeds, Qwen2.5-3B at 14 requests/min)
    arms = ["S1\nhold", "S2\nglide", "S3\nsignature\ncache", "S4\nkNN first\naction", "S5\nhybrid"]
    live = [22, 17, 19, 20, 23]
    cache = [0, 0, 6, 8, 14]
    glide = [0, 23, 19, 21, 34]
    idle = [78, 59, 57, 52, 29]
    fig, ax = plt.subplots(figsize=(COL, 1.95))
    x = range(len(arms))
    b = [0] * len(arms)
    for vals, lab, col in ((live, "live model keys", "#2e7d32"), (cache, "cached first action", "#1565c0"),
                           (glide, "own last move (glide)", "#c0ca33"), (idle, "standing idle", "#bdbdbd")):
        ax.bar(x, vals, 0.62, bottom=b, label=lab, color=col, edgecolor="white", linewidth=0.5)
        b = [p + q for p, q in zip(b, vals)]
    for i, v in enumerate(idle):
        ax.text(i, 100 - v / 2, f"{v}%", ha="center", va="center", fontsize=6.5, color="#424242")
    ax.set_xticks(list(x))
    ax.set_xticklabels(arms, fontsize=6.5)
    ax.set_ylabel("share of match time (%)")
    ax.set_ylim(0, 104)
    ax.legend(fontsize=6, ncol=2, loc="upper center", bbox_to_anchor=(0.5, 1.27), frameon=False)
    save(fig, "fig_gap_strategies")


def slots():
    # r1/report.md, "Several fighters on one GPU" (first key, seconds)
    n = [1, 2, 4]
    shared_p50, shared_p95 = [0.0868, 0.0919, 0.5507], [0.0964, 1.565, 2.5258]
    own_p50, own_p95 = [0.0932, 0.0897, 0.1026], [0.0972, 0.0951, 0.1394]
    fig, ax = plt.subplots(figsize=(COL, 1.7))
    w = 0.36
    xs = range(len(n))
    ax.bar([i - w / 2 for i in xs], shared_p95, w, color="#e57373", label="one shared engine, p95")
    ax.bar([i + w / 2 for i in xs], own_p95, w, color="#64b5f6", label="one engine per fighter, p95")
    ax.scatter([i - w / 2 for i in xs], shared_p50, marker="_", s=120, color="#b71c1c", label="median", zorder=3)
    ax.scatter([i + w / 2 for i in xs], own_p50, marker="_", s=120, color="#0d47a1", zorder=3)
    for i, v in enumerate(shared_p95):
        ax.text(i - w / 2, v + 0.05, f"{v:.2f}", ha="center", fontsize=6)
    for i, v in enumerate(own_p95):
        ax.text(i + w / 2, v + 0.05, f"{v:.2f}", ha="center", fontsize=6)
    ax.set_xticks(list(xs))
    ax.set_xticklabels([f"{k} fighter{'s' if k > 1 else ''}" for k in n])
    ax.set_ylabel("time to first key (s)")
    ax.set_ylim(0, 2.9)
    ax.legend(fontsize=6, frameon=False, loc="upper left")
    save(fig, "fig_engines")


def box(ax, x, y, w, h, title, sub="", fc="#ffffff", tfs=6.6, sfs=5.3):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.25,rounding_size=0.8", fc=fc, ec="#37474f",
                                lw=0.8))
    ax.text(x + w / 2, y + h - 1.4, title, ha="center", va="top", fontsize=tfs, weight="bold")
    if sub:
        ax.text(x + w / 2, y + h - 4.4, sub, ha="center", va="top", fontsize=sfs, linespacing=1.25)
    return x, y, w, h


def arrow(ax, p, q, label="", rad=0.0, fs=5.8):
    ax.add_patch(FancyArrowPatch(p, q, arrowstyle="-|>", mutation_scale=7, lw=0.8, color="#37474f",
                                 connectionstyle=f"arc3,rad={rad}"))
    if label:
        ax.text((p[0] + q[0]) / 2, (p[1] + q[1]) / 2 + 1.0, label, ha="center", va="bottom", fontsize=fs,
                color="#263238")


def route(ax, pts, label="", lx=None, ly=None):
    """A right-angled connector through the given points, with an arrow head on the last segment."""
    xs, ys = zip(*pts)
    ax.plot(xs[:-1], ys[:-1], color="#37474f", lw=0.8)
    ax.plot([xs[-2], xs[-1]], [ys[-2], ys[-1]], color="#37474f", lw=0.8)
    ax.add_patch(FancyArrowPatch(pts[-2], pts[-1], arrowstyle="-|>", mutation_scale=7, lw=0.8, color="#37474f"))
    if label:
        ax.text(lx, ly, label, ha="center", va="bottom", fontsize=5.8, color="#263238")


def overview():
    fig, ax = plt.subplots(figsize=(7.1, 2.9))
    ax.set_xlim(0, 102)
    ax.set_ylim(0, 58)
    ax.axis("off")
    ax.text(0.3, 57.5, "(a) Commander: a bandit picks the counter plan, an LLM writes each bot's order",
            fontsize=7.2, weight="bold", va="top")
    y, h, w, step = 34, 15, 11.6, 18
    labels = [("Game", "player and\nbot squad", "#dbe9f6"), ("Context x", "22 features,\n6 battle values,\nbias",
                                                           "#fff2cc"),
              ("LinUCB", "8 counter plans,\nsoftmax,\npropensity", "#fff2cc"),
              ("Grammar", "JSON schema\nfrom the live\nroster", "#fde2e4"),
              ("Local LLM", "one order per\nliving bot", "#fde2e4"),
              ("Reward", "HP-race share\nin [0.40, 0.50]", "#e2f0d9")]
    xs = [0.3 + i * step for i in range(len(labels))]
    for x, (t, s, c) in zip(xs, labels):
        box(ax, x, y, w, h, t, s, c)
    m = y + h / 2
    for x, lab in zip(xs[:4], ["telemetry", "per 20 s", "plan", ""]):
        arrow(ax, (x + w + 0.5, m), (x + step - 0.5, m), lab, fs=4.9)
    cx = [x + w / 2 for x in xs]
    route(ax, [(cx[4], y - 0.5), (cx[4], 29.5), (cx[0], 29.5), (cx[0], y - 0.5)],
          "orders (template orders if the LLM is late)", (cx[0] + cx[2]) / 2, 29.7)
    route(ax, [(cx[5], y - 0.5), (cx[5], 26.0), (cx[2], 26.0), (cx[2], y - 0.5)], "update the chosen arm",
          (cx[2] + cx[5]) / 2 + 8, 26.2)
    ax.text(0.3, 22.5, "(b) Fighter: an LLM plays with the human's body by pressing keys", fontsize=7.2,
            weight="bold", va="top")
    y2, h2, w2 = 0.5, 17, 14
    box(ax, 0.3, y2, w2, h2, "Situation", "enemies, aim hint\nas turn keys,\nhealth, cover", "#dbe9f6")
    box(ax, 20.3, y2, w2, h2, "LLM", "key grammar,\nup to 6 presses,\nstreamed", "#fde2e4")
    box(ax, 40.3, y2, w2, h2, "Fighter", "same body and\nweapons as\nthe human", "#dbe9f6")
    box(ax, 60.3, y2, 41.4, h2, "When the keys run out (gap strategy)",
        "S1 stand still    S2 glide on the model's last move\n"
        "S3 cached full answer    S4 cached first action (kNN)\n"
        "S5 hybrid: glide; from 0.4 s a cached first action\n"
        "if the situation type is trusted; still after 1 s", "#ededed")
    m2 = y2 + h2 / 2
    arrow(ax, (14.8, m2), (19.8, m2))
    arrow(ax, (34.8, m2), (39.8, m2), "keys")
    arrow(ax, (54.8, m2), (59.8, m2))
    save(fig, "fig_overview")


if __name__ == "__main__":
    overview()
    control_share()
    slots()
    print("figures in", OUT)
