"""Job store on Postgres (guildops_v07, files 027 + 030): the work server claims jobs and reads uploads in the DB.

The same methods as `SqliteJobStore` for the worker (`claim`, `step`, `finish`, `get`, `active_for_guild`), plus
`read_file`, and the wake housekeeping `requeue_stale` and `expire_files` (plan 23). `claim`, `requeue_stale` and `rerun`
take the server's `runner` (044, G4): a server claims and requeues only jobs for its own runner or with no runner, and a
re-run it queues is for its own runner, so a job the face sent to one server never runs on another. Every call is one of the 030 functions (security definer, execute granted to `guildops_worker`), so
the work server needs no table access. Rows hold ids, hashes, counts and codes; never cell values or member names. The
summary also carries the compact operator guide (headline, next steps, issue prompts that name the guild's own tabs),
the same tenant data as the run folder's operator_guide.json.

The runner shells out to `psql` (a dependency-free choice: the pinned requirements stay as they are, G28).
Parameters travel as psql variables and are quoted by psql (`:'name'`), never spliced into the SQL text. A
production image can swap `PsqlRunner` for a pinned driver (psycopg) without touching the store: it only needs
`rows(sql, **params) -> list[dict]`. Remote use needs min's go (nothing here applies SQL remotely).
"""

from __future__ import annotations

import base64
import hashlib
import json
import re
import secrets
import subprocess
from urllib.parse import urlparse

PARAM_RE = re.compile(r"^[a-z][a-z0-9_]{0,30}$")


class DbError(Exception):
    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class PsqlRunner:
    """`psql` over stdin. `rows()` expects a statement that returns one JSON array (`select coalesce(json_agg(t), '[]')`)."""

    def __init__(self, dsn: str, *, local_only: bool = False, psql: str = "psql"):
        parsed = urlparse(dsn)
        if parsed.scheme not in {"postgres", "postgresql"} or not parsed.hostname:
            raise DbError("bad_dsn")
        if local_only and parsed.hostname not in {"127.0.0.1", "localhost", "::1"}:
            raise DbError("dsn_not_local")
        self.dsn = dsn
        self.psql = psql

    def _run(self, sql: str, params: dict) -> str:
        cmd = [self.psql, "-X", "-q", "-A", "-t", "-v", "ON_ERROR_STOP=1", "-d", self.dsn, "-f", "-"]
        for key, value in params.items():
            if not PARAM_RE.match(key):
                raise DbError("bad_param_name")
            cmd += ["-v", f"{key}={value}"]
        done = subprocess.run(cmd, input=sql, capture_output=True, text=True, check=False)
        if done.returncode != 0:
            lines = (done.stderr or "").strip().splitlines() or ["psql_failed"]
            raise DbError(re.sub(r"[^A-Za-z0-9_ .:'|-]", "", " | ".join(lines))[:400])  # the error text only (no values)
        return done.stdout

    def rows(self, sql: str, **params) -> list[dict]:
        out = self._run(sql, params).strip()
        if not out:
            return []
        data = json.loads(out.splitlines()[-1])
        return data if isinstance(data, list) else []

    def execute(self, sql: str, **params) -> None:
        self._run(sql, params)

    def rows_with_json(self, sql: str, document, **params) -> list[dict]:
        """`rows()` for one large JSON document (048: ~25k calc rows). A psql -v value is one process argument, and Linux
        caps one argument at 128 KB, so the document travels on stdin instead: `sql` names it as :json, which becomes a
        dollar-quoted literal with a random tag that the text does not contain (psql neither reads variables nor
        backslash commands inside it). The document is the work server's own JSON (json.dumps), never SQL text."""
        text = json.dumps(document, ensure_ascii=False, separators=(",", ":"))
        tag = "j" + secrets.token_hex(8)
        while f"${tag}$" in text:
            tag = "j" + secrets.token_hex(8)
        if ":json" not in sql:
            raise DbError("bad_json_slot")
        return self.rows(sql.replace(":json", f"${tag}${text}${tag}$::jsonb", 1), **params)


class PostgresJobStore:
    def __init__(self, runner: PsqlRunner, worker_name: str = "ax-worker"):
        self.db = runner
        self.worker = worker_name

    def put(self, **_kw) -> str:
        raise DbError("jobs_are_queued_by_the_platform")  # the platform writes ingest_jobs (027); the server only claims

    def claim(self, runner: str | None = None) -> dict | None:
        """`ingest_claim_job` (044): the oldest queued job for `runner` or with no runner. No runner: only jobs with none."""
        rows = self.db.rows(
            "select coalesce(json_agg(t), '[]') from guildops_v07.ingest_claim_job(:'worker', nullif(:'runner', '')) t",
            worker=self.worker, runner=runner or "",
        )
        if not rows:
            return None
        row = rows[0]
        return {
            "id": row["job_id"], "guild": row["guild_slug"], "guild_id": row["guild_id"], "game": row["game"], "actor": row["actor"],
            "workbook_ref": f"ingest_files:{row['file_id']}" if row.get("file_id") else "",
            "fresh_classify": bool(row.get("fresh_classify")), "rerun_of": row.get("rerun_of") or "",
        }

    def read_file(self, job_id: str) -> bytes | None:
        rows = self.db.rows(
            "select coalesce(json_agg(json_build_object('sha256', sha256, 'b64', encode(bytes, 'base64'))), '[]') "
            "from guildops_v07.ingest_job_file(:'job'::uuid)",
            job=job_id,
        )
        if not rows:
            return None
        data = base64.b64decode(rows[0]["b64"])
        if hashlib.sha256(data).hexdigest() != rows[0]["sha256"]:
            raise DbError("file_hash_mismatch")  # the bytes are not what the platform stored
        return data

    def step(self, job_id: str, node: str) -> None:
        self.db.execute("select guildops_v07.ingest_job_step(:'job'::uuid, :'step');", job=job_id, step=node)

    def finish(self, job_id: str, result: dict) -> None:
        status = result.get("status") if result.get("status") in {"confirmed", "needs_review", "unchanged", "failed"} else "failed"
        keys = ("status", "reupload", "strict_pass", "verify_pass", "review_source", "confirmed_hash", "definition_hash",
                "packet_hash", "issue_summary", "cost", "node_log", "failed_node", "fail_code", "policy",
                "guide", "decisions", "ran_on", "power", "roster")  # guide: the compact operator guide (headline, next steps, issue prompts) for the panel
        summary = {key: result.get(key) for key in keys}
        self.db.execute(
            "select guildops_v07.ingest_job_finish(:'job'::uuid, :'status', :'run', :'sha', :'conf', :'summary'::jsonb, :'issues'::jsonb);",
            job=job_id, status=status, run=result.get("run_id") or "", sha=result.get("workbook_sha256") or "",
            conf=result.get("confirmed_hash") or "", summary=json.dumps(summary, ensure_ascii=False),
            issues=json.dumps(result.get("issues") or [], ensure_ascii=False),
        )

    def store_power(self, job_id: str, power: dict) -> dict:
        """`ingest_job_store_power` (046): a confirmed job's combat power column -> one sheet snapshot per matched
        character of the job's guild, gaps for the rest. Raises DbError(code) on refusal."""
        try:
            rows = self.db.rows(
                "select coalesce(json_agg(guildops_v07.ingest_job_store_power(:'job'::uuid, :'power'::jsonb)), '[]')",
                job=job_id, power=json.dumps(power, ensure_ascii=False),
            )
        except DbError as exc:
            for code in ("unknown_job", "job_not_confirmed", "actor_not_staff", "already_stored", "bad_power", "bad_row"):
                if code in exc.message:
                    raise DbError(code) from exc
            raise
        return rows[0] if rows else {}

    def store_binding(self, job_id: str, payload: dict) -> dict:
        """`ingest_job_store_binding` (048): a confirmed job's binding rows (calc results and inputs, items with their
        screen) and the sheet's member names as roster candidates. Raises DbError(code) on refusal."""
        try:
            rows = self.db.rows_with_json(
                "select coalesce(json_agg(guildops_v07.ingest_job_store_binding(:'job'::uuid, :json)), '[]')",
                payload, job=job_id,
            )
        except DbError as exc:
            for code in ("unknown_job", "job_not_confirmed", "actor_not_staff", "hash_mismatch", "bad_payload"):
                if code in exc.message:
                    raise DbError(code) from exc
            raise
        return rows[0] if rows else {}

    def binding_failed(self, job_id: str, code: str) -> None:
        """`ingest_job_binding_failed` (048): the job row's summary says the store failed (the job stays confirmed)."""
        code = re.sub(r"[^a-z_]", "_", str(code or "").lower())[:40].strip("_") or "store_failed"
        self.db.execute("select guildops_v07.ingest_job_binding_failed(:'job'::uuid, :'code');", job=job_id, code=code)

    def rerun(self, job_id: str, actor: str, runner: str | None = None) -> str:
        """Queue a fresh model classification of a job waiting for review, for `runner` (this server). Raises DbError(code) on refusal."""
        try:
            rows = self.db.rows(
                "select coalesce(json_agg(guildops_v07.ingest_job_rerun(:'job'::uuid, :'actor', nullif(:'runner', ''))), '[]')",
                job=job_id, actor=actor, runner=runner or "",
            )
        except DbError as exc:
            for code in ("unknown_job", "not_waiting_for_review", "job_active", "file_expired", "bad_actor", "bad_runner"):
                if code in exc.message:
                    raise DbError(code) from exc
            raise
        return str(rows[0])

    def requeue_stale(self, minutes: int, runner: str | None = None) -> int:
        """`ingest_requeue_stale` (030, 044): running jobs for `runner` (or with no runner) that have not moved for `minutes`
        go back to the queue (a stopped container left them `running`); a job already tried three times becomes `failed`
        instead. Another server's stale job is left to that server. Returns the requeued count."""
        rows = self.db.rows(
            "select coalesce(json_agg(guildops_v07.ingest_requeue_stale(:'mins'::int, nullif(:'runner', ''))), '[]')",
            mins=str(int(minutes)), runner=runner or "",
        )
        return int(rows[0]) if rows else 0

    def expire_files(self) -> int:
        """`ingest_files_expire` (030): uploads past `delete_after` whose job is not queued or running are deleted."""
        rows = self.db.rows("select coalesce(json_agg(guildops_v07.ingest_files_expire()), '[]')")
        return int(rows[0]) if rows else 0

    def get(self, job_id: str) -> dict | None:
        rows = self.db.rows("select coalesce(json_agg(guildops_v07.ingest_job_read(:'job'::uuid)), '[]')", job=job_id)
        return rows[0] if rows and rows[0] else None
