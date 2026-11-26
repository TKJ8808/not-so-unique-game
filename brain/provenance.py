# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-0fb884ec7f0a839e297f
"""Ownership of Elder Mind: Tarun Kumar Jain (sole owner).

OWNERS holds the copyright notice, the keyed signatures in every source file header (tools/authorship.py)
and the project fingerprint. AUTHOR is the owner's name as one line; the game and the AI service show it.
FINGERPRINT is a public, stable value derived from the project name and the owner; the AI service reports
it on /v1/health and tools/experiments put it in their reports, so copies of the code or its outputs
carry it. The report of the project has four authors (docs/project_report/latex/config.tex); ownership of
the code, the name and the other assets is recorded here and in AUTHORS.md.

Version history of the header and fingerprint:
  EM1  (until 2026-11-15)  sole owner Tarun Kumar Jain; fingerprint EM1-C64E863DA2D3A9DF
  EM2  (from 2026-11-15)   joint owners Tarun Kumar Jain and Nirmit Srivastava; fingerprint EM2-573226FF20968358
  EM3  (from 2026-11-26)   sole owner Tarun Kumar Jain
"""
from __future__ import annotations

import hashlib

OWNERS = ("Tarun Kumar Jain",)
AUTHOR = " and ".join(OWNERS)
PROJECT = "Elder Mind"
YEAR = 2026
VERSION = "EM3"
NOTICE = f"{PROJECT} (c) {YEAR} {AUTHOR}. All rights reserved."
FINGERPRINT = VERSION + "-" + hashlib.sha256(f"{PROJECT}|{AUTHOR}|{VERSION}".encode("utf-8")).hexdigest()[:16].upper()

# Earlier headers, recognised so that `python -m tools.authorship stamp` replaces them instead of adding a
# second header. They are never written again.
LEGACY_NOTICES = (
    f"{PROJECT} (c) {YEAR} Tarun Kumar Jain. All rights reserved.",
    f"{PROJECT} (c) {YEAR} Tarun Kumar Jain and Nirmit Srivastava. All rights reserved.",
)
LEGACY_FINGERPRINTS = {"EM1": "EM1-C64E863DA2D3A9DF", "EM2": "EM2-573226FF20968358"}
