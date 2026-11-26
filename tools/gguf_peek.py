# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-5bed0ff362a34e073fe3
"""Read a GGUF file's header from Hugging Face without downloading the whole file.

    python tools/gguf_peek.py bartowski/Llama-3.2-1B-Instruct-GGUF Llama-3.2-1B-Instruct-Q4_K_M.gguf

Prints the size, architecture, pre-tokenizer, context length, whether there is a chat template,
and unusual tensors (rope_freqs, rope_factors), using HTTP range requests (a few MB).
"""
from __future__ import annotations

import json
import struct
import sys

import httpx

HF = "https://huggingface.co"
_TYPES = {0: "B", 1: "b", 2: "H", 3: "h", 4: "I", 5: "i", 6: "f", 7: "?", 10: "Q", 11: "q", 12: "d"}


class _Reader:
    def __init__(self, url: str, client: httpx.Client):
        self.url, self.client = url, client
        self.buf, self.pos = b"", 0

    def _need(self, n: int) -> None:
        while self.pos + n > len(self.buf):
            want = max(4 << 20, self.pos + n - len(self.buf))
            r = self.client.get(self.url, headers={"Range": f"bytes={len(self.buf)}-{len(self.buf) + want - 1}"},
                                follow_redirects=True, timeout=60)
            r.raise_for_status()
            if not r.content:
                raise EOFError("end of file")
            self.buf += r.content

    def take(self, n: int) -> bytes:
        self._need(n)
        b = self.buf[self.pos:self.pos + n]
        self.pos += n
        return b

    def num(self, fmt: str):
        return struct.unpack("<" + fmt, self.take(struct.calcsize(fmt)))[0]

    def string(self) -> str:
        return self.take(self.num("Q")).decode("utf-8", "replace")

    def value(self, t: int):
        if t == 8:
            return self.string()
        if t == 9:
            et, n = self.num("I"), self.num("Q")
            if et == 8:
                for _ in range(n):
                    self.string()
                return f"<{n} strings>"
            self.take(n * struct.calcsize(_TYPES[et]))
            return f"<{n} values>"
        return self.num(_TYPES[t])


def peek(repo: str, filename: str) -> dict:
    url = f"{HF}/{repo}/resolve/main/{filename}"
    with httpx.Client(headers={"User-Agent": "elder-mind-catalog"}) as c:
        head = c.head(url, follow_redirects=False, timeout=30)
        size = int(head.headers.get("x-linked-size") or head.headers.get("content-length") or 0)
        sha = head.headers.get("x-linked-etag", "").strip('"')
        r = _Reader(url, c)
        if r.take(4) != b"GGUF":
            raise ValueError("not a GGUF file")
        version, n_tensors, n_kv = r.num("I"), r.num("Q"), r.num("Q")
        kv = {}
        for _ in range(n_kv):
            k = r.string()
            kv[k] = r.value(r.num("I"))
        names = []
        for _ in range(n_tensors):
            names.append(r.string())
            nd = r.num("I")
            r.take(8 * nd + 4 + 8)
    arch = kv.get("general.architecture")
    return {"repo": repo, "file": filename, "size": size, "sha256": sha, "gguf_version": version, "arch": arch,
            "pre": kv.get("tokenizer.ggml.pre"), "tokenizer": kv.get("tokenizer.ggml.model"),
            "ctx": kv.get(f"{arch}.context_length"), "chat_template": "tokenizer.chat_template" in kv,
            "rope_scaling": kv.get(f"{arch}.rope.scaling.type"), "tensors": n_tensors,
            "special_tensors": sorted({n for n in names if "rope" in n}),
            "name": kv.get("general.name")}


if __name__ == "__main__":
    args = sys.argv[1:]
    for i in range(0, len(args), 2):
        try:
            print(json.dumps(peek(args[i], args[i + 1])), flush=True)
        except Exception as exc:  # noqa: BLE001
            print(json.dumps({"repo": args[i], "file": args[i + 1], "error": f"{type(exc).__name__}: {exc}"[:300]}),
                  flush=True)
