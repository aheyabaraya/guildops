"""FastAPI surface: POST /chat/turn (jobserver/chat.py), POST /assistant/step and GET /assistant/info (jobserver/assistant.py, plan 24), POST /screenshot/read and GET /screenshot/info (jobserver/screenshot.py), POST /intake/sheet-link (jobserver/sheet_link.py, D108), GET/POST /chat/conversations, GET/PUT/DELETE /chat/conversations/{id}, GET/PUT /chat/conversations/{id}/words (jobserver/chat_store.py), POST /jobs, POST /jobs/wake, GET /jobs/{id}, POST /jobs/{id}/rerun-classify, GET /policy/{guild}, POST /policy/apply, POST /policy/lift, GET /records/layout/{guild}, POST /records/calc, POST /records/restore, POST /recalc, POST /showcase/reset (D107), GET /health. Server-to-server only."""

from __future__ import annotations

import hmac
import json
import os
import re
import shutil
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from jobserver import joblog
from jobserver.assistant import assistant_router
from jobserver.chat import Limits, chat_dir_for, chat_router
from jobserver.chat_store import chat_store_router
from jobserver.screenshot import screenshot_router
from jobserver.sheet_link import sheet_link_router
from jobserver.store import SqliteJobStore
from jobserver.pgstore import cause_of
from jobserver.worker import RerunRefused, Settings, drain, rerun_classify
from pipeline import policy as policy_mod
from pipeline import ROOT

from product.service import record_layout
from product.service.calc_runtime import CalcRuntimeError, cmd_set
from product.service.sheet_inventory import GAMES


class JobIn(BaseModel):
    guild: str = Field(min_length=1, max_length=80)
    game: str
    workbook_ref: str = Field(min_length=1, max_length=1024)
    actor: str = Field(min_length=1, max_length=80)


class RerunIn(BaseModel):
    actor: str = Field(min_length=1, max_length=80)


class RatioChange(BaseModel):
    key: str = Field(min_length=1, max_length=20)
    pct: float


class PolicyApplyIn(BaseModel):
    guild: str = Field(min_length=1, max_length=80)
    ratios: list[RatioChange] = Field(min_length=1, max_length=8)
    actor: str = Field(min_length=1, max_length=80)


class PolicyLiftIn(BaseModel):
    guild: str = Field(min_length=1, max_length=80)
    keys: list[str] = Field(min_length=1, max_length=12)
    actor: str = Field(min_length=1, max_length=80)
    approved_by: str = Field(min_length=1, max_length=80)
    dry_run: bool = False


class RecordIn(BaseModel):
    guild: str = Field(min_length=1, max_length=80)
    record: dict
    roster: list[str] = Field(max_length=5000)
    actor: str = Field(min_length=1, max_length=80)


class RecordRestoreIn(BaseModel):
    guild: str = Field(min_length=1, max_length=80)
    restore: list[dict] = Field(min_length=1, max_length=5000)
    actor: str = Field(min_length=1, max_length=80)


class RecalcIn(BaseModel):
    guild: str = Field(min_length=1, max_length=80)
    tab: str = Field(min_length=1, max_length=200)
    cell: str = Field(min_length=2, max_length=12)
    value: str | None = None
    clear: bool = False
    actor: str = Field(min_length=1, max_length=80)


def settings_from_env() -> Settings:
    roots = [Path(item) for item in os.environ.get("GUILDOPS_UPLOAD_ROOT", "").split(os.pathsep) if item]
    settings = Settings(token=os.environ.get("GUILDOPS_JOB_TOKEN", ""))
    if roots:
        settings.upload_roots = roots
    settings.model = os.environ.get("GUILDOPS_PIPELINE_MODEL", settings.model)
    runner = os.environ.get("GUILDOPS_JOB_RUNNER", "")
    if re.fullmatch(r"[a-z0-9_-]{1,20}", runner):
        settings.runner = runner
    if os.environ.get("GUILDOPS_WORKER_POLL_SECONDS"):
        settings.poll_seconds = max(1.0, float(os.environ["GUILDOPS_WORKER_POLL_SECONDS"]))
    if os.environ.get("GUILDOPS_WAKE_DRAIN_SECONDS"):
        settings.wake_drain_seconds = max(0.0, min(840.0, float(os.environ["GUILDOPS_WAKE_DRAIN_SECONDS"])))
    if os.environ.get("GUILDOPS_JOB_STALE_MINUTES"):
        settings.stale_minutes = max(1, int(os.environ["GUILDOPS_JOB_STALE_MINUTES"]))
    if os.environ.get("GUILDOPS_PIPELINE_WORK_DIR"):
        settings.work_dir = Path(os.environ["GUILDOPS_PIPELINE_WORK_DIR"])
    # separate model answers and stored reviews (a demo or a test that must call the model for real)
    if os.environ.get("GUILDOPS_PIPELINE_MODEL_CACHE"):
        settings.model_cache_dir = Path(os.environ["GUILDOPS_PIPELINE_MODEL_CACHE"])
    if os.environ.get("GUILDOPS_PIPELINE_REVIEW_STORE"):
        settings.review_store = Path(os.environ["GUILDOPS_PIPELINE_REVIEW_STORE"])
    return settings


def _safe_guild(guild: str) -> str:
    if "/" in guild or "\\" in guild or guild in {".", ".."}:
        raise HTTPException(status_code=400, detail="bad_guild")
    return guild


def build_store(settings: Settings):
    """The job store of this server: Postgres (030) when GUILDOPS_JOB_DB_DSN is set, else the local SQLite file."""
    dsn = os.environ.get("GUILDOPS_JOB_DB_DSN", "")
    if dsn:
        from jobserver.pgstore import PostgresJobStore, PsqlRunner

        return PostgresJobStore(PsqlRunner(dsn, local_only=os.environ.get("GUILDOPS_JOB_DB_LOCAL_ONLY") == "1"))
    return SqliteJobStore(Path(settings.work_dir) / "jobs.sqlite")


# D107: the public showcase guild (SQL 067), by slug and by id. The only refs POST /showcase/reset touches.
SHOWCASE_REFS = ("g-showcase", "bbbbbbbb-0001-4000-8000-0000000000a1")

WRITE_METHODS = frozenset({"POST", "PUT", "DELETE"})  # requests after which a hosted work folder is persisted
# The per-guild files a record write changes (calc store and its SQLite side files, the distribution policy). A write
# refused after it ran (a job of the guild started meanwhile) puts exactly these back.
GUILD_WRITE_FILES = ("calc.sqlite", "calc.sqlite-journal", "calc.sqlite-wal", "calc.sqlite-shm", "distribution_policy.json")


def _snapshot(guild_dir: Path) -> tuple[Path, set[str]]:
    """Copy the guild's write files to a container-local temp folder (never the work folder). Returns (folder, names)."""
    keep = Path(tempfile.mkdtemp(prefix="guild-write-"))
    names = set()
    for name in GUILD_WRITE_FILES:
        path = guild_dir / name
        if path.is_file():
            shutil.copy2(path, keep / name)
            names.add(name)
    return keep, names


def _put_back(guild_dir: Path, keep: Path, names: set[str]) -> None:
    for name in GUILD_WRITE_FILES:
        path = guild_dir / name
        if name in names:
            shutil.copy2(keep / name, path)
        elif path.exists():
            path.unlink()  # a side file the refused write created


def create_app(settings: Settings | None = None, store=None, on_change=None, chat_options: dict | None = None,
               screenshot_options: dict | None = None, sheet_link_options: dict | None = None,
               assistant_options: dict | None = None, dispatch=None, refresh=None, refresh_prefixes: tuple[str, ...] = ()) -> FastAPI:
    """`chat_options` (tests) go to `chat_router` (backend, pack, limits, env); `screenshot_options` (tests) to
    `screenshot_router` (backend, pack, limits, env); `sheet_link_options` (tests) to `sheet_link_router` (get: the fake
    fetch); `assistant_options` (tests) to `assistant_router` (backend, pack, limits, env). One `Limits` is shared by
    chat and assistant (`chat_options.limits` wins when set). `on_change` (optional) is called after every successful
    write request (a hosted work folder persists its files there, e.g. a Modal Volume commit). It never changes an
    answer: an error in it is swallowed.

    `dispatch` (optional, 2026-12-02): the wake hands queued jobs to it (Modal: spawn the job function) instead of
    running them inside the request, and answers at once. `refresh` (optional): called before every request whose path
    starts with one of `refresh_prefixes` (Modal: a Volume reload, so the record routes see what a job committed in
    another container); an error in it is swallowed and the request reads what this container has."""
    settings = settings or settings_from_env()
    if store is None:
        store = build_store(settings)
    app = FastAPI(title="guildops ax-agent jobs", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.settings = settings
    app.state.store = store
    app.state.job_lock = threading.Lock()  # one job at a time: the wake drain and the background Worker share it
    app.state.wake_lock = threading.Lock()  # one draining wake at a time; other wakes return at once (request slots stay free)

    refresh_lock = threading.Lock()

    if refresh is not None and refresh_prefixes:
        @app.middleware("http")
        async def refresh_before_guild_files(request, call_next):
            if request.url.path.startswith(tuple(refresh_prefixes)):
                def reload_once() -> None:
                    with refresh_lock:  # one reload at a time; a reload with a file open elsewhere fails and is skipped
                        refresh()

                try:
                    from starlette.concurrency import run_in_threadpool

                    await run_in_threadpool(reload_once)
                except Exception:
                    pass
            return await call_next(request)

    if on_change is not None:
        @app.middleware("http")
        async def persist_after_write(request, call_next):
            response = await call_next(request)
            if request.method in WRITE_METHODS and response.status_code < 400:
                try:
                    from starlette.concurrency import run_in_threadpool

                    await run_in_threadpool(on_change)
                except Exception:  # persisting must never turn an answered request into an error
                    pass
            return response

    guild_locks: dict[str, threading.Lock] = {}
    guild_locks_guard = threading.Lock()

    @contextmanager
    def guild_write(guild: str):
        """NEXT 0 (2026-12-02): a guild record write never races a sheet job of the same guild. On Modal a job runs in
        the job function and commits the work folder (Volume) when it ends; the web function commits after each write.
        Volume files are last-commit-wins, so a write made while the job ran was overwritten by the job's commit (or
        overwrote the job's new calc store). Refused with 409 instead:
        - `job_running`: a job of this guild (this runner, or none) is running now. Nothing is written.
        - `job_started`: a job was claimed or finished while this write ran (the mark changed). Its container read the
          work folder before this write was committed, so the write is undone here (the files are put back from a
          container-local copy) and not committed. The face says to write it again after the analysis.
        Writes of one guild in this container run one at a time, so an undo never takes back another write. A store
        without `guild_job_mark` (tests that pass none) is not checked."""
        safe = _safe_guild(guild)
        if not hasattr(store, "guild_job_mark"):
            yield
            return
        with guild_locks_guard:
            lock = guild_locks.setdefault(safe, threading.Lock())
        with lock:
            try:
                before = store.guild_job_mark(safe, runner=settings.runner)
            except Exception as exc:
                code, cause = cause_of(exc)
                joblog.log("worker_error", where="write_guard", runner=settings.runner, code=code[:60], cause=cause or None)
                raise HTTPException(status_code=503, detail="store_unavailable") from exc
            if before.get("running"):
                joblog.log("write_refused", runner=settings.runner, reason="job_running")
                raise HTTPException(status_code=409, detail="job_running")
            guild_dir = Path(settings.work_dir) / safe
            keep, names = _snapshot(guild_dir)
            try:
                yield
                try:
                    after = store.guild_job_mark(safe, runner=settings.runner)
                except Exception as exc:  # cannot tell whether a job read the folder meanwhile: undo, nothing is claimed saved
                    _put_back(guild_dir, keep, names)
                    code, cause = cause_of(exc)
                    joblog.log("worker_error", where="write_guard", runner=settings.runner, code=code[:60], cause=cause or None)
                    raise HTTPException(status_code=503, detail="store_unavailable") from exc
                if after.get("running") or after.get("mark") != before.get("mark"):
                    _put_back(guild_dir, keep, names)
                    joblog.log("write_refused", runner=settings.runner, reason="job_started")
                    raise HTTPException(status_code=409, detail="job_started")
            finally:
                shutil.rmtree(keep, ignore_errors=True)

    def require_token(x_job_token: str = Header(default="")) -> None:
        if not settings.token:
            raise HTTPException(status_code=503, detail="job_token_unset")
        if not hmac.compare_digest(x_job_token.encode(), settings.token.encode()):
            raise HTTPException(status_code=401, detail="bad_token")

    chat_options = dict(chat_options or {})
    assistant_options = dict(assistant_options or {})
    shared_limits = chat_options.get("limits") or assistant_options.get("limits")
    if shared_limits is None:
        env_for = chat_options.get("env") if chat_options.get("env") is not None else assistant_options.get("env")
        folder = chat_dir_for(settings, env_for)
        env_map = env_for if env_for is not None else os.environ
        shared_limits = Limits(
            folder,
            turns_per_minute=int(env_map.get("GUILDOPS_CHAT_TURNS_PER_MINUTE", "6") or 6),
            daily_tokens=int(env_map.get("GUILDOPS_CHAT_DAILY_TOKENS", "200000") or 200000),
        )
    chat_options["limits"] = shared_limits
    assistant_options["limits"] = shared_limits
    app.include_router(chat_router(settings, store, require_token, **chat_options))  # operator chat model call (plan 22, D92)
    app.include_router(assistant_router(settings, store, require_token, **assistant_options))  # role assistant (plan 24)
    # the operator chat's conversations (masked documents) for a face that cannot write a disk (Vercel, D92)
    app.include_router(chat_store_router(chat_dir_for(settings, (chat_options or {}).get("env")), require_token))
    # the screenshot read's model call for a face without a key (Vercel; D61, D65, D70, 2026-12-02)
    app.include_router(screenshot_router(settings, store, require_token, **(screenshot_options or {})))
    # 시트 넣기 by Google Sheets link (D108, 068): fetch the export, store it like a chunked upload, queue the job
    app.include_router(sheet_link_router(settings, store, require_token, **(sheet_link_options or {})))

    @app.get("/health")
    def health() -> dict:
        return {"ok": True}

    @app.post("/showcase/reset", dependencies=[Depends(require_token)])
    def showcase_reset() -> dict:
        """D107 (2026-12-02): empty the public showcase guild's files on this server (work folder, chat conversations and
        transcripts) for product/bin/guildops-showcase-seed, after SQL 067 showcase_reset. Only the fixed showcase refs;
        no guild is taken from the request, so no other guild's folder can be named. Refused while a job of it runs."""
        if hasattr(store, "guild_job_mark"):
            for ref in SHOWCASE_REFS:
                try:
                    if store.guild_job_mark(ref, runner=settings.runner).get("running"):
                        raise HTTPException(status_code=409, detail="job_running")
                except HTTPException:
                    raise
                except Exception:
                    pass
        chat_dir = chat_dir_for(settings, (chat_options or {}).get("env"))
        removed = 0
        for ref in SHOWCASE_REFS:
            for folder in (Path(settings.work_dir) / ref, chat_dir / "store" / ref, chat_dir / "conversations" / ref):
                if folder.is_dir():
                    shutil.rmtree(folder, ignore_errors=True)
                    removed += 1
        joblog.log("showcase_reset", runner=settings.runner, folders=removed)
        return {"ok": True, "folders": removed}

    @app.post("/jobs", status_code=202, dependencies=[Depends(require_token)])
    def put_job(body: JobIn) -> dict:
        if body.game not in GAMES:
            raise HTTPException(status_code=400, detail="bad_game")
        try:
            job_id = store.put(guild=_safe_guild(body.guild), game=body.game, workbook_ref=body.workbook_ref, actor=body.actor)
        except Exception as exc:
            if getattr(exc, "message", "") == "jobs_are_queued_by_the_platform":
                raise HTTPException(status_code=501, detail="jobs_are_queued_by_the_platform") from exc
            raise
        return {"job_id": job_id, "status": "queued"}

    @app.post("/jobs/wake", dependencies=[Depends(require_token)])
    def wake() -> dict:
        """The platform calls this once after it queues an upload (plan 23), and again when someone opens the intake
        panel of an unfinished job. Housekeeping first: running jobs that stopped moving for `stale_minutes` (a
        container stopped mid-run) go back to the queue, expired uploads are deleted. Then, with `dispatch` (Modal),
        the queue is handed to the job function and this answers at once; without it (the local server) the queue is
        drained inside this request, up to `wake_drain_seconds`. The caller does not wait for the answer; a job that
        is still queued when this ends is picked up by the next wake or the worker."""
        try:
            # only this server's stale jobs (or ones with no runner): another server's job is that server's to requeue (044)
            requeued = store.requeue_stale(settings.stale_minutes, runner=settings.runner) if hasattr(store, "requeue_stale") else 0
            expired = store.expire_files() if hasattr(store, "expire_files") else 0
        except Exception as exc:
            raise HTTPException(status_code=503, detail="store_unavailable") from exc
        if dispatch is not None:
            # the job function runs the queue in its own container with its own timeout and CPU; nothing runs here
            try:
                dispatch()
            except Exception as exc:  # the jobs stay queued; the next wake tries again
                code, cause = cause_of(exc)
                joblog.log("worker_error", where="dispatch", runner=settings.runner, code=code[:60], cause=cause or None)
                raise HTTPException(status_code=503, detail="dispatch_failed") from exc
            joblog.log("wake", runner=settings.runner, requeued=int(requeued or 0), expired=int(expired or 0), dispatched=True)
            return {"ok": True, "requeued": requeued, "expired": expired, "ran": [], "draining": False, "dispatched": True}
        if not app.state.wake_lock.acquire(blocking=False):
            # another wake is already draining (and keeps the host alive); holding this request too would only use up
            # request slots (Modal max_inputs) that the record routes need
            joblog.log("wake", runner=settings.runner, requeued=int(requeued or 0), expired=int(expired or 0), draining=True)
            return {"ok": True, "requeued": requeued, "expired": expired, "ran": [], "draining": True}
        joblog.log("wake", runner=settings.runner, requeued=int(requeued or 0), expired=int(expired or 0), draining=False)
        try:
            ran = drain(store, settings, app.state.job_lock, time.monotonic() + settings.wake_drain_seconds, after_job=on_change)
        finally:
            app.state.wake_lock.release()
        joblog.log("wake_done", runner=settings.runner, ran=len(ran))
        return {"ok": True, "requeued": requeued, "expired": expired, "ran": ran, "draining": False}

    @app.get("/jobs/{job_id}", dependencies=[Depends(require_token)])
    def get_job(job_id: str) -> dict:
        job = store.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="unknown_job")
        job.pop("workbook_ref", None)
        return job

    @app.post("/jobs/{job_id}/rerun-classify", status_code=202, dependencies=[Depends(require_token)])
    def rerun(job_id: str, body: RerunIn) -> dict:
        try:
            new_id = rerun_classify(store, settings, job_id, body.actor)
        except RerunRefused as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.code) from exc
        return {"job_id": new_id, "status": "queued", "rerun_of": job_id}

    @app.get("/policy/{guild}", dependencies=[Depends(require_token)])
    def get_policy(guild: str) -> dict:
        path = policy_mod.current_path(settings.work_dir, _safe_guild(guild))
        if not path.is_file():
            raise HTTPException(status_code=404, detail="no_policy")
        return json.loads(path.read_text(encoding="utf-8"))

    @app.post("/policy/apply", dependencies=[Depends(require_token)])
    def apply_policy(body: PolicyApplyIn) -> dict:
        """The operator's ratios in percent. Weights live in the sheet's own input cells, so this is a service
        input change (recalculation + input log). The platform decides who may call it and holds it for an
        approver before it reaches the bank (D16)."""
        changes = {row.key: row.pct for row in body.ratios}
        with guild_write(body.guild):
            try:
                return policy_mod.apply_adjustment(settings.work_dir, _safe_guild(body.guild), changes, body.actor)
            except policy_mod.PolicyError as exc:
                code = str(exc)
                raise HTTPException(status_code=404 if code in {"no_policy", "no_calc_store"} else 400, detail=code) from exc

    @app.post("/policy/lift", dependencies=[Depends(require_token)])
    def lift_policy(body: PolicyLiftIn) -> dict:
        """Give numbers written inside formulas their own input cells (D91 stays: the sheet is untouched). The
        approver must differ from the requester; `dry_run` shows the proof first. AI never calls this."""
        with guild_write(body.guild):
            try:
                return policy_mod.apply_lift(
                    settings.work_dir, _safe_guild(body.guild), body.keys, body.actor, body.approved_by, dry_run=body.dry_run
                )
            except policy_mod.PolicyError as exc:
                code = str(exc)
                status = 404 if code in {"no_policy", "no_calc_store"} else 409 if code == "proof_diff" else 400
                raise HTTPException(status_code=status, detail=code) from exc

    @app.get("/records/layout/{guild}", dependencies=[Depends(require_token)])
    def records_layout(guild: str) -> dict:
        """What a record screen needs: the groups (which week's tab), their shape and content, and the record fields
        each one takes. Cell addresses are left out. Ids (`g1`...) follow the sheet's order in the current layout, so a
        screen reads this list each time instead of remembering an id. `accepts_total` is true for a group whose formula number the
        sheet explains: a record may then carry `total` (the sale total) and the rate is worked out, not typed. `rate` is
        `derived` or `fixed`; for `fixed`, `rate_reason` says why the sheet did not explain it."""
        try:
            layout = record_layout.load(settings.work_dir, _safe_guild(guild))
        except record_layout.LayoutError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return {
            "default_group": layout.get("default_group"),
            "groups": [
                {"id": g["id"], "shape": g["shape"], "content": g.get("content", ""), "tab_index": g["tab_index"], "tab": g["tab"],
                 "rows": len(g["amounts"]), "fields": [w["field"] for w in g["writes"]], "has_total": bool(g.get("totals")),
                 "accepts_total": (g.get("derived") or {}).get("status") == "proven", "rate": (g.get("rate") or {}).get("mode"),
                 "rate_reason": (g.get("rate") or {}).get("reason") or None, "people_rows": g.get("people_rows")}
                for g in layout.get("groups") or []
            ],
        }

    @app.post("/records/calc", dependencies=[Depends(require_token)])
    def records_calc(body: RecordIn) -> dict:
        """One new record -> the guild's calc store (the layout says which cells) -> the engine recalculates -> the
        shares the sheet's own formulas give. A record may carry `total` for a group that `accepts_total`: the number the
        formula holds is then worked out from the total, the policy's cut and the values, and written to its input cell
        (answer: `derived`, `remainder`). An unresolved record (no layout, group not chosen, a field the layout
        does not know, a name off the roster) comes back with ok=false, writes nothing and gets no equal split.
        After /policy/apply the shares use the new ratios: both go through the same calc store."""
        with guild_write(body.guild):
            return record_layout.apply(settings.work_dir, _safe_guild(body.guild), body.actor, body.record, body.roster)

    @app.post("/records/restore", dependencies=[Depends(require_token)])
    def records_restore(body: RecordRestoreIn) -> dict:
        """Put back what a rejected record replaced (the `restore` list /records/calc returned)."""
        with guild_write(body.guild):
            try:
                restored = record_layout.restore(settings.work_dir, _safe_guild(body.guild), body.actor, body.restore)
            except CalcRuntimeError as exc:
                raise HTTPException(status_code=404 if str(exc) == "no_calc_store" else 400, detail=str(exc)) from exc
            except KeyError as exc:
                raise HTTPException(status_code=400, detail="bad_restore") from exc
        return {"ok": True, "restored": restored}

    @app.post("/recalc", dependencies=[Depends(require_token)])
    def recalc(body: RecalcIn) -> dict:
        db = Path(settings.work_dir) / _safe_guild(body.guild) / "calc.sqlite"
        if not db.is_file():
            raise HTTPException(status_code=404, detail="missing_definition")
        with guild_write(body.guild):
            try:
                text = cmd_set(body.guild, db, body.actor, body.tab, body.cell.upper(), body.value, clear=body.clear)
            except CalcRuntimeError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"recomputed": int(text.split()[1]) if text.startswith("recomputed ") else 0}

    return app
