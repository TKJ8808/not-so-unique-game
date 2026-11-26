# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-ac861ec1d146173bfd8c
"""Ownership signature for every source file of Elder Mind (sole owner: Tarun Kumar Jain).

Each source file starts with a two-line header:

    # Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
    # Original work of Tarun Kumar Jain. Signature: EM3-<20 hex>

The visible part names the owner. The signature is
HMAC-SHA256(secret key, "Tarun Kumar Jain|EM3|<path>") cut to 20 hex digits: only the
holder of the secret key can produce or check it, so a matching signature in a copied file is evidence
that it came from this work. The key is kept in the OS keyring (service "elder-mind-authorship"), never in
the repository; AUTHORS.md records a public fingerprint of the key, and the git history records when it
was committed. Only the owner may hold or import a backup copy of the key.

Headers of earlier versions (EM1, EM2) are recognised and replaced by `stamp`.

    python -m tools.authorship init      create the secret key (once) and print its public fingerprint
    python -m tools.authorship stamp     add or refresh the header in every source file
    python -m tools.authorship verify    check every header (with the key: also every signature)
    python -m tools.authorship check     headers present (no key needed; used by the tests)
    python -m tools.authorship export    print the secret key so it can be backed up offline (owner only)
    python -m tools.authorship import    store a backed-up key in this PC's keyring
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from brain.provenance import AUTHOR, LEGACY_NOTICES, NOTICE, VERSION  # noqa: E402

SERVICE, USER = "elder-mind-authorship", "Tarun Kumar Jain"     # keyring entry: where the existing key lives
COMMENT = {".py": "#", ".gd": "#", ".ps1": "#", ".gdshader": "//", ".js": "//", ".tex": "%", ".sty": "%",
           ".bib": "%"}
SKIP_DIRS = {".git", ".venv", ".tools", ".dist", "node_modules", ".godot", "__pycache__", ".pytest_cache",
             ".ruff_cache", ".vs", ".vscode", ".idea", "build", "dist", "data", "models", "logs",
             "addons", "assets", "export", "ElderRIng 5.8"}
LINE2 = re.compile(r"^(#|//|%) Original work of (.+?)\. Signature: ((EM\d)-[0-9a-f]{20})\s*$")


def source_files() -> list[str]:
    out = []
    for r, ds, fs in os.walk(ROOT):
        ds[:] = sorted(d for d in ds if d not in SKIP_DIRS)
        for f in sorted(fs):
            if os.path.splitext(f)[1] in COMMENT:
                out.append(os.path.relpath(os.path.join(r, f), ROOT).replace(os.sep, "/"))
    return out


def get_key() -> str | None:
    try:
        import keyring
        return keyring.get_password(SERVICE, USER)
    except Exception:  # noqa: BLE001 - no keyring backend: headers can still be checked
        return None


def signature(key: str, rel: str) -> str:
    msg = f"{AUTHOR}|{VERSION}|{rel}".encode("utf-8")
    return f"{VERSION}-" + hmac.new(key.encode("utf-8"), msg, hashlib.sha256).hexdigest()[:20]


def key_fingerprint(key: str) -> str:
    return hashlib.sha256(f"EM1-commit|{key}".encode("utf-8")).hexdigest()[:32]


def header(rel: str, key: str) -> list[str]:
    c = COMMENT[os.path.splitext(rel)[1]]
    return [f"{c} {NOTICE}", f"{c} Original work of {AUTHOR}. Signature: {signature(key, rel)}"]


def _split(lines: list[str], rel: str):
    """(lines that must stay first: shebang / encoding cookie, existing header or None, the rest)."""
    head = []
    i = 0
    if rel.endswith(".py"):
        while i < len(lines) and i < 2 and (lines[i].startswith("#!") or re.match(r"^#.*coding[:=]", lines[i])):
            head.append(lines[i])
            i += 1
    old = None
    if i + 1 < len(lines) and any(n in lines[i] for n in (NOTICE,) + LEGACY_NOTICES) and LINE2.match(lines[i + 1]):
        old = lines[i:i + 2]
        i += 2
    return head, old, lines[i:]


def _current(old: list[str]) -> bool:
    """The header is the current version (owners, notice and version tag), not an EM1 header."""
    m = LINE2.match(old[1])
    return NOTICE in old[0] and m is not None and m.group(2) == AUTHOR and m.group(4) == VERSION


def stamp(key: str) -> tuple[int, int]:
    changed = total = 0
    for rel in source_files():
        path = os.path.join(ROOT, rel)
        with open(path, "r", encoding="utf-8", newline="") as fh:
            text = fh.read()
        bom = text.startswith("\ufeff")
        body = text[1:] if bom else text
        nl = "\r\n" if "\r\n" in body else "\n"
        lines = body.split(nl)
        head, old, rest = _split(lines, rel)
        new = header(rel, key)
        total += 1
        if old == new:
            continue
        out = nl.join(head + new + rest)
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(("\ufeff" if bom else "") + out)
        changed += 1
    return changed, total


def verify(key: str | None) -> dict:
    missing, outdated, bad, ok = [], [], [], 0
    for rel in source_files():
        with open(os.path.join(ROOT, rel), "r", encoding="utf-8") as fh:
            lines = fh.read().lstrip("\ufeff").splitlines()
        _head, old, _rest = _split(lines, rel)
        if old is None:
            missing.append(rel)
            continue
        if not _current(old):
            outdated.append(rel)                         # an EM1 (sole-owner) header: run stamp
            continue
        if key is not None and LINE2.match(old[1]).group(3) != signature(key, rel):
            bad.append(rel)
            continue
        ok += 1
    return {"files": ok + len(missing) + len(outdated) + len(bad), "ok": ok, "missing_header": missing + outdated,
            "outdated_header": outdated, "bad_signature": bad, "signatures_checked": key is not None}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["init", "stamp", "verify", "check", "export", "import"])
    a = ap.parse_args()
    key = get_key()
    if a.what == "init":
        if key is None:
            import secrets

            import keyring
            key = secrets.token_hex(32)
            keyring.set_password(SERVICE, USER, key)
            print("created a new secret signing key in the OS keyring")
        print("public key fingerprint:", key_fingerprint(key))
    elif a.what == "stamp":
        if key is None:
            raise SystemExit("no signing key: run  python -m tools.authorship init  first")
        changed, total = stamp(key)
        print(f"stamped {changed} of {total} source files")
    elif a.what in ("verify", "check"):
        r = verify(key if a.what == "verify" else None)
        print(f"{r['ok']}/{r['files']} files signed ({VERSION}: {AUTHOR}); missing or outdated header: "
              f"{len(r['missing_header'])}; bad signature: {len(r['bad_signature'])}; "
              f"signatures checked: {r['signatures_checked']}")
        for rel in r["missing_header"][:20] + r["bad_signature"][:20]:
            print("  ", rel)
        if r["missing_header"] or r["bad_signature"]:
            raise SystemExit(1)
    elif a.what == "export":
        if key is None:
            raise SystemExit("no signing key in the keyring")
        print(key)
    elif a.what == "import":
        import getpass

        import keyring
        new = getpass.getpass("signing key from the other owner (input hidden): ").strip()
        if not re.fullmatch(r"[0-9a-f]{64}", new):
            raise SystemExit("that is not an Elder Mind signing key (64 hex digits)")
        if key is not None and key != new:
            raise SystemExit("this PC already holds a different key; nothing changed")
        keyring.set_password(SERVICE, USER, new)
        print("key stored; public key fingerprint:", key_fingerprint(new))


if __name__ == "__main__":
    main()
