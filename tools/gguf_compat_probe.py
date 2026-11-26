# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-77e02d4bfe2489bd083c
"""Check whether this PC's llama.cpp build can load a Hugging Face GGUF, without downloading it.

    python tools/gguf_compat_probe.py REPO FILE [REPO FILE ...]

For each file: download only the header (metadata and tensor list, a few MB), write a file of the
full size with zeros for the weights, then load it with the game's engine and run one chat turn
through the file's own chat template. Loading checks the architecture, the pre-tokenizer and the
tensor list; the chat turn checks the template. The answer itself is garbage (zero weights).
Each probe runs in its own process, so a crash in llama.cpp cannot take the others down.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def _header(repo: str, filename: str, path: str) -> dict:
    import httpx

    from tools.gguf_peek import _Reader, peek
    info = peek(repo, filename)
    url = f"https://huggingface.co/{repo}/resolve/main/{filename}"
    with httpx.Client(headers={"User-Agent": "elder-mind-catalog"}) as c:
        r = _Reader(url, c)
        r.take(4)
        _v, n_tensors, n_kv = r.num("I"), r.num("Q"), r.num("Q")
        for _ in range(n_kv):
            r.string()
            r.value(r.num("I"))
        for _ in range(n_tensors):
            r.string()
            nd = r.num("I")
            r.take(8 * nd + 4 + 8)
        end = r.pos
        r._need(min(info["size"], end + 65536) - r.pos)
        head = r.buf[:min(len(r.buf), info["size"])]
    with open(path, "wb") as fh:
        fh.write(head)
        fh.truncate(info["size"])
    return info


def _load(path: str) -> dict:
    from brain.llm.engine import LlamaEngine
    from client.pilot import SCHEMA, SYSTEM_PROMPT
    eng = LlamaEngine(path, max_tokens=4)
    out = {"loaded": True, "prompt_format": eng.prompt_format, "gpu": eng.gpu}
    try:
        eng.chat(SYSTEM_PROMPT, "You are at full health. One enemy is 20 m away.", SCHEMA)
        out["chat"] = "ok"
    except Exception as exc:  # noqa: BLE001
        out["chat"] = f"{type(exc).__name__}: {exc}"[:300]
    return out


if __name__ == "__main__":
    if sys.argv[1:2] == ["--load"]:
        try:
            print("PROBE " + json.dumps(_load(sys.argv[2])), flush=True)
        except Exception as exc:  # noqa: BLE001
            print("PROBE " + json.dumps({"loaded": False, "error": f"{type(exc).__name__}: {exc}"[:300]}), flush=True)
        sys.exit(0)
    args = sys.argv[1:]
    tmp = tempfile.mkdtemp(prefix="gguf_probe_")
    for i in range(0, len(args), 2):
        repo, filename = args[i], args[i + 1]
        path = os.path.join(tmp, filename)
        res: dict = {"repo": repo, "file": filename}
        try:
            info = _header(repo, filename, path)
            res.update({k: info[k] for k in ("arch", "pre", "size")})
            p = subprocess.run([sys.executable, __file__, "--load", path], capture_output=True, text=True,
                               timeout=600, cwd=ROOT)
            line = next((ln for ln in p.stdout.splitlines() if ln.startswith("PROBE ")), None)
            if line:
                res.update(json.loads(line[6:]))
            else:
                tail = (p.stderr or p.stdout).strip().splitlines()[-3:]
                res.update({"loaded": False, "error": f"exit {p.returncode}: " + " | ".join(tail)[:300]})
        except Exception as exc:  # noqa: BLE001
            res["error"] = f"{type(exc).__name__}: {exc}"[:300]
        finally:
            if os.path.exists(path):
                os.remove(path)
        print(json.dumps(res), flush=True)
    os.rmdir(tmp)
