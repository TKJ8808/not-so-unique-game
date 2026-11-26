# Project Coding Guidelines

Follow these behavioral rules on every task in this repository so code stays minimal, clear, and easy to review.

## 1. Think Before Coding
- **State assumptions explicitly** before writing code. Do not guess silently.
- **Surface ambiguity and tradeoffs:** if a request has multiple interpretations or a simpler alternative exists, lay them out and ask before implementing.
- **Read first, edit second:** locate and read only the relevant functions/blocks before changing anything.
- **Graph context first:** before scanning many files, inspect `docs/PROJECT_GRAPH.md` or run `.\.venv\Scripts\python.exe -m tools.project_graph --focus <query> --budget 800` to fetch only the connected files and exact line ranges.

## 2. Simplicity First (No Excess Code)
- **Write the minimum code that solves the stated problem.** Nothing speculative, nothing "just in case."
- **No premature abstractions:** do not create helpers, base classes, wrappers, or config knobs for single-use logic. Only extract a helper when logic is genuinely duplicated or non-trivial.
- **No unrequested features or fallbacks:** do not add extra CLI flags, defensive layers for impossible states, or silent fallbacks that hide failures.
- **Litmus test:** if a senior engineer would ask *"why is all this here?"*, cut it down.

## 3. Surgical Changes
- **Touch only what the task requires.** Every changed line must trace directly to the user's request.
- **No drive-by edits:** do not reformat, rename, or "clean up" adjacent working code, docstrings, or existing authorship/signature headers.
- **Leave existing legacy/superseded code alone** (`legacy/pygame_v1/`, `client/`, `web/`) unless explicitly asked to modify or remove it.
- **Clean up only your own mess:** remove unused imports, variables, or dead code introduced by *your* edit; leave pre-existing dead code alone unless asked.

## 4. Goal-Driven Execution
- **Turn vague tasks into verifiable checks** (reproduce a bug, define expected output, or pick the exact check to run) before editing.
- **Verify after your final edit** using the lightest relevant check:
  - Godot scripts (`godot/`): `powershell -ExecutionPolicy Bypass -File godot\tools\check.ps1` (expect `COMPILE_OK`)
  - Python (`brain/`, `server/`, `sim/`, `client/`, `tests/`): `.venv\Scripts\python.exe -m pytest -q tests -p no:warnings` (or targeted test file)
  - Colyseus (`server/colyseus/`): `node --check server/colyseus/index.js`
- Report only outputs and checks you actually ran and observed.
