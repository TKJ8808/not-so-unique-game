# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-f4ed4a4495d8ef7191f0
"""Probe which grammar variant makes llama.cpp abort (each case runs in its own process).

    python -m tools.llm_grammar_probe            # runs all cases
    python -m tools.llm_grammar_probe <case>     # one case (used internally)
"""
import json
import subprocess
import sys

CASES = ["generic", "roster", "roster_ascii", "free"]


def run_case(case: str) -> None:
    from brain.llm.commander import SYSTEM_PROMPT, build_prompt, chatml, request_schema
    from brain.llm.engine import LlamaEngine
    from tools.llm_bench import fixture_states
    eng = LlamaEngine()
    states = fixture_states(6, seed=3)
    for i, ctx in enumerate(states):
        prompt = chatml(SYSTEM_PROMPT, build_prompt(ctx))
        if case == "generic":
            raw = eng.generate(prompt, None)
        elif case == "free":
            raw = eng.generate(prompt, None, grammar=False)
        else:
            schema = request_schema(ctx)
            if case == "roster_ascii":
                schema["properties"]["broadcast"] = {"type": "string", "pattern": "^[ -!#-\\[\\]-~]{0,90}$"}
            raw = eng.generate(prompt, schema)
        print(f"{case} state {i}: {raw[:160]!r}", flush=True)


def main():
    if len(sys.argv) > 1:
        run_case(sys.argv[1])
        return
    for case in CASES:
        p = subprocess.run([sys.executable, "-m", "tools.llm_grammar_probe", case], capture_output=True, text=True,
                           timeout=600)
        tail = (p.stdout + p.stderr).strip().splitlines()[-3:]
        print(f"== {case}: exit {p.returncode}")
        for ln in tail:
            print("   ", ln[:220])


if __name__ == "__main__":
    main()
