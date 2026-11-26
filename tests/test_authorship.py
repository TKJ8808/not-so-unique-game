# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-31ff58920ba052a5359a
"""Every source file carries the current ownership header of Tarun Kumar Jain (AUTHORS.md)."""
from tools.authorship import verify


def test_every_source_file_has_the_authorship_header():
    r = verify(None)
    assert r["files"] > 200
    assert r["missing_header"] == [], "run: python -m tools.authorship stamp"
