# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-27187fe5fc9458ef4549
"""Fetch /admin/status from the local brain server (reads data/admin.key).

    python -m tools.admin_status            # pretty JSON
    python -m tools.admin_status llm        # one section
"""
import json
import sys

import httpx

from tools.sim_client import read_key


def fetch(host: str = "127.0.0.1", port: int = 8000) -> dict:
    r = httpx.get(f"http://{host}:{port}/admin/status", headers={"x-admin-key": read_key("admin.key")}, timeout=10)
    r.raise_for_status()
    return r.json()


if __name__ == "__main__":
    data = fetch()
    if len(sys.argv) > 1:
        data = data.get(sys.argv[1])
    print(json.dumps(data, indent=2, default=str))
