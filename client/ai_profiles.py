# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-bd1e8142ce8e9dbc8907
"""Which AI to play against: find local models and servers, keep cloud profiles and keys.

Sources, in the order the menu lists them:
- "No language model": bots and fighters use the built-in playbook only.
- GGUF files in models/, in LM Studio / GPT4All / Jan / Hugging Face model folders, or added by
  path: run inside the game through llama.cpp (GPU when available).
- Local servers that are running now: Ollama (11434), LM Studio (1234), llama.cpp server (8080),
  vLLM (8001). Their model lists are read from the server.
- Cloud profiles you added: provider preset + model name. The key is the one you typed in the menu,
  kept in the system credential store (Windows Credential Manager, macOS Keychain, Secret Service
  on Linux) through `keyring`, never in a file or an environment variable, and never shown in full.

Engines are created on first use and shared, so two fighters on the same local model share
one copy of it in memory.
"""
from __future__ import annotations

import glob
import json
import os
import re
import threading
from dataclasses import asdict, dataclass

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODELS = os.path.join(ROOT, "models")
PROFILES_FILE = os.path.join(ROOT, "data", "ai_profiles.json")
KEYRING_SERVICE = "adaptive-arena"
LEGACY_KEYS_FILE = os.path.join(ROOT, "data", "ai_keys.json")   # plain-text key file used before 2026-10-29
LOCAL_SERVERS = [("ollama", "Ollama", "http://127.0.0.1:11434"), ("lmstudio", "LM Studio", "http://127.0.0.1:1234"),
                 ("llamacpp", "llama.cpp server", "http://127.0.0.1:8080"), ("vllm", "vLLM", "http://127.0.0.1:8001")]
# Other apps' model folders that hold plain GGUF files (Ollama keeps unnamed blobs: use its server instead).
# More folders: set ADAPTIVE_ARENA_MODEL_DIRS (separated by ';' on Windows).
MODEL_DIRS = [("~/.lmstudio/models", "LM Studio folder"), ("~/.cache/lm-studio/models", "LM Studio folder"),
              ("~/AppData/Local/nomic.ai/GPT4All", "GPT4All folder"), ("~/jan/models", "Jan folder"),
              ("~/.cache/huggingface/hub", "Hugging Face cache")]
CLOUD_PRESETS = ["openai", "gemini", "anthropic", "groq", "openrouter", "together", "deepseek", "mistral", "xai",
                 "custom"]
CLOUD_NAMES = {"openai": "OpenAI", "gemini": "Google Gemini", "anthropic": "Anthropic", "groq": "Groq",
               "openrouter": "OpenRouter", "together": "Together", "deepseek": "DeepSeek", "mistral": "Mistral",
               "xai": "xAI", "custom": "OpenAI-compatible server"}


@dataclass
class AIProfile:
    id: str
    label: str
    kind: str                       # none | gguf | server | cloud
    preset: str | None = None
    model: str | None = None
    base_url: str | None = None
    model_path: str | None = None
    note: str = ""

    @property
    def short(self) -> str:
        """Name shown above a fighter or in the score line."""
        if self.kind == "none":
            return "Playbook AI"
        name = (self.model or self.label).replace("\\", "/").split("/")[-1].split(":")[0] \
            if self.kind != "server" else (self.model or self.label).split("/")[-1]
        name = re.sub(r"\.gguf$", "", name, flags=re.I)
        name = re.sub(r"[-_.](i?q\d[a-z0-9_]*|f16|bf16|fp16)$", "", name, flags=re.I)   # quantization tag
        name = re.sub(r"[-_](instruct|chat|it)(?=$|[-_])", "", name, flags=re.I)
        return name[:28] or self.label[:28]

    @property
    def third_party(self) -> bool:
        return self.kind == "cloud"


NONE_PROFILE = AIProfile("none", "No language model (built-in playbook only)", "none", note="instant, no setup")


# --------------------------------------------------------------------- keys
def _load_json(path: str, default):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return default


def _save_json(path: str, data) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)
    os.replace(tmp, path)


def key_name(preset: str | None, base_url: str | None = None) -> str:
    """Where a profile's key is stored: per provider, or per URL for custom servers."""
    return f"custom:{(base_url or '').rstrip('/')}" if preset == "custom" else (preset or "")


_migrated = False


def _migrate_legacy_keys(kr) -> None:
    """Move keys from the old plain-text data/ai_keys.json into the credential store, then delete it."""
    global _migrated
    if _migrated:
        return
    _migrated = True
    keys = _load_json(LEGACY_KEYS_FILE, None)
    if not isinstance(keys, dict):
        return
    for name, k in keys.items():
        if isinstance(k, str) and k.strip() and not kr.get_password(KEYRING_SERVICE, name):
            kr.set_password(KEYRING_SERVICE, name, k.strip())
    os.remove(LEGACY_KEYS_FILE)


def _keyring():
    import keyring
    _migrate_legacy_keys(keyring)
    return keyring


def get_key(preset: str) -> str | None:
    """preset: a provider name or a key_name(). Only the key the player entered; no environment fallback."""
    try:
        return _keyring().get_password(KEYRING_SERVICE, preset) or None
    except Exception:  # noqa: BLE001 - no usable credential store: behave as "no key saved"
        return None


def set_key(preset: str, key: str) -> None:
    try:
        _keyring().set_password(KEYRING_SERVICE, preset, key.strip())
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(f"could not save the key in the system credential store ({type(exc).__name__})") from None


def masked_key(preset: str) -> str:
    k = get_key(preset)
    if not k:
        return "no key"
    return f"key …{k[-4:]}" if len(k) > 8 else "key saved"


# ------------------------------------------------------------------ profiles
def saved_profiles() -> list[AIProfile]:
    out = []
    for d in _load_json(PROFILES_FILE, {}).get("profiles", []):
        try:
            out.append(AIProfile(**d))
        except TypeError:
            continue
    return out


def add_cloud_profile(preset: str, model: str, base_url: str | None = None) -> AIProfile:
    if preset == "custom":
        from urllib.parse import urlparse
        base_url = (base_url or "").rstrip("/")
        pid = f"cloud:custom:{base_url}:{model}"
        label = f"{urlparse(base_url).hostname or base_url} · {model}"
    else:
        pid = f"cloud:{preset}:{model}"
        label = f"{CLOUD_NAMES.get(preset, preset)} · {model}"
    p = AIProfile(pid, label, "cloud", preset=preset, model=model, base_url=base_url)
    data = _load_json(PROFILES_FILE, {})
    profs = [x for x in data.get("profiles", []) if x.get("id") != pid]
    profs.append(asdict(p))
    data["profiles"] = profs
    _save_json(PROFILES_FILE, data)
    return p


def remove_profile(pid: str) -> None:
    data = _load_json(PROFILES_FILE, {})
    data["profiles"] = [x for x in data.get("profiles", []) if x.get("id") != pid]
    _save_json(PROFILES_FILE, data)


def remember_choice(slot: str, pid: str) -> None:
    data = _load_json(PROFILES_FILE, {})
    data.setdefault("last", {})[slot] = pid
    _save_json(PROFILES_FILE, data)


def last_choice(slot: str) -> str | None:
    return _load_json(PROFILES_FILE, {}).get("last", {}).get(slot)


def _get(url: str, timeout: float = 0.6):
    import httpx
    r = httpx.get(url, timeout=timeout)
    r.raise_for_status()
    return r.json()


def _chat_model_file(path: str) -> bool:
    """GGUF files that can chat: not vision projectors, embedding models or later split parts."""
    name = os.path.basename(path).lower()
    if "mmproj" in name or "embed" in name:
        return False
    m = re.search(r"-(\d{5})-of-\d{5}\.gguf$", name)
    return m is None or m.group(1) == "00001"


def _model_files() -> list[tuple[str, str]]:
    """(path, where) for GGUF files in models/ and in other apps' model folders on this PC."""
    out = [(p, "models folder") for p in sorted(glob.glob(os.path.join(MODELS, "*.gguf")))]
    dirs = [(os.path.expanduser(p), where) for p, where in MODEL_DIRS]
    dirs += [(d, "your folder") for d in os.environ.get("ADAPTIVE_ARENA_MODEL_DIRS", "").split(os.pathsep) if d]
    seen = {os.path.normcase(os.path.abspath(p)) for p, _w in out}
    for d, where in dirs:
        if not os.path.isdir(d):
            continue
        for p in sorted(glob.glob(os.path.join(d, "**", "*.gguf"), recursive=True))[:200]:
            key = os.path.normcase(os.path.abspath(p))
            if key not in seen:
                seen.add(key)
                out.append((p, where))
    return [(p, w) for p, w in out if _chat_model_file(p)]


def add_file_profile(path: str) -> AIProfile:
    """Remember a GGUF file anywhere on disk."""
    path = os.path.abspath(os.path.expanduser(path.strip().strip('"')))
    if not (os.path.isfile(path) and path.lower().endswith(".gguf")):
        raise ValueError("that is not a .gguf file")
    name = os.path.basename(path)
    p = AIProfile(f"gguf:{path}", name.replace(".gguf", ""), "gguf", model=name, model_path=path)
    data = _load_json(PROFILES_FILE, {})
    data["profiles"] = [x for x in data.get("profiles", []) if x.get("id") != p.id] + [asdict(p)]
    _save_json(PROFILES_FILE, data)
    return p


def discover(timeout: float = 0.6) -> list[AIProfile]:
    """All usable AIs right now. Network checks are local only and take well under a second each."""
    out = [NONE_PROFILE]
    for path, where in _model_files():
        name = os.path.basename(path)
        gb = os.path.getsize(path) / 1e9
        pid = f"gguf:{name}" if where == "models folder" else f"gguf:{path}"
        out.append(AIProfile(pid, f"{name.replace('.gguf', '')}", "gguf", model=name, model_path=path,
                             note=f"model file, runs in the game · {gb:.1f} GB · {where}"))
    for preset, title, base in LOCAL_SERVERS:
        try:
            if preset == "ollama":
                names = [m.get("name") for m in _get(f"{base}/api/tags", timeout).get("models", [])]
            else:
                names = [m.get("id") for m in _get(f"{base}/v1/models", timeout).get("data", [])]
        except Exception:  # noqa: BLE001 - server not running
            continue
        for n in [n for n in names if n]:
            out.append(AIProfile(f"server:{preset}:{n}", f"{n}", "server", preset=preset, model=n,
                                 base_url=f"{base}/v1", note=f"{title} on this PC"))
    known = {p.id for p in out}
    for p in saved_profiles():
        if p.id in known:
            continue
        if p.kind == "gguf":                     # a file added by path
            if not (p.model_path and os.path.isfile(p.model_path)):
                continue
            p.note = f"model file, runs in the game · {os.path.getsize(p.model_path) / 1e9:.1f} GB · added by you"
        else:
            p.note = masked_key(key_name(p.preset, p.base_url))
            if p.preset == "custom" and p.note == "no key":
                p.note = f"{p.base_url}, no key"
        out.append(p)
    return out


def list_models(preset: str, key: str | None = None, base_url: str | None = None, timeout: float = 10.0) -> list[str]:
    """Model ids the provider offers to this key (GET /models). The key goes only to that provider."""
    import httpx
    from brain.llm.providers import PRESETS
    if preset == "anthropic":
        url = (base_url or PRESETS["anthropic"]["base_url"]).rstrip("/") + "/v1/models?limit=100"
        headers = {"x-api-key": key or "", "anthropic-version": "2023-06-01"}
    else:
        base = base_url or (PRESETS.get(preset) or {}).get("base_url")
        if not base:
            raise ValueError("enter the server's base URL first, for example http://192.168.1.20:8000/v1")
        url = base.rstrip("/") + "/models"
        headers = {"Authorization": f"Bearer {key}"} if key else {}
    r = httpx.get(url, headers=headers, timeout=timeout)
    if r.status_code != 200:
        try:
            err = r.json().get("error", r.text)
            err = err.get("message", err) if isinstance(err, dict) else err
        except ValueError:
            err = r.text
        raise RuntimeError(f"HTTP {r.status_code}: {str(err)[:160]}")
    data = r.json()
    items = (data.get("data") or data.get("models") or []) if isinstance(data, dict) else data
    ids = []
    for m in items:
        mid = (m.get("id") or m.get("name")) if isinstance(m, dict) else str(m)
        if mid:
            ids.append(mid[len("models/"):] if mid.startswith("models/") else mid)
    return sorted(set(ids))


# ------------------------------------------------------------------- engines
_engines: dict = {}
_lock = threading.Lock()


REMOTE_TIMEOUT_S = 60.0      # a slow model still plays: the game never waits, it uses each answer when it comes
SLOW_S = 5.0                 # answers slower than this: the Test stops after one, and says the model is slow


def engine_for(profile: AIProfile, timeout_s: float = REMOTE_TIMEOUT_S):
    """The engine for a profile (created once, shared). None for the playbook-only profile.
    Requests run on worker threads, so a long timeout never stalls the game: while a slow model
    thinks, the built-in playbook keeps its fighter moving, and its answer is used when it arrives."""
    if profile.kind == "none":
        return None
    with _lock:
        eng = _engines.get(profile.id)
        if eng is not None:
            return eng
        from brain.llm.providers import OpenAICompatEngine, make_engine
        if profile.kind == "gguf":
            eng = make_engine("local", model_path=profile.model_path)
        elif profile.kind == "server":
            eng = make_engine("openai", base_url=profile.base_url, model=profile.model, timeout_s=timeout_s)
        elif profile.preset == "custom":           # any OpenAI-compatible URL; the key is optional
            eng = OpenAICompatEngine(profile.base_url, profile.model, api_key=get_key(key_name("custom", profile.base_url)),
                                     timeout_s=timeout_s, preset="custom")
        else:
            eng = make_engine(profile.preset, preset=profile.preset, base_url=profile.base_url, model=profile.model,
                              api_key=get_key(profile.preset), timeout_s=timeout_s)
        _engines[profile.id] = eng
        return eng


def forget_engine(pid: str) -> None:
    """Drop a cached engine (after its key or settings changed)."""
    with _lock:
        _engines.pop(pid, None)


def explain_error(err: str, profile: AIProfile | None = None) -> str:
    """A provider error in words a player can act on (the raw text follows, shortened)."""
    if not err:
        return ""
    low = err.lower()
    who = CLOUD_NAMES.get(profile.preset, "the provider") if profile is not None else "the provider"
    if "http 401" in low or ("http 403" in low and "key" in low):
        why = (f"{who} refused the API key: it is wrong, revoked, or its account no longer exists"
               + (" (OpenRouter says 'User not found')" if "user not found" in low else "")
               + ". Make a new key on the provider's site and enter it again in AI models.")
    elif "http 402" in low or "credit" in low or "insufficient" in low or "quota" in low:
        why = f"The key works, but its {who} account has no credit or quota left."
    elif "http 404" in low and ("not found for account" in low or "function" in low):
        why = (f"The key works, but this model is not enabled for your {who} account (it can be listed "
               "and still not be usable). Choose another model with List models.")
    elif "http 404" in low:
        why = "The model name or server address is wrong. Choose the model again with List models."
    elif "http 429" in low:
        why = f"{who} is rate-limiting this key. Wait a minute, or use a key with a higher limit."
    elif "timeout" in low or "timed out" in low:
        why = (f"The model did not answer within {REMOTE_TIMEOUT_S:.0f} s: the provider is overloaded or queuing "
               "requests for this model. Try again later, or choose another model.")
    elif "connecterror" in low or "name resolution" in low or "getaddrinfo" in low:
        why = "Could not reach the server: check the internet connection or the server address."
    else:
        return err[:200]
    return f"{why}  ({err[:90]})"


def test_profile(profile: AIProfile, states: int = 3) -> dict:
    """Quick check on real game states for both jobs an AI can have: fighter pilot (tactic calls)
    and squad commander (bot orders). Valid answers and latency for each."""
    eng = engine_for(profile)
    if eng is None:
        return {"ok": True, "note": "built-in playbook: no model to test"}
    from client.pilot import test_pilot
    from tools.llm_connect import calibrate
    # One situation first: a slow model is not asked twice more (that would take minutes)
    pilot = test_pilot(eng, 1)
    if pilot["valid"] and (pilot.get("p50_s") or 0) < SLOW_S and states > 1:
        more = test_pilot(eng, states - 1, seed=4)
        pilot = {**more, "states": states, "valid": pilot["valid"] + more["valid"],
                 "p50_s": pilot["p50_s"] if more.get("p50_s") is None else round((pilot["p50_s"] + more["p50_s"]) / 2, 2),
                 "first_error": more.get("first_error") or pilot.get("first_error", ""),
                 "sample_say": pilot.get("sample_say") or more.get("sample_say", "")}
    slow = (pilot.get("p50_s") or 0) >= SLOW_S
    cmd = calibrate(eng, 1 if slow or not pilot["valid"] else states)
    cmd.pop("rows", None)
    pilot["first_error"] = explain_error(pilot.get("first_error", ""), profile)
    cmd["first_error"] = explain_error(cmd.get("first_error", ""), profile)
    if slow:
        pilot["note"] = (f"Usable, but slow: about {pilot['p50_s']:.0f} s per answer. The built-in playbook keeps "
                         "the fighter moving between answers, so it plays more like the playbook than like the model.")
    return {"ok": pilot["valid"] > 0 or cmd["valid"] > 0, "pilot": pilot,
            "commander": {k: cmd.get(k) for k in ("states", "valid", "errors", "p50_s", "first_error", "first_invalid")}}
