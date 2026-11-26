# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-f71d3afd6c6b6bac24e0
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

API keys are always supplied by the player (the desktop menu, or the player's hello message to
the brain server). They are never read from environment variables or server files, are sent
only in request headers, and are never logged or included in error messages.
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

# name -> provider kind and base URL
PRESETS: dict[str, dict] = {
    "openai": {"kind": "openai", "base_url": "https://api.openai.com/v1"},
    "gemini": {"kind": "openai", "base_url": "https://generativelanguage.googleapis.com/v1beta/openai"},
    "groq": {"kind": "openai", "base_url": "https://api.groq.com/openai/v1"},
    "openrouter": {"kind": "openai", "base_url": "https://openrouter.ai/api/v1"},
    "together": {"kind": "openai", "base_url": "https://api.together.xyz/v1"},
    "deepseek": {"kind": "openai", "base_url": "https://api.deepseek.com/v1"},
    "mistral": {"kind": "openai", "base_url": "https://api.mistral.ai/v1"},
    "xai": {"kind": "openai", "base_url": "https://api.x.ai/v1"},
    "anthropic": {"kind": "anthropic", "base_url": "https://api.anthropic.com"},
    # local servers (no key needed)
    "ollama": {"kind": "openai", "base_url": "http://127.0.0.1:11434/v1"},
    "lmstudio": {"kind": "openai", "base_url": "http://127.0.0.1:1234/v1"},
    "llamacpp": {"kind": "openai", "base_url": "http://127.0.0.1:8080/v1"},
    "vllm": {"kind": "openai", "base_url": "http://127.0.0.1:8001/v1"},
}
LADDER = ["json_schema_strict", "json_schema", "json_object", "none"]
REASONING_BUDGET = 2048        # extra output tokens for models that think before answering
# Key mode (stream()) asks cloud models not to think: thinking only delays the first key. Providers
# accept different values (OpenAI gpt-5.1+ and Groq qwen3: "none"; gpt-5: "minimal"; Groq gpt-oss:
# "low"), and models without thinking refuse the parameter: on a refusal the next value is tried,
# then the parameter is dropped for that engine.
EFFORT_LADDER = ["none", "minimal", "low"]
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


class ProviderError(RuntimeError):
    """A provider refused or failed a request. The message never contains credentials."""


# ------------------------------------------------------------------ helpers
def is_third_party(base_url: str) -> bool:
    return (urlparse(base_url).hostname or "") not in LOCAL_HOSTS


# Presets a player may choose when sending their own key to the brain server. Only fixed public
# endpoints: the server never connects to a URL a player supplies.
CLOUD_PRESETS = frozenset(n for n, p in PRESETS.items() if is_third_party(p["base_url"]))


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
    except ValueError:
        return str(resp.text)[:300]
    # Most servers send {"error": {...}}; Gemini's OpenAI-compatible endpoint sends a list of them
    # ([{"error": {...}}]); some send a bare string.
    if isinstance(body, list):
        body = body[0] if body else {}
    msg = body.get("error", body) if isinstance(body, dict) else body
    if isinstance(msg, list):
        msg = msg[0] if msg else ""
    if isinstance(msg, dict):
        msg = msg.get("message") or json.dumps(msg)[:300]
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
        self.stream_usage = True        # ask streamed answers for token counts (dropped if refused)
        self.last_usage: dict = {}
        self.tokens_param = "max_tokens"
        self.reasoning = False          # set once the model is seen thinking (reasoning_content in answers)
        self.gpu = False
        self.third_party = is_third_party(self.base_url)
        # reasoning_effort for streamed (key mode) answers; None: not sent (local servers, or refused)
        self.stream_effort: str | None = EFFORT_LADDER[0] if self.third_party else None
        headers = {"Content-Type": "application/json", **(extra_headers or {})}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        self._headers = headers
        self._client = client or httpx.Client(timeout=timeout_s)
        self._lock = threading.Lock()
        self.last_usage: dict = {}
        self.last_error = ""
        self.calls = 0

    def _budget(self, tokens: int) -> int:
        """Output tokens to ask for. A reasoning ("thinking") model spends tokens thinking before it
        answers, and those count against the limit: without room it returns an empty answer."""
        return tokens + (REASONING_BUDGET if self.reasoning else 0)

    def _body(self, system: str, user: str, schema: dict | None) -> dict:
        body = {"model": self.model, "messages": [{"role": "system", "content": system},
                                                  {"role": "user", "content": user}],
                self.tokens_param: self._budget(self.max_tokens)}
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
                choice = data["choices"][0]
                msg = choice.get("message") or {}
                content = msg.get("content") or ""
                if isinstance(content, list):          # some servers return content parts
                    content = "".join(p.get("text", "") for p in content if isinstance(p, dict))
                if msg.get("reasoning_content") or msg.get("reasoning"):
                    self.reasoning = True
                if not content.strip() and choice.get("finish_reason") == "length" and self.reasoning \
                        and time.monotonic() < deadline:
                    continue                           # its thinking used the budget: ask again with room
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

    def stream(self, messages: list[dict], max_tokens: int = 32, grammar: str | None = None,
               stop: list[str] | None = None, temperature: float | None = None):
        """Yield the answer piece by piece (server-sent events, "stream": true). grammar is ignored:
        remote answers are parsed leniently by the caller."""
        body = {"model": self.model, "messages": messages, self.tokens_param: self._budget(max_tokens), "stream": True}
        if self.stream_usage:
            body["stream_options"] = {"include_usage": True}   # token counts, incl. cached prompt tokens
        if self.send_temperature:
            body["temperature"] = self.temperature if temperature is None else temperature
        if stop:
            body["stop"] = list(stop)
        retried = False
        for _attempt in range(8):                       # parameter fallbacks, as in chat()
            body[self.tokens_param] = self._budget(max_tokens)
            if self.stream_effort is not None:
                body["reasoning_effort"] = self.stream_effort
            else:
                body.pop("reasoning_effort", None)
            with self._client.stream("POST", f"{self.base_url}/chat/completions", headers=self._headers,
                                     json=body, timeout=self.timeout_s) as resp:
                if resp.status_code != 200:
                    resp.read()
                    err = _error_text(resp)
                    self.last_error = f"HTTP {resp.status_code}: {err}"
                    low = err.lower()
                    if resp.status_code in (400, 422):
                        effort = body.get("reasoning_effort")
                        if effort is not None and ("reasoning" in low or f"'{effort}'" in low or f'"{effort}"' in low):
                            with self._lock:
                                self.stream_effort = _next_effort(effort, low)
                            continue
                        if "temperature" in low and "temperature" in body:
                            body.pop("temperature")
                            self.send_temperature = False
                            continue
                        if "max_tokens" in low and "max_tokens" in body:
                            body.pop("max_tokens")
                            self.tokens_param = "max_completion_tokens"
                            continue
                        if "stop" in low and "stop" in body:
                            body.pop("stop")
                            continue
                        if ("stream_options" in low or "include_usage" in low) and "stream_options" in body:
                            body.pop("stream_options")
                            self.stream_usage = False
                            continue
                        if "reasoning_effort" in body:
                            with self._lock:
                                self.stream_effort = None   # an unclear refusal: never let this setting break keys
                            continue
                    raise ProviderError(self.last_error)
                self.calls += 1
                self.last_error = ""
                self.last_usage = {}
                said, cut = False, False
                for line in resp.iter_lines():
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    try:
                        obj = json.loads(data)
                    except ValueError:
                        continue
                    if isinstance(obj.get("usage"), dict):
                        self.last_usage = dict(obj["usage"])      # token counts (with stream_options)
                    choice = (obj.get("choices") or [{}])[0]
                    delta = choice.get("delta") or {}
                    if delta.get("reasoning_content") or delta.get("reasoning"):
                        self.reasoning = True           # a thinking model: its thoughts are not keys
                    piece = delta.get("content") or ""
                    if piece:
                        said = True
                        yield piece
                    if choice.get("finish_reason") == "length":
                        cut = True
                if said or not (cut and self.reasoning) or retried:
                    return
                retried = True                          # thinking used the whole budget: once more, with room
        raise ProviderError(self.last_error or "too many retries")

    def info(self) -> dict:
        return {"provider": self.provider, "preset": self.preset, "model": self.model,
                "host": urlparse(self.base_url).hostname, "structured": self.mode,
                "third_party": self.third_party, "gpu_offload": False, "temperature": self.temperature,
                "stream_effort": self.stream_effort}


def _next_effort(current: str | None, error_text: str) -> str | None:
    """The reasoning_effort to try after `current` was refused: a lower value the error lists as
    supported ("Supported values are: 'none', 'low', ..."), else the next one down the ladder;
    None (stop sending it) when nothing is left."""
    rest = EFFORT_LADDER[EFFORT_LADDER.index(current) + 1:] if current in EFFORT_LADDER else []
    tail = error_text.split("supported", 1)[-1] if "supported" in error_text else error_text.split("one of", 1)[-1]
    listed = [v for v in rest if re.search(rf"\b{v}\b", tail)]
    if listed:
        return listed[0]
    if any(w in error_text for w in ("unrecognized", "unknown", "not support", "does not accept")) \
            and "value" not in error_text:
        return None                                    # the parameter itself is refused (a model without thinking)
    if "supported values" in error_text or "must be one of" in error_text:
        return None                                    # it lists its values and none of ours is there
    return rest[0] if rest else None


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
            raise ValueError("an Anthropic API key is required (the player enters it)")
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

    def stream(self, messages: list[dict], max_tokens: int = 32, grammar: str | None = None,
               stop: list[str] | None = None, temperature: float | None = None):
        """Yield the answer piece by piece (Messages API with "stream": true)."""
        system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
        body = {"model": self.model, "max_tokens": max_tokens, "stream": True,
                "temperature": self.temperature if temperature is None else temperature,
                "system": system, "messages": [m for m in messages if m["role"] != "system"]}
        stops = [s for s in (stop or []) if s.strip()]      # the API refuses whitespace-only stop sequences
        if stops:
            body["stop_sequences"] = stops
        with self._client.stream("POST", f"{self.base_url}/v1/messages", headers=self._headers, json=body,
                                 timeout=self.timeout_s) as resp:
            if resp.status_code != 200:
                resp.read()
                self.last_error = f"HTTP {resp.status_code}: {_error_text(resp)}"
                raise ProviderError(self.last_error)
            self.calls += 1
            self.last_error = ""
            for line in resp.iter_lines():
                if not line.startswith("data:"):
                    continue
                try:
                    obj = json.loads(line[5:].strip())
                except ValueError:
                    continue
                kind = obj.get("type")
                if kind == "content_block_delta":
                    piece = (obj.get("delta") or {}).get("text") or ""
                    if piece:
                        yield piece
                elif kind == "message_stop":
                    return
                elif kind == "error":
                    self.last_error = str((obj.get("error") or {}).get("message", "stream error"))[:300]
                    raise ProviderError(self.last_error)

    def info(self) -> dict:
        return {"provider": self.provider, "preset": "anthropic", "model": self.model,
                "host": urlparse(self.base_url).hostname, "structured": self.mode,
                "third_party": self.third_party, "gpu_offload": False, "temperature": self.temperature}


# ------------------------------------------------------------------ factory
def make_engine(provider: str = "local", preset: str | None = None, base_url: str | None = None,
                model: str | None = None, model_path: str | None = None, api_key: str | None = None,
                timeout_s: float = 6.0, temperature: float = 0.2, structured: str = "auto"):
    """Build an engine. provider: local | openai | anthropic, or a preset name.
    api_key is the player's own key; cloud providers fail without one."""
    if provider in PRESETS and provider not in ("openai", "anthropic"):
        preset, provider = provider, PRESETS[provider]["kind"]
    if preset and preset not in PRESETS:
        raise ValueError(f"unknown preset {preset!r}; known: {', '.join(sorted(PRESETS))}")
    p = PRESETS.get(preset or "", {})
    if provider == "openai" and not preset and not base_url:
        p = PRESETS["openai"]
    if provider == "local":
        from brain.llm.engine import LlamaEngine, LlamaServerEngine
        if not os.environ.get("ADAPTIVE_ARENA_NO_LLAMA_SERVER"):
            try:
                from client.model_catalog import llama_server_path
                exe = llama_server_path()
                if exe:
                    return LlamaServerEngine(exe, model_path, temperature=temperature)
            except Exception as exc:  # noqa: BLE001 - fall back to in-process llama_cpp
                log.warning("llama-server unavailable, using in-process LlamaEngine: %s", exc)
        return LlamaEngine(model_path, temperature=temperature)
    url = base_url or p.get("base_url")
    key = (api_key or "").strip() or None
    if provider == "anthropic":
        return AnthropicEngine(model, key, base_url=url or PRESETS["anthropic"]["base_url"], timeout_s=timeout_s,
                               temperature=temperature)
    if provider == "openai":
        if not url:
            raise ValueError("llm_base_url or a preset is required")
        if is_third_party(url) and not key:
            raise ValueError(f"no API key for {preset or url}: the player must enter their own key")
        return OpenAICompatEngine(url, model, api_key=key, timeout_s=timeout_s, temperature=temperature,
                                  structured=structured, preset=preset)
    raise ValueError(f"unknown llm provider {provider!r}")
