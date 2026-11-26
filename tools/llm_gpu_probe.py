# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-b631024d4950e9d4b190
"""Check that the model produces sensible text on GPU / CPU with different llama.cpp options.

    python -m tools.llm_gpu_probe                 # all variants, each in its own process
    python -m tools.llm_gpu_probe <variant>       # one variant
"""
import subprocess
import sys
import time

VARIANTS = {
    "gpu": {"n_gpu_layers": -1},
    "gpu_flash": {"n_gpu_layers": -1, "flash_attn": True},
    "cpu": {"n_gpu_layers": 0},
}
PROMPT = ("<|im_start|>system\nYou are a helpful assistant.<|im_end|>\n<|im_start|>user\n"
          "Name three colors, comma separated.<|im_end|>\n<|im_start|>assistant\n")


def run(variant: str) -> None:
    from brain.llm.engine import DEFAULT_MODELS, _add_cuda_dll_dirs
    _add_cuda_dll_dirs()
    import os
    import llama_cpp
    path = sys.argv[2] if len(sys.argv) > 2 else next(p for p in DEFAULT_MODELS if os.path.exists(p))
    t0 = time.perf_counter()
    llm = llama_cpp.Llama(model_path=path, n_ctx=1024, verbose=False, **VARIANTS[variant])
    load = time.perf_counter() - t0
    t0 = time.perf_counter()
    out = llm(PROMPT, max_tokens=24, temperature=0.0, stop=["<|im_end|>"])
    dt = time.perf_counter() - t0
    print(f"{variant}: load {load:.1f}s gen {dt:.2f}s tokens {out['usage']['completion_tokens']} "
          f"text={out['choices'][0]['text']!r}", flush=True)


def main():
    if len(sys.argv) > 1 and sys.argv[1] in VARIANTS:
        run(sys.argv[1])
        return
    for v in VARIANTS:
        p = subprocess.run([sys.executable, "-m", "tools.llm_gpu_probe", v] + sys.argv[1:], capture_output=True,
                           text=True, timeout=900)
        lines = (p.stdout + p.stderr).strip().splitlines()
        print(f"== {v} (exit {p.returncode}): " + (lines[-1][:300] if lines else ""))


if __name__ == "__main__":
    main()
