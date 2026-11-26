# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-63484b9c697fc2a1710e
# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
"""Tests for the token-frugal codebase dependency graph (tools/project_graph.py)."""
from tools import project_graph


def test_graph_captures_python_gdscript_and_ipc_edges():
    g = project_graph.build_graph()
    assert "godot/scripts/fighter_ai.gd" in g["nodes"]
    assert "server/local_fighters.py" in g["nodes"]
    assert "brain/llm/engine.py" in g["nodes"]
    assert "server/local_fighters.py" in g["out"]["godot/scripts/fighter_link.gd"]
    assert "godot/scripts/fighter_ai.gd" in g["out"]["godot/scripts/arena.gd"]
    assert "godot/scripts/session.gd" in g["out"]["godot/scripts/menu.gd"]


def test_focus_query_respects_token_budget_and_finds_neighbors():
    g = project_graph.build_graph()
    out = project_graph.focus_query(g, "answer_base", depth=1, budget_tokens=300)
    assert "server/answer_base.py" in out
    assert "client/answer_cache.py" in out
    assert len(out) <= 300 * 4 + 80


def test_summary_markdown_stays_compact():
    g = project_graph.build_graph()
    md = project_graph.summary_markdown(g)
    assert "Cross-Language IPC Bridges" in md
    assert len(md) // 4 < 3500
