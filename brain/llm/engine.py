"""LLM engines: llama.cpp (GPU when available) and a deterministic stub for tests."""
from __future__ import annotations

import json
import logging
import os
import threading
import time
from collections import OrderedDict

from brain.llm.commander import OUTPUT_SCHEMA

log = logging.getLogger("brain.llm")
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_MODELS = [os.path.join(ROOT, "models", "qwen2.5-1.5b-instruct-q4_k_m.gguf"),
                  os.path.join(ROOT, "models", "qwen2.5-3b-instruct-q4_k_m.gguf")]


def _add_cuda_dll_dirs() -> None:
    """Make pip-installed NVIDIA runtime DLLs visible to llama.dll on Windows."""
    if os.name != "nt":
        return
    import site
    for base in site.getsitepackages():
        for sub in ("nvidia\\cuda_runtime\\bin", "nvidia\\cublas\\bin"):
            p = os.path.join(base, sub)
            if os.path.isdir(p):
                try:
                    os.add_dll_directory(p)
                    os.environ["PATH"] = p + os.pathsep + os.environ.get("PATH", "")
                except OSError:
                    pass


class LlamaEngine:
    """Thread-safe wrapper over llama_cpp.Llama with JSON-schema grammars.

    generate(prompt, schema) compiles (and caches) a grammar for the given schema; without a
    schema the generic OUTPUT_SCHEMA grammar is used.
    """

    def __init__(self, model_path: str | None = None, n_ctx: int = 2048, n_gpu_layers: int = -1,
                 n_threads: int = 6, temperature: float = 0.2, max_tokens: int = 256, seed: int = 1234,
                 flash_attn: bool = True):
        """flash_attn=True is required for Qwen2 on CUDA with llama-cpp-python 0.2.77: without it the
        fp16 attention overflows and the model emits garbage ('GGGG' / '!!!!'), which also trips
        llama.cpp's grammar assertion. See tools/llm_gpu_probe.py and docs/report/llm_bench.md."""
        _add_cuda_dll_dirs()
        import llama_cpp
        from llama_cpp.llama_grammar import LlamaGrammar
        self._LlamaGrammar = LlamaGrammar
        path = model_path or next((p for p in DEFAULT_MODELS if os.path.exists(p)), None)
        if path is None or not os.path.exists(path):
            raise FileNotFoundError("no GGUF model found in models/")
        self.gpu = bool(llama_cpp.llama_supports_gpu_offload())
        self.flash_attn = bool(flash_attn and self.gpu)
        t0 = time.perf_counter()
        self.llm = llama_cpp.Llama(model_path=path, n_ctx=n_ctx, n_gpu_layers=n_gpu_layers if self.gpu else 0,
                                   n_threads=n_threads, seed=seed, flash_attn=self.flash_attn, verbose=False)
        self.load_s = time.perf_counter() - t0
        self._grammars: "OrderedDict[str, object]" = OrderedDict()
        self.default_grammar = self._grammar(OUTPUT_SCHEMA)
        self.model_path = path
        self.model_name = os.path.basename(path)
        # Qwen models use the ChatML prompt the grammar was measured with (60/60 valid); any
        # other GGUF uses the chat template stored in the file (llama.cpp reads it).
        self.prompt_format = "chatml" if "qwen" in self.model_name.lower() else "template"
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.last_usage: dict = {}
        self._lock = threading.Lock()
        log.info("LLM loaded %s gpu_offload=%s in %.1fs", self.model_name, self.gpu, self.load_s)

    def _grammar(self, schema: dict):
        key = json.dumps(schema, sort_keys=True)
        g = self._grammars.get(key)
        if g is None:
            g = self._LlamaGrammar.from_json_schema(key, verbose=False)
            self._grammars[key] = g
            if len(self._grammars) > 64:
                self._grammars.popitem(last=False)
        else:
            self._grammars.move_to_end(key)
        return g

    def generate(self, prompt: str, schema: dict | None = None, grammar: bool = True) -> str:
        """grammar=False decodes freely (used only to measure what the grammar buys)."""
        with self._lock:
            g = None
            if grammar:
                g = self._grammar(schema) if schema is not None else self.default_grammar
            out = self.llm(prompt, max_tokens=self.max_tokens, temperature=self.temperature,
                           grammar=g, stop=["<|im_end|>"])
            self.last_usage = dict(out.get("usage") or {})
        return out["choices"][0]["text"]

    def chat(self, system: str, user: str, schema: dict | None = None) -> str:
        """Provider-neutral entry point used by the scheduler (same as the remote engines)."""
        if self.prompt_format == "chatml":
            from brain.llm.commander import chatml
            return self.generate(chatml(system, user), schema)
        with self._lock:
            g = self._grammar(schema) if schema is not None else self.default_grammar
            out = self.llm.create_chat_completion(
                messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                grammar=g, temperature=self.temperature, max_tokens=self.max_tokens)
            self.last_usage = dict(out.get("usage") or {})
        return out["choices"][0]["message"]["content"] or ""

    def info(self) -> dict:
        return {"provider": "local", "model": self.model_name, "gpu_offload": self.gpu,
                "flash_attn": self.flash_attn, "prompt_format": self.prompt_format, "structured": "grammar",
                "third_party": False, "temperature": self.temperature}


class StubEngine:
    """Deterministic engine for tests: returns template-consistent JSON (or a scripted reply)."""

    def __init__(self, reply=None, delay: float = 0.0):
        self.reply = reply
        self.delay = delay
        self.calls = 0
        self.gpu = False
        self.model_name = "stub"

    def generate(self, prompt: str, schema: dict | None = None, grammar: bool = True) -> str:
        self.calls += 1
        self.last_schema = schema
        if self.delay:
            time.sleep(self.delay)
        if callable(self.reply):
            return self.reply(prompt)
        if self.reply is not None:
            return self.reply
        orders = []
        for line in prompt.splitlines():
            line = line.strip()
            if line.startswith("bot_id="):
                parts = dict(p.split("=", 1) for p in line.split() if "=" in p)
                orders.append({"bot_id": parts["bot_id"], "action": parts["default"], "target": "plan"})
        return json.dumps({"orders": orders, "broadcast": "Moving in."})

    def chat(self, system: str, user: str, schema: dict | None = None) -> str:
        return self.generate(user, schema)

    def info(self) -> dict:
        return {"provider": "stub", "model": "stub", "gpu_offload": False, "third_party": False, "temperature": 0.0}
