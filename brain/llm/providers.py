"""Bring your own model: remote LLM engines with the same interface as LlamaEngine.

Every engine implements
    chat(system: str, user: str, schema: dict | None) -> str     # JSON text of the orders
    info() -> dict
so the scheduler does not care where the model runs. Engines here:

- OpenAICompatEngine: any server that speaks the OpenAI chat-completions API. That covers
  OpenAI, Google Gemini (OpenAI-compatible endpoint), Groq, OpenRouter, Together, DeepSeek,
  Mistral, xAI, and local servers such as Ollama, LM Studio, the llama.cpp server and vLLM.
- AnthropicEngine: the Anthropic Messages API, with the order schema as a forced tool call.

Structured output: remote engines get a portable version of the per-request schema (no
tuple validation or string-length keywords, which several providers reject) and climb down a
ladder when a server refuses a mode: strict JSON schema -> non-strict JSON schema -> JSON
object mode -> prompt only. Whatever comes back is still validated by
brain/llm/commander.py::validate_output, so a weaker mode costs validity, never safety.

API keys come from an explicit argument, an environment variable, or data/llm_api_key. They
are sent only in request headers and never logged or included in error messages.
"""
from __future__ import annotations

import copy
import json
import logging
import os
import re
import threading
import time
from urllib.parse import urlparse

log = logging.getLogger("brain.llm")
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
KEY_FILE = os.path.join(ROOT, "data", "llm_api_key")

# name -> provider kind, base URL, environment variable for the key
PRESETS: dict[str, dict] = {
    "openai": {"kind": "openai", "base_url": "https://api.openai.com/v1", "key_env": "OPENAI_API_KEY"},
    "gemini": {"kind": "openai", "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
               "key_env": "GEMINI_API_KEY"},
    "groq": {"kind": "openai", "base_url": "https://api.groq.com/openai/v1", "key_env": "GROQ_API_KEY"},
    "openrouter": {"kind": "openai", "base_url": "https://openrouter.ai/api/v1", "key_env": "OPENROUTER_API_KEY"},
    "together": {"kind": "openai", "base_url": "https://api.together.xyz/v1", "key_env": "TOGETHER_API_KEY"},
    "deepseek": {"kind": "openai", "base_url": "https://api.deepseek.com/v1", "key_env": "DEEPSEEK_API_KEY"},
    "mistral": {"kind": "openai", "base_url": "https://api.mistral.ai/v1", "key_env": "MISTRAL_API_KEY"},
    "xai": {"kind": "openai", "base_url": "https://api.x.ai/v1", "key_env": "XAI_API_KEY"},
    "anthropic": {"kind": "anthropic", "base_url": "https://api.anthropic.com", "key_env": "ANTHROPIC_API_KEY"},
    # local servers (no key needed)
    "ollama": {"kind": "openai", "base_url": "http://127.0.0.1:11434/v1", "key_env": None},
    "lmstudio": {"kind": "openai", "base_url": "http://127.0.0.1:1234/v1", "key_env": None},
    "llamacpp": {"kind": "openai", "base_url": "http://127.0.0.1:8080/v1", "key_env": None},
    "vllm": {"kind": "openai", "base_url": "http://127.0.0.1:8001/v1", "key_env": None},
}
LADDER = ["json_schema_strict", "json_schema", "json_object", "none"]
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


class ProviderError(RuntimeError):
    """A provider refused or failed a request. The message never contains credentials."""


# ------------------------------------------------------------------ helpers
def resolve_key(api_key: str | None = None, key_env: str | None = None, key_file: str = KEY_FILE) -> str | None:
    if api_key:
        return api_key.strip()
    if key_env and os.environ.get(key_env):
        return os.environ[key_env].strip()
    if key_file and os.path.exists(key_file):
        with open(key_file, "r", encoding="utf-8") as fh:
            k = fh.read().strip()
        return k or None
    return None


def is_third_party(base_url: str) -> bool:
    return (urlparse(base_url).hostname or "") not in LOCAL_HOSTS


BOT_KEY = "bot_"


def portable_schema(schema: dict) -> dict:
    """Rewrite the per-request schema into the subset most providers accept.

    - The fixed list of orders (`prefixItems`, one item per living bot) becomes an object with
      one required property per bot, "bot_<id>": {action, target}. Required properties and
      enums are supported almost everywhere, so the model still has to give exactly one order
      per living bot with an action its role allows. normalize_orders() turns the answer back
      into the list the validator expects.
    - `const` becomes a one-value `enum`.
    - String length, pattern and item-count keywords are dropped (several providers reject
      them; the validator sanitises broadcasts).
    - Every object gets `additionalProperties: false` and lists all its properties as required.
    """
    s = copy.deepcopy(schema)
    orders = s.get("properties", {}).get("orders", {})
    if isinstance(orders, dict) and "prefixItems" in orders:
        props = {}
        for item in orders["prefixItems"]:
            p = item.get("properties", {})
            bid = p.get("bot_id", {}).get("const")
            if bid is None:
                continue
            props[f"{BOT_KEY}{bid}"] = {"type": "object",
                                        "properties": {k: v for k, v in p.items() if k != "bot_id"}}
        s["properties"]["orders"] = {"type": "object", "properties": props}

    def walk(node):
        if isinstance(node, dict):
            if "prefixItems" in node:
                node["items"] = {"anyOf": node.pop("prefixItems")}
            if "const" in node:
                node["enum"] = [node.pop("const")]
            for k in ("maxLength", "minLength", "pattern", "minItems", "maxItems"):
                node.pop(k, None)
            if node.get("type") == "object" or "properties" in node:
                node.setdefault("type", "object")
                props = node.get("properties", {})
                node["required"] = list(props.keys())
                node["additionalProperties"] = False
            for v in list(node.values()):
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)
    walk(s)
    return s


_FENCE = re.compile(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", re.S)


def strip_fences(text: str) -> str:
    m = _FENCE.match(text or "")
    return m.group(1) if m else (text or "")


def normalize_orders(text: str) -> str:
    """Accept both answer shapes: {"orders": {"bot_<id>": {...}}} (portable schema) or the list
    form the prompt describes; always return the list form. Unparseable text is returned as is
    (the validator rejects it and the template orders stay)."""
    text = strip_fences(text)
    try:
        data = json.loads(text)
    except (ValueError, TypeError):
        return text
    if isinstance(data, dict) and isinstance(data.get("orders"), dict):
        data["orders"] = [dict(v, bot_id=k[len(BOT_KEY):] if k.startswith(BOT_KEY) else k)
                          for k, v in data["orders"].items() if isinstance(v, dict)]
        return json.dumps(data)
    return text


def _error_text(resp) -> str:
    try:
        body = resp.json()
        msg = body.get("error", body)
        if isinstance(msg, dict):
            msg = msg.get("message") or json.dumps(msg)[:300]
    except ValueError:
        msg = resp.text
    return str(msg)[:300]


# ------------------------------------------------------------------ engines
class OpenAICompatEngine:
    """POST {base_url}/chat/completions. Thread-safe (one HTTP client, per-call state only)."""

    provider = "openai-compatible"

    def __init__(self, base_url: str, model: str, api_key: str | None = None, timeout_s: float = 6.0,
                 temperature: float = 0.2, max_tokens: int = 256, structured: str = "auto",
                 extra_headers: dict | None = None, client=None, preset: str | None = None):
        import httpx
        if not model:
            raise ValueError("a model name is required (llm_model / --model)")
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.model_name = model
        self.preset = preset
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.timeout_s = timeout_s
        self.mode = LADDER[0] if structured in ("auto", None) else structured
        if self.mode not in LADDER:
            raise ValueError(f"structured must be auto or one of {LADDER}")
        self.send_temperature = True
        self.tokens_param = "max_tokens"
        self.gpu = False
        self.third_party = is_third_party(self.base_url)
        headers = {"Content-Type": "application/json", **(extra_headers or {})}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        self._headers = headers
        self._client = client or httpx.Client(timeout=timeout_s)
        self._lock = threading.Lock()
        self.last_usage: dict = {}
        self.last_error = ""
        self.calls = 0

    def _body(self, system: str, user: str, schema: dict | None) -> dict:
        body = {"model": self.model, "messages": [{"role": "system", "content": system},
                                                  {"role": "user", "content": user}],
                self.tokens_param: self.max_tokens}
        if self.send_temperature:
            body["temperature"] = self.temperature
        if schema is not None and self.mode.startswith("json_schema"):
            body["response_format"] = {"type": "json_schema", "json_schema": {
                "name": "squad_orders", "schema": portable_schema(schema), "strict": self.mode == "json_schema_strict"}}
        elif schema is not None and self.mode == "json_object":
            body["response_format"] = {"type": "json_object"}
        return body

    def chat(self, system: str, user: str, schema: dict | None = None) -> str:
        deadline = time.monotonic() + self.timeout_s
        for _attempt in range(6):                       # parameter and mode fallbacks, bounded
            resp = self._client.post(f"{self.base_url}/chat/completions", headers=self._headers,
                                     json=self._body(system, user, schema),
                                     timeout=max(0.5, deadline - time.monotonic()))
            self.calls += 1
            if resp.status_code == 200:
                data = resp.json()
                self.last_usage = dict(data.get("usage") or {})
                content = data["choices"][0]["message"].get("content") or ""
                if isinstance(content, list):          # some servers return content parts
                    content = "".join(p.get("text", "") for p in content if isinstance(p, dict))
                self.last_error = ""
                return normalize_orders(content)
            err = _error_text(resp)
            self.last_error = f"HTTP {resp.status_code}: {err}"
            if resp.status_code in (400, 404, 422) and time.monotonic() < deadline:
                low = err.lower()
                with self._lock:
                    if "temperature" in low and self.send_temperature:
                        self.send_temperature = False       # e.g. reasoning models with fixed temperature
                        continue
                    if "max_tokens" in low and self.tokens_param == "max_tokens":
                        self.tokens_param = "max_completion_tokens"
                        continue
                    about_format = any(w in low for w in ("response_format", "json", "schema", "strict", "structured"))
                    if schema is not None and self.mode != "none" and resp.status_code != 404 and about_format:
                        self.mode = LADDER[LADDER.index(self.mode) + 1]
                        log.warning("%s refused structured mode, falling back to %s (%s)", self.base_url,
                                    self.mode, err[:120])
                        continue
            raise ProviderError(self.last_error)
        raise ProviderError(self.last_error or "too many retries")

    def info(self) -> dict:
        return {"provider": self.provider, "preset": self.preset, "model": self.model,
                "host": urlparse(self.base_url).hostname, "structured": self.mode,
                "third_party": self.third_party, "gpu_offload": False, "temperature": self.temperature}


class AnthropicEngine:
    """Anthropic Messages API. The schema is a tool the model must call, so the answer is the
    tool input (a JSON object), not free text."""

    provider = "anthropic"
    VERSION = "2023-06-01"

    def __init__(self, model: str, api_key: str | None, base_url: str = "https://api.anthropic.com",
                 timeout_s: float = 6.0, temperature: float = 0.2, max_tokens: int = 400, client=None):
        import httpx
        if not model:
            raise ValueError("a model name is required (llm_model / --model)")
        if not api_key:
            raise ValueError("an Anthropic API key is required (ANTHROPIC_API_KEY or data/llm_api_key)")
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.model_name = model
        self.preset = "anthropic"
        self.temperature, self.max_tokens, self.timeout_s = temperature, max_tokens, timeout_s
        self.gpu = False
        self.third_party = is_third_party(self.base_url)
        self.mode = "tool"
        self._headers = {"x-api-key": api_key, "anthropic-version": self.VERSION,
                         "content-type": "application/json"}
        self._client = client or httpx.Client(timeout=timeout_s)
        self.last_usage: dict = {}
        self.last_error = ""
        self.calls = 0

    def chat(self, system: str, user: str, schema: dict | None = None) -> str:
        body = {"model": self.model, "max_tokens": self.max_tokens, "temperature": self.temperature,
                "system": system, "messages": [{"role": "user", "content": user}]}
        if schema is not None:
            body["tools"] = [{"name": "issue_orders", "description": "Issue one order per living bot.",
                              "input_schema": portable_schema(schema)}]
            body["tool_choice"] = {"type": "tool", "name": "issue_orders"}
        resp = self._client.post(f"{self.base_url}/v1/messages", headers=self._headers, json=body,
                                 timeout=self.timeout_s)
        self.calls += 1
        if resp.status_code != 200:
            self.last_error = f"HTTP {resp.status_code}: {_error_text(resp)}"
            raise ProviderError(self.last_error)
        data = resp.json()
        self.last_usage = dict(data.get("usage") or {})
        self.last_error = ""
        for block in data.get("content", []):
            if block.get("type") == "tool_use":
                return normalize_orders(json.dumps(block.get("input", {})))
        return normalize_orders("".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text"))

    def info(self) -> dict:
        return {"provider": self.provider, "preset": "anthropic", "model": self.model,
                "host": urlparse(self.base_url).hostname, "structured": self.mode,
                "third_party": self.third_party, "gpu_offload": False, "temperature": self.temperature}


# ------------------------------------------------------------------ factory
def make_engine(provider: str = "local", preset: str | None = None, base_url: str | None = None,
                model: str | None = None, model_path: str | None = None, api_key: str | None = None,
                api_key_env: str | None = None, timeout_s: float = 6.0, temperature: float = 0.2,
                structured: str = "auto", key_file: str = KEY_FILE):
    """Build an engine from settings. provider: local | openai | anthropic, or a preset name."""
    if provider in PRESETS and provider not in ("openai", "anthropic"):
        preset, provider = provider, PRESETS[provider]["kind"]
    if preset and preset not in PRESETS:
        raise ValueError(f"unknown preset {preset!r}; known: {', '.join(sorted(PRESETS))}")
    p = PRESETS.get(preset or "", {})
    if provider == "openai" and not preset and not base_url:
        p = PRESETS["openai"]
    if provider == "local":
        from brain.llm.engine import LlamaEngine
        return LlamaEngine(model_path, temperature=temperature)
    url = base_url or p.get("base_url")
    key = resolve_key(api_key, api_key_env or p.get("key_env"), key_file if is_third_party(url or "") else "")
    if provider == "anthropic":
        return AnthropicEngine(model, key, base_url=url or PRESETS["anthropic"]["base_url"], timeout_s=timeout_s,
                               temperature=temperature)
    if provider == "openai":
        if not url:
            raise ValueError("llm_base_url or a preset is required")
        if is_third_party(url) and not key:
            raise ValueError(f"no API key for {preset or url}: set {p.get('key_env') or 'llm_api_key_env'} "
                             "or run python -m tools.llm_connect --ask-key --save")
        return OpenAICompatEngine(url, model, api_key=key, timeout_s=timeout_s, temperature=temperature,
                                  structured=structured, preset=preset)
    raise ValueError(f"unknown llm provider {provider!r}")
