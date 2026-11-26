# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-ab1ea700d37834330007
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
import json
import os
import platform
import shutil
import statistics
import subprocess
import sys
import threading
import time
import uuid

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODELS = os.path.join(ROOT, "models")
PROFILE_PATH = os.path.join(ROOT, "data", "hardware_profile.json")
RUNNER_DIR = os.path.join(ROOT, ".tools", "llama_cpp")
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
_VENDOR_KIND = {0x10DE: "nvidia", 0x1002: "amd", 0x8086: "intel", 0x5143: "qualcomm", 0x4D4F: "qualcomm"}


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


def _cpu_name() -> str:
    if os.name == "nt":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as k:
                return str(winreg.QueryValueEx(k, "ProcessorNameString")[0]).strip()
        except OSError:
            pass
    elif platform.system() == "Darwin":
        try:
            out = subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"],
                                 capture_output=True, text=True, timeout=2).stdout.strip()
            if out:
                return out
        except (OSError, subprocess.SubprocessError):
            pass
    elif os.path.isfile("/proc/cpuinfo"):
        try:
            for line in open("/proc/cpuinfo", "r", encoding="utf-8", errors="ignore"):
                if line.lower().startswith("model name"):
                    return line.split(":", 1)[1].strip()
        except OSError:
            pass
    return platform.processor() or platform.machine() or "CPU"


def _probe_nvidia() -> tuple[str, float] | None:
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=4,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout.strip()
        if out:
            name, mib = out.splitlines()[0].rsplit(",", 1)
            return name.strip(), float(mib) / 1024.0
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return None


def _probe_dxgi() -> list[dict]:
    """Enumerate Windows GPUs (NVIDIA/AMD/Intel/Qualcomm) via DXGI without WMI/CIM."""
    if os.name != "nt":
        return []
    try:
        class _LUID(ctypes.Structure):
            _fields_ = [("LowPart", ctypes.c_uint32), ("HighPart", ctypes.c_int32)]

        class _Desc(ctypes.Structure):
            _fields_ = [("Description", ctypes.c_wchar * 128), ("VendorId", ctypes.c_uint),
                        ("DeviceId", ctypes.c_uint), ("SubSysId", ctypes.c_uint), ("Revision", ctypes.c_uint),
                        ("DedicatedVideoMemory", ctypes.c_size_t), ("DedicatedSystemMemory", ctypes.c_size_t),
                        ("SharedSystemMemory", ctypes.c_size_t), ("AdapterLuid", _LUID), ("Flags", ctypes.c_uint)]
        dxgi = ctypes.windll.dxgi
        guid = uuid.UUID("{770aae78-f26f-4dba-a829-253c83d1b387}").bytes_le
        fac = ctypes.c_void_p()
        if dxgi.CreateDXGIFactory1(guid, ctypes.byref(fac)) != 0:
            return []
        vt = ctypes.cast(fac, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        enum_fn = ctypes.WINFUNCTYPE(ctypes.c_int32, ctypes.c_void_p, ctypes.c_uint, ctypes.POINTER(ctypes.c_void_p))(vt[12])
        rel_fn = ctypes.WINFUNCTYPE(ctypes.c_uint32, ctypes.c_void_p)
        gpus = []
        i = 0
        while True:
            adp = ctypes.c_void_p()
            if enum_fn(fac, i, ctypes.byref(adp)) != 0:
                break
            avt = ctypes.cast(adp, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
            get_desc = ctypes.WINFUNCTYPE(ctypes.c_int32, ctypes.c_void_p, ctypes.POINTER(_Desc))(avt[10])
            desc = _Desc()
            if get_desc(adp, ctypes.byref(desc)) == 0 and not (desc.Flags & 2):   # skip software adapter
                gpus.append({"name": desc.Description.strip(),
                             "kind": _VENDOR_KIND.get(desc.VendorId, "other"),
                             "vram_gb": desc.DedicatedVideoMemory / (1024 ** 3),
                             "shared_gb": desc.SharedSystemMemory / (1024 ** 3)})
            rel_fn(avt[2])(adp)
            i += 1
        rel_fn(vt[2])(fac)
        gpus.sort(key=lambda g: (g["kind"] == "nvidia", g["vram_gb"], g["shared_gb"]), reverse=True)
        return gpus
    except Exception:  # noqa: BLE001
        return []


def _probe_macos_gpu(ram_gb: float) -> tuple[str, str, float, float]:
    arch = platform.machine().lower()
    if arch == "arm64":
        return "Apple Silicon (Metal)", "apple", round(ram_gb * 0.75, 1), round(ram_gb * 0.75, 1)
    try:
        out = subprocess.run(["system_profiler", "SPDisplaysDataType", "-json"],
                             capture_output=True, text=True, timeout=4).stdout
        data = json.loads(out).get("SPDisplaysDataType", [])
        for d in data:
            name = str(d.get("sppci_model") or d.get("_name") or "")
            vram_txt = str(d.get("spdisplays_vram") or d.get("spdisplays_vram_shared") or "")
            gb = 0.0
            if "GB" in vram_txt:
                gb = float(vram_txt.split("GB")[0].split()[-1])
            elif "MB" in vram_txt:
                gb = float(vram_txt.split("MB")[0].split()[-1]) / 1024.0
            kind = "amd" if "amd" in name.lower() or "radeon" in name.lower() else ("intel" if "intel" in name.lower() else "other")
            if name:
                return name, kind, gb, 0.0
    except Exception:  # noqa: BLE001
        pass
    return "", "none", 0.0, 0.0


def _probe_linux_gpu() -> tuple[str, str, float]:
    try:
        for card in sorted(os.listdir("/sys/class/drm")):
            vpath = os.path.join("/sys/class/drm", card, "device", "vendor")
            if not os.path.isfile(vpath):
                continue
            vid = int(open(vpath, "r", encoding="utf-8").read().strip(), 16)
            kind = _VENDOR_KIND.get(vid, "other")
            vram_p = os.path.join("/sys/class/drm", card, "device", "mem_info_vram_total")
            vram = int(open(vram_p, "r", encoding="utf-8").read().strip()) / (1024 ** 3) if os.path.isfile(vram_p) else 0.0
            if kind in ("amd", "intel", "nvidia"):
                return f"{kind.upper()} GPU ({card})", kind, vram
    except (OSError, ValueError):
        pass
    return "", "none", 0.0


def llama_server_path() -> str:
    exe = "llama-server.exe" if os.name == "nt" else "llama-server"
    for p in (os.path.join(RUNNER_DIR, exe), shutil.which(exe) or ""):
        if p and os.path.isfile(p):
            return p
    return ""


def _llama_cpp_has_gpu() -> bool:
    try:
        from brain.llm.engine import _add_cuda_dll_dirs, _prepend_backend_path
        _prepend_backend_path()
        _add_cuda_dll_dirs()
        import llama_cpp
        return bool(llama_cpp.llama_supports_gpu_offload())
    except Exception:  # noqa: BLE001
        return False


def _recommended_backend(os_name: str, arch: str, gpu_kind: str, vulkan_ok: bool) -> str:
    if os_name == "Darwin":
        return "metal" if arch.lower() == "arm64" or gpu_kind == "amd" else "cpu"
    if gpu_kind == "nvidia":
        return "cuda"
    if gpu_kind in ("amd", "intel") and vulkan_ok:
        return "vulkan"
    if gpu_kind == "amd" and os_name == "Linux":
        return "rocm"
    return "cpu"


def _runner_meta() -> dict:
    p = os.path.join(RUNNER_DIR, "runner.json")
    try:
        with open(p, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def system(refresh: bool = False) -> dict:
    """Cross-platform CPU, RAM, GPU and inference backend capabilities (cached once unless refresh=True)."""
    global _system
    if _system is None or refresh:
        os_name, arch = platform.system(), platform.machine()
        ram = round(_ram_gb(), 1)
        cores = os.cpu_count() or 1
        cpu = _cpu_name()
        gpu, gpu_kind, vram, shared = "", "none", 0.0, 0.0
        nv = _probe_nvidia()
        if nv:
            gpu, gpu_kind, vram = nv[0], "nvidia", nv[1]
        elif os_name == "Windows":
            gpus = _probe_dxgi()
            if gpus:
                g = gpus[0]
                gpu, gpu_kind, vram, shared = g["name"], g["kind"], g["vram_gb"], g["shared_gb"]
        elif os_name == "Darwin":
            gpu, gpu_kind, vram, shared = _probe_macos_gpu(ram)
        else:
            gpu, gpu_kind, vram = _probe_linux_gpu()
        win_sys = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "System32")
        vulkan_ok = os_name != "Windows" or os.path.isfile(os.path.join(win_sys, "vulkan-1.dll"))
        rec_backend = _recommended_backend(os_name, arch, gpu_kind, vulkan_ok)
        srv = llama_server_path()
        srv_meta = _runner_meta()
        llama_gpu = _llama_cpp_has_gpu()
        if srv:
            active_backend = srv_meta.get("backend") or rec_backend
        elif llama_gpu:
            active_backend = "metal" if os_name == "Darwin" else ("cuda" if gpu_kind == "nvidia" else rec_backend)
        else:
            active_backend = "cpu"
        _system = {
            "os": os_name, "arch": arch, "cpu": cpu, "cores": cores,
            "ram_gb": ram, "gpu": gpu, "gpu_kind": gpu_kind,
            "vram_gb": round(vram, 1), "shared_gb": round(shared, 1),
            "vulkan_capable": bool(vulkan_ok and gpu_kind in ("amd", "intel", "nvidia")),
            "backend": active_backend, "recommended_backend": rec_backend,
            "llama_gpu": llama_gpu, "llama_server": srv,
        }
    return _system


def optimal_threads(cores: int) -> int:
    """Memory-bandwidth-friendly thread count (half logical cores, capped at 12)."""
    if cores >= 8:
        return max(4, min(12, cores // 2))
    return max(1, cores - 1 if cores > 2 else cores)


def calc_gpu_layers(size_bytes: int, sysinfo: dict, total_layers: int = 32) -> int:
    """-1 for full GPU, 0 for CPU-only, or proportional 1..total_layers-1 for hybrid CPU+GPU."""
    backend = sysinfo.get("backend")
    if backend == "cpu":
        return 0
    vram = float(sysinfo.get("vram_gb", 0.0))
    if vram <= 0.0:
        return 0
    size_gb = max(0.2, size_bytes / 1e9)
    need = size_gb + 0.6
    if vram >= need + 0.4:
        return -1
    usable = vram - 0.8
    if usable >= 0.8:
        return max(1, min(total_layers - 1, int(total_layers * usable / size_gb)))
    return 0


def hardware_signature(sysinfo: dict) -> str:
    return "|".join([
        str(sysinfo.get("os", "")), str(sysinfo.get("arch", "")),
        str(sysinfo.get("cpu", "")), str(sysinfo.get("gpu", "")),
        str(int(round(float(sysinfo.get("ram_gb", 0))))),
        str(int(round(float(sysinfo.get("vram_gb", 0))))),
        str(sysinfo.get("backend", "cpu")),
    ])


def recommend_config(sysinfo: dict, bench: dict | None = None) -> dict:
    """Choose optimal model size, GPU/CPU layer split, threads, fighter limit and pacing."""
    cores = int(sysinfo.get("cores", 4))
    ram = float(sysinfo.get("ram_gb", 8.0))
    vram = float(sysinfo.get("vram_gb", 0.0))
    backend = sysinfo.get("backend", "cpu")
    threads = optimal_threads(cores)
    best_first = None
    best_ngl = -1 if backend != "cpu" and vram >= 2.0 else 0
    if bench:
        valid_runs = [(k, v) for k, v in bench.items() if isinstance(v, dict) and v.get("first_key_p50") is not None]
        if valid_runs:
            best_k, best_v = min(valid_runs, key=lambda kv: kv[1]["first_key_p50"])
            best_first = float(best_v["first_key_p50"])
            best_ngl = int(best_v.get("n_gpu_layers", best_ngl))
            threads = int(best_v.get("n_threads", threads))
    if best_first is not None:
        if best_first < 0.4:
            rec_model, max_f, pacing = "qwen2.5-1.5b", 3, 0.0
        elif best_first < 1.5:
            rec_model, max_f, pacing = "qwen2.5-1.5b", 2, 0.0
        elif best_first < 4.0:
            rec_model, max_f, pacing = "qwen2.5-0.5b", 2, 0.5
        else:
            rec_model, max_f, pacing = "qwen2.5-0.5b", 2 if cores >= 12 else 1, 1.0
    elif backend != "cpu" and vram >= 6.0:
        rec_model, max_f, pacing = "qwen2.5-3b" if vram >= 8.0 else "qwen2.5-1.5b", 3, 0.0
    elif backend != "cpu" and vram >= 2.5:
        rec_model, max_f, pacing = "qwen2.5-1.5b", 2, 0.0
    elif cores >= 12 and ram >= 12.0:
        rec_model, max_f, pacing = "qwen2.5-0.5b", 2, 0.5
    else:
        rec_model, max_f, pacing = "qwen2.5-0.5b", 1, 1.5
    return {
        "signature": hardware_signature(sysinfo),
        "os": sysinfo.get("os", ""), "arch": sysinfo.get("arch", ""),
        "cpu": sysinfo.get("cpu", ""), "cores": cores,
        "gpu": sysinfo.get("gpu", ""), "gpu_kind": sysinfo.get("gpu_kind", "none"),
        "ram_gb": ram, "vram_gb": vram,
        "backend": backend, "recommended_backend": sysinfo.get("recommended_backend", "cpu"),
        "runner": "llama_server" if sysinfo.get("llama_server") else "llama_cpp",
        "n_gpu_layers": best_ngl,
        "n_threads": threads,
        "flash_attn": backend == "cuda",
        "recommended_model": rec_model,
        "max_local_fighters": max_f,
        "request_pacing_s": pacing,
        "first_key_p50": best_first,
        "bench_results": bench or {},
        "bench_date": time.strftime("%Y-%m-%d"),
    }


def load_hardware_profile() -> dict | None:
    try:
        with open(PROFILE_PATH, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def save_hardware_profile(profile: dict) -> None:
    os.makedirs(os.path.dirname(PROFILE_PATH), exist_ok=True)
    tmp = PROFILE_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(profile, fh, indent=2)
    os.replace(tmp, PROFILE_PATH)


def hardware_profile(refresh: bool = False) -> dict:
    """Return cached hardware profile when this machine + backend matches; otherwise compute & save."""
    sysinfo = system(refresh=refresh)
    sig = hardware_signature(sysinfo)
    saved = load_hardware_profile()
    if saved and saved.get("signature") == sig and not refresh:
        return saved
    prof = recommend_config(sysinfo)
    if sysinfo.get("os"):
        try:
            save_hardware_profile(prof)
        except OSError:
            pass
    return prof


def autotune(model_path: str | None = None, run_bench: bool = True) -> dict:
    """Detect hardware and (when run_bench=True and a model exists) benchmark CPU/hybrid/GPU configs."""
    sysinfo = system(refresh=True)
    if not model_path:
        for e in CATALOG:
            if installed(e):
                model_path = path_of(e)
                break
    bench = {}
    if run_bench and model_path and os.path.isfile(model_path):
        from brain.llm.engine import LlamaEngine
        from client.key_pilot import BRIEFING_SITUATION, MAX_TOKENS, few_shot_messages
        msgs = few_shot_messages(BRIEFING_SITUATION)
        size = os.path.getsize(model_path)
        cores = int(sysinfo.get("cores", 4))
        candidates = [{"label": f"cpu_t{optimal_threads(cores)}", "n_gpu_layers": 0, "n_threads": optimal_threads(cores)}]
        if sysinfo.get("llama_gpu") and sysinfo.get("vram_gb", 0) >= 1.5:
            ngl_full = calc_gpu_layers(size, sysinfo)
            candidates.insert(0, {"label": "gpu_auto", "n_gpu_layers": ngl_full, "n_threads": optimal_threads(cores)})
            if ngl_full == -1:
                candidates.insert(1, {"label": "hybrid_16", "n_gpu_layers": 16, "n_threads": optimal_threads(cores)})
        for c in candidates:
            try:
                eng = LlamaEngine(model_path=model_path, n_ctx=2048, n_gpu_layers=c["n_gpu_layers"],
                                  n_threads=c["n_threads"], flash_attn=(sysinfo["backend"] == "cuda"))
                times = []
                for _ in range(2):
                    t0 = time.perf_counter()
                    for _p in eng.stream(msgs, max_tokens=min(8, MAX_TOKENS), stop=["\n"]):
                        times.append(time.perf_counter() - t0)
                        break
                bench[c["label"]] = {
                    "load_s": round(eng.load_s, 2),
                    "first_key_p50": round(statistics.median(times), 3) if times else None,
                    "n_gpu_layers": c["n_gpu_layers"],
                    "n_threads": c["n_threads"],
                }
            except Exception as exc:  # noqa: BLE001
                bench[c["label"]] = {"error": str(exc)[:120]}
    prof = recommend_config(sysinfo, bench=bench)
    save_hardware_profile(prof)
    return prof


def fit(entry: dict, sysinfo: dict) -> tuple[str, str]:
    """("gpu" | "cpu" | "no", words): where the model would run on this PC."""
    need = entry["size"] / 1e9 + 0.6
    vram = float(sysinfo.get("vram_gb", 0.0))
    ram = float(sysinfo.get("ram_gb", 0.0))
    gpu = str(sysinfo.get("gpu", ""))
    gpu_kind = str(sysinfo.get("gpu_kind", "")).upper()
    backend = sysinfo.get("backend")
    if vram >= need + 0.4:
        if backend == "cpu" and gpu:
            rec = str(sysinfo.get("recommended_backend", "vulkan")).upper()
            return "cpu", f"{gpu} ({vram:.0f} GB) found, CPU runner active — install {rec} runner or use Ollama/LM Studio"
        tag = f" {gpu_kind}" if gpu_kind and gpu_kind != "NONE" else ""
        return "gpu", f"fits your GPU ({vram:.0f} GB{tag})"
    if backend not in (None, "cpu") and vram >= 1.5 and ram >= need + 1.0:
        return "cpu", f"hybrid GPU+CPU ({vram:.0f} GB VRAM + RAM): partial layer offload"
    if ram >= need + 2.0:
        if vram > 0:
            return "cpu", f"too big for your GPU ({vram:.0f} GB): hybrid/CPU offload, slower"
        return "cpu", f"no GPU detected ({gpu or 'CPU only'}): runs on the CPU, slowly"
    return "no", f"needs about {need + 2.0:.0f} GB of memory; this PC has {ram:.0f} GB"


def _runner_asset_tag(sysinfo: dict) -> tuple[str, str]:
    """Match official ggml-org/llama.cpp release archive substring for this OS + GPU."""
    os_name = sysinfo.get("os", platform.system())
    arch = sysinfo.get("arch", platform.machine()).lower()
    rec = sysinfo.get("recommended_backend", "cpu")
    if os_name == "Windows":
        if rec == "vulkan":
            return "vulkan", "bin-win-vulkan-x64.zip"
        if rec == "cuda":
            return "cuda", "bin-win-cuda-12.4-x64.zip"
        return "cpu", "bin-win-cpu-x64.zip"
    if os_name == "Darwin":
        if "arm" in arch:
            return "metal", "bin-macos-arm64.zip"
        return "cpu", "bin-macos-x64.zip"
    if rec == "vulkan":
        return "vulkan", "bin-ubuntu-vulkan-x64.zip"
    return "cpu", "bin-ubuntu-x64.zip"


def install_llama_server(timeout_s: float = 120.0) -> dict:
    """Download and extract the official llama-server binary matching this PC's GPU/OS."""
    import io
    import zipfile
    import httpx
    sysinfo = system(refresh=True)
    backend, suffix = _runner_asset_tag(sysinfo)
    rel = httpx.get("https://api.github.com/repos/ggml-org/llama.cpp/releases/latest",
                    headers={"User-Agent": "elder-mind-runner"}, timeout=15.0, follow_redirects=True)
    rel.raise_for_status()
    data = rel.json()
    asset = next((a for a in data.get("assets", []) if a.get("name", "").endswith(suffix)), None)
    if asset is None:
        raise RuntimeError(f"no official llama.cpp release asset matching {suffix}")
    os.makedirs(RUNNER_DIR, exist_ok=True)
    buf = io.BytesIO()
    with httpx.stream("GET", asset["browser_download_url"], follow_redirects=True, timeout=timeout_s) as r:
        r.raise_for_status()
        for chunk in r.iter_bytes(CHUNK):
            buf.write(chunk)
    buf.seek(0)
    with zipfile.ZipFile(buf) as zf:
        for member in zf.infolist():
            if member.is_dir():
                continue
            name = os.path.basename(member.filename)
            if not name:
                continue
            out_path = os.path.join(RUNNER_DIR, name)
            with zf.open(member) as src, open(out_path, "wb") as dst:
                shutil.copyfileobj(src, dst)
            if os.name != "nt" and name.startswith("llama-"):
                os.chmod(out_path, 0o755)
    exe = llama_server_path()
    if not exe:
        raise RuntimeError("downloaded archive did not contain llama-server")
    with open(os.path.join(RUNNER_DIR, "runner.json"), "w", encoding="utf-8") as fh:
        json.dump({"backend": backend, "asset": asset["name"], "tag": data.get("tag_name", "")}, fh, indent=2)
    prof = hardware_profile(refresh=True)
    return {"ok": True, "backend": backend, "runner": exe, "profile": prof}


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
    return {"models": out, "system": sysinfo, "hardware": hardware_profile(), "disk_free": free}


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
