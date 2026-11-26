# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-cf6cb25dd9a21b9ba35a
"""LLM engines: llama.cpp (GPU when available) and a deterministic stub for tests."""
from __future__ import annotations

import atexit
import json
import logging
import os
import socket
import subprocess
import sys
import threading
import time
from collections import OrderedDict

from brain.llm.commander import OUTPUT_SCHEMA

log = logging.getLogger("brain.llm")
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_MODELS = [os.path.join(ROOT, "models", "qwen2.5-1.5b-instruct-q4_k_m.gguf"),
                  os.path.join(ROOT, "models", "qwen2.5-3b-instruct-q4_k_m.gguf")]
BACKENDS_DIR = os.path.join(ROOT, "data", "backends")


def _prepend_backend_path(backend: str | None = None) -> str | None:
    """If a per-backend llama_cpp folder exists under data/backends/<backend>/, put it first on sys.path."""
    if not os.path.isdir(BACKENDS_DIR):
        return None
    candidates = [backend] if backend else ["vulkan", "cuda", "metal", "rocm", "cpu"]
    for name in candidates:
        if not name:
            continue
        p = os.path.join(BACKENDS_DIR, name)
        if os.path.isdir(os.path.join(p, "llama_cpp")):
            if p not in sys.path:
                sys.path.insert(0, p)
            return name
    return None


def _hw_profile() -> dict:
    try:
        from client.model_catalog import hardware_profile
        return hardware_profile()
    except Exception:  # noqa: BLE001
        return {}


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


def chatml_messages(messages: list[dict]) -> str:
    """ChatML prompt for a list of chat turns, ending with the assistant's open turn."""
    body = "".join(f"<|im_start|>{m['role']}\n{m['content']}<|im_end|>\n" for m in messages)
    return body + "<|im_start|>assistant\n"


class LlamaEngine:
    """Thread-safe wrapper over llama_cpp.Llama with JSON-schema grammars.

    generate(prompt, schema) compiles (and caches) a grammar for the given schema; without a
    schema the generic OUTPUT_SCHEMA grammar is used.
    """

    def __init__(self, model_path: str | None = None, n_ctx: int = 4096, n_gpu_layers: int | None = None,
                 n_threads: int | None = None, temperature: float = 0.2, max_tokens: int = 256, seed: int = 1234,
                 flash_attn: bool | None = None):
        """flash_attn=True is required for Qwen2 on CUDA with llama-cpp-python 0.2.77: without it the
        fp16 attention overflows and the model emits garbage ('GGGG' / '!!!!'), which also trips
        llama.cpp's grammar assertion. See tools/llm_gpu_probe.py and docs/report/llm_bench.md."""
        prof = _hw_profile()
        _prepend_backend_path(prof.get("recommended_backend"))
        _add_cuda_dll_dirs()
        import llama_cpp
        from llama_cpp.llama_grammar import LlamaGrammar
        self._LlamaGrammar = LlamaGrammar
        path = model_path or next((p for p in DEFAULT_MODELS if os.path.exists(p)), None)
        if path is None or not os.path.exists(path):
            raise FileNotFoundError("no GGUF model found in models/")
        self.gpu = bool(llama_cpp.llama_supports_gpu_offload())
        threads = int(n_threads if n_threads is not None else prof.get("n_threads", 6))
        if n_gpu_layers is not None:
            ngl = int(n_gpu_layers) if self.gpu else 0
        elif self.gpu:
            try:
                from client.model_catalog import calc_gpu_layers, system
                ngl = calc_gpu_layers(os.path.getsize(path), system())
            except Exception:  # noqa: BLE001
                ngl = int(prof.get("n_gpu_layers", -1))
        else:
            ngl = 0
        fa = bool(prof.get("flash_attn", True) if flash_attn is None else flash_attn)
        self.n_threads = threads
        self.n_gpu_layers = ngl
        self.backend = prof.get("backend", "cuda" if self.gpu else "cpu")
        self.flash_attn = bool(fa and self.gpu)
        t0 = time.perf_counter()
        self.llm = llama_cpp.Llama(model_path=path, n_ctx=n_ctx, n_gpu_layers=self.n_gpu_layers,
                                   n_threads=self.n_threads, seed=seed, flash_attn=self.flash_attn, verbose=False)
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
        self._lock = threading.RLock()
        log.info("LLM loaded %s backend=%s gpu_offload=%s ngl=%d threads=%d in %.1fs",
                 self.model_name, self.backend, self.gpu, self.n_gpu_layers, self.n_threads, self.load_s)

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

    def stream(self, messages: list[dict], max_tokens: int = 32, grammar: str | None = None,
               stop: list[str] | None = None, temperature: float | None = None):
        """Yield the answer piece by piece as llama.cpp decodes it, so a caller can act on the first
        token before the rest exists. messages: chat turns (system, then user/assistant pairs: few-shot
        examples stay a fixed prefix, which llama.cpp keeps in its KV cache between calls). grammar: a
        GBNF grammar string. The engine lock is held until the generator ends or is closed."""
        g = self._gbnf(grammar) if grammar else None
        temp = self.temperature if temperature is None else temperature
        with self._lock:
            if self.prompt_format == "chatml":
                prompt = chatml_messages(messages)
                n_out = 0
                try:
                    self.last_usage = {"prompt_tokens": len(self.llm.tokenize(prompt.encode("utf-8"), special=True))}
                except Exception:  # noqa: BLE001 - token counts are only for the logs
                    self.last_usage = {}
                it = self.llm(prompt, max_tokens=max_tokens, temperature=temp, grammar=g,
                              stop=list(stop or []) + ["<|im_end|>"], stream=True)
                for ch in it:
                    piece = ch["choices"][0].get("text") or ""
                    if piece:
                        n_out += 1
                        self.last_usage["completion_tokens"] = n_out
                        yield piece
            else:
                it = self.llm.create_chat_completion(messages=messages, grammar=g, temperature=temp,
                                                     max_tokens=max_tokens, stop=stop, stream=True)
                for ch in it:
                    piece = (ch["choices"][0].get("delta") or {}).get("content") or ""
                    if piece:
                        yield piece

    def _gbnf(self, text: str):
        key = "gbnf:" + text
        g = self._grammars.get(key)
        if g is None:
            g = self._LlamaGrammar.from_string(text, verbose=False)
            self._grammars[key] = g
        return g

    def info(self) -> dict:
        return {"provider": "local", "model": self.model_name, "gpu_offload": self.gpu,
                "n_gpu_layers": self.n_gpu_layers, "n_threads": self.n_threads, "backend": self.backend,
                "flash_attn": self.flash_attn, "prompt_format": self.prompt_format, "structured": "grammar",
                "third_party": False, "temperature": self.temperature}


_managed_servers: list["LlamaServerEngine"] = []
_managed_lock = threading.Lock()


def close_managed_engines() -> None:
    with _managed_lock:
        items = list(_managed_servers)
        _managed_servers.clear()
    for eng in items:
        eng.close()


atexit.register(close_managed_engines)


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


class LlamaServerEngine:
    """Managed official llama.cpp llama-server subprocess (Vulkan / CUDA / Metal / CPU)."""

    provider = "local"

    def __init__(self, server_exe: str, model_path: str | None = None, n_ctx: int = 4096,
                 n_gpu_layers: int | None = None, n_threads: int | None = None,
                 temperature: float = 0.2, max_tokens: int = 256, flash_attn: bool | None = None):
        import httpx
        from brain.llm.providers import OpenAICompatEngine
        path = model_path or next((p for p in DEFAULT_MODELS if os.path.exists(p)), None)
        if path is None or not os.path.exists(path):
            raise FileNotFoundError("no GGUF model found in models/")
        prof = _hw_profile()
        self.model_path = path
        self.model_name = os.path.basename(path)
        self.backend = prof.get("backend", "cpu")
        self.gpu = self.backend != "cpu"
        if n_gpu_layers is not None:
            ngl = int(n_gpu_layers)
        elif self.gpu:
            try:
                from client.model_catalog import calc_gpu_layers, system
                ngl = calc_gpu_layers(os.path.getsize(path), system())
            except Exception:  # noqa: BLE001
                ngl = int(prof.get("n_gpu_layers", -1))
        else:
            ngl = 0
        self.n_gpu_layers = ngl
        self.n_threads = int(n_threads if n_threads is not None else prof.get("n_threads", 6))
        self.flash_attn = bool((prof.get("flash_attn", False) if flash_attn is None else flash_attn) and self.gpu)
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.last_usage: dict = {}
        self._lock = threading.RLock()
        self.port = _free_port()
        args = [server_exe, "-m", path, "--host", "127.0.0.1", "--port", str(self.port),
                "-c", str(n_ctx), "-ngl", str(99 if self.n_gpu_layers < 0 else self.n_gpu_layers),
                "-t", str(self.n_threads)]
        if self.flash_attn:
            args.extend(["-fa", "on"])
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        t0 = time.perf_counter()
        self._proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, creationflags=flags)
        base = f"http://127.0.0.1:{self.port}"
        self._http = httpx.Client(timeout=60.0)
        deadline = time.monotonic() + 45.0
        ready = False
        while time.monotonic() < deadline:
            if self._proc.poll() is not None:
                err = (self._proc.stderr.read() or b"").decode("utf-8", "ignore")[-240:]
                raise RuntimeError(f"llama-server exited ({self._proc.returncode}): {err}")
            try:
                r = self._http.get(f"{base}/health", timeout=1.0)
                if r.status_code == 200 and r.json().get("status") == "ok":
                    ready = True
                    break
            except Exception:  # noqa: BLE001
                pass
            time.sleep(0.2)
        if not ready:
            self.close()
            raise RuntimeError("llama-server did not become ready within 45 s")
        self.load_s = time.perf_counter() - t0
        self._compat = OpenAICompatEngine(f"{base}/v1", self.model_name, timeout_s=60.0,
                                          temperature=temperature, max_tokens=max_tokens, client=self._http)
        with _managed_lock:
            _managed_servers.append(self)
        log.info("llama-server loaded %s backend=%s ngl=%d threads=%d in %.1fs",
                 self.model_name, self.backend, self.n_gpu_layers, self.n_threads, self.load_s)

    def chat(self, system: str, user: str, schema: dict | None = None) -> str:
        with self._lock:
            out = self._compat.chat(system, user, schema)
            self.last_usage = dict(self._compat.last_usage)
            return out

    def stream(self, messages: list[dict], max_tokens: int = 32, grammar: str | None = None,
               stop: list[str] | None = None, temperature: float | None = None):
        temp = self.temperature if temperature is None else temperature
        body = {"model": self.model_name, "messages": messages, "max_tokens": max_tokens,
                "temperature": temp, "stream": True, "stream_options": {"include_usage": True}}
        if stop:
            body["stop"] = stop
        if grammar:
            body["grammar"] = grammar
        with self._lock:
            self.last_usage = {}
            with self._http.stream("POST", f"http://127.0.0.1:{self.port}/v1/chat/completions",
                                   json=body, timeout=60.0) as resp:
                resp.raise_for_status()
                for line in resp.iter_lines():
                    if not line.startswith("data:"):
                        continue
                    raw = line[5:].strip()
                    if raw == "[DONE]":
                        return
                    try:
                        obj = json.loads(raw)
                    except ValueError:
                        continue
                    if isinstance(obj.get("usage"), dict):
                        self.last_usage = dict(obj["usage"])
                    choices = obj.get("choices") or []
                    if choices:
                        piece = (choices[0].get("delta") or {}).get("content") or ""
                        if piece:
                            yield piece

    def close(self) -> None:
        p = getattr(self, "_proc", None)
        if p is not None and p.poll() is None:
            p.terminate()
            try:
                p.wait(timeout=3)
            except subprocess.TimeoutExpired:
                p.kill()
        if hasattr(self, "_http"):
            try:
                self._http.close()
            except Exception:  # noqa: BLE001
                pass

    def info(self) -> dict:
        return {"provider": "local-server", "model": self.model_name, "gpu_offload": self.gpu,
                "n_gpu_layers": self.n_gpu_layers, "n_threads": self.n_threads, "backend": self.backend,
                "flash_attn": self.flash_attn, "structured": "grammar", "third_party": False,
                "temperature": self.temperature}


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

    def stream(self, messages: list[dict], max_tokens: int = 32, grammar: str | None = None,
               stop: list[str] | None = None, temperature: float | None = None):
        """The scripted reply (reply(last user text) if callable), one character at a time."""
        self.calls += 1
        user = messages[-1]["content"] if messages else ""
        text = self.reply(user) if callable(self.reply) else (self.reply if self.reply is not None else "S\n")
        for ch in text:
            if self.delay:
                time.sleep(self.delay)
            yield ch

    def info(self) -> dict:
        return {"provider": "stub", "model": "stub", "gpu_offload": False, "third_party": False, "temperature": 0.0}
