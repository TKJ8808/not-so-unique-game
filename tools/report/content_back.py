# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-90ceeeb844dc84d6ba57
"""References and appendices."""
from __future__ import annotations


def back(r):
    r.references()
    r.appendix(0, "Protocol and Endpoint Reference")
    r.p("Chapter 4 summarises the protocols (Tables {tab:protov1} and {tab:protofighter}), and Section 5.3 the routes "
        "(Table {tab:routes}). This appendix lists the limits enforced on them.")
    r.table("limits", "Protocol limits.", ["Item", "Limit"],
            [["Messages per socket", "token bucket, 20 per second, burst 40 (simulator role: 5,000 per second)"],
             ["Message size", "64 KB"],
             ["Invalid messages", "more than 50 closes the socket (code 1008)"], ["match_start cover points", "at most 4,000"],
             ["Contested zones", "at most 64"], ["Event buffer (client)", "400 events, sent every 0.25 s"],
             ["Consent tokens", "HMAC-SHA256, 30 days, 10 per IP per hour"],
             ["Fighter situation text", "4,000 characters (keys), 6,000 (tactics report)"],
             ["Bots in a match_start roster", "at most 16"], ["LLM scheduler", "latest request per match only, dropped after 8 s, 4 active"]],
            widths=[2.4, 3.9], fs=10)
    r.appendix(1, "Test Inventory and Commands")
    r.code("""# Python tests: 118 passed, 1 skipped
.venv\\Scripts\\python.exe -m pytest -q
# Godot compile check: COMPILE_OK
powershell -ExecutionPolicy Bypass -File godot\\tools\\check.ps1
# Commander exit test: 13 PASS lines, COMMANDER_EXIT_OK
.tools\\godot\\Godot_v4.7.2-stable_win64_console.exe --path godot --headless `
    --script res://tools/test_commander_exit.gd
# Authorship: 286/286 files signed
.venv\\Scripts\\python.exe -m tools.authorship verify""")
    r.p("Table {tab:tests} lists the Python test files.")
    r.appendix(2, "Database Schema")
    r.code("""CREATE TABLE players (anon_id TEXT PRIMARY KEY, consent_version TEXT NOT NULL, created_at REAL NOT NULL);
CREATE TABLE sessions (token_hash TEXT PRIMARY KEY, anon_id TEXT NOT NULL, created_at REAL NOT NULL,
    ip_hash TEXT);
CREATE TABLE matches (id TEXT PRIMARY KEY, anon_id TEXT, role TEXT NOT NULL, started REAL NOT NULL,
    ended REAL, outcome TEXT, policy_version_start INTEGER, policy_version_end INTEGER, schema_version INTEGER,
    level INTEGER, client_version TEXT);
CREATE TABLE windows (match_id TEXT NOT NULL, window INTEGER NOT NULL, anon_id TEXT, t0 REAL, t1 REAL,
    plan TEXT, propensity REAL, probs_json TEXT, x_json TEXT, archetype_pred TEXT, advantage REAL, reward REAL,
    idle INTEGER, in_band INTEGER, counter_eff REAL, order_source TEXT, used_for_update INTEGER,
    plausible INTEGER, policy_version INTEGER, schema_version INTEGER, features_json TEXT,
    PRIMARY KEY (match_id, window));
CREATE TABLE event_batches (match_id TEXT NOT NULL, window INTEGER NOT NULL, anon_id TEXT,
    n_events INTEGER, blob BLOB);
CREATE INDEX idx_windows_anon ON windows(anon_id);
CREATE INDEX idx_matches_anon ON matches(anon_id);""")
    r.p("Source: `server/storage.py`. Every query is parameterised.", style="Source Note")
    r.appendix(3, "Configuration and Run Instructions")
    r.numbered(["Install Python 3.11 and create the environment: `python -m venv .venv`, then "
                "`.venv\\Scripts\\pip install -r requirements.txt`. For GPU inference, install the CUDA build of "
                "llama-cpp-python 0.2.77.",
                "Put Godot 4.7.2 in `.tools\\godot\\`, and GGUF models in `models\\` (or use the in-game catalog).",
                "For LAN play: `cd server\\colyseus`, `npm install`, `node index.js` (Node 20 or later; listens on port 2567).",
                "Start the game with the AI service: `powershell -ExecutionPolicy Bypass -File godot\\play.ps1`. Add "
                "`-Offline` to play without it.",
                "AI service only: `.venv\\Scripts\\python.exe -m uvicorn server.app:app --host 127.0.0.1 --port 8000`. "
                "The dashboard is at `http://127.0.0.1:8000/admin`, and the admin key is in `data\\admin.key`.",
                "Reproduce the experiments: `python -m sim.run` and `python -m tools.experiments.report` (simulation); "
                "`python -m tools.experiments.arch_compare --model local:<file>.gguf` and "
                "`python -m tools.experiments.arch_report --run <run>` (latency architectures).",
                "Rebuild this report from its LaTeX sources in `docs\\project_report\\latex\\`: "
                "`powershell -ExecutionPolicy Bypass -File docs\\project_report\\latex\\build.ps1` (XeLaTeX and "
                "BibTeX through Tectonic). Team and university details are set once in `config.tex`."])
    r.appendix(4, "User Manual")
    r.table("controls", "Controls.", ["Action", "Key"],
            [["Move / aim / shoot", "W A S D / mouse / left click"], ["Scope (4x)", "hold right mouse button"],
             ["Jump / sprint / crouch", "Space / Shift / C"], ["Parry (blocks bullets from the front for 0.3 s)", "K"],
             ["Reload / switch camera", "R / V"], ["Pause / full screen", "Esc / F11"],
             ["Watch mode", "Tab: follow the next fighter; O: overview"]], widths=[3.4, 2.9], fs=10)
    r.bullets(["**Duel 1 vs 1:** choose an opponent under Change, then the rules. Under \"How AIs with a model play\", "
               "choose Calls tactics, Presses every key, or Hybrid.",
               "**Commander:** a ten-level campaign against an AI-led squad. The next level unlocks when you win.",
               "**Free-for-all, Teams, AI vs AI:** set the number of AIs and pick each one.",
               "**AI models:** add a model file, a local server, or a cloud model with your own API key. Use Test to "
               "check an AI before playing.",
               "**Multiplayer fight:** Host a fight, or Look for fights on the network, or type a PC's address."])
    r.appendix(5, "Discrepancies Between Documentation and Code")
    r.table("discrepancies", "Discrepancies found while writing this report (the code was taken as correct).",
            ["Item", "Documentation", "Code"],
            [["Reward formula", "`brain/reward.py` docstring shows the v1 damage share", "HP-race advantage (Equation {eq:adv})"],
             ["Aim pitch", "pitch sent in state", "always sent as 0"],
             ["Retrieval modules", "`rag_retriever.py`, `context_builder.py`", "not used by the current system"],
             ["Contested zones", "part of match_start", "the Godot client does not generate them"],
             ["Key-mode fallback", "an older Godot README said the playbook takes over", "Godot keeps the model's own "
              "last move, then stands still (fixed in the README)"],
             ["Export", "build instructions", "no `export_presets.cfg` in the repository"],
             ["Consent", "consent screen described", "the Godot client has none, so anon_id is NULL"]],
            widths=[1.4, 2.4, 2.5], fs=9.5)
    r.appendix(6, "Authorship Verification")
    r.p("Every source file starts with:")
    r.code("""# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-<20 hex>""")
    r.p("The signature is HMAC-SHA256(key, \"Tarun Kumar Jain|EM3|<file path>\"), cut to "
        "20 hex digits. Only the holder of the secret key can produce or check it. "
        "`python -m tools.authorship verify` re-computes every signature. The key's "
        "public fingerprint, committed in `AUTHORS.md`, is `5dc7333a83364dfc76361170fbbc7bed`. The AI service "
        "reports the project fingerprint EM3-79701483BADA1778 on `/v1/health`. Earlier headers "
        "(EM1/EM2) were replaced by the same tool.", left=True)
