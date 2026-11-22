"""SQLite access for the unapproved draft schema.

Remote ax-guildops apply is a human packet. This module stays on SQLite
until a person applies schema/review/apply.sql and a later hand switches
the dashboard. aheyabaraya_prod is not a GuildOps database.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "schema" / "draft" / "schema.sql"
ALLOWED_REMOTE_PROJECT = "ax-guildops"
FORBIDDEN_REMOTE_PROJECTS = frozenset({"aheyabaraya_prod"})


def active_backend(_environ: dict | None = None) -> str:
    return "sqlite"


def source_of_truth() -> str:
    return "sqlite"


def remote_project(project: str) -> str:
    if project in FORBIDDEN_REMOTE_PROJECTS or project != ALLOWED_REMOTE_PROJECT:
        raise ValueError("project_not_allowed")
    return ALLOWED_REMOTE_PROJECT


def connect(path: str | Path = ":memory:", check_same_thread: bool = True) -> sqlite3.Connection:
    conn = sqlite3.connect(path, check_same_thread=check_same_thread)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
    return conn


def column(conn: sqlite3.Connection, sql: str, params: tuple = ()) -> object:
    row = conn.execute(sql, params).fetchone()
    if row is None:
        return None
    return row[0]
