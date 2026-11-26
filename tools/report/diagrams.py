# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-e4df4162738ed9cb48ab
"""Design diagrams for the project report (docs/project_report/figures/), drawn with matplotlib.

Each diagram is saved as PNG (for the DOCX/PDF) and SVG (editable vector), and a Mermaid text
source of the same diagram is written next to it (figures/src/*.mmd) so it can be re-drawn or edited
in any Mermaid editor. Run with the report environment:

    .tools\\reportenv\\Scripts\\python.exe tools\\report\\diagrams.py
"""
from __future__ import annotations

import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Ellipse, FancyArrowPatch, FancyBboxPatch  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "docs", "project_report", "figures")
SRC = os.path.join(OUT, "src")
C = {"client": "#dbe9f6", "service": "#e2f0d9", "brain": "#fff2cc", "llm": "#fde2e4", "data": "#ededed",
     "net": "#e8def8", "edge": "#37474f"}
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "pdf.fonttype": 42})


def canvas(w=11, h=6.5):
    fig, ax = plt.subplots(figsize=(w, h))
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.axis("off")
    return fig, ax


def box(ax, x, y, w, h, text, color="#ffffff", fs=8.5, bold_first=True, round_=True, lw=1.0):
    p = FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.4,rounding_size=1.2" if round_ else "square,pad=0.3",
                       fc=color, ec=C["edge"], lw=lw)
    ax.add_patch(p)
    lines = text.split("\n")
    if bold_first and len(lines) > 1:
        ax.text(x + w / 2, y + h - 2.2, lines[0], ha="center", va="top", fontsize=fs + 0.5, weight="bold")
        ax.text(x + w / 2, y + h - 5.6, "\n".join(lines[1:]), ha="center", va="top", fontsize=fs - 0.8, linespacing=1.25)
    else:
        ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs,
                weight="bold" if bold_first else "normal")
    return (x, y, w, h)


def group(ax, x, y, w, h, title, color):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.5,rounding_size=2", fc=color, ec="#90a4ae",
                                lw=1.0, ls="--", alpha=0.55))
    ax.text(x + 1, y + h - 1, title, ha="left", va="top", fontsize=9.5, weight="bold", color="#263238")


def arrow(ax, p, q, label="", both=False, fs=7.2, rad=0.0, color=None, ls="-", lpos=0.5, loff=(0, 1.2)):
    a = FancyArrowPatch(p, q, arrowstyle="<|-|>" if both else "-|>", mutation_scale=10, lw=1.0,
                        color=color or C["edge"], connectionstyle=f"arc3,rad={rad}", ls=ls)
    ax.add_patch(a)
    if label:
        mx, my = p[0] + (q[0] - p[0]) * lpos + loff[0], p[1] + (q[1] - p[1]) * lpos + loff[1]
        ax.text(mx, my, label, ha="center", va="bottom", fontsize=fs, color="#263238",
                bbox=dict(fc="white", ec="none", alpha=0.85, pad=0.6))


def save(fig, name, mermaid: str):
    os.makedirs(OUT, exist_ok=True)
    os.makedirs(SRC, exist_ok=True)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, name + ".png"), dpi=200, bbox_inches="tight", pad_inches=0.1)
    fig.savefig(os.path.join(OUT, name + ".svg"), bbox_inches="tight", pad_inches=0.1)
    fig.savefig(os.path.join(OUT, name + ".pdf"), bbox_inches="tight", pad_inches=0.1)   # vector, for LaTeX
    plt.close(fig)
    with open(os.path.join(SRC, name + ".mmd"), "w", encoding="utf-8") as fh:
        fh.write(mermaid.strip() + "\n")


def mid(b, side):
    x, y, w, h = b
    return {"l": (x - 0.4, y + h / 2), "r": (x + w + 0.4, y + h / 2), "t": (x + w / 2, y + h + 0.4),
            "b": (x + w / 2, y - 0.4)}[side]


# ------------------------------------------------------------------ 1. system architecture
def architecture():
    fig, ax = canvas(12, 7.4)
    group(ax, 1, 48, 30, 51, "Player's PC: Godot 4.7 client", C["client"])
    box(ax, 3, 84, 26, 10, "Scenes\nintro → menu → main (Commander)\nor arena (Duel, FFA, Teams, Watch)", "#ffffff")
    g2 = box(ax, 3, 72, 26, 9, "brain_link.gd: WS /v1/ws\nprotocol v1; state 10 Hz, events 4 Hz", "#ffffff")
    g3 = box(ax, 3, 61, 26, 8, "fighter_link.gd: WS /local/fighter\nthink, keys, cache, brief", "#ffffff")
    g4 = box(ax, 3, 51, 26, 7, "lan.gd: Colyseus client, UDP discovery 47811", "#ffffff", bold_first=False, fs=7.8)
    group(ax, 35, 30, 38, 70, "AI service: FastAPI + uvicorn (127.0.0.1:8000)", C["service"])
    s1 = box(ax, 37, 80, 16, 12, "Public /v1\nhealth, consent,\ndata/delete, ws", "#ffffff")
    s2 = box(ax, 55, 80, 16, 12, "Local-only /local\nais, models, catalog,\nfighter WS", "#ffffff")
    s3 = box(ax, 37, 60, 16, 16, "Session + MatchBrain\nfeatures (22)\narchetypes (6)\nLinUCB (8 plans)\nreward, windows 20 s", C["brain"])
    s4 = box(ax, 55, 60, 16, 16, "LLM layer\nscheduler (latest-only)\ncommander prompt +\nper-request grammar\nfighter pilots", C["llm"])
    d1 = box(ax, 37, 44, 16, 12, "Storage\nSQLite brain.db (WAL)\npolicy_vNNN .npz + .json\n(atomic snapshots)", C["data"])
    s6 = box(ax, 55, 44, 16, 12, "Answer bases\n(Hybrid fighters)\nkNN first action,\nshadow checks", C["brain"])
    box(ax, 37, 33, 34, 7, "Security: token bucket 20 msg/s (burst 40), 64 KB limit, HMAC tokens,\n"
                           "admin key, loopback-only /local, safe rule evaluator", "#ffffff", bold_first=False, fs=7.4)
    group(ax, 78, 52, 21, 46, "Model providers", C["llm"])
    m1 = box(ax, 80, 80, 17, 12, "Local GGUF\nllama.cpp (CUDA)\nQwen2.5 0.5/1.5/3B", "#ffffff")
    m2 = box(ax, 80, 66, 17, 11, "Local servers\nOllama, LM Studio,\nvLLM, llama-server", "#ffffff")
    m3 = box(ax, 80, 54, 17, 9, "Cloud (player's key)\nGemini, OpenRouter, ...", "#ffffff", fs=7.8)
    group(ax, 1, 4, 30, 40, "Multiplayer", C["net"])
    n1 = box(ax, 3, 24, 26, 12, "Colyseus 0.18 relay (Node)\nport 2567, room 'fight'\nup to 8 players, no auth", "#ffffff")
    n2 = box(ax, 3, 7, 12, 12, "Host PC\nauthoritative,\nsnapshots 20 Hz", "#ffffff", fs=7.6)
    n3 = box(ax, 17, 7, 12, 12, "Other players\nposition, aim,\nshots ~30/s", "#ffffff", fs=7.6)
    arrow(ax, mid(g2, "r"), mid(s1, "l"), "", both=True)
    ax.plot([29.4, 33.5, 33.5, 63], [65, 65, 95.6, 95.6], color=C["edge"], lw=1.0)     # fighter_link -> /local
    arrow(ax, (63, 95.6), mid(s2, "t"), "")
    arrow(ax, mid(s1, "b"), mid(s3, "t"), "", both=True)
    arrow(ax, mid(s3, "r"), mid(s4, "l"), "")
    arrow(ax, mid(s2, "b"), mid(s4, "t"), "", both=True)
    arrow(ax, mid(s4, "b"), mid(s6, "t"), "")
    arrow(ax, mid(s3, "b"), mid(d1, "t"), "")
    arrow(ax, mid(s4, "r"), mid(m1, "l"), "", both=True)
    arrow(ax, (71.4, 66), mid(m2, "l"), "", both=True)
    arrow(ax, (71.4, 62), mid(m3, "l"), "HTTPS", both=True, fs=6.8)
    arrow(ax, mid(g4, "b"), mid(n1, "t"), "WebSocket", both=True)
    arrow(ax, mid(n1, "b"), mid(n2, "t"), "", both=True)
    arrow(ax, (24, 23.6), mid(n3, "t"), "", both=True)
    save(fig, "fig_architecture", """
flowchart LR
  subgraph PC[Player's PC: Godot 4.7]
    Scenes --> BL[brain_link.gd]
    Scenes --> FL[fighter_link.gd]
    Scenes --> LAN[lan.gd]
  end
  subgraph SVC[AI service FastAPI 127.0.0.1:8000]
    V1[/v1 public/] --> SB[Session + MatchBrain: features, archetypes, LinUCB, reward]
    LOC[/local loopback/] --> LLM[LLM layer: scheduler, commander, pilots]
    SB --> LLM
    LLM --> AB[Answer bases kNN]
    SB --> DB[(brain.db SQLite)]
    SB --> PS[(policy store npz+json)]
    SEC[Security: token bucket, HMAC, loopback]
  end
  BL <-->|WS /v1/ws protocol v1| V1
  FL <-->|WS /local/fighter| LOC
  LLM <--> GGUF[llama.cpp Qwen2.5]
  LLM <--> SRV[Ollama / LM Studio / vLLM]
  LLM <-->|HTTPS player's key| CLOUD[Gemini, OpenRouter]
  LAN <-->|WebSocket| RELAY[Colyseus relay :2567]
  RELAY <--> HOST[Host PC authoritative 20 Hz]
  RELAY <--> PEERS[Other players]
""")


# ------------------------------------------------------------------ 2. use cases
def use_cases():
    fig, ax = canvas(11.5, 7.5)
    ax.add_patch(FancyBboxPatch((22, 3), 56, 94, boxstyle="round,pad=0.4", fc="#fafafa", ec=C["edge"]))
    ax.text(50, 95.5, "Elder Mind", ha="center", fontsize=11, weight="bold")
    cases = ["Play a Duel against an AI fighter", "Play the Commander campaign (10 levels)",
             "Play Free-for-all / Teams with AIs", "Watch AI vs AI", "Choose or test an AI model",
             "Add a cloud AI with own API key", "Download a model from the catalog", "Host or join a LAN match",
             "Give or refuse consent; delete own data", "Monitor the server (admin dashboard)",
             "Run simulations and experiments", "Verify authorship signatures"]
    ys = [88 - i * 7.2 for i in range(len(cases))]
    pos = {}
    for c, y in zip(cases, ys):
        ax.add_patch(Ellipse((50, y), 50, 6, fc="#e3f2fd", ec=C["edge"]))
        ax.text(50, y, c, ha="center", va="center", fontsize=8.3)
        pos[c] = y

    def actor(x, y, name):
        ax.add_patch(plt.Circle((x, y + 4), 1.6, fc="white", ec=C["edge"]))
        ax.plot([x, x], [y + 2.4, y - 2], color=C["edge"])
        ax.plot([x - 2.5, x + 2.5], [y + 1, y + 1], color=C["edge"])
        ax.plot([x, x - 2], [y - 2, y - 5.5], color=C["edge"])
        ax.plot([x, x + 2], [y - 2, y - 5.5], color=C["edge"])
        ax.text(x, y - 8, name, ha="center", va="top", fontsize=8.5, weight="bold")
    actor(8, 72, "Player")
    actor(8, 30, "Host player")
    actor(92, 75, "AI model\n(local or cloud)")
    actor(92, 38, "Researcher /\nadministrator")
    for c in cases[:9]:
        ax.plot([11, 25], [72, pos[c]], color="#78909c", lw=0.7)
    ax.plot([11, 25], [30, pos["Host or join a LAN match"]], color="#78909c", lw=0.7)
    for c in cases[:5]:
        ax.plot([75, 89], [pos[c], 75], color="#78909c", lw=0.7)
    for c in cases[9:]:
        ax.plot([75, 89], [pos[c], 38], color="#78909c", lw=0.7)
    save(fig, "fig_use_cases", """
flowchart LR
  P((Player)) --- U1([Play a Duel]) & U2([Commander campaign]) & U3([FFA / Teams]) & U4([Watch AI vs AI])
  P --- U5([Choose / test an AI]) & U6([Add cloud AI with own key]) & U7([Download a model]) & U8([Host / join LAN]) & U9([Consent / delete data])
  H((Host player)) --- U8
  M((AI model)) --- U1 & U2 & U3 & U4 & U5
  R((Researcher / admin)) --- U10([Monitor server]) & U11([Run experiments]) & U12([Verify authorship])
""")


# ------------------------------------------------------------------ 3/4. sequence diagrams
def sequence(name, title, actors, msgs, mermaid, h=7.0):
    fig, ax = canvas(11.5, h)
    n = len(actors)
    xs = [8 + i * (84 / (n - 1)) for i in range(n)]
    for x, a in zip(xs, actors):
        box(ax, x - 8, 85, 16, 7, a, "#e3f2fd", fs=8, bold_first=False)
        ax.plot([x, x], [3, 85], color="#90a4ae", ls="--", lw=0.8)
    ax.text(50, 99, title, ha="center", va="top", fontsize=10, weight="bold")
    y = 80
    step = 76 / max(len(msgs), 1)
    for m in msgs:
        if m[0] == "note":
            ax.text(50, y, m[1], ha="center", va="center", fontsize=7.4, style="italic",
                    bbox=dict(fc="#fff8e1", ec="#ffb300", pad=2))
        else:
            a, b, text = m[0], m[1], m[2]
            dashed = len(m) > 3 and m[3]
            xa, xb = xs[actors.index(a)], xs[actors.index(b)]
            if xa == xb:
                ax.add_patch(FancyArrowPatch((xa, y + 0.8), (xa, y - 1.6), connectionstyle="arc3,rad=-1.8",
                                             arrowstyle="-|>", mutation_scale=9, color=C["edge"]))
                ax.text(xa + 2.5, y, text, ha="left", va="center", fontsize=7.2)
            else:
                ax.add_patch(FancyArrowPatch((xa, y), (xb, y), arrowstyle="-|>", mutation_scale=9, lw=1.0,
                                             color=C["edge"], ls="--" if dashed else "-"))
                ax.text((xa + xb) / 2, y + 0.6, text, ha="center", va="bottom", fontsize=7.2,
                        bbox=dict(fc="white", ec="none", alpha=0.8, pad=0.3))
        y -= step
    save(fig, name, mermaid)


def seq_commander():
    A = ["Godot main.gd", "AI service\nSession", "MatchBrain\n+ LinUCB", "LLM scheduler", "Model"]
    msgs = [(A[0], A[1], "hello (protocol 1, role desktop, key)"), (A[1], A[0], "welcome", True),
            (A[0], A[1], "match_start (level, cover points, roster)"), (A[1], A[0], "match_ack", True),
            ("note", "every 0.1 s: state; every 0.25 s: events (input categories, shots, hits)"),
            (A[0], A[1], "state / events"), (A[1], A[2], "accumulate window"),
            ("note", "window end (20 s): features -> z-score -> context x (29 dims)"),
            (A[2], A[2], "reward r = band(advantage); update A, b"), (A[2], A[2], "select plan: softmax(UCB / tau)"),
            (A[1], A[0], "plan (plan_id, roles, propensity)", True), (A[1], A[0], "orders (template, every 2 s)", True),
            (A[1], A[3], "submit latest-only request (every 8 s)"), (A[3], A[4], "prompt + per-request JSON grammar"),
            (A[4], A[3], "orders + broadcast", True), (A[3], A[1], "validated assignment", True),
            (A[1], A[0], "orders (source llm), broadcast", True), (A[0], A[1], "order_result (nav status)"),
            (A[0], A[1], "match_end"), (A[1], A[0], "match_summary (windows used, policy version)", True)]
    sequence("fig_seq_commander", "Commander: one decision window", A, msgs, """
sequenceDiagram
  participant G as Godot main.gd
  participant S as AI service Session
  participant B as MatchBrain + LinUCB
  participant Q as LLM scheduler
  participant M as Model
  G->>S: hello (protocol 1)
  S-->>G: welcome
  G->>S: match_start
  S-->>G: match_ack
  loop every 0.1 s / 0.25 s
    G->>S: state / events
  end
  Note over S,B: window end (20 s): features, z-score, context x (29)
  B->>B: reward = band(advantage); update A, b
  B->>B: plan = softmax(UCB / tau)
  S-->>G: plan + template orders
  S->>Q: latest-only request (8 s)
  Q->>M: prompt + per-request grammar
  M-->>Q: orders + broadcast
  Q-->>S: validated assignment
  S-->>G: orders (llm), broadcast
  G->>S: match_end
  S-->>G: match_summary
""", h=7.6)


def seq_hybrid():
    A = ["Godot fighter_ai.gd", "AI service\n/local/fighter", "Answer base\n(kNN)", "Model"]
    msgs = [(A[0], A[1], "hello (fighters, control keys, hybrid)"), (A[1], A[0], "ready", True),
            (A[0], A[1], "brief"), (A[1], A[3], "fixed prompt (KV cache warm-up)"), (A[1], A[0], "briefed", True),
            ("note", "event (enemy in view, damage, respawn) or keys about to run out"),
            (A[0], A[1], "keys {situation text, feats}"), (A[1], A[2], "shadow = predict(feats)"),
            (A[1], A[3], "few-shot prefix + situation (GBNF grammar)"),
            (A[3], A[1], "streamed tokens", True), (A[1], A[0], "key, key, ... (as soon as parsed)", True),
            (A[1], A[2], "shadow check + add answer"), (A[1], A[0], "keys_done (first_s, total_s)", True),
            ("note", "out of keys: own last move 0.4 s, then ask the base"),
            (A[0], A[1], "cache {feats}"), (A[1], A[2], "first action if this type is trusted"),
            (A[1], A[0], "cached {head: 'AIM S' or ''}", True),
            ("note", "AIM -> turn keys toward the enemy now; the next live key replaces it")]
    sequence("fig_seq_hybrid", "Hybrid key mode: live keys, shadow check, cached first action", A, msgs, """
sequenceDiagram
  participant G as Godot fighter_ai.gd
  participant S as AI service /local/fighter
  participant K as Answer base (kNN)
  participant M as Model
  G->>S: hello (hybrid)
  S-->>G: ready
  G->>S: brief
  S->>M: fixed prompt (KV warm-up)
  S-->>G: briefed
  Note over G: event or keys about to run out
  G->>S: keys {situation, feats}
  S->>K: shadow = predict(feats)
  S->>M: few-shot prefix + situation (GBNF)
  M-->>S: streamed tokens
  S-->>G: key ... key
  S->>K: shadow check + add
  S-->>G: keys_done
  Note over G: out of keys: own last move 0.4 s
  G->>S: cache {feats}
  S->>K: first action if type trusted
  S-->>G: cached {head}
""", h=7.4)


# ------------------------------------------------------------------ 5. Godot components
def components():
    fig, ax = canvas(12, 7)
    group(ax, 1, 70, 98, 27, "Autoloads and scenes", C["client"])
    a = [box(ax, 3, 76, 14, 14, "main.gd\nCommander,\n10 levels", "#fff"),
         box(ax, 19, 76, 14, 14, "menu.gd\nmodes, AI picker,\nrules, catalog", "#fff"),
         box(ax, 35, 76, 14, 14, "session.gd\nAI service HTTP,\nprefs, config", "#fff"),
         box(ax, 51, 76, 14, 14, "lan.gd\nColyseus,\ndiscovery", "#fff"),
         box(ax, 67, 76, 14, 14, "sfx.gd\nsound", "#fff"),
         box(ax, 83, 76, 14, 14, "arena.gd\nDuel, FFA,\nTeams, Watch", "#fff")]
    group(ax, 1, 36, 98, 30, "Match objects", C["brain"])
    b = [box(ax, 3, 42, 14, 17, "bot.gd\nCommander\naliens, orders", "#fff"),
         box(ax, 19, 42, 14, 17, "brain_link.gd\nprotocol v1", "#fff"),
         box(ax, 35, 42, 14, 17, "hud.gd /\narena_hud.gd", "#fff"),
         box(ax, 51, 42, 14, 17, "fighter_link.gd\n/local/fighter", "#fff"),
         box(ax, 67, 42, 14, 17, "fighter_ai.gd\nperception, tactics,\nkey mode, hybrid,\nplaybook rules", "#fff"),
         box(ax, 83, 42, 14, 17, "fighter.gd\nbody, rifle, dash,\nparry, crouch,\npower-ups", "#fff")]
    group(ax, 1, 3, 98, 29, "World", C["data"])
    box(ax, 3, 9, 20, 16, "city_builder.gd\nCity streets\n(built in code)", "#fff")
    box(ax, 26, 9, 20, 16, "wilds_look.gd\nOpen hills look,\nshaders", "#fff")
    box(ax, 49, 9, 20, 16, "crouch_pose.gd, gun.gd,\npickups, tracers", "#fff")
    w = box(ax, 72, 9, 25, 16, "world.gd\nmaps, navmesh bake,\ncover points", "#fff")
    arrow(ax, mid(a[0], "b"), mid(b[0], "t"), "spawns")
    arrow(ax, (14, 75.6), mid(b[1], "t"), "")
    arrow(ax, mid(a[5], "b"), mid(b[5], "t"), "spawns")
    arrow(ax, (86, 75.6), mid(b[3], "t"), "")
    arrow(ax, mid(b[4], "r"), mid(b[5], "l"), "ctrl")
    arrow(ax, mid(b[4], "l"), mid(b[3], "r"), "")
    arrow(ax, mid(b[4], "b"), (80, 25.4), "nav, LOS")
    save(fig, "fig_components", """
flowchart TB
  subgraph Autoloads_and_scenes
    session.gd; lan.gd; sfx.gd; menu.gd; main.gd; arena.gd
  end
  subgraph Match
    fighter.gd; fighter_ai.gd; bot.gd; brain_link.gd; fighter_link.gd; hud[hud.gd / arena_hud.gd]
  end
  subgraph World
    world.gd; city_builder.gd; wilds_look.gd; props[crouch_pose.gd, gun.gd, pickups]
  end
  main.gd --> bot.gd & brain_link.gd
  arena.gd --> fighter.gd & fighter_link.gd
  fighter_ai.gd -->|ctrl| fighter.gd
  fighter_ai.gd --> world.gd
""")


# ------------------------------------------------------------------ 6. ER diagram
def er():
    fig, ax = canvas(12, 6.8)

    def ent(x, y, w, name, fields):
        h = 4 + 3.1 * len(fields)
        ax.add_patch(FancyBboxPatch((x, y - h), w, h, boxstyle="square,pad=0.2", fc="white", ec=C["edge"]))
        ax.add_patch(FancyBboxPatch((x, y - 4), w, 4, boxstyle="square,pad=0.2", fc="#cfd8dc", ec=C["edge"]))
        ax.text(x + w / 2, y - 2, name, ha="center", va="center", weight="bold", fontsize=9)
        for i, f in enumerate(fields):
            ax.text(x + 1, y - 6 - 3.1 * i, f, ha="left", va="center", fontsize=7.2,
                    weight="bold" if f.startswith("PK") else "normal")
        return (x, y - h, w, h)
    p = ent(2, 95, 20, "players", ["PK anon_id TEXT", "consent_version TEXT", "created_at REAL"])
    s = ent(2, 62, 20, "sessions", ["PK token_hash TEXT", "FK anon_id TEXT", "created_at REAL", "ip_hash TEXT"])
    m = ent(30, 95, 22, "matches", ["PK id TEXT", "FK anon_id TEXT", "role TEXT", "started / ended REAL", "outcome TEXT",
                                    "policy_version_start / end", "schema_version, level", "client_version TEXT"])
    w = ent(60, 97, 38, "windows", ["PK match_id + window", "FK anon_id", "t0, t1 REAL", "plan TEXT, propensity REAL",
                                     "probs_json, x_json TEXT", "archetype_pred TEXT", "advantage, reward REAL",
                                     "idle, in_band INTEGER", "counter_eff REAL, order_source TEXT",
                                     "used_for_update, plausible INTEGER", "policy_version, schema_version",
                                     "features_json TEXT"])
    e = ent(30, 45, 22, "event_batches", ["FK match_id, window", "FK anon_id", "n_events INTEGER", "blob BLOB (gzip)"])
    arrow(ax, mid(p, "b"), mid(s, "t"), "1 : N")
    arrow(ax, (22.4, 88), (29.6, 88), "1 : N")
    arrow(ax, (52.4, 85), (59.6, 85), "1 : N")
    arrow(ax, mid(m, "b"), mid(e, "t"), "1 : N")
    ax.text(60, 40, "Indexes: idx_windows_anon (windows.anon_id), idx_matches_anon (matches.anon_id).\n"
                    "Deleting a player (POST /v1/data/delete) removes its rows from every table;\n"
                    "policy updates already applied cannot be separated from the model.", fontsize=7.6, va="top")
    save(fig, "fig_er", """
erDiagram
  players ||--o{ sessions : has
  players ||--o{ matches : plays
  matches ||--o{ windows : contains
  matches ||--o{ event_batches : logs
  players { TEXT anon_id PK
            TEXT consent_version
            REAL created_at }
  sessions { TEXT token_hash PK
             TEXT anon_id FK
             REAL created_at
             TEXT ip_hash }
  matches { TEXT id PK
            TEXT anon_id FK
            TEXT role
            REAL started
            REAL ended
            TEXT outcome
            INTEGER level }
  windows { TEXT match_id PK
            INTEGER window PK
            TEXT plan
            REAL propensity
            REAL advantage
            REAL reward
            TEXT order_source
            TEXT features_json }
  event_batches { TEXT match_id FK
                  INTEGER window
                  INTEGER n_events
                  BLOB blob }
""")


# ------------------------------------------------------------------ 7. DFD
def dfd():
    fig, ax = canvas(12, 5.6)
    ext = dict(fc="#eceff1")
    b1 = box(ax, 1, 40, 12, 18, "Player\n(input, movement,\nshots)", ext["fc"])
    b2 = box(ax, 17, 40, 13, 18, "1. Telemetry\nstate 10 Hz,\nevents 4 Hz", "#fff")
    b3 = box(ax, 34, 40, 13, 18, "2. Features\n22 per window,\nz-score, clip ±3", "#fff")
    b4 = box(ax, 51, 64, 13, 18, "3a. Archetype\n6 prototypes,\nsoftmax tau 4", "#fff")
    b5 = box(ax, 51, 18, 13, 18, "3b. Context\nEMA behaviour +\n6 battle values", "#fff")
    b6 = box(ax, 68, 40, 13, 18, "4. LinUCB\nselect plan,\nlog propensity", C["brain"])
    b7 = box(ax, 85, 40, 14, 18, "5. Orders\ntemplate 2 s,\nLLM 8 s", C["llm"])
    b8 = box(ax, 68, 5, 13, 16, "6. Reward\nband(advantage)\nupdate A, b", C["brain"])
    b9 = box(ax, 85, 72, 14, 14, "Bots (squad)\nexecute orders", ext["fc"])
    d = box(ax, 85, 8, 14, 9, "D1 brain.db\nwindows", C["data"], bold_first=False, fs=7.8)
    arrow(ax, mid(b1, "r"), mid(b2, "l"), "")
    arrow(ax, mid(b2, "r"), mid(b3, "l"), "samples")
    arrow(ax, mid(b3, "r"), mid(b4, "l"), "z", rad=-0.1)
    arrow(ax, mid(b3, "r"), mid(b5, "l"), "z", rad=0.1)
    arrow(ax, mid(b5, "r"), mid(b6, "l"), "x (29)", rad=0.1)
    arrow(ax, mid(b4, "r"), (68, 55), "label (explanation)", rad=-0.1, fs=6.6)
    arrow(ax, mid(b6, "r"), mid(b7, "l"), "plan")
    arrow(ax, mid(b7, "t"), mid(b9, "b"), "orders")
    arrow(ax, (90, 72), (16, 58.4), "the fight", rad=0.25, color="#78909c", ls="--", loff=(0, 17))
    arrow(ax, (24, 39.6), mid(b8, "l"), "damage dealt / taken", rad=0.2, fs=6.8, loff=(0, -9))
    arrow(ax, mid(b8, "t"), mid(b6, "b"), "r")
    arrow(ax, mid(b8, "r"), mid(d, "l"), "")
    save(fig, "fig_dfd", """
flowchart LR
  P[Player] --> T[1 Telemetry: state 10 Hz, events 4 Hz]
  T --> F[2 Features: 22, z-score]
  F --> A[3a Archetype: 6 prototypes]
  F --> X[3b Context x: EMA + 6 battle values + bias]
  X --> L[4 LinUCB: plan + propensity]
  A -.->|explanation| L
  L --> O[5 Orders: template 2 s, LLM 8 s]
  O --> B[Bots]
  B -.->|the fight| P
  T --> R[6 Reward: band of advantage]
  R --> L
  R --> D[(brain.db windows)]
""")


# ------------------------------------------------------------------ 8. campaign activity
def campaign():
    fig, ax = canvas(11, 6.2)
    n = [box(ax, 2, 80, 16, 10, "Menu: Commander\n(best level saved)", "#e3f2fd"),
         box(ax, 24, 80, 18, 10, "Start level L\nsquad = min(8, 4 + L/2)\nHP = 80 + 10(L-1)", "#fff", fs=7.8),
         box(ax, 48, 80, 18, 10, "Fight\n(brain plans, LLM orders,\nor offline: bots attack)", "#fff", fs=7.8),
         box(ax, 72, 80, 18, 10, "Round end\nall aliens down,\nplayer down or 3:00", "#fff", fs=7.8)]
    win = box(ax, 72, 56, 18, 10, "Won?", "#fff8e1", bold_first=False)
    nx = box(ax, 48, 28, 18, 12, "Next level\n(8 s or Enter)\nsave best level", "#e2f0d9", fs=7.8)
    again = box(ax, 76, 28, 18, 12, "Play again /\nBack to menu", "#fde2e4", fs=7.8)
    last = box(ax, 20, 28, 22, 12, "Level 10 won:\nPlay again (no wrap)", "#e2f0d9", fs=7.8)
    pause = box(ax, 48, 58, 18, 10, "Esc: pause\n(squad waits)", "#ededed", fs=7.8)
    for p, q in ((n[0], n[1]), (n[1], n[2]), (n[2], n[3])):
        arrow(ax, mid(p, "r"), mid(q, "l"))
    arrow(ax, mid(n[3], "b"), mid(win, "t"))
    arrow(ax, (73, 55.6), mid(nx, "t"), "yes, L < 10", lpos=0.45, loff=(3, 0))
    arrow(ax, (84, 55.6), mid(again, "t"), "no")
    arrow(ax, (72, 57), mid(last, "t"), "yes, L = 10", lpos=0.35, loff=(0, 0.5))
    arrow(ax, mid(nx, "l"), (31, 79.6), "L + 1", lpos=0.75, loff=(-3, 0))
    arrow(ax, mid(n[2], "b"), mid(pause, "t"), "", both=True)
    save(fig, "fig_campaign", """
flowchart LR
  M[Menu: Commander] --> S[Start level L: squad min 8, 4+L/2; HP 80+10(L-1)]
  S --> F[Fight]
  F <--> P[Esc: pause]
  F --> E[Round end]
  E --> W{Won?}
  W -->|yes, L<10| N[Next level, save best] --> S
  W -->|yes, L=10| R[Play again]
  W -->|no| A[Play again / Back to menu]
""")


# ------------------------------------------------------------------ 9. LAN deployment
def lan():
    fig, ax = canvas(11, 5.4)
    h = box(ax, 3, 30, 26, 40, "Host PC\nGodot (authoritative\nsimulation of all fighters\nand AIs)\n+ AI service (models)\n+ Colyseus relay :2567", C["client"])
    r = box(ax, 40, 40, 20, 22, "Room 'fight'\n(relay only, no game logic,\nno authentication)", C["net"])
    p1 = box(ax, 72, 64, 24, 18, "Player B PC\nGodot client: moves own\nfighter; sends position,\naim, shots ~30/s", C["client"])
    p2 = box(ax, 72, 22, 24, 18, "Player C PC\nGodot client", C["client"])
    arrow(ax, mid(h, "r"), mid(r, "l"), "snapshots 20 Hz", both=True)
    arrow(ax, (60.4, 56), mid(p1, "l"), "", both=True)
    arrow(ax, (60.4, 46), mid(p2, "l"), "", both=True)
    ax.text(50, 12, "Discovery: UDP probe on port 47811 (same network) or typed address; relay over WebSocket (TCP 2567).\n"
                    "Checked on one PC with two game instances: same score on host and joiner (42 s match).",
            ha="center", fontsize=8)
    save(fig, "fig_lan", """
flowchart LR
  H[Host PC: Godot authoritative + AI service + Colyseus :2567] <-->|snapshots 20 Hz| R[Room fight: relay only]
  R <-->|position, aim, shots ~30/s| B[Player B]
  R <--> C[Player C]
""")


# ------------------------------------------------------------------ 10. hybrid ladder
def hybrid_ladder():
    fig, ax = canvas(11.5, 4.6)
    s = [box(ax, 2, 40, 17, 22, "1. Live keys\nthe model's answer,\nstreamed; always\nwins", "#c8e6c9"),
         box(ax, 23, 40, 17, 22, "2. Own last move\nfor 0.4 s, if 2 m\nof room (glide)", "#f0f4c3"),
         box(ax, 44, 40, 17, 22, "3. Cached first\naction (kNN), only\nfor trusted\nsituation types", "#bbdefb"),
         box(ax, 65, 40, 15, 22, "4. Stand still\n(glide ends at 1 s)", "#eeeeee"),
         box(ax, 84, 40, 14, 22, "Never:\nthe playbook", "#ffcdd2")]
    for p, q in zip(s[:3], s[1:4]):
        arrow(ax, mid(p, "r"), mid(q, "l"), "")
    ax.text(21, 64, "out of keys →", ha="center", fontsize=7.2)
    arrow(ax, (52, 39.6), (10, 39.6), "any live key replaces it", rad=-0.35, fs=7.2, lpos=0.5, loff=(0, -10))
    ax.text(50, 10, "Requests: at once on events (enemy in view, damage, respawn); back-off after HTTP 429.  "
                    "Fairness for every source: 120-degree view, reaction floor ~0.22 s, aim-hint error.",
            ha="center", fontsize=7.8)
    save(fig, "fig_hybrid", """
stateDiagram-v2
  [*] --> Live
  Live --> Glide: out of keys
  Glide --> Cached: 0.4 s, type trusted
  Glide --> Idle: 1 s, nothing trusted
  Cached --> Live: live key arrives
  Glide --> Live: live key arrives
  Idle --> Live: live key arrives
""")


def hybrid_results():
    arms = ["Panel", "Kiro", "User", "User v2", "Hybrid"]
    live = [22, 17, 19, 20, 23]
    cache = [0, 0, 6, 8, 14]
    glide = [0, 23, 19, 21, 34]
    idle = [78, 59, 57, 52, 29]
    fig, ax = plt.subplots(figsize=(8, 3.8))
    bottom = [0] * 5
    for vals, lab, col in ((live, "model live", "#2e7d32"), (cache, "cache", "#1565c0"),
                           (glide, "glide (own last move)", "#9e9d24"), (idle, "idle", "#9e9e9e")):
        ax.bar(arms, vals, bottom=bottom, label=lab, color=col)
        bottom = [b + v for b, v in zip(bottom, vals)]
    ax.set_ylabel("% of game steps")
    ax.set_title("Who drove the fighter, Qwen2.5-3B at 14 requests/min (run r3, 3 seeds)")
    ax.legend(fontsize=8, loc="upper left", bbox_to_anchor=(1.0, 1.0))
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "fig_hybrid_results.png"), dpi=200)
    fig.savefig(os.path.join(OUT, "fig_hybrid_results.svg"))
    fig.savefig(os.path.join(OUT, "fig_hybrid_results.pdf"))
    plt.close(fig)


if __name__ == "__main__":
    for f in (architecture, use_cases, seq_commander, seq_hybrid, components, er, dfd, campaign, lan, hybrid_ladder,
              hybrid_results):
        f()
        print("drew", f.__name__)
