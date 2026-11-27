"""Job worker: claim a queued job, run the graph once, write status and issue rows."""

from __future__ import annotations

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


def failed_result(code: str) -> dict:
    row = make_issue("workbook_unreadable", "frame", code=code)
    return {"status": "failed", "failed_node": "frame", "fail_code": code, "issues": [row], "issue_summary": issue_summary([row])}


def process_next(store, settings: Settings) -> dict | None:
    job = store.claim()
    if job is None:
        return None
    job_id = job["id"]
    try:
        path = resolve_workbook(job["workbook_ref"], settings.upload_roots)
    except ValueError as exc:
        result = failed_result(str(exc))
    else:
        try:
            result = run_pipeline(
                {
                    "guild": job["guild"],
                    "game": job["game"],
                    "workbook_ref": str(path),
                    "actor": job["actor"],
                    "model": settings.model,
                    "work_dir": str(settings.work_dir),
                    "model_cache_dir": str(settings.model_cache_dir),
                    "review_store": str(settings.review_store),
                },
                on_step=lambda node, _summary: store.step(job_id, node),
            )
        except Exception as exc:  # an unexpected crash is a visible failed job, never a silent pass
            row = make_issue("unknown", "worker", code=type(exc).__name__)
            result = {"status": "failed", "fail_code": "worker_exception", "issues": [row], "issue_summary": issue_summary([row])}
    store.finish(job_id, result)
    retry = any(row.get("retry") for row in result.get("issues") or [])
    if retry and settings.model in RETRY_MODES and not str(job["actor"]).startswith("retry:"):
        store.put(guild=job["guild"], game=job["game"], workbook_ref=job["workbook_ref"], actor=f"retry:{job_id}")
    return result


class Worker(threading.Thread):
    def __init__(self, store, settings: Settings):
        super().__init__(daemon=True, name="ax-job-worker")
        self.store = store
        self.settings = settings
        self.stop_event = threading.Event()

    def run(self) -> None:
        while not self.stop_event.is_set():
            if process_next(self.store, self.settings) is None:
                self.stop_event.wait(self.settings.poll_seconds)

    def stop(self) -> None:
        self.stop_event.set()
