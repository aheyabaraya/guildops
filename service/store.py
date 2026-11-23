"""SQLite by default. Remote ax-guildops snapshot when GUILDOPS_STORE=remote.

The snapshot is pulled with the linked Supabase CLI. aheyabaraya_prod is
not a GuildOps database. Secrets stay out of the repository.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "schema" / "draft" / "schema.sql"
APPLY_SQL = ROOT / "schema" / "review" / "apply.sql"
PROJECT_REF_PATH = ROOT / "supabase" / ".temp" / "project-ref"
ALLOWED_REMOTE_PROJECT = "ax-guildops"
ALLOWED_REMOTE_REF = "hexctebqzssokukdgirt"
FORBIDDEN_REMOTE_PROJECTS = frozenset({"aheyabaraya_prod"})
FORBIDDEN_REMOTE_REFS = frozenset({"mwcauaqvuqoyamoeahso"})
CREATE_TABLE = re.compile(r"CREATE TABLE\s+([A-Za-z_][A-Za-z0-9_]*)", re.IGNORECASE)


def active_backend(environ: dict | None = None) -> str:
    env = environ if environ is not None else os.environ
    if env.get("GUILDOPS_STORE") == "remote":
        return "remote"
    return "sqlite"


def source_of_truth(environ: dict | None = None) -> str:
    return "sqlite" if active_backend(environ) == "sqlite" else "ax-guildops"


def remote_project(project: str) -> str:
    if project in FORBIDDEN_REMOTE_PROJECTS or project != ALLOWED_REMOTE_PROJECT:
        raise ValueError("project_not_allowed")
    return ALLOWED_REMOTE_PROJECT


def remote_dsn(environ: dict | None = None) -> str:
    env = environ if environ is not None else os.environ
    dsn = (env.get("GUILDOPS_DATABASE_URL") or "").strip()
    if not dsn:
        raise ValueError("remote_dsn_missing")
    lowered = dsn.lower()
    if any(name in lowered for name in FORBIDDEN_REMOTE_PROJECTS | FORBIDDEN_REMOTE_REFS):
        raise ValueError("project_not_allowed")
    if ALLOWED_REMOTE_REF not in lowered and ALLOWED_REMOTE_PROJECT not in lowered:
        raise ValueError("project_not_allowed")
    return dsn


def linked_project_ref() -> str:
    if not PROJECT_REF_PATH.is_file():
        raise ValueError("remote_not_linked")
    ref = PROJECT_REF_PATH.read_text(encoding="utf-8").strip()
    if ref in FORBIDDEN_REMOTE_REFS:
        raise ValueError("project_not_allowed")
    if ref != ALLOWED_REMOTE_REF:
        raise ValueError("project_not_allowed")
    return ref


def apply_tables() -> list[str]:
    return CREATE_TABLE.findall(APPLY_SQL.read_text(encoding="utf-8"))


def _dump_sql(names: list[str]) -> str:
    fields = []
    for name in names:
        fields.append(
            f"'{name}', (SELECT coalesce(json_agg(t), '[]'::json) FROM {name} t)"
        )
    return "SELECT json_build_object(" + ", ".join(fields) + ") AS dump;"


def pull_linked_dump() -> dict:
    linked_project_ref()
    sql = _dump_sql(apply_tables())
    result = subprocess.run(
        ["supabase", "db", "query", "--linked", "--agent=yes", sql],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise ValueError("remote_pull_failed")
    payload = json.loads(result.stdout)
    rows = payload.get("rows") if isinstance(payload, dict) else None
    if not rows or not isinstance(rows[0], dict) or "dump" not in rows[0]:
        raise ValueError("remote_pull_failed")
    dump = rows[0]["dump"]
    if isinstance(dump, str):
        dump = json.loads(dump)
    if not isinstance(dump, dict):
        raise ValueError("remote_pull_failed")
    return dump


def load_dump(conn: sqlite3.Connection, dump: dict) -> None:
    for table in apply_tables():
        records = dump.get(table) or []
        if not records:
            continue
        for record in records:
            if not isinstance(record, dict) or not record:
                continue
            columns = list(record.keys())
            placeholders = ", ".join("?" for _ in columns)
            names = ", ".join(columns)
            values = [record[key] for key in columns]
            if isinstance(values[0], dict):
                continue
            conn.execute(
                f"INSERT INTO {table} ({names}) VALUES ({placeholders})",
                tuple(json.dumps(value) if isinstance(value, (dict, list)) else value for value in values),
            )
    conn.commit()


def connect(path: str | Path = ":memory:", check_same_thread: bool = True) -> sqlite3.Connection:
    conn = sqlite3.connect(path, check_same_thread=check_same_thread)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
    return conn


def connect_remote(environ: dict | None = None) -> sqlite3.Connection:
    remote_project(ALLOWED_REMOTE_PROJECT)
    conn = connect(check_same_thread=False)
    load_dump(conn, pull_linked_dump())
    return conn


def column(conn: sqlite3.Connection, sql: str, params: tuple = ()) -> object:
    row = conn.execute(sql, params).fetchone()
    if row is None:
        return None
    return row[0]
