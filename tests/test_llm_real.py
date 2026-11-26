# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-abdc40c0acf158f4e371
"""Real-model test (slow). Runs only when RUN_LLM_TESTS=1 and a GGUF model is present.

    $env:RUN_LLM_TESTS=1; .\\.venv\\Scripts\\python.exe -m pytest -q tests\\test_llm_real.py
"""
import os

import pytest

from brain.llm.engine import DEFAULT_MODELS

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_LLM_TESTS") != "1" or not any(os.path.exists(p) for p in DEFAULT_MODELS),
    reason="set RUN_LLM_TESTS=1 and download a model to run the real LLM test")


def test_real_model_valid_rate_at_least_90_percent():
    from brain.llm.commander import SYSTEM_PROMPT, build_prompt, chatml, request_schema, validate_output
    from brain.llm.engine import LlamaEngine
    from tools.llm_bench import fixture_states
    engine = LlamaEngine()
    states = fixture_states(20, seed=11)
    ok = 0
    for ctx in states:
        raw = engine.generate(chatml(SYSTEM_PROMPT, build_prompt(ctx)), request_schema(ctx))
        ok += validate_output(raw, ctx).ok
    assert ok / len(states) >= 0.9, f"valid {ok}/{len(states)}"
