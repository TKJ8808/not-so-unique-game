# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-7c4b4093fe5e8270cc62
import os
import sqlite3
import time

from tools.backup import MARKER, backup, list_backups, prune


def test_backup_copies_db_and_policies_and_prunes(tmp_path):
    data = tmp_path / "data"
    (data / "policies" / "live").mkdir(parents=True)
    (data / "policies" / "live" / "v00001.npz").write_bytes(b"x")
    con = sqlite3.connect(data / "brain.db")
    con.execute("CREATE TABLE t (a INTEGER)")
    con.execute("INSERT INTO t VALUES (42)")
    con.commit()
    dests = []
    for _ in range(3):
        dests.append(backup(str(tmp_path)))
        time.sleep(1.05)   # folder names have one-second resolution
    for d in dests:
        assert os.path.exists(os.path.join(d, MARKER))
        assert os.path.exists(os.path.join(d, "policies_live", "v00001.npz"))
        c = sqlite3.connect(os.path.join(d, "brain.db"))
        assert c.execute("SELECT a FROM t").fetchone() == (42,)
        c.close()   # Windows cannot delete an open database file
    (data / "backups" / "not_ours").mkdir()
    removed = prune(1, str(tmp_path))
    assert len(removed) == 2 and list_backups(str(tmp_path)) == [dests[-1]]
    assert (data / "backups" / "not_ours").exists()   # folders without the marker are never removed
    con.close()
