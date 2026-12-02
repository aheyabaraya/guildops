"""Job and issue storage. SQLite locally; the same columns as ingest_tables.sql for Postgres.

Rows hold ids, status, hashes, counts and issue rows (no values, no names). Postgres writing
is the same four statements against guildops_v07.ingest_jobs / ingest_issues once min applies
the table SQL; it is not wired here.
"""

from __future__ import annotations

import json
import secrets
import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

STATUSES = ("queued", "running", "confirmed", "needs_review", "unchanged", "failed")
SCHEMA = """
CREATE TABLE IF NOT EXISTS ingest_jobs (
  id TEXT PRIMARY KEY,
  guild TEXT NOT NULL,
  game TEXT NOT NULL,
  workbook_ref TEXT NOT NULL,
  actor TEXT NOT NULL,
  status TEXT NOT NULL,
  step TEXT,
  run_id TEXT,
  workbook_sha256 TEXT,
  confirmed_hash TEXT,
  summary_json TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  fresh_classify INTEGER NOT NULL DEFAULT 0,
  rerun_of TEXT
);
CREATE TABLE IF NOT EXISTS ingest_issues (
  id INTEGER PRIMARY KEY,
  job_id TEXT NOT NULL REFERENCES ingest_jobs(id),
  kind TEXT NOT NULL,
  node TEXT NOT NULL,
  severity TEXT NOT NULL,
  guild_apply TEXT NOT NULL,
  retry INTEGER NOT NULL,
  message TEXT NOT NULL,
  code TEXT NOT NULL,
  tab_index INTEGER,
  cells_json TEXT NOT NULL,
  count INTEGER NOT NULL
);
"""
SUMMARY_KEYS = ("status", "reupload", "strict_pass", "verify_pass", "review_source", "confirmed_hash", "definition_hash", "packet_hash", "issue_summary", "cost", "node_log", "failed_node", "fail_code", "guide", "decisions", "ran_on", "roster")


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class SqliteJobStore:
    def __init__(self, path: Path | str):
        self.path = str(path)
        self.lock = threading.Lock()
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with self._conn() as conn:
            conn.executescript(SCHEMA)
            have = {row["name"] for row in conn.execute("PRAGMA table_info(ingest_jobs)")}
            for column, ddl in (("fresh_classify", "INTEGER NOT NULL DEFAULT 0"), ("rerun_of", "TEXT")):
                if column not in have:  # a jobs file made before the re-run step existed
                    conn.execute(f"ALTER TABLE ingest_jobs ADD COLUMN {column} {ddl}")

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=30)
        conn.row_factory = sqlite3.Row
        return conn

    def put(self, *, guild: str, game: str, workbook_ref: str, actor: str, fresh_classify: bool = False, rerun_of: str | None = None) -> str:
        job_id = secrets.token_hex(8)
        stamp = now_iso()
        with self.lock, self._conn() as conn:
            conn.execute(
                "INSERT INTO ingest_jobs (id, guild, game, workbook_ref, actor, status, created_at, updated_at, fresh_classify, rerun_of) "
                "VALUES (?, ?, ?, ?, ?, 'queued', ?, ?, ?, ?)",
                (job_id, guild, game, workbook_ref, actor, stamp, stamp, 1 if fresh_classify else 0, rerun_of),
            )
        return job_id

    def active_for_guild(self, guild: str) -> bool:
        with self._conn() as conn:
            row = conn.execute("SELECT 1 FROM ingest_jobs WHERE guild = ? AND status IN ('queued', 'running') LIMIT 1", (guild,)).fetchone()
        return row is not None

    def guild_job_mark(self, guild: str, runner: str | None = None) -> dict:
        """The same answer as `ingest_guild_job_mark` (064) for the local jobs file: {running, mark}. `mark` changes
        whenever a job of the guild is claimed or finished (`runner` is unused: the file belongs to one server)."""
        with self._conn() as conn:
            row = conn.execute(
                "SELECT COALESCE(MAX(status = 'running'), 0) AS running, "
                "SUM(CASE WHEN status <> 'queued' THEN 1 ELSE 0 END) AS done, "
                "MAX(CASE WHEN status <> 'queued' THEN updated_at END) AS last FROM ingest_jobs WHERE guild = ?",
                (guild,),
            ).fetchone()
        return {"running": bool(row["running"]), "mark": f"{int(row['done'] or 0)}:{row['last'] or '-'}"}

    def claim(self, runner: str | None = None) -> dict | None:
        """Take the oldest queued job (queued -> running). One worker per job. `runner` is accepted for the worker's sake and
        not used: a SQLite jobs file belongs to one server, so no other server can take its jobs (044 is for Postgres)."""
        with self.lock, self._conn() as conn:
            row = conn.execute("SELECT * FROM ingest_jobs WHERE status = 'queued' ORDER BY created_at, id LIMIT 1").fetchone()
            if row is None:
                return None
            updated = conn.execute(
                "UPDATE ingest_jobs SET status = 'running', updated_at = ? WHERE id = ? AND status = 'queued'",
                (now_iso(), row["id"]),
            ).rowcount
            return dict(row) if updated == 1 else None

    def requeue_stale(self, minutes: int, runner: str | None = None) -> int:
        """A running job that has not moved for `minutes` (its process stopped) goes back to the queue."""
        if minutes < 1:
            raise ValueError("bad_minutes")
        cutoff = (datetime.now(timezone.utc) - timedelta(minutes=minutes)).isoformat()
        with self.lock, self._conn() as conn:
            return conn.execute(
                "UPDATE ingest_jobs SET status = 'queued', step = NULL, updated_at = ? WHERE status = 'running' AND updated_at < ?",
                (now_iso(), cutoff),
            ).rowcount

    def expire_files(self) -> int:
        """The local store keeps no uploaded bytes (the workbook is a path in an upload root): nothing to expire."""
        return 0

    def step(self, job_id: str, node: str) -> None:
        with self.lock, self._conn() as conn:
            conn.execute("UPDATE ingest_jobs SET step = ?, updated_at = ? WHERE id = ?", (node, now_iso(), job_id))

    def finish(self, job_id: str, result: dict) -> None:
        status = result.get("status") if result.get("status") in STATUSES else "failed"
        summary = {key: result.get(key) for key in SUMMARY_KEYS}
        with self.lock, self._conn() as conn:
            conn.execute(
                "UPDATE ingest_jobs SET status = ?, run_id = ?, workbook_sha256 = ?, confirmed_hash = ?, "
                "summary_json = ?, updated_at = ? WHERE id = ?",
                (
                    status,
                    result.get("run_id"),
                    result.get("workbook_sha256"),
                    result.get("confirmed_hash") or None,
                    json.dumps(summary, ensure_ascii=False, sort_keys=True),
                    now_iso(),
                    job_id,
                ),
            )
            conn.execute("DELETE FROM ingest_issues WHERE job_id = ?", (job_id,))
            conn.executemany(
                "INSERT INTO ingest_issues (job_id, kind, node, severity, guild_apply, retry, message, code, tab_index, cells_json, count) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    (
                        job_id,
                        row["kind"],
                        row["node"],
                        row["severity"],
                        row["guild_apply"],
                        1 if row["retry"] else 0,
                        row["message"],
                        row["code"],
                        row["tab_index"],
                        json.dumps(row["cells"]),
                        row["count"],
                    )
                    for row in result.get("issues") or []
                ],
            )

    def get(self, job_id: str) -> dict | None:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM ingest_jobs WHERE id = ?", (job_id,)).fetchone()
            if row is None:
                return None
            issues = conn.execute("SELECT * FROM ingest_issues WHERE job_id = ? ORDER BY id", (job_id,)).fetchall()
        job = dict(row)
        job["fresh_classify"] = bool(job.get("fresh_classify"))
        job["summary"] = json.loads(job.pop("summary_json") or "null")
        job["issues"] = [
            {
                "kind": item["kind"],
                "node": item["node"],
                "severity": item["severity"],
                "guild_apply": item["guild_apply"],
                "retry": bool(item["retry"]),
                "message": item["message"],
                "code": item["code"],
                "tab_index": item["tab_index"],
                "cells": json.loads(item["cells_json"]),
                "count": item["count"],
            }
            for item in issues
        ]
        return job
