# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-c4f3e836d2999b38ac26
# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
"""Token-frugal codebase dependency and symbol graph for AI coding assistants.

Parses Python (.py), GDScript (.gd), Colyseus JS (.js) and Godot shaders (.gdshader)
using stdlib only, builds cross-language dependency + IPC edges, writes a compact
repo overview (docs/PROJECT_GRAPH.md), and answers focused --focus queries within
a strict token budget so AIs load only the relevant subgraph instead of scanning files.

    python -m tools.project_graph --write
    python -m tools.project_graph --focus fighter_ai --depth 1 --budget 800
    python -m tools.project_graph --summary
"""
from __future__ import annotations

import argparse
import ast
import os
import re
from collections import deque

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DOC = os.path.join(ROOT, "docs", "PROJECT_GRAPH.md")
ACTIVE_GLOBS = ("brain", "server", "sim", "client", "godot/scripts", "godot/shaders", "tools")
SKIP_PARTS = {"__pycache__", "legacy", "web", "data", "models", ".venv", ".tools", ".godot", "addons",
              "node_modules", "experiments", "report"}
AUTOLOADS = {"Session": "godot/scripts/session.gd", "Lan": "godot/scripts/lan.gd", "Sfx": "godot/scripts/sfx.gd"}
ROUTE_PATHS = ("/local/fighter", "/v1/ws", "/v1/health", "/v1/consent", "/v1/data/delete", "/admin")
ACTIVE_SHARED_CLIENT = {
    "client/ai_profiles.py", "client/answer_cache.py", "client/key_pilot.py",
    "client/model_catalog.py", "client/pilot.py",
}

_GD_EXTENDS_RE = re.compile(r'^\s*extends\s+"res://([^"]+)"', re.M)
_GD_LOAD_RE = re.compile(r'(?:preload|load)\("res://([^"]+)"\)')
_GD_FUNC_RE = re.compile(r'^(?:static\s+)?func\s+([A-Za-z0-9_]+)\s*\(([^)]*)\)', re.M)
_GD_SIG_RE = re.compile(r'^\s*signal\s+([A-Za-z0-9_]+)', re.M)
_GD_CLASS_RE = re.compile(r'^\s*class_name\s+([A-Za-z0-9_]+)', re.M)
_ROUTE_RE = re.compile(r'(?:^|[\s"\'`(])(/(?:v1|local|admin)(?:/[A-Za-z0-9_{}-]+)*)')


def _iter_files(include_tests: bool = False) -> list[str]:
    roots = ACTIVE_GLOBS + (("tests",) if include_tests else ())
    out: list[str] = []
    for base in roots:
        full = os.path.join(ROOT, base)
        if not os.path.exists(full):
            continue
        for dp, ds, fs in os.walk(full):
            rel_dir = os.path.relpath(dp, ROOT).replace(os.sep, "/")
            ds[:] = sorted(d for d in ds if d not in SKIP_PARTS)
            for fn in sorted(fs):
                if fn.endswith((".py", ".gd", ".gdshader", ".js")):
                    rel = f"{rel_dir}/{fn}" if rel_dir != "." else fn
                    if rel.endswith("__init__.py") and os.path.getsize(os.path.join(dp, fn)) < 120:
                        continue
                    out.append(rel)
    return out


def _first_line(text: str | None) -> str:
    if not text:
        return ""
    for line in text.strip().splitlines():
        s = line.strip()
        if s:
            return s[:110]
    return ""


def _resolve_py_mod(mod: str, file_set: set[str]) -> str | None:
    parts = mod.split(".")
    cand = "/".join(parts) + ".py"
    if cand in file_set:
        return cand
    pkg = "/".join(parts) + "/__init__.py"
    if pkg in file_set:
        return pkg
    if len(parts) > 1:
        parent = "/".join(parts[:-1]) + ".py"
        if parent in file_set:
            return parent
    return None


def _parse_py(rel: str, src: str, file_set: set[str]) -> dict:
    tree = ast.parse(src)
    doc = _first_line(ast.get_docstring(tree))
    syms: list[dict] = []
    imports: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            methods = [f"{node.name}.{m.name}" for m in node.body
                       if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)) and not m.name.startswith("__")]
            syms.append({"name": node.name, "kind": "class", "l0": node.lineno, "l1": node.end_lineno or node.lineno,
                         "members": methods[:8]})
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if not node.name.startswith("__"):
                syms.append({"name": node.name, "kind": "fn", "l0": node.lineno, "l1": node.end_lineno or node.lineno})
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                tgt = _resolve_py_mod(alias.name, file_set)
                if tgt:
                    imports.add(tgt)
        elif isinstance(node, ast.ImportFrom) and node.module:
            tgt = _resolve_py_mod(node.module, file_set)
            if tgt:
                imports.add(tgt)
            for alias in node.names:
                sub = _resolve_py_mod(f"{node.module}.{alias.name}", file_set)
                if sub:
                    imports.add(sub)
    routes = sorted({m.group(1) for m in _ROUTE_RE.finditer(src)})
    return {"path": rel, "lang": "py", "lines": src.count("\n") + 1, "doc": doc,
            "symbols": syms, "imports": sorted(imports), "routes": routes}


def _parse_gd(rel: str, src: str, file_set: set[str]) -> dict:
    lines = src.splitlines()
    doc_parts: list[str] = []
    for ln in lines[:12]:
        s = ln.strip()
        if s.startswith("##"):
            doc_parts.append(s.lstrip("#").strip())
        elif doc_parts:
            break
    doc = _first_line(" ".join(doc_parts))
    deps: set[str] = set()
    for m in _GD_EXTENDS_RE.finditer(src):
        cand = "godot/" + m.group(1)
        if cand in file_set:
            deps.add(cand)
    for m in _GD_LOAD_RE.finditer(src):
        cand = "godot/" + m.group(1)
        if cand in file_set:
            deps.add(cand)
    for auto, tgt in AUTOLOADS.items():
        if tgt != rel and tgt in file_set and f"{auto}." in src:
            deps.add(tgt)
    matches = list(_GD_FUNC_RE.finditer(src))
    syms: list[dict] = []
    for m in _GD_CLASS_RE.finditer(src):
        ln = src.count("\n", 0, m.start()) + 1
        syms.append({"name": m.group(1), "kind": "class", "l0": ln, "l1": ln})
    for m in _GD_SIG_RE.finditer(src):
        ln = src.count("\n", 0, m.start()) + 1
        syms.append({"name": f"signal:{m.group(1)}", "kind": "signal", "l0": ln, "l1": ln})
    for i, m in enumerate(matches):
        l0 = src.count("\n", 0, m.start()) + 1
        l1 = (src.count("\n", 0, matches[i + 1].start()) if i + 1 < len(matches) else len(lines))
        syms.append({"name": m.group(1), "kind": "fn", "l0": l0, "l1": max(l0, l1)})
    routes = sorted({m.group(1) for m in _ROUTE_RE.finditer(src)})
    return {"path": rel, "lang": "gd", "lines": len(lines), "doc": doc,
            "symbols": syms, "imports": sorted(deps), "routes": routes}


def _parse_other(rel: str, src: str) -> dict:
    ext = os.path.splitext(rel)[1].lstrip(".")
    routes = sorted({m.group(1) for m in _ROUTE_RE.finditer(src)})
    doc = ""
    for ln in src.splitlines()[:10]:
        s = ln.strip().lstrip("/# ").strip()
        if s and not s.startswith(("Elder Mind", "Original work", "shader_type")):
            doc = s[:110]
            break
    return {"path": rel, "lang": ext, "lines": src.count("\n") + 1, "doc": doc,
            "symbols": [], "imports": [], "routes": routes}


def build_graph(include_tests: bool = False) -> dict:
    """Parse active source files and construct directed + IPC dependency graph."""
    rels = _iter_files(include_tests=include_tests)
    file_set = set(rels)
    nodes: dict[str, dict] = {}
    for rel in rels:
        with open(os.path.join(ROOT, rel), "r", encoding="utf-8", errors="replace") as fh:
            src = fh.read()
        if rel.endswith(".py"):
            nodes[rel] = _parse_py(rel, src, file_set)
        elif rel.endswith(".gd"):
            nodes[rel] = _parse_gd(rel, src, file_set)
        else:
            nodes[rel] = _parse_other(rel, src)

    # Infer cross-language HTTP/WS bridges cleanly via route endpoints + known port handlers.
    route_owners = {r: set() for r in ROUTE_PATHS}
    for rel, n in nodes.items():
        if rel.startswith("server/"):
            for r in n["routes"]:
                if r in route_owners:
                    route_owners[r].add(rel)
    if "server/local_fighters.py" in nodes:
        route_owners["/local/fighter"].add("server/local_fighters.py")

    out_edges: dict[str, list[str]] = {r: list(n["imports"]) for r, n in nodes.items()}
    in_edges: dict[str, list[str]] = {r: [] for r in nodes}
    for rel, n in nodes.items():
        if rel == "tools/project_graph.py":
            continue
        for r in n["routes"]:
            for owner in sorted(route_owners.get(r, ())):
                if owner != rel and owner not in out_edges[rel]:
                    out_edges[rel].append(owner)
        if "lan.gd" in rel and "server/colyseus/index.js" in nodes:
            out_edges[rel].append("server/colyseus/index.js")
        out_edges[rel] = sorted(set(out_edges[rel]) - {rel})
    for src, targets in out_edges.items():
        for tgt in targets:
            if tgt in in_edges:
                in_edges[tgt].append(src)
    for tgt in in_edges:
        in_edges[tgt].sort()
    return {"nodes": nodes, "out": out_edges, "in": in_edges}


def _short_syms(node: dict, limit: int = 8) -> str:
    parts = []
    for s in node["symbols"][:limit]:
        parts.append(f"{s['name']}(L{s['l0']}-{s['l1']})" if s["l1"] > s["l0"] else f"{s['name']}(L{s['l0']})")
    if len(node["symbols"]) > limit:
        parts.append(f"+{len(node['symbols']) - limit}")
    return ", ".join(parts)


def summary_markdown(g: dict) -> str:
    """Render compact whole-project architecture & dependency map (~1.5-2.5k tokens)."""
    nodes, out_e, in_e = g["nodes"], g["out"], g["in"]
    groups = [
        ("Godot Gameplay, Menu & UI", lambda p: p.startswith("godot/scripts/") and any(k in p for k in ("menu", "arena", "main", "hud", "session", "lan", "ui_", "sfx", "intro"))),
        ("Godot 3D World, Visuals & AI", lambda p: p.startswith("godot/scripts/") and not any(k in p for k in ("menu", "arena", "main", "hud", "session", "lan", "ui_", "sfx", "intro"))),
        ("Server & LAN (server/)", lambda p: p.startswith("server/")),
        ("RL Brain & LLMs (brain/)", lambda p: p.startswith("brain/")),
        ("Shared Pilot, Cache & Profiles", lambda p: p in ACTIVE_SHARED_CLIENT),
    ]
    lines = [
        "# Elder Mind Codebase Graph",
        "",
        "Compact index for AI assistants (`python -m tools.project_graph --focus <name> --depth 1 --budget 800`).",
        "",
        "## Cross-Language IPC Bridges",
        "- `godot/scripts/fighter_link.gd` + `arena.gd` <-> `server/local_fighters.py` (`WS /local/fighter`)",
        "- `godot/scripts/brain_link.gd` <-> `server/app.py` (`WS /v1/ws`)",
        "- `godot/scripts/session.gd` <-> `server/app.py` & `server/local_api.py` (`HTTP 127.0.0.1:8000`)",
        "- `godot/scripts/lan.gd` <-> `server/colyseus/index.js` (`WS 2567`)",
        "",
    ]
    used: set[str] = set()
    for title, pred in groups:
        chunk = [p for p in sorted(nodes) if p not in used and pred(p)]
        if not chunk:
            continue
        used.update(chunk)
        lines.append(f"## {title}")
        for p in chunk:
            n = nodes[p]
            doc = (n["doc"][:38].rstrip() + "..") if len(n["doc"]) > 40 else n["doc"]
            top_syms = ", ".join(s["name"] for s in n["symbols"][:3] if not s["name"].startswith("_")) if (len(in_e[p]) >= 3 or len(n["symbols"]) <= 6) else ""
            dep = ", ".join(os.path.basename(d) for d in out_e[p][:3])
            if len(out_e[p]) > 3:
                dep += f" +{len(out_e[p]) - 3}"
            line = f"- `{p}` ({n['lines']}L)"
            if doc:
                line += f": {doc}"
            if top_syms:
                line += f" | `{top_syms}`"
            if dep:
                line += f" -> {dep}"
            lines.append(line)
        lines.append("")
    other_groups = [
        ("Shaders", [p for p in sorted(nodes) if p not in used and p.startswith("godot/shaders/")]),
        ("Simulator (`sim/`)", [p for p in sorted(nodes) if p not in used and p.startswith("sim/")]),
        ("Legacy Pygame UI (`client/`)", [p for p in sorted(nodes) if p not in used and p.startswith("client/")]),
        ("CLI & Tools (`tools/`)", [p for p in sorted(nodes) if p not in used and p.startswith("tools/")]),
    ]
    lines.append("## Other Modules (use `--focus <name>` for symbols & edges)")
    for label, paths in other_groups:
        if paths:
            lines.append(f"- **{label}:** " + ", ".join(f"`{os.path.basename(p)}`" for p in paths))
    lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def focus_query(g: dict, query: str, depth: int = 1, budget_tokens: int = 900) -> str:
    """Return a BFS dependency subgraph matching query, capped strictly to budget_tokens."""
    nodes, out_e, in_e = g["nodes"], g["out"], g["in"]
    q = query.strip().lower()
    scored: list[tuple[int, str]] = []
    for p, n in nodes.items():
        score = 0
        if q in p.lower():
            score += 6 if p.lower().endswith(q) or os.path.splitext(os.path.basename(p))[0].lower() == q else 4
        if q in n["doc"].lower() or any(q in r.lower() for r in n["routes"]):
            score += 2
        if any(q in s["name"].lower() for s in n["symbols"]):
            score += 3
        if score:
            scored.append((-score, p))
    scored.sort()
    seeds = [p for _, p in scored[:4]]
    if not seeds:
        return f"No match for {query!r}. Run `python -m tools.project_graph --summary` to list modules."

    dist: dict[str, int] = {}
    dq: deque[tuple[str, int]] = deque((s, 0) for s in seeds)
    order: list[str] = []
    while dq:
        cur, d = dq.popleft()
        if cur in dist:
            continue
        dist[cur] = d
        order.append(cur)
        if d < depth:
            for nb in out_e[cur] + in_e[cur]:
                if nb not in dist:
                    dq.append((nb, d + 1))

    char_budget = max(200, budget_tokens * 4)
    header = f"# Focus: {query} (depth={depth}, seeds={len(seeds)}, nodes={len(order)})\n"
    blocks = [header]
    used = len(header)
    shown = 0
    for p in order:
        n = nodes[p]
        sym_txt = _short_syms(n, limit=10 if dist[p] == 0 else 5)
        chunk = [f"## `{p}` ({n['lines']}L, hop={dist[p]})"]
        if n["doc"]:
            chunk.append(f"  doc: {n['doc']}")
        if out_e[p]:
            chunk.append("  -> " + ", ".join(out_e[p][:10]))
        if in_e[p]:
            chunk.append("  <- " + ", ".join(in_e[p][:10]))
        if sym_txt:
            chunk.append(f"  syms: {sym_txt}")
        block = "\n".join(chunk) + "\n"
        if used + len(block) > char_budget and shown > 0:
            rem = len(order) - shown
            tail = f"...({rem} more neighbor nodes omitted to stay within ~{budget_tokens} tokens)"
            if used + len(tail) <= char_budget:
                blocks.append(tail)
            break
        blocks.append(block)
        used += len(block)
        shown += 1
    return "\n".join(blocks).rstrip()


def main() -> None:
    ap = argparse.ArgumentParser(description="Build or query the Elder Mind codebase dependency graph.")
    ap.add_argument("--write", action="store_true", help="Write compact docs/PROJECT_GRAPH.md")
    ap.add_argument("--summary", action="store_true", help="Print the compact whole-repo graph summary")
    ap.add_argument("--focus", default="", help="Focus query (filename, module, route, or symbol)")
    ap.add_argument("--depth", type=int, default=1, help="Graph neighborhood hop depth")
    ap.add_argument("--budget", type=int, default=900, help="Approximate output token budget")
    ap.add_argument("--tests", action="store_true", help="Also include tests/ in the graph")
    a = ap.parse_args()

    g = build_graph(include_tests=a.tests)
    if a.write:
        txt = summary_markdown(g)
        os.makedirs(os.path.dirname(DEFAULT_DOC), exist_ok=True)
        with open(DEFAULT_DOC, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(txt)
        print(f"wrote {os.path.relpath(DEFAULT_DOC, ROOT)} ({len(g['nodes'])} nodes, ~{len(txt) // 4} tokens)")
    if a.focus:
        print(focus_query(g, a.focus, depth=max(0, a.depth), budget_tokens=max(100, a.budget)))
    elif a.summary or not a.write:
        print(summary_markdown(g))


if __name__ == "__main__":
    main()
