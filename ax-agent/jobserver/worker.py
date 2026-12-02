"""Job worker: claim a queued job, run the graph once, write status and issue rows."""

from __future__ import annotations

import json
import shutil
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from jobserver import joblog
from jobserver.pgstore import DbError, cause_of
from pipeline import DEFAULT_MODEL_CACHE, DEFAULT_REVIEW_STORE, DEFAULT_WORK_DIR, ROOT, run_pipeline
from pipeline import call_log
from pipeline import history as history_mod
from pipeline import power_column as power_mod
from pipeline import roster_names as roster_mod
from pipeline import sheet_labels as labels_mod
from pipeline.issues import make_issue, summary as issue_summary

RETRY_MODES = frozenset({"api", "local"})
# 2026-12-02: a running job whose step has not moved this long is put back in the queue by the next wake
# (`ingest_requeue_stale`). It must be longer than the longest a job may run (the hosted job function's timeout,
# jobserver/modal_app.py JOB_TIMEOUT_SECONDS = 3600 s), or a live job on a big sheet would be requeued under itself.
# Before it was 10 minutes, while one node of a Zeus-size sheet on Modal ran longer than that. The face says the job is
# taking longer than usual after the same window (JOB_STALE_MINUTES in product/face/lib/jobs/live-poll.js, kept equal by
# jobserver/test_modal_app.py). GUILDOPS_JOB_STALE_MINUTES overrides it.
STALE_MINUTES = 70


@dataclass
class Settings:
    token: str = ""
    upload_roots: list[Path] = field(default_factory=lambda: [ROOT / "var" / "uploads"])
    work_dir: Path = DEFAULT_WORK_DIR
    model_cache_dir: Path = DEFAULT_MODEL_CACHE
    review_store: Path = DEFAULT_REVIEW_STORE
    model: str = "api"
    poll_seconds: float = 2.0
    wake_drain_seconds: float = 780.0  # a wake request runs queued jobs this long (below Modal's 900 s request timeout)
    stale_minutes: int = STALE_MINUTES  # a running job that has not moved this long is requeued by the next wake
    runner: str = "local"  # which server this is (local | modal): in every job log line and in the job row's summary


def resolve_workbook(ref: str, roots: list[Path]) -> Path:
    """Local resolver: the reference must be an existing .xlsx inside an allowed upload root."""
    path = Path(ref or "").expanduser()
    if not path.is_absolute() and roots:
        path = roots[0] / path
    path = path.resolve()
    if path.suffix.lower() != ".xlsx" or not path.is_file():
        raise ValueError("workbook_ref")
    for root in roots:
        try:
            path.relative_to(Path(root).resolve())
            return path
        except ValueError:
            continue
    raise ValueError("workbook_ref")


class RerunRefused(Exception):
    """The re-run of the model classification step was not allowed; `code` is the reason."""

    def __init__(self, code: str, status_code: int = 409):
        super().__init__(code)
        self.code = code
        self.status_code = status_code


def rerun_classify(store, settings: Settings, job_id: str, actor: str) -> str:
    """A person re-runs the model classification step of a job that waits for review (D88: the retry rules
    stay the same; the new run reads no cached answer). Returns the new queued job id."""
    if hasattr(store, "rerun"):  # DB-backed: the checks (waiting for review, no active job, file still there) are in SQL
        if settings.model not in RETRY_MODES:
            raise RerunRefused("model_off")
        try:
            return store.rerun(job_id, actor, runner=settings.runner)  # the new job is for this server (044)
        except Exception as exc:
            code = getattr(exc, "message", "")
            if code == "unknown_job":
                raise RerunRefused("unknown_job", 404) from exc
            if code in {"not_waiting_for_review", "job_active", "file_expired", "bad_actor", "bad_runner"}:
                raise RerunRefused(code) from exc
            raise
    job = store.get(job_id)
    if job is None:
        raise RerunRefused("unknown_job", 404)
    if job["status"] != "needs_review":
        raise RerunRefused("not_waiting_for_review")
    if settings.model not in RETRY_MODES:
        raise RerunRefused("model_off")  # cache / none cannot call a model
    if store.active_for_guild(job["guild"]):
        raise RerunRefused("job_active")
    return store.put(
        guild=job["guild"], game=job["game"], workbook_ref=job["workbook_ref"], actor=actor,
        fresh_classify=True, rerun_of=job_id,
    )


def failed_result(code: str) -> dict:
    row = make_issue("workbook_unreadable", "frame", code=code)
    return {"status": "failed", "failed_node": "frame", "fail_code": code, "issues": [row], "issue_summary": issue_summary([row])}


def _graph_order() -> list[str]:
    try:
        from pipeline.graph import graph_order

        return graph_order()
    except Exception:
        return []


def step_logger(store, job_id: str, *, clock=time.monotonic):
    """`on_step` for `run_pipeline`: the store's step row, plus `node_end` and `node_start` of the next node in graph
    order. Codes and counts only.

    H3 (job e8f87271, 2026-11-30): every `node_end.seconds` was 0.0 while the lines were ~1.5 s apart. The seconds came
    from the node's own row (skipped nodes of an unchanged re-upload are 0 by design, fast ones round to 0.0), and the
    gap was this callback's own `store.step` write (psql to the pooler) logged inside the next node's start/end window.
    Now: `seconds` is the wall time from this node's `node_start` line to the moment the graph handed its result back
    (node, graph and summary), `store_seconds` is the step write, and `skipped` marks a node the unchanged re-upload
    did not run. 2026-12-01: the step is written when a node STARTS (right before its `node_start` line), so the panel
    names the node that is running, not the one that just ended; `store_seconds` on `node_end` is that start write. Returns (on_step, first_node, start) where `start()` stamps the
    first node's start; call it right before `run_pipeline`."""
    order = _graph_order()
    started = {"at": None, "store": None}

    def start(node: str) -> None:
        # The step row names the node that is running now (before: the node that had just ended, so the panel was one
        # step behind). The write comes before the start line, so the node's own time never includes it.
        began = clock()
        try:
            store.step(job_id, node)
        except Exception as exc:  # 2026-12-01: the step column is for the panel only; a failed write never fails the job
            code, cause = cause_of(exc)
            joblog.log("worker_error", job=job_id, node=node, where="step", code=code[:60], cause=cause or None)
        started["store"] = clock() - began
        joblog.log("node_start", job=job_id, node=node)
        started["at"] = clock()

    def on_step(node: str, summary: dict) -> None:
        ended = clock()
        wall = ended - started["at"] if started["at"] is not None else None
        rows = [row for row in (summary or {}).get("node_log") or [] if isinstance(row, dict) and row.get("node") == node]
        row = rows[-1] if rows else {}
        joblog.log("node_end", job=job_id, node=node, ok=bool(row.get("ok", True)),
                   seconds=wall if wall is not None else row.get("seconds"), store_seconds=started.get("store"),
                   skipped=True if row.get("skipped") else None,
                   model_calls=row.get("model_calls") if isinstance(row.get("model_calls"), int) else 0)
        if (summary or {}).get("status") != "failed" and node in order and order.index(node) + 1 < len(order):
            start(order[order.index(node) + 1])
        else:
            started["at"] = None

    return on_step, (order[0] if order else ""), start


def process_next(store, settings: Settings, after_claim=None) -> dict | None:
    """Claim one queued job and run it. `after_claim` (the Modal job function: a Volume reload, 064) runs right after
    the claim and before the run reads the work folder: a guild record write committed before the claim is seen, and
    one still running then is refused by the web function (the claim changes the guild's job mark, jobserver/app.py
    guild_write). A reload before the claim would leave a window where such a write is neither seen nor refused."""
    job = store.claim(runner=settings.runner)  # only jobs for this server, or with no runner (044)
    if job is None:
        return None
    job_id = job["id"]
    if after_claim is not None:
        try:
            after_claim()
        except Exception as exc:  # a reload that fails (an open file) must not lose the job: the run reads the last view
            joblog.log("worker_error", job=str(job_id), runner=settings.runner, where="reload", code=type(exc).__name__[:60])
    joblog.log("job_claimed", job=str(job_id), runner=settings.runner, game=job.get("game"), model=settings.model,
               fresh=bool(job.get("fresh_classify")), rerun_of=str(job.get("rerun_of") or "") or None)
    incoming: Path | None = None
    calls: list[dict] = []  # D64 (057): this run's model calls, written to model_usage_logs after the job row
    try:
        if str(job["workbook_ref"]).startswith("ingest_files:") and hasattr(store, "read_file"):
            data = store.read_file(job_id)  # the upload lives in the DB (030); the folder is a scratch copy for this run
            if data is None:
                raise ValueError("file_missing")
            incoming = Path(settings.work_dir) / "_incoming" / str(job_id)
            incoming.mkdir(parents=True, exist_ok=True)
            path = incoming / "book.xlsx"
            path.write_bytes(data)
        else:
            path = resolve_workbook(job["workbook_ref"], settings.upload_roots)
    except ValueError as exc:
        result = failed_result(str(exc))
    except Exception as exc:  # the store could not give the file: a visible failed job with a short, value-free cause
        code, cause = cause_of(exc)
        joblog.log("worker_error", job=str(job_id), runner=settings.runner, where="read", code=code[:60], cause=cause or None)
        result = failed_result(code[:60] or "read_failed")
    else:
        try:
            on_step, first, start = step_logger(store, str(job_id))
            if first:
                start(first)
            with call_log.collect() as calls:
                result = run_pipeline(
                    {
                        "guild": job["guild"],
                        "game": job["game"],
                        "workbook_ref": str(path),
                        "actor": job["actor"],
                        "model": settings.model,
                        "fresh_classify": bool(job.get("fresh_classify")),
                        "job_id": job_id,
                        "rerun_of": job.get("rerun_of") or "",
                        "work_dir": str(settings.work_dir),
                        "model_cache_dir": str(settings.model_cache_dir),
                        "review_store": str(settings.review_store),
                    },
                    on_step=on_step,
                )
        except Exception as exc:  # an unexpected crash is a visible failed job, never a silent pass
            code, cause = cause_of(exc)  # db_connect / db_lost / db_sql:<code> for the database, else the class name
            joblog.log("worker_error", job=str(job_id), runner=settings.runner, where="job", code=code[:60], cause=cause or None)
            row = make_issue("unknown", "worker", code=code)
            result = {"status": "failed", "fail_code": "worker_exception", "issues": [row], "issue_summary": issue_summary([row])}
    finally:
        if incoming is not None:
            shutil.rmtree(incoming, ignore_errors=True)  # no workbook copy is left behind
    result["ran_on"] = settings.runner  # the job row says which server ran it (several servers can share one queue)
    store.finish(job_id, result)
    store_power(store, settings, job, result)
    store_binding(store, settings, job, result, retry=result.get("status") == "unchanged")
    record_model_calls(store, settings, job, calls)
    summary = result.get("issue_summary") or {}
    joblog.log("job_finished", job=str(job_id), runner=settings.runner, status=result.get("status"), fail_code=result.get("fail_code") or None,
               failed_node=result.get("failed_node") or None, model_calls=int((result.get("cost") or {}).get("calls") or 0),
               issues=int(summary.get("total") or 0), block=int(summary.get("block") or 0))
    retry = any(row.get("retry") for row in result.get("issues") or [])
    queues_itself = not hasattr(store, "read_file")  # a DB-backed store: the platform decides about another attempt
    if queues_itself and retry and settings.model in RETRY_MODES and not str(job["actor"]).startswith("retry:") and not job.get("fresh_classify"):
        store.put(guild=job["guild"], game=job["game"], workbook_ref=job["workbook_ref"], actor=f"retry:{job_id}")
    return result


def store_power(store, settings: Settings, job: dict, result: dict) -> dict | None:
    """H1: a confirmed job's combat power column (pipeline/power_column.py) goes to the guild's DB through
    `ingest_job_store_power` (SQL 046), only after the job row says confirmed. It never changes the job's outcome: a
    refusal is a `worker_error` line (where=power), and the roster keeps showing those powers as missing."""
    if result.get("status") != "confirmed" or (result.get("power") or {}).get("status") != "found" or not hasattr(store, "store_power"):
        return None
    path = Path(settings.work_dir) / str(job["guild"]) / "runs" / str(result.get("run_id") or "") / power_mod.FILE
    try:
        payload = power_mod.store_payload(json.loads(path.read_text(encoding="utf-8")))
        if payload is None:
            return None
        return store.store_power(str(job["id"]), payload)
    except Exception as exc:  # the job stays confirmed; the missing power stays visible on the roster
        code = getattr(exc, "message", "") or type(exc).__name__
        joblog.log("worker_error", job=str(job["id"]), runner=settings.runner, where="power", code=str(code)[:60])
        return None


def binding_payload(settings: Settings, job: dict, result: dict) -> dict:
    """This run's confirmed binding (`confirmed-<the job's confirmed hash>.json`, calc.sqlite) as SQL 048/056 takes it:
    the same rows as the local loader (product/service/binding_load.py build_payload) with the text of the shown rows
    (sheet_labels.json of this run, 056), plus the sheet's member names (roster_names.json of this run) as roster
    candidates.

    The file is chosen by the job's own confirmed hash, never by CURRENT: CURRENT names the proposal packet, and when
    the review changed an item the confirmed packet has another hash (a real sheet does; the synthetic book did not,
    2026-12-01). SQL 048 checks the same hash against the job row."""
    from product.service import binding_load, binding_view

    guild_dir = Path(settings.work_dir) / str(job["guild"])
    packet_dir = guild_dir / "packets" / str(job["guild"])
    digest = str(result.get("confirmed_hash") or "")
    if not binding_view.HASH_RE.match(digest):
        raise ValueError("bad_confirmed_hash")
    path = packet_dir / f"confirmed-{digest}.json"
    if not path.is_file():
        raise ValueError("binding_missing")  # never store another run's binding
    confirmed = json.loads(path.read_text(encoding="utf-8"))
    run_dir = guild_dir / "runs" / str(result.get("run_id") or "")
    labels_path = run_dir / labels_mod.FILE  # 056: this run's text of the shown rows (names), never another run's
    labels = json.loads(labels_path.read_text(encoding="utf-8")) if labels_path.is_file() else None
    payload = binding_load.build_payload(confirmed, guild_dir / "calc.sqlite", binding_hash=digest,
                                         screen_map=binding_view.load_screen_map(), labels=labels)
    roster_path = run_dir / roster_mod.FILE
    payload["roster"] = roster_mod.store_payload(json.loads(roster_path.read_text(encoding="utf-8"))) if roster_path.is_file() else None
    return payload


def store_binding(store, settings: Settings, job: dict, result: dict, *, retry: bool = False) -> dict | None:
    """2026-12-01: a confirmed job fills the guild's screens and roster candidates. Right after the job row says
    confirmed (and after the power column, so an unknown name keeps its power for approval), the run's binding goes to
    `ingest_job_store_binding` (SQL 048) in one call, inside the worker, because a hosted container loses its run folder.
    It never changes the job's outcome: a failure is a `worker_error` line (where=binding) and the job row's
    summary.binding_store says failed.

    `retry` (064, an `unchanged` job): the same file uploaded again ends unchanged and runs no node, so a guild whose
    store failed (or ran before 048/060) could not fix its screens without changing the sheet. Now, when the guild has
    no binding of the job's confirmed hash (`ingest_job_binding_missing`), the binding of the last confirmed run is
    stored again: its confirmed packet and the guild's calc store, with the text and names of that run's folder (the
    unchanged run has none). No model call, no re-analysis. A guild whose binding is stored is left alone."""
    if not hasattr(store, "store_binding"):
        return None
    if retry:
        if result.get("status") != "unchanged" or not hasattr(store, "binding_missing"):
            return None
        try:
            if not store.binding_missing(str(job["id"])):
                return None
        except Exception as exc:
            code, cause = cause_of(exc) if isinstance(exc, DbError) else (type(exc).__name__, "")
            joblog.log("worker_error", job=str(job["id"]), runner=settings.runner, where="binding", code=code[:80], cause=cause or None)
            return None
        last = history_mod.load_last(str(settings.work_dir), str(job["guild"])) or {}
        if last.get("confirmed_hash") != result.get("confirmed_hash"):
            result = dict(result, run_id="")  # never another run's labels; the payload still refuses a missing packet
        else:
            result = dict(result, run_id=str(last.get("run_id") or ""))
    elif result.get("status") != "confirmed":
        return None
    try:
        out = store.store_binding(str(job["id"]), binding_payload(settings, job, result))
        joblog.log("binding_stored", job=str(job["id"]), runner=settings.runner, items=int(out.get("items") or 0),
                   unplaced=int(out.get("unplaced") or 0), candidates=int(out.get("candidates") or 0),
                   labels=int(out.get("labels") or 0), retry=True if retry else None)
        return out
    except Exception as exc:  # the job stays confirmed; the panel says the screens were not filled
        if retry and isinstance(exc, DbError) and exc.message == "binding_present":
            return None  # stored meanwhile (or by a first try whose answer was lost): nothing failed
        # 060: the whole short code (db_sql:<the refusal words> or a refusal code such as duplicate_cell), the
        # sanitized first line, and the broken constraint's name. Before, the raw message was logged as the code
        # (spaces: dropped by joblog) and the summary kept its first 40 characters (`..._violates_uniq`).
        code, cause = cause_of(exc) if isinstance(exc, DbError) else ((str(exc) if isinstance(exc, ValueError) else "") or type(exc).__name__, "")
        constraint = getattr(exc, "constraint", "") or ""
        joblog.log("worker_error", job=str(job["id"]), runner=settings.runner, where="binding", code=code[:80],
                   cause=cause or None, constraint=constraint or None)
        try:
            store.binding_failed(str(job["id"]), code, constraint)
        except Exception:
            pass
        return None


def record_model_calls(store, settings: Settings, job: dict, calls: list[dict]) -> dict | None:
    """D64 (SQL 057): one model_usage_logs row per model call this job's run made (pipeline/call_log.py), feature
    mapping, the job's guild. After the job row, for every outcome. Counts and codes only. It never changes the job's
    outcome: a failure is a `worker_error` line (where=usage)."""
    if not calls or not hasattr(store, "record_model_calls"):
        return None
    try:
        out = store.record_model_calls(str(job["id"]), calls[: call_log.MAX_CALLS])
        joblog.log("model_calls_logged", job=str(job["id"]), runner=settings.runner, logged=int(out.get("logged") or 0),
                   refused=int(out.get("skipped") or 0) + max(len(calls) - call_log.MAX_CALLS, 0))
        return out
    except Exception as exc:  # the job keeps its outcome; summary.cost still has the totals
        code = getattr(exc, "message", "") or type(exc).__name__
        joblog.log("worker_error", job=str(job["id"]), runner=settings.runner, where="usage", code=str(code)[:60])
        return None


def drain(store, settings: Settings, lock: threading.Lock, deadline: float, after_job=None) -> list[dict]:
    """Run queued jobs one after another inside the caller (a wake request) until the queue is empty or `deadline`
    (time.monotonic) passes. No job starts after the deadline; a started job runs to its end. `lock` is shared with the
    background `Worker`, so one container runs one job at a time: when the worker is mid-job, this waits for it (the open
    request keeps a scale-to-zero host alive meanwhile) and then goes on. Returns one short line per finished job."""
    done: list[dict] = []
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0 or not lock.acquire(timeout=remaining):
            break
        try:
            if time.monotonic() >= deadline:
                break
            result = process_next(store, settings)
        except Exception as exc:
            code, cause = cause_of(exc)
            joblog.log("worker_error", where="wake", runner=settings.runner, code=code[:60], cause=cause or None)
            raise
        finally:
            lock.release()
        if result is None:
            break
        done.append({"status": result.get("status"), "fail_code": result.get("fail_code") or ""})
        if after_job is not None:
            try:
                after_job()
            except Exception:
                pass
    return done


class Worker(threading.Thread):
    def __init__(self, store, settings: Settings, after_job=None, lock: threading.Lock | None = None):
        super().__init__(daemon=True, name="ax-job-worker")
        self.store = store
        self.settings = settings
        self.after_job = after_job  # called after each finished job (a hosted work folder persists its files there)
        self.lock = lock or threading.Lock()  # shared with the wake drain (app.state.job_lock): one job at a time
        self.stop_event = threading.Event()

    def run(self) -> None:
        last_error = ""
        while not self.stop_event.is_set():
            try:
                with self.lock:
                    result = process_next(self.store, self.settings)
                last_error = ""
            except Exception as exc:  # a store that cannot be reached for a moment (a pooler, a network) must not end the worker
                code, cause = cause_of(exc)
                if code != last_error:  # one line per kind of failure, not one per poll
                    joblog.log("worker_error", where="poll", runner=self.settings.runner, code=code[:60], cause=cause or None)
                last_error = code
                result = None
            if result is None:
                self.stop_event.wait(self.settings.poll_seconds)
            elif self.after_job is not None:
                try:
                    self.after_job()
                except Exception:
                    pass

    def stop(self) -> None:
        self.stop_event.set()
