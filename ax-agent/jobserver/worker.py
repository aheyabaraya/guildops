"""Job worker: claim a queued job, run the graph once, write status and issue rows."""

from __future__ import annotations

import shutil
import threading
from dataclasses import dataclass, field
from pathlib import Path

from pipeline import DEFAULT_MODEL_CACHE, DEFAULT_REVIEW_STORE, DEFAULT_WORK_DIR, ROOT, run_pipeline
from pipeline.issues import make_issue, summary as issue_summary

RETRY_MODES = frozenset({"api", "local"})


@dataclass
class Settings:
    token: str = ""
    upload_roots: list[Path] = field(default_factory=lambda: [ROOT / "var" / "uploads"])
    work_dir: Path = DEFAULT_WORK_DIR
    model_cache_dir: Path = DEFAULT_MODEL_CACHE
    review_store: Path = DEFAULT_REVIEW_STORE
    model: str = "api"
    poll_seconds: float = 2.0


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
            return store.rerun(job_id, actor)
        except Exception as exc:
            code = getattr(exc, "message", "")
            if code == "unknown_job":
                raise RerunRefused("unknown_job", 404) from exc
            if code in {"not_waiting_for_review", "job_active", "file_expired", "bad_actor"}:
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


def process_next(store, settings: Settings) -> dict | None:
    job = store.claim()
    if job is None:
        return None
    job_id = job["id"]
    incoming: Path | None = None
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
    except Exception as exc:  # the store could not give the file: a visible failed job
        result = failed_result((getattr(exc, "message", "") or type(exc).__name__.lower())[:40] or "read_failed")
    else:
        try:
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
                on_step=lambda node, _summary: store.step(job_id, node),
            )
        except Exception as exc:  # an unexpected crash is a visible failed job, never a silent pass
            row = make_issue("unknown", "worker", code=type(exc).__name__)
            result = {"status": "failed", "fail_code": "worker_exception", "issues": [row], "issue_summary": issue_summary([row])}
    finally:
        if incoming is not None:
            shutil.rmtree(incoming, ignore_errors=True)  # no workbook copy is left behind
    store.finish(job_id, result)
    retry = any(row.get("retry") for row in result.get("issues") or [])
    queues_itself = not hasattr(store, "read_file")  # a DB-backed store: the platform decides about another attempt
    if queues_itself and retry and settings.model in RETRY_MODES and not str(job["actor"]).startswith("retry:") and not job.get("fresh_classify"):
        store.put(guild=job["guild"], game=job["game"], workbook_ref=job["workbook_ref"], actor=f"retry:{job_id}")
    return result


class Worker(threading.Thread):
    def __init__(self, store, settings: Settings, after_job=None):
        super().__init__(daemon=True, name="ax-job-worker")
        self.store = store
        self.settings = settings
        self.after_job = after_job  # called after each finished job (a hosted work folder persists its files there)
        self.stop_event = threading.Event()

    def run(self) -> None:
        while not self.stop_event.is_set():
            try:
                result = process_next(self.store, self.settings)
            except Exception:  # a store that cannot be reached for a moment (a pooler, a network) must not end the worker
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
