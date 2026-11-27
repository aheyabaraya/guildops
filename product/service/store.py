"""SQLite by default. Remote ax-guildops is source of truth when GUILDOPS_STORE=remote.

Reads use a local cache. Writes flush to the linked project on commit.
aheyabaraya_prod is not a GuildOps database. Secrets stay out of the repository.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCHEMA_PATH = ROOT / "examples" / "db" / "draft" / "schema.sql"
APPLY_SQL = ROOT / "examples" / "db" / "review" / "apply.sql"
# The Supabase CLI folder lives in product/db/supabase; the CLI runs with --workdir product/db.
SUPABASE_WORKDIR = ROOT / "product" / "db"
PROJECT_REF_PATH = ROOT / "product" / "db" / "supabase" / ".temp" / "project-ref"
ALLOWED_REMOTE_PROJECT = "ax-guildops"
ALLOWED_REMOTE_REF = "hexctebqzssokukdgirt"
FORBIDDEN_REMOTE_PROJECTS = frozenset({"aheyabaraya_prod"})
FORBIDDEN_REMOTE_REFS = frozenset({"mwcauaqvuqoyamoeahso"})
CREATE_TABLE = re.compile(r"CREATE TABLE\s+([A-Za-z_][A-Za-z0-9_]*)", re.IGNORECASE)
WRITE_SQL = re.compile(r"^\s*(INSERT|UPDATE|DELETE|REPLACE)\b", re.IGNORECASE)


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


def is_write_sql(sql: str) -> bool:
    return WRITE_SQL.match(sql or "") is not None


def bind_sql(sql: str, params: tuple | list = ()) -> str:
    values = list(params or ())
    parts = sql.split("?")
    if len(parts) != len(values) + 1:
        raise ValueError("remote_bind_mismatch")
    out = [parts[0]]
    for value, part in zip(values, parts[1:]):
        out.append(_sql_literal(value))
        out.append(part)
    return "".join(out)


def _sql_literal(value) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return str(value)
    if isinstance(value, (dict, list)):
        value = json.dumps(value, ensure_ascii=False)
    text = str(value)
    return "'" + text.replace("'", "''") + "'"


LOCAL_DSN_ENV = "GUILDOPS_V07_LOCAL_DSN"
LOCAL_HOST = re.compile(r"^postgres(?:ql)?://[^@/]*@(?:127\.0\.0\.1|localhost)(?::\d+)?/")
LOCAL_RUNNER = """
import postgres from "postgres";
import { readFileSync } from "node:fs";
const sql = postgres(process.env.GUILDOPS_V07_LOCAL_DSN, { max: 1, onnotice: () => {} });
try {
  const out = await sql.unsafe(readFileSync(process.argv[1], "utf8")).simple();
  const sets = Array.isArray(out[0]) || (out.length && out.every((r) => Array.isArray(r))) ? out : [out];
  const last = [...sets].reverse().find((r) => r.command === "SELECT" || (Array.isArray(r) && r.length)) || [];
  process.stdout.write(JSON.stringify({ rows: [...last] }, (k, v) => (typeof v === "bigint" ? Number(v) : v)));
} catch (err) {
  process.stderr.write(String(err.message || err));
  process.exitCode = 1;
} finally {
  await sql.end();
}
"""


def local_dsn() -> str | None:
    """A throwaway localhost Postgres for the v07 SQL tests. Never a remote host."""
    dsn = os.environ.get(LOCAL_DSN_ENV)
    if not dsn:
        return None
    if not LOCAL_HOST.match(dsn):
        raise ValueError("local_dsn_not_localhost")
    return dsn


def _run_local_sql(path: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["node", "--input-type=module", "-e", LOCAL_RUNNER, str(path)],
        cwd=ROOT / "product" / "face",
        capture_output=True,
        text=True,
        check=False,
    )


def run_linked_sql(sql: str) -> dict:
    local = local_dsn()
    if not local:
        linked_project_ref()
    handle, name = tempfile.mkstemp(prefix="guildops-remote-", suffix=".sql")
    path = Path(name)
    os.close(handle)
    try:
        path.write_text(sql if sql.endswith(";") or not sql.strip() else sql + "\n", encoding="utf-8")
        if local:
            result = _run_local_sql(path)
        else:
            result = subprocess.run(
                ["supabase", "db", "query", "--linked", "--agent=yes", "--workdir", str(SUPABASE_WORKDIR), "--file", str(path)],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
        if result.returncode != 0:
            if local and os.environ.get("GUILDOPS_V07_LOCAL_DEBUG") == "1":
                print(result.stderr[-2000:])
            raise ValueError("remote_sql_failed")
        if not result.stdout.strip():
            return {"rows": []}
        return json.loads(result.stdout)
    finally:
        path.unlink(missing_ok=True)


def push_linked_statements(statements: list[str]) -> None:
    if not statements:
        return
    body = "\n".join(stmt if stmt.rstrip().endswith(";") else stmt + ";" for stmt in statements)
    run_linked_sql(body)


def _dump_sql(names: list[str]) -> str:
    fields = []
    for name in names:
        fields.append(
            f"'{name}', (SELECT coalesce(json_agg(t), '[]'::json) FROM {name} t)"
        )
    return "SELECT json_build_object(" + ", ".join(fields) + ") AS dump;"


def pull_linked_dump() -> dict:
    payload = run_linked_sql(_dump_sql(apply_tables()))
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


class DualConn:
    """Local sqlite cache. Writes flush to ax-guildops on commit."""

    def __init__(self, local: sqlite3.Connection, pusher=push_linked_statements):
        self._local = local
        self._pusher = pusher
        self._pending: list[str] = []
        self._depth = 0

    def execute(self, sql: str, params: tuple | list = ()):
        cursor = self._local.execute(sql, params)
        if is_write_sql(sql):
            self._pending.append(bind_sql(sql, params))
            if self._depth == 0:
                self.flush()
        return cursor

    def executescript(self, script: str) -> None:
        raise ValueError("remote_executescript_unsupported")

    def flush(self) -> None:
        if not self._pending:
            return
        statements = list(self._pending)
        self._pusher(statements)
        self._pending.clear()

    def __getattr__(self, name):
        return getattr(self._local, name)

    def commit(self) -> None:
        self.flush()
        self._local.commit()

    def rollback(self) -> None:
        self._pending.clear()
        self._local.rollback()

    def close(self) -> None:
        try:
            if self._pending:
                self.flush()
                self._local.commit()
        finally:
            self._local.close()

    def __enter__(self):
        self._depth += 1
        if self._depth == 1 and not self._local.in_transaction:
            self._local.execute("BEGIN")
        return self

    def __exit__(self, exc_type, exc, tb):
        self._depth -= 1
        if self._depth:
            return False
        if exc_type is None:
            self.flush()
            self._local.commit()
        else:
            self._pending.clear()
            self._local.rollback()
        return False


def connect(path: str | Path = ":memory:", check_same_thread: bool = True) -> sqlite3.Connection:
    conn = sqlite3.connect(path, check_same_thread=check_same_thread)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
    return conn


def connect_remote(environ: dict | None = None) -> DualConn:
    remote_project(ALLOWED_REMOTE_PROJECT)
    local = connect(check_same_thread=False)
    load_dump(local, pull_linked_dump())
    return DualConn(local)


def column(conn, sql: str, params: tuple = ()) -> object:
    row = conn.execute(sql, params).fetchone()
    if row is None:
        return None
    return row[0]
