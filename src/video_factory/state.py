from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from .hashing import sha256_file


def now() -> str:
    return datetime.now(UTC).isoformat()


@dataclass(frozen=True)
class CacheResult:
    valid: bool
    reason: str


class StateStore:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(
            """
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS runs (
                run_id TEXT PRIMARY KEY,
                input_hash TEXT NOT NULL,
                status TEXT NOT NULL,
                started_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                last_error TEXT
            );
            CREATE TABLE IF NOT EXISTS steps (
                run_id TEXT NOT NULL,
                name TEXT NOT NULL,
                cache_key TEXT NOT NULL,
                status TEXT NOT NULL,
                started_at TEXT NOT NULL,
                ended_at TEXT,
                details_json TEXT NOT NULL DEFAULT '{}',
                PRIMARY KEY (run_id, name)
            );
            CREATE TABLE IF NOT EXISTS artifacts (
                run_id TEXT NOT NULL,
                step_name TEXT NOT NULL,
                path TEXT NOT NULL,
                sha256 TEXT NOT NULL,
                size_bytes INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                PRIMARY KEY (run_id, step_name, path)
            );
            """
        )

    def begin_run(self, run_id: str, input_hash: str) -> None:
        stamp = now()
        self.db.execute(
            """INSERT INTO runs(run_id,input_hash,status,started_at,updated_at,last_error)
               VALUES(?,?,?,?,?,NULL)
               ON CONFLICT(run_id) DO UPDATE SET status='RUNNING',updated_at=excluded.updated_at,last_error=NULL""",
            (run_id, input_hash, "RUNNING", stamp, stamp),
        )
        self.db.commit()

    def finish_run(self, run_id: str, status: str, error: str | None = None) -> None:
        self.db.execute(
            "UPDATE runs SET status=?,updated_at=?,last_error=? WHERE run_id=?",
            (status, now(), error, run_id),
        )
        self.db.commit()

    def cache_status(self, run_id: str, name: str, cache_key: str, outputs: list[Path]) -> CacheResult:
        step = self.db.execute(
            "SELECT * FROM steps WHERE run_id=? AND name=?", (run_id, name)
        ).fetchone()
        if step is None:
            return CacheResult(False, "no_state")
        if step["status"] != "DONE":
            return CacheResult(False, f"status_{step['status'].lower()}")
        if step["cache_key"] != cache_key:
            return CacheResult(False, "cache_key_changed")
        records = {
            row["path"]: row
            for row in self.db.execute(
                "SELECT * FROM artifacts WHERE run_id=? AND step_name=?", (run_id, name)
            )
        }
        for output in outputs:
            key = str(output.resolve())
            record = records.get(key)
            if record is None:
                return CacheResult(False, "artifact_untracked")
            if not output.is_file():
                return CacheResult(False, "missing_output")
            if output.stat().st_size != record["size_bytes"]:
                return CacheResult(False, "size_changed")
            if sha256_file(output) != record["sha256"]:
                return CacheResult(False, "hash_changed")
        return CacheResult(True, "valid")

    def start_step(self, run_id: str, name: str, cache_key: str) -> None:
        stamp = now()
        self.db.execute(
            """INSERT INTO steps(run_id,name,cache_key,status,started_at,ended_at,details_json)
               VALUES(?,?,?,?,?,NULL,'{}')
               ON CONFLICT(run_id,name) DO UPDATE SET cache_key=excluded.cache_key,
               status='RUNNING',started_at=excluded.started_at,ended_at=NULL,details_json='{}'""",
            (run_id, name, cache_key, "RUNNING", stamp),
        )
        self.db.execute("DELETE FROM artifacts WHERE run_id=? AND step_name=?", (run_id, name))
        self.db.commit()

    def finish_step(self, run_id: str, name: str, outputs: list[Path], details: dict) -> None:
        stamp = now()
        for output in outputs:
            self.db.execute(
                "INSERT INTO artifacts(run_id,step_name,path,sha256,size_bytes,created_at) VALUES(?,?,?,?,?,?)",
                (run_id, name, str(output.resolve()), sha256_file(output), output.stat().st_size, stamp),
            )
        self.db.execute(
            "UPDATE steps SET status='DONE',ended_at=?,details_json=? WHERE run_id=? AND name=?",
            (stamp, json.dumps(details, ensure_ascii=False, sort_keys=True), run_id, name),
        )
        self.db.commit()

    def fail_step(self, run_id: str, name: str, error: str) -> None:
        self.db.execute(
            "UPDATE steps SET status='FAILED',ended_at=?,details_json=? WHERE run_id=? AND name=?",
            (now(), json.dumps({"error": error}, ensure_ascii=False), run_id, name),
        )
        self.db.commit()

    def close(self) -> None:
        self.db.close()
