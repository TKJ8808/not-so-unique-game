# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-0f2adc416e3a80b26181
"""Back up the brain server's data while it runs.

    python -m tools.backup                 # one backup into data/backups/<timestamp>/
    python -m tools.backup --keep 14       # also remove the oldest backups made by this tool beyond 14
    python -m tools.backup --list

Copies:
- data/brain.db through SQLite's online backup API (consistent even while the server writes)
- data/policies/live/ (policy snapshots and state.json)
- data/server_config.json, if present
Secrets (secret.key, admin.key, client_api_key) are NOT copied; keep them separately.
Only folders containing the marker file BACKUP_OK written by this tool are ever removed by --keep.

Nightly at 03:00 with Windows Task Scheduler (run once in a terminal; asks for nothing else):
    schtasks /Create /SC DAILY /ST 03:00 /TN "AdaptiveArenaBackup" ^
      /TR "\"W:\\cappastone\\game\\.venv\\Scripts\\python.exe\" -m tools.backup --keep 14" /F
(The task runs in the repo directory only if you set "Start in"; otherwise use --root.)
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sqlite3
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MARKER = "BACKUP_OK"


def backup(root: str = ROOT) -> str:
    data = os.path.join(root, "data")
    dest = os.path.join(data, "backups", time.strftime("%Y%m%d_%H%M%S"))
    os.makedirs(dest, exist_ok=False)
    info = {"created": time.time(), "files": []}
    db = os.path.join(data, "brain.db")
    if os.path.exists(db):
        src = sqlite3.connect(db)
        dst = sqlite3.connect(os.path.join(dest, "brain.db"))
        with dst:
            src.backup(dst)
        dst.close()
        src.close()
        info["files"].append("brain.db")
    live = os.path.join(data, "policies", "live")
    if os.path.isdir(live):
        shutil.copytree(live, os.path.join(dest, "policies_live"))
        info["files"].append("policies_live/")
    cfg = os.path.join(data, "server_config.json")
    if os.path.exists(cfg):
        shutil.copy2(cfg, dest)
        info["files"].append("server_config.json")
    with open(os.path.join(dest, MARKER), "w", encoding="utf-8") as fh:
        json.dump(info, fh, indent=2)
    return dest


def list_backups(root: str = ROOT) -> list[str]:
    base = os.path.join(root, "data", "backups")
    if not os.path.isdir(base):
        return []
    return sorted(os.path.join(base, d) for d in os.listdir(base)
                  if os.path.exists(os.path.join(base, d, MARKER)))


def prune(keep: int, root: str = ROOT) -> list[str]:
    removed = []
    for d in list_backups(root)[:-keep] if keep > 0 else []:
        shutil.rmtree(d)
        removed.append(d)
    return removed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep", type=int, default=0, help="keep only the newest N backups made by this tool")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--root", default=ROOT)
    a = ap.parse_args()
    if a.list:
        for d in list_backups(a.root):
            print(d)
        return
    print("backup written to", backup(a.root))
    for d in prune(a.keep, a.root):
        print("removed old backup", d)


if __name__ == "__main__":
    main()
