"""The model catalog: language models a player can download from Hugging Face and run in the game.

Every entry was checked to load in this game's llama.cpp build (llama-cpp-python 0.2.77) with
tools/gguf_compat_probe.py, which loads the real file header with zero weights and runs one chat turn
through the file's chat template. Models that need a newer llama.cpp (Llama 3.2, SmolLM2, Gemma 2,
Phi-3.5) are left out. How well each model plays is not measured here: use "Test it" in the menu.

A download goes to models/<file>.part (resumed if it was interrupted), is checked against the file's
SHA-256 from Hugging Face, then renamed to models/<file>, where client/ai_profiles.py finds it as
"gguf:<file>". One download at a time. Only catalog files can be downloaded or deleted.
"""
from __future__ import annotations

import ctypes
import hashlib
import os
import shutil
import subprocess
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODELS = os.path.join(ROOT, "models")
HF = "https://huggingface.co"
CHUNK = 1 << 20

# size and sha256 read from Hugging Face (tools/gguf_peek.py); speed is an estimate from the size
CATALOG: list[dict] = [
    {"id": "qwen2.5-0.5b", "name": "Qwen2.5 0.5B Instruct", "maker": "Alibaba Qwen", "params": "0.5B",
     "repo": "Qwen/Qwen2.5-0.5B-Instruct-GGUF", "file": "qwen2.5-0.5b-instruct-q4_k_m.gguf", "quant": "Q4_K_M",
     "size": 491400032, "sha256": "74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db",
     "license": "Apache 2.0", "speed": "fastest",
     "about": "Tiny and very fast. Answers in a blink, but makes more mistakes."},
    {"id": "qwen2.5-1.5b", "name": "Qwen2.5 1.5B Instruct", "maker": "Alibaba Qwen", "params": "1.5B",
     "repo": "Qwen/Qwen2.5-1.5B-Instruct-GGUF", "file": "qwen2.5-1.5b-instruct-q4_k_m.gguf", "quant": "Q4_K_M",
     "size": 1117320736, "sha256": "6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e",
     "license": "Apache 2.0", "speed": "fast", "tag": "recommended",
     "about": "The game's default model: fast enough to press keys in real time (measured)."},
    {"id": "stablelm2-1.6b", "name": "StableLM 2 Zephyr 1.6B", "maker": "Stability AI", "params": "1.6B",
     "repo": "second-state/stablelm-2-zephyr-1.6b-GGUF", "file": "stablelm-2-zephyr-1_6b-Q4_K_M.gguf",
     "quant": "Q4_K_M", "size": 1031442432,
     "sha256": "4224a8a08417e34d5a224efb1291491c4f5762b46aa012021adaf0a0578848e2",
     "license": "Stability AI Non-Commercial", "speed": "fast",
     "about": "A small model from a different family than Qwen. Non-commercial license."},
    {"id": "qwen2.5-3b", "name": "Qwen2.5 3B Instruct", "maker": "Alibaba Qwen", "params": "3B",
     "repo": "Qwen/Qwen2.5-3B-Instruct-GGUF", "file": "qwen2.5-3b-instruct-q4_k_m.gguf", "quant": "Q4_K_M",
     "size": 2104932768, "sha256": "626b4a6678b86442240e33df819e00132d3ba7dddfe1cdc4fbb18e0a9615c62d",
     "license": "Qwen Research (non-commercial)", "speed": "medium",
     "about": "Smarter tactics than 1.5B, about twice as slow."},
    {"id": "phi3-mini", "name": "Phi-3 Mini 4K Instruct", "maker": "Microsoft", "params": "3.8B",
     "repo": "microsoft/Phi-3-mini-4k-instruct-gguf", "file": "Phi-3-mini-4k-instruct-q4.gguf", "quant": "Q4",
     "size": 2393231072, "sha256": "8a83c7fb9049a9b2e92266fa7ad04933bb53aa1e85136b7b30f1b8000ff2edef",
     "license": "MIT", "speed": "medium",
     "about": "Microsoft's small reasoning model. Good at following rules."},
    {"id": "mistral-7b", "name": "Mistral 7B Instruct v0.3", "maker": "Mistral AI", "params": "7B",
     "repo": "bartowski/Mistral-7B-Instruct-v0.3-GGUF", "file": "Mistral-7B-Instruct-v0.3-Q4_K_M.gguf",
     "quant": "Q4_K_M", "size": 4372812000,
     "sha256": "1270d22c0fbb3d092fb725d4d96c457b7b687a5f5a715abe1e818da303e562b6",
     "license": "Apache 2.0", "speed": "slow",
     "about": "A strong 7B model. Needs a GPU with 6 GB or more to keep up."},
    {"id": "qwen2.5-7b", "name": "Qwen2.5 7B Instruct", "maker": "Alibaba Qwen", "params": "7B",
     "repo": "bartowski/Qwen2.5-7B-Instruct-GGUF", "file": "Qwen2.5-7B-Instruct-Q4_K_M.gguf", "quant": "Q4_K_M",
     "size": 4683074240, "sha256": "65b8fcd92af6b4fefa935c625d1ac27ea29dcb6ee14589c55a8f115ceaaa1423",
     "license": "Apache 2.0", "speed": "slow",
     "about": "The smartest Qwen that fits a gaming laptop. Best as a commander."},
    {"id": "llama3-8b", "name": "Llama 3 8B Instruct", "maker": "Meta", "params": "8B",
     "repo": "bartowski/Meta-Llama-3-8B-Instruct-GGUF", "file": "Meta-Llama-3-8B-Instruct-Q4_K_M.gguf",
     "quant": "Q4_K_M", "size": 4920734272,
     "sha256": "8ba9baf3a7345f705a11878397500fb25174034f0fd784e83aa4a96aaa47735f",
     "license": "Meta Llama 3 Community", "speed": "slow",
     "about": "Meta's 8B model. Needs a GPU with 6 GB or more to keep up."},
]
_BY_ID = {e["id"]: e for e in CATALOG}


# ------------------------------------------------------------------- this PC
_system: dict | None = None


def _ram_gb() -> float:
    if os.name != "nt":
        try:
            return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1e9
        except (ValueError, OSError, AttributeError):
            return 0.0

    class _Mem(ctypes.Structure):
        _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
    m = _Mem()
    m.dwLength = ctypes.sizeof(_Mem)
    return m.ullTotalPhys / 1e9 if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)) else 0.0


def system() -> dict:
    """RAM, and the NVIDIA GPU and its memory if there is one (read once)."""
    global _system
    if _system is None:
        gpu, vram = "", 0.0
        try:
            out = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
                                 capture_output=True, text=True, timeout=5,
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout.strip()
            if out:
                name, mib = out.splitlines()[0].rsplit(",", 1)
                gpu, vram = name.strip(), float(mib) / 1024.0
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
        _system = {"ram_gb": round(_ram_gb(), 1), "gpu": gpu, "vram_gb": round(vram, 1)}
    return _system


def fit(entry: dict, sysinfo: dict) -> tuple[str, str]:
    """("gpu" | "cpu" | "no", words): where the model would run on this PC. The model needs about its
    file size in memory, plus room for the context (about 0.6 GB at 4096 tokens for these sizes)."""
    need = entry["size"] / 1e9 + 0.6
    if sysinfo.get("vram_gb", 0) >= need + 0.4:
        return "gpu", f"fits your GPU ({sysinfo['vram_gb']:.0f} GB)"
    if sysinfo.get("ram_gb", 0) >= need + 2.0:
        if sysinfo.get("vram_gb", 0) > 0:
            return "cpu", f"too big for your GPU ({sysinfo['vram_gb']:.0f} GB): runs on the CPU, slowly"
        return "cpu", "no NVIDIA GPU: runs on the CPU, slowly"
    return "no", f"needs about {need + 2.0:.0f} GB of memory; this PC has {sysinfo.get('ram_gb', 0):.0f} GB"


# ------------------------------------------------------------------ downloads
class _Job:
    def __init__(self, entry: dict):
        self.entry = entry
        self.state = "starting"          # starting | downloading | verifying | done | error | cancelled
        self.done = 0
        self.total = entry["size"]
        self.speed = 0.0                 # bytes per second (smoothed)
        self.error = ""
        self.cancel = False
        self.started = time.time()


_jobs: dict[str, _Job] = {}
_lock = threading.Lock()


def path_of(entry: dict) -> str:
    return os.path.join(MODELS, entry["file"])


def installed(entry: dict) -> bool:
    p = path_of(entry)
    return os.path.isfile(p) and os.path.getsize(p) == entry["size"]


def _job_dict(j: _Job | None) -> dict | None:
    if j is None:
        return None
    eta = (j.total - j.done) / j.speed if j.speed > 1 and j.state == "downloading" else None
    return {"state": j.state, "done": j.done, "total": j.total, "speed": round(j.speed),
            "eta_s": round(eta) if eta is not None else None, "error": j.error}


def listing() -> dict:
    sysinfo = system()
    out = []
    for e in CATALOG:
        where, why = fit(e, sysinfo)
        part = path_of(e) + ".part"
        out.append({**{k: e.get(k, "") for k in ("id", "name", "maker", "params", "repo", "file", "quant", "size",
                                                  "license", "speed", "about", "tag")},
                    "installed": installed(e), "profile": f"gguf:{e['file']}", "fit": where, "fit_text": why,
                    "partial": os.path.getsize(part) if os.path.isfile(part) else 0,
                    "job": _job_dict(_jobs.get(e["id"]))})
    try:
        free = shutil.disk_usage(MODELS if os.path.isdir(MODELS) else ROOT).free
    except OSError:
        free = 0
    return {"models": out, "system": sysinfo, "disk_free": free}


def start(model_id: str) -> dict:
    e = _BY_ID.get(model_id)
    if e is None:
        raise KeyError("not in the catalog")
    with _lock:
        busy = [j for j in _jobs.values() if j.state in ("starting", "downloading", "verifying")]
        if any(j.entry["id"] == model_id for j in busy):
            return _job_dict(_jobs[model_id])
        if busy:
            raise RuntimeError(f"{busy[0].entry['name']} is downloading: wait for it, or cancel it")
        if installed(e):
            raise RuntimeError("already downloaded")
        os.makedirs(MODELS, exist_ok=True)
        part = path_of(e) + ".part"
        have = os.path.getsize(part) if os.path.isfile(part) else 0
        free = shutil.disk_usage(MODELS).free
        if free < e["size"] - have + 512 * 1024 * 1024:
            raise RuntimeError(f"not enough disk space: needs {(e['size'] - have) / 1e9:.1f} GB, "
                               f"{free / 1e9:.1f} GB free")
        j = _Job(e)
        _jobs[model_id] = j
    threading.Thread(target=_download, args=(j,), daemon=True, name=f"download-{model_id}").start()
    return _job_dict(j)


def cancel(model_id: str) -> None:
    j = _jobs.get(model_id)
    if j is not None:
        j.cancel = True


def delete(model_id: str) -> None:
    """Delete a downloaded catalog model (and any partial download). Only files in models/."""
    e = _BY_ID.get(model_id)
    if e is None:
        raise KeyError("not in the catalog")
    j = _jobs.get(model_id)
    if j is not None and j.state in ("starting", "downloading", "verifying"):
        raise RuntimeError("cancel the download first")
    from client import ai_profiles as aip
    aip.forget_engine(f"gguf:{e['file']}")
    for p in (path_of(e), path_of(e) + ".part"):
        if os.path.isfile(p):
            try:
                os.remove(p)
            except PermissionError:
                raise RuntimeError("the model is in use: close the game (or the AI service) and try again")
    _jobs.pop(model_id, None)


def _download(j: _Job) -> None:
    import httpx
    e = j.entry
    final = path_of(e)
    part = final + ".part"
    url = f"{HF}/{e['repo']}/resolve/main/{e['file']}"
    try:
        have = os.path.getsize(part) if os.path.isfile(part) else 0
        if have > e["size"]:
            os.remove(part)
            have = 0
        j.done = have
        if have < e["size"]:
            headers = {"User-Agent": "elder-mind-model-catalog"}
            if have:
                headers["Range"] = f"bytes={have}-"
            timeout = httpx.Timeout(30.0, read=60.0)
            with httpx.stream("GET", url, headers=headers, follow_redirects=True, timeout=timeout) as r:
                if r.status_code == 200 and have:             # the server ignored the range: start over
                    have = 0
                    j.done = 0
                elif r.status_code not in (200, 206):
                    raise RuntimeError(f"Hugging Face answered HTTP {r.status_code}")
                j.state = "downloading"
                t_last, n_last = time.perf_counter(), j.done
                with open(part, "ab" if have else "wb") as fh:
                    for chunk in r.iter_bytes(CHUNK):
                        if j.cancel:
                            j.state = "cancelled"
                            return
                        fh.write(chunk)
                        j.done += len(chunk)
                        now = time.perf_counter()
                        if now - t_last >= 0.5:
                            rate = (j.done - n_last) / (now - t_last)
                            j.speed = rate if j.speed == 0 else 0.7 * j.speed + 0.3 * rate
                            t_last, n_last = now, j.done
        if os.path.getsize(part) != e["size"]:
            raise RuntimeError(f"the download stopped early ({os.path.getsize(part) / 1e9:.2f} of "
                               f"{e['size'] / 1e9:.2f} GB): press Download to resume")
        if e.get("sha256"):
            j.state = "verifying"
            h = hashlib.sha256()
            with open(part, "rb") as fh:
                while block := fh.read(8 * CHUNK):
                    if j.cancel:
                        j.state = "cancelled"
                        return
                    h.update(block)
            if h.hexdigest() != e["sha256"]:
                os.remove(part)
                raise RuntimeError("the file is damaged (checksum does not match): it was deleted, download again")
        os.replace(part, final)
        j.state = "done"
    except Exception as exc:  # noqa: BLE001 - shown in the menu
        j.state = "error"
        j.error = (f"{type(exc).__name__}: {exc}" if not isinstance(exc, RuntimeError) else str(exc))[:240]
