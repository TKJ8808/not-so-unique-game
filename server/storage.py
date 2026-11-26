# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-72487348dd76d6b04247
"""SQLite storage for the brain server (data/brain.db, WAL). Parameterized SQL only."""
from __future__ import annotations

import gzip
import json
import sqlite3
import threading
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS players (anon_id TEXT PRIMARY KEY, consent_version TEXT NOT NULL, created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS sessions (token_hash TEXT PRIMARY KEY, anon_id TEXT NOT NULL, created_at REAL NOT NULL,
    ip_hash TEXT);
CREATE TABLE IF NOT EXISTS matches (id TEXT PRIMARY KEY, anon_id TEXT, role TEXT NOT NULL, started REAL NOT NULL,
    ended REAL, outcome TEXT, policy_version_start INTEGER, policy_version_end INTEGER, schema_version INTEGER,
    level INTEGER, client_version TEXT);
CREATE TABLE IF NOT EXISTS windows (match_id TEXT NOT NULL, window INTEGER NOT NULL, anon_id TEXT, t0 REAL, t1 REAL,
    plan TEXT, propensity REAL, probs_json TEXT, x_json TEXT, archetype_pred TEXT, advantage REAL, reward REAL,
    idle INTEGER, in_band INTEGER, counter_eff REAL, order_source TEXT, used_for_update INTEGER,
    plausible INTEGER, policy_version INTEGER, schema_version INTEGER, features_json TEXT,
    PRIMARY KEY (match_id, window));
CREATE TABLE IF NOT EXISTS event_batches (match_id TEXT NOT NULL, window INTEGER NOT NULL, anon_id TEXT,
    n_events INTEGER, blob BLOB);
CREATE INDEX IF NOT EXISTS idx_windows_anon ON windows(anon_id);
CREATE INDEX IF NOT EXISTS idx_matches_anon ON matches(anon_id);
"""


class Storage:
    def __init__(self, path: str):
        self.path = path
        self._lock = threading.Lock()
        self.con = sqlite3.connect(path, check_same_thread=False)
        self.con.execute("PRAGMA journal_mode=WAL")
        self.con.execute("PRAGMA synchronous=NORMAL")
        self.con.executescript(SCHEMA)
        self.con.commit()

    def close(self):
        with self._lock:
            self.con.close()

    # ------------------------------------------------------------ players
    def add_player(self, anon_id: str, consent_version: str) -> None:
        with self._lock:
            self.con.execute("INSERT OR IGNORE INTO players(anon_id, consent_version, created_at) VALUES (?,?,?)",
                             (anon_id, consent_version, time.time()))
            self.con.commit()

    def add_session(self, token_hash: str, anon_id: str, ip_hash: str) -> None:
        with self._lock:
            self.con.execute("INSERT OR REPLACE INTO sessions(token_hash, anon_id, created_at, ip_hash) VALUES (?,?,?,?)",
                             (token_hash, anon_id, time.time(), ip_hash))
            self.con.commit()

    def player_exists(self, anon_id: str) -> bool:
        with self._lock:
            return self.con.execute("SELECT 1 FROM players WHERE anon_id=?", (anon_id,)).fetchone() is not None

    def delete_player(self, anon_id: str) -> dict:
        with self._lock:
            counts = {}
            for table in ("event_batches", "windows", "matches", "sessions", "players"):
                cur = self.con.execute(f"DELETE FROM {table} WHERE anon_id=?", (anon_id,))  # table names are constants
                counts[table] = cur.rowcount
            self.con.commit()
        return counts

    # ------------------------------------------------------------ matches
    def start_match(self, match_id: str, anon_id: str | None, role: str, policy_version: int, schema_version: int,
                    level: int, client_version: str) -> None:
        with self._lock:
            self.con.execute("INSERT OR REPLACE INTO matches(id, anon_id, role, started, policy_version_start,"
                             " schema_version, level, client_version) VALUES (?,?,?,?,?,?,?,?)",
                             (match_id, anon_id, role, time.time(), policy_version, schema_version, level, client_version))
            self.con.commit()

    def end_match(self, match_id: str, outcome: str, policy_version: int) -> None:
        with self._lock:
            self.con.execute("UPDATE matches SET ended=?, outcome=?, policy_version_end=? WHERE id=?",
                             (time.time(), outcome, policy_version, match_id))
            self.con.commit()

    def add_windows(self, anon_id: str | None, records: list[dict], events_by_window: dict) -> None:
        if not records:
            return
        rows, blobs = [], []
        for r in records:
            rows.append((r["match_id"], r["window"], anon_id, r["t0"], r["t1"], r["plan"], r["propensity"],
                         json.dumps(r["probs"]), json.dumps(r["x"]), r["archetype_pred"], r["advantage"], r["reward"],
                         int(r["idle"]), int(r["in_band"]), r["counter_eff"], r["order_source"],
                         int(r.get("used_for_update", False)), int(r.get("plausible", True)), r["policy_version"],
                         r["schema_version"], json.dumps(_finite(r["features"]))))
            evs = events_by_window.get(r["window"], [])
            blobs.append((r["match_id"], r["window"], anon_id, len(evs),
                          gzip.compress(json.dumps(evs, separators=(",", ":")).encode())))
        with self._lock:
            self.con.executemany("INSERT OR REPLACE INTO windows VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
            self.con.executemany("INSERT INTO event_batches VALUES (?,?,?,?,?)", blobs)
            self.con.commit()

    # ------------------------------------------------------------ queries
    def recent_windows(self, limit: int = 5000) -> list[tuple]:
        with self._lock:
            return self.con.execute("SELECT x_json, plan, reward, archetype_pred FROM windows WHERE idle=0 "
                                    "ORDER BY rowid DESC LIMIT ?", (limit,)).fetchall()

    def stats(self) -> dict:
        with self._lock:
            c = self.con
            out = {
                "players": c.execute("SELECT COUNT(*) FROM players").fetchone()[0],
                "matches": c.execute("SELECT COUNT(*) FROM matches").fetchone()[0],
                "matches_ended": c.execute("SELECT COUNT(*) FROM matches WHERE ended IS NOT NULL").fetchone()[0],
                "windows": c.execute("SELECT COUNT(*) FROM windows").fetchone()[0],
                "windows_used_for_update": c.execute("SELECT COUNT(*) FROM windows WHERE used_for_update=1").fetchone()[0],
                "windows_implausible": c.execute("SELECT COUNT(*) FROM windows WHERE plausible=0").fetchone()[0],
            }
            day = time.time() - 86400
            out["matches_last_24h"] = c.execute("SELECT COUNT(*) FROM matches WHERE started>?", (day,)).fetchone()[0]
            row = c.execute("SELECT AVG(reward), AVG(in_band), AVG(order_source='llm') FROM windows WHERE idle=0"
                            " AND rowid > (SELECT COALESCE(MAX(rowid),0)-500 FROM windows)").fetchone()
            out["recent_mean_reward"], out["recent_band_attainment"], out["recent_llm_share"] = row
            out["plans_by_archetype"] = [
                {"archetype": a, "plan": p, "n": n} for a, p, n in
                c.execute("SELECT archetype_pred, plan, COUNT(*) FROM windows GROUP BY archetype_pred, plan")]
            out["matches_per_day"] = [
                {"day": d, "n": n} for d, n in
                c.execute("SELECT date(started, 'unixepoch'), COUNT(*) FROM matches GROUP BY 1 ORDER BY 1 DESC LIMIT 14")]
        return out


def _finite(d: dict) -> dict:
    import math
    return {k: (None if isinstance(v, float) and (math.isnan(v) or math.isinf(v)) else v) for k, v in d.items()}
