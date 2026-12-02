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
import os
import re
import secrets
import subprocess
import time
from urllib.parse import urlparse

PARAM_RE = re.compile(r"^[a-z][a-z0-9_]{0,30}$")

# 2026-12-01 real uploads (local server -> Supabase transaction pooler :6543): every call spawns one psql (a new TCP + TLS
# + auth), hundreds per job, and one failed connection killed the whole job. Transient connection failures are retried.
# CONNECT: the connection was never made, so the statement never ran: any call may be retried.
CONNECT_RE = re.compile(
    r"(connection refused|could not connect to server|could not translate host name|timeout expired|"
    r"too many clients|too many connections|remaining connection slots are reserved|max client connections|"
    r"max clients reached|emaxconn|no more connections allowed|network is unreachable|no route to host|"
    r"temporary failure in name resolution|name or service not known|the database system is starting up|"
    r"the database system is shutting down|connection reset|server closed the connection unexpectedly|"
    r"ssl syscall|ssl connection has been closed unexpectedly|dbhandler exited|could not receive data from server|"
    r"could not send data to server)",
    re.IGNORECASE,
)
# LOST: the connection broke after the statement was sent, so it may have committed. Only calls marked idempotent retry.
LOST_RE = re.compile(
    r"(server closed the connection unexpectedly|connection to server was lost|ssl syscall|"
    r"ssl connection has been closed unexpectedly|connection reset|could not receive data from server|"
    r"could not send data to server|terminating connection due to administrator command|no connection to the server)",
    re.IGNORECASE,
)
# 060: the name of the constraint a statement broke (a schema identifier such as calc_results_definition_id_tab_row_col_key,
# never a value). clean_line drops every quoted word, so the job log and the job summary lost which key it was.
CONSTRAINT_RE = re.compile(r'violates (?:unique|foreign key|check|not-null|exclusion) constraint "([a-z0-9_]{1,63})"')
STARTUP_PREFIX = "psql: error:"  # psql prints this before a failure to open the connection (no statement ran)
BACKOFF = (0.5, 1.5, 4.0)  # three retries after the first try (four tries, at most 6 s of waiting per call)


def clean_line(text: str) -> str:
    """One psql/libpq line with no connection string, host, address, port, user or database name: the names libpq
    quotes, the address it puts in brackets, and bare host names are cut. Letters, digits and `_ .:'|-` stay."""
    out = re.sub(r"postgres(?:ql)?://\S*", "", text or "", flags=re.IGNORECASE)
    out = re.sub(r"psql:<stdin>:\d+:\s*", "", out)
    out = re.sub(r"^\s*psql:\s*error:\s*", "", out)
    out = re.sub(r"connection to server (?:at|on socket) .*?failed:", "connection to server failed:", out)
    out = re.sub(r'"[^"]*"', "", out)  # host, user, database and socket names are quoted by libpq
    out = re.sub(r"\([^)]*\)", "", out)  # the resolved address
    out = re.sub(r"\b\d{1,3}(?:\.\d{1,3}){3}\b", "", out)
    out = re.sub(r"\b(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,}\b", "", out)  # a bare host name (aws-0-....pooler.supabase.com)
    out = re.sub(r"\b(port|user|database|host|dbname)\s*[= ]\s*[^\s,]+", r"\1", out, flags=re.IGNORECASE)
    out = re.sub(r"password authentication failed", "authentication failed", out, flags=re.IGNORECASE)
    out = re.sub(r"[^A-Za-z0-9_ .:'|-]", "", out)
    out = re.sub(r"\s+", " ", out).strip(" :,|-")
    return out[:160]


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9_]+", "_", (text or "").lower()).strip("_")[:48]


def classify(stderr: str) -> tuple[str, str, str]:
    """psql's stderr -> (kind, code, line). kind: connect (no statement ran, retry), lost (the connection broke during
    the statement, retry only an idempotent call), connect_fatal (refused for good: authentication, unknown tenant),
    sql (the database refused the statement: never retried), other. code is short and value-free: db_connect, db_lost,
    db_connect_fatal, db_sql:<the refusal code or the first words of the error>, db_error. line is the first stderr line
    after clean_line."""
    lines = [row for row in (stderr or "").strip().splitlines() if row.strip()]
    first = lines[0] if lines else ""
    line = clean_line(first) or "psql_failed"
    text = stderr or ""
    if first.lstrip().startswith(STARTUP_PREFIX) or "could not connect to server" in text:
        if CONNECT_RE.search(text):
            return "connect", "db_connect", line
        return "connect_fatal", "db_connect_fatal", line
    error = re.search(r"\b(?:ERROR|FATAL):\s+(.*)", text)
    if LOST_RE.search(text) and not (error and not LOST_RE.search(error.group(1))):
        return "lost", "db_lost", line
    if error:
        words = re.split(r"[:\"(]", error.group(1), maxsplit=1)[0]  # the refusal code, or the words before any value
        return "sql", "db_sql:" + (_slug(words) or "error"), clean_line(error.group(0)) or line
    if CONNECT_RE.search(text):
        return "lost", "db_lost", line
    return "other", "db_error", line


class DbError(Exception):
    """`message`: the sanitized stderr (refusal codes stay in it, callers match them). `kind`, `code`, `line`: see
    `classify`. A DbError the store raises itself (a refusal code such as `file_hash_mismatch`) has code = that code."""

    def __init__(self, message: str, *, kind: str = "refusal", code: str = "", line: str = "", constraint: str = ""):
        super().__init__(message)
        self.message = message
        self.kind = kind
        self.constraint = constraint if re.fullmatch(r"[a-z0-9_]{1,63}", constraint or "") else ""
        self.code = code or (message if re.fullmatch(r"[a-z_]{1,40}", message or "") else "db_error")
        self.line = line or clean_line(message)

    @property
    def transient(self) -> bool:
        return self.kind in {"connect", "lost"}


def cause_of(exc: BaseException) -> tuple[str, str]:
    """(short code, sanitized line) of an exception for an issue row and the job log. Never a DSN, host or user."""
    if isinstance(exc, DbError):
        return exc.code, exc.line
    return type(exc).__name__, ""


class PsqlRunner:
    """`psql` over stdin. `rows()` expects a statement that returns one JSON array (`select coalesce(json_agg(t), '[]')`).

    Retries (2026-12-01): a failure to connect (`kind` connect) is retried for every call, because the statement never
    reached the server. A connection lost during the statement (`kind` lost) is retried only when the caller says the
    call is idempotent (`idempotent=True`), because the first try may have committed. A SQL error is never retried.
    `sleep` and `backoff` are for tests."""

    def __init__(self, dsn: str, *, local_only: bool = False, psql: str = "psql", sleep=time.sleep,
                 backoff: tuple[float, ...] = BACKOFF, connect_timeout: int = 10):
        parsed = urlparse(dsn)
        if parsed.scheme not in {"postgres", "postgresql"} or not parsed.hostname:
            raise DbError("bad_dsn")
        if local_only and parsed.hostname not in {"127.0.0.1", "localhost", "::1"}:
            raise DbError("dsn_not_local")
        self.dsn = dsn
        self.psql = psql
        self.sleep = sleep
        self.backoff = tuple(backoff)
        self.connect_timeout = int(connect_timeout)

    def _once(self, sql: str, params: dict) -> str:
        cmd = [self.psql, "-X", "-q", "-A", "-t", "-v", "ON_ERROR_STOP=1", "-d", self.dsn, "-f", "-"]
        for key, value in params.items():
            if not PARAM_RE.match(key):
                raise DbError("bad_param_name")
            cmd += ["-v", f"{key}={value}"]
        env = dict(os.environ)
        env.setdefault("PGCONNECT_TIMEOUT", str(self.connect_timeout))  # a hung connect becomes `timeout expired`, retried
        done = subprocess.run(cmd, input=sql, capture_output=True, text=True, check=False, env=env)
        if done.returncode != 0:
            stderr = done.stderr or ""
            kind, code, line = classify(stderr)
            kept = [row for row in stderr.strip().splitlines() if row.strip() and not row.lstrip().startswith("DETAIL:")]
            message = " | ".join(clean_line(row) for row in kept if clean_line(row))[:400] or "psql_failed"
            found = CONSTRAINT_RE.search(stderr) if kind == "sql" else None
            raise DbError(message, kind=kind, code=code, line=line,  # the error text only (no values, no DSN or host)
                          constraint=found.group(1) if found else "")
        return done.stdout

    def _run(self, sql: str, params: dict, idempotent: bool = False) -> str:
        tries = 0
        while True:
            try:
                return self._once(sql, params)
            except DbError as exc:
                retry = exc.kind == "connect" or (exc.kind == "lost" and idempotent)
                if not retry or tries >= len(self.backoff):
                    raise
                self.sleep(self.backoff[tries])
                tries += 1

    def rows(self, sql: str, *, idempotent: bool = False, **params) -> list[dict]:
        out = self._run(sql, params, idempotent).strip()
        if not out:
            return []
        data = json.loads(out.splitlines()[-1])
        return data if isinstance(data, list) else []

    def execute(self, sql: str, *, idempotent: bool = False, **params) -> None:
        self._run(sql, params, idempotent)

    def rows_with_json(self, sql: str, document, *, idempotent: bool = False, **params) -> list[dict]:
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
        return self.rows(sql.replace(":json", f"${tag}${text}${tag}$::jsonb", 1), idempotent=idempotent, **params)

    def rows_with_text(self, sql: str, text: str, *, idempotent: bool = False, **params) -> list[dict]:
        """`rows()` with one long base64 text (068: a 1 MiB piece of a fetched sheet is ~1.4 MB, past the 128 KB argument
        cap). `sql` names it as :b64, which becomes a dollar-quoted literal like :json above. Only base64 is accepted."""
        if ":b64" not in sql:
            raise DbError("bad_b64_slot")
        if not re.fullmatch(r"[A-Za-z0-9+/=]*", text or ""):
            raise DbError("bad_chunk")
        tag = "b" + secrets.token_hex(8)  # base64 has no `$`, so no tag can occur inside it
        return self.rows(sql.replace(":b64", f"${tag}${text}${tag}$::text", 1), idempotent=idempotent, **params)


class PostgresJobStore:
    """Retry safety per call (PsqlRunner): every call is retried when the connection could not be made. After a connection
    lost mid-statement, only the calls below marked `idempotent=True` are retried; each says why a second run cannot
    apply twice. `claim` and `rerun` are not: a second claim could take a second job, a second rerun queues a second job."""

    def __init__(self, runner: PsqlRunner, worker_name: str = "ax-worker"):
        self.db = runner
        self.worker = worker_name

    def put(self, **_kw) -> str:
        raise DbError("jobs_are_queued_by_the_platform")  # the platform writes ingest_jobs (027); the server only claims

    def claim(self, runner: str | None = None) -> dict | None:
        """`ingest_claim_job` (044): the oldest queued job for `runner` or with no runner. No runner: only jobs with none."""
        # Not idempotent: a lost answer may hide a job this call already set running; a retry would claim another one.
        # Only a failed connect is retried (nothing ran). A job lost that way stays running and is requeued as stale.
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
            job=job_id, idempotent=True,  # a read
        )
        if not rows:
            return None
        data = base64.b64decode(rows[0]["b64"])
        if hashlib.sha256(data).hexdigest() != rows[0]["sha256"]:
            raise DbError("file_hash_mismatch")  # the bytes are not what the platform stored
        return data

    def step(self, job_id: str, node: str) -> None:
        # idempotent: sets the job's step column to the same value again
        self.db.execute("select guildops_v07.ingest_job_step(:'job'::uuid, :'step');", job=job_id, step=node, idempotent=True)

    def finish(self, job_id: str, result: dict) -> None:
        status = result.get("status") if result.get("status") in {"confirmed", "needs_review", "unchanged", "failed"} else "failed"
        keys = ("status", "reupload", "strict_pass", "verify_pass", "review_source", "confirmed_hash", "definition_hash",
                "packet_hash", "issue_summary", "cost", "node_log", "failed_node", "fail_code", "policy",
                "guide", "decisions", "ran_on", "power", "roster")  # guide: the compact operator guide (headline, next steps, issue prompts) for the panel
        summary = {key: result.get(key) for key in keys}
        run_id = result.get("run_id") or ""
        try:
            # idempotent: keyed by the job id; it replaces the job's issue rows. A retry after the first try committed is
            # refused with job_not_running (the job is no longer running), handled below.
            self.db.execute(
                "select guildops_v07.ingest_job_finish(:'job'::uuid, :'status', :'run', :'sha', :'conf', :'summary'::jsonb, :'issues'::jsonb);",
                job=job_id, status=status, run=run_id, sha=result.get("workbook_sha256") or "",
                conf=result.get("confirmed_hash") or "", summary=json.dumps(summary, ensure_ascii=False),
                issues=json.dumps(result.get("issues") or [], ensure_ascii=False), idempotent=True,
            )
        except DbError as exc:
            if "job_not_running" not in exc.message:
                raise
            row = self.get(job_id) or {}  # the lost first try may have written exactly this result: then it is done
            if row.get("status") != status or (row.get("run_id") or "") != run_id or \
                    ((row.get("summary") or {}).get("ran_on") or None) != (summary.get("ran_on") or None):
                raise

    def store_power(self, job_id: str, power: dict) -> dict:
        """`ingest_job_store_power` (046): a confirmed job's combat power column -> one sheet snapshot per matched
        character of the job's guild, gaps for the rest. Raises DbError(code) on refusal."""
        try:
            rows = self.db.rows(
                "select coalesce(json_agg(guildops_v07.ingest_job_store_power(:'job'::uuid, :'power'::jsonb)), '[]')",
                job=job_id, power=json.dumps(power, ensure_ascii=False),
                idempotent=True,  # a second run is refused with already_stored (one store per job), never stored twice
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
                idempotent=True,  # the same binding again replaces its rows; names already pending are skipped (048, 053)
            )
        except DbError as exc:
            for code in ("unknown_job", "job_not_confirmed", "actor_not_staff", "hash_mismatch", "bad_payload",
                         "duplicate_cell", "duplicate_item",  # 060: one cell or item id twice in the payload
                         "binding_present"):  # 064: an unchanged job whose binding is already stored
                if code in exc.message:
                    raise DbError(code) from exc
            raise
        return rows[0] if rows else {}

    def record_model_calls(self, job_id: str, calls: list[dict]) -> dict:
        """`ingest_job_record_model_calls` (057): one model_usage_logs row per model call of the job's run (D64), the
        job's guild. Rows hold counts and codes only. Raises DbError(code) on refusal."""
        try:
            rows = self.db.rows_with_json(
                "select coalesce(json_agg(guildops_v07.ingest_job_record_model_calls(:'job'::uuid, :json)), '[]')",
                calls, job=job_id,
                idempotent=True,  # (job_id, call_index) is unique: a second write logs nothing twice
            )
        except DbError as exc:
            for code in ("unknown_job", "job_not_finished", "bad_calls"):
                if code in exc.message:
                    raise DbError(code) from exc
            raise
        return rows[0] if rows else {}

    def binding_failed(self, job_id: str, code: str, constraint: str = "") -> None:
        """`ingest_job_binding_failed` (048, 060): the job row's summary says the store failed (the job stays confirmed),
        with the whole code (060: up to 80 of `a-z 0-9 _ : . -`, such as db_sql:duplicate_key_value_violates_unique_constraint)
        and the broken constraint's name. A database without 060 gets 048's short form, so the panel still says failed."""
        full = re.sub(r"[^a-z0-9_:.-]", "_", str(code or "").lower())[:80].strip("_") or "store_failed"
        constraint = constraint if re.fullmatch(r"[a-z0-9_]{1,63}", constraint or "") else ""
        try:
            self.db.execute("select guildops_v07.ingest_job_binding_failed(:'job'::uuid, :'code', nullif(:'con', ''));",
                            job=job_id, code=full, con=constraint, idempotent=True)  # sets one summary key
            return
        except DbError as exc:
            if exc.kind != "sql":
                raise
        short = re.sub(r"[^a-z_]", "_", full)[:40].strip("_") or "store_failed"  # 048's form (before 060)
        self.db.execute("select guildops_v07.ingest_job_binding_failed(:'job'::uuid, :'code');", job=job_id, code=short,
                        idempotent=True)

    def rerun(self, job_id: str, actor: str, runner: str | None = None) -> str:
        """Queue a fresh model classification of a job waiting for review, for `runner` (this server). Raises DbError(code) on refusal."""
        try:
            rows = self.db.rows(
                "select coalesce(json_agg(guildops_v07.ingest_job_rerun(:'job'::uuid, :'actor', nullif(:'runner', ''))), '[]')",
                job=job_id, actor=actor, runner=runner or "",
            )  # not idempotent: a second run would queue a second job (only a failed connect is retried)
        except DbError as exc:
            for code in ("unknown_job", "not_waiting_for_review", "job_active", "file_expired", "bad_actor", "bad_runner"):
                if code in exc.message:
                    raise DbError(code) from exc
            raise
        return str(rows[0])

    # 068 (D108): 시트 넣기 by Google Sheets link. The job server fetched the bytes; these wrap the 052 chunked upload for
    # the operator the face checked (the SQL checks the role again). A refusal raises DbError(code).
    SHEET_LINK_CODES = ("not_staff", "actor_mismatch", "demo_guild", "unknown_guild", "job_active", "too_many_files",
                        "too_many_uploads", "no_sheet_link", "bad_sheet_link", "file_too_large", "file_empty", "not_xlsx",
                        "upload_hash_mismatch", "upload_incomplete", "upload_unknown", "bad_runner", "bad_sha256", "bad_chunk")

    def _sheet_link_call(self, fn, *args, **kwargs):
        try:
            rows = fn(*args, **kwargs)
        except DbError as exc:
            for code in self.SHEET_LINK_CODES:
                if code in exc.message:
                    raise DbError(code) from exc
            raise
        return rows[0] if rows and isinstance(rows[0], dict) else {}

    def sheet_link_prepare(self, guild: str, actor: str, sheet_id: str | None) -> dict:
        """068 prepare: {guild_id, sheet_id} (sheet_id None: the guild's kept link). Writes nothing."""
        return self._sheet_link_call(
            self.db.rows,
            "select coalesce(json_agg(guildops_v07.ingest_sheet_link_prepare(:'guild', :'actor'::uuid, nullif(:'sheet', ''))), '[]')",
            guild=guild, actor=actor, sheet=sheet_id or "", idempotent=True,  # a read
        )

    def sheet_link_begin(self, guild: str, actor: str, sheet_id: str, size: int, sha256: str) -> dict:
        """068 begin: {upload_id, chunk_bytes, chunk_count, size, unchanged} or {unchanged: true, job_id}."""
        return self._sheet_link_call(
            self.db.rows,
            "select coalesce(json_agg(guildops_v07.ingest_sheet_link_begin(:'guild', :'actor'::uuid, :'sheet', :'size'::int, :'sha')), '[]')",
            guild=guild, actor=actor, sheet=sheet_id, size=str(int(size)), sha=sha256,
        )  # not idempotent: a second begin drops the first (052); only a failed connect is retried

    def sheet_link_chunk(self, upload_id: str, actor: str, seq: int, b64: str) -> dict:
        return self._sheet_link_call(
            self.db.rows_with_text,
            "select coalesce(json_agg(guildops_v07.ingest_sheet_link_chunk(:'upload'::uuid, :'actor'::uuid, :'seq'::int, :b64)), '[]')",
            b64, upload=upload_id, actor=actor, seq=str(int(seq)),
            idempotent=True,  # a piece sent twice replaces itself (052)
        )

    def sheet_link_finish(self, upload_id: str, actor: str, runner: str | None) -> dict:
        """068 finish: {job_id, file_id, sha256, runner}. Not idempotent (a lost answer may hide a queued job)."""
        return self._sheet_link_call(
            self.db.rows,
            "select coalesce(json_agg(guildops_v07.ingest_sheet_link_finish(:'upload'::uuid, :'actor'::uuid, nullif(:'runner', ''))), '[]')",
            upload=upload_id, actor=actor, runner=runner or "",
        )

    def guild_job_mark(self, guild: str, runner: str | None = None) -> dict:
        """`ingest_guild_job_mark` (064): {running, mark} for the guild's jobs of `runner` (or with no runner). `running`
        is true while such a job runs; `mark` changes whenever one is claimed or finished. A guild record write checks it
        before and after (jobserver/app.py guild_write)."""
        rows = self.db.rows(
            "select coalesce(json_agg(guildops_v07.ingest_guild_job_mark(:'guild', nullif(:'runner', ''))), '[]')",
            guild=guild, runner=runner or "", idempotent=True,  # a read
        )
        row = rows[0] if rows and isinstance(rows[0], dict) else {}
        return {"running": bool(row.get("running")), "mark": str(row.get("mark") or "")}

    def binding_missing(self, job_id: str) -> bool:
        """`ingest_job_binding_missing` (064): the job's confirmed binding is not stored for its guild (the earlier store
        failed or never ran). An unchanged re-upload stores it again (worker.retry_binding_store)."""
        rows = self.db.rows("select coalesce(json_agg(guildops_v07.ingest_job_binding_missing(:'job'::uuid)), '[]')",
                            job=job_id, idempotent=True)  # a read
        return bool(rows and rows[0] is True)

    def requeue_stale(self, minutes: int, runner: str | None = None) -> int:
        """`ingest_requeue_stale` (030, 044): running jobs for `runner` (or with no runner) that have not moved for `minutes`
        go back to the queue (a stopped container left them `running`); a job already tried three times becomes `failed`
        instead. Another server's stale job is left to that server. Returns the requeued count."""
        rows = self.db.rows(
            "select coalesce(json_agg(guildops_v07.ingest_requeue_stale(:'mins'::int, nullif(:'runner', ''))), '[]')",
            mins=str(int(minutes)), runner=runner or "",
            idempotent=True,  # a requeued job is no longer running, so a second run does not touch it again
        )
        return int(rows[0]) if rows else 0

    def expire_files(self) -> int:
        """`ingest_files_expire` (030): uploads past `delete_after` whose job is not queued or running are deleted."""
        rows = self.db.rows("select coalesce(json_agg(guildops_v07.ingest_files_expire()), '[]')", idempotent=True)  # deletes what is past due
        return int(rows[0]) if rows else 0

    def get(self, job_id: str) -> dict | None:
        rows = self.db.rows("select coalesce(json_agg(guildops_v07.ingest_job_read(:'job'::uuid)), '[]')", job=job_id, idempotent=True)
        return rows[0] if rows and rows[0] else None
