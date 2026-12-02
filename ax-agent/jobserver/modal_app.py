"""The work server on Modal (D90): a web function (the FastAPI app) and a job function (one graph run per call).

It scales to zero (min 2026-11-30): the server is only needed when an operator first loads a sheet or an image, so
no container runs while nobody uses it. Any request wakes it (a cold start), and it stops `SCALEDOWN_SECONDS` after
the last request. A queued `ingest_jobs` row alone does not wake it, so the platform calls `POST /jobs/wake` after it
queues an upload (plan 23) and again when someone opens the intake panel of an unfinished job.

2026-12-02 (a Zeus-size real sheet on the preview never finished): the graph used to run inside the wake request
(`GUILDOPS_WAKE_DRAIN_SECONDS` 780 s under the 900 s request limit) on Modal's small default CPU. The `implement` node
was still running when the request hit 900 s, the container went down and the job row stayed `running/implement`.
Now the wake only does the housekeeping (stale running jobs back to the queue, expired uploads deleted) and spawns
`run_job`, then answers at once. `run_job` is its own Modal function with its own limits: `JOB_TIMEOUT_SECONDS` (3600),
`JOB_CPU` cores and `JOB_MEMORY_MB`. One call claims one job (`ingest_claim_job`, 044: the oldest queued job of this
runner whose guild has no running job), runs the graph, persists the work folder, and spawns the next call when it ran
a job, so every job gets the whole timeout. `max_containers` 1 on the job function keeps one job at a time (and one
writer of the per-guild files). A run the host stops anyway (past the timeout, a crash) stays `running` and the next
wake puts it back in the queue once its step has not moved for `STALE_MINUTES` (worker.py, 70; longer than the
timeout, so a live job is never requeued under itself; three attempts, then `failed`).
`GUILDOPS_MODAL_MIN_CONTAINERS=1` keeps one web container on (paid all day).

Why the work folder is shared, and how: the per-guild calc stores (SQLite files), the distribution policy and the
record layout live in the work folder, a Modal Volume (`/data`). The job function writes them (a sheet upload) and the
web function's record routes (`/records/calc`, `/policy/*`, `/recalc`) read and write them. The job function reloads
the Volume before each job and commits after it; the web function commits after every successful write request and
reloads before every guild-file request (`GUILD_FILE_ROUTES`), so each side sees what the other committed.
Volume files are last-commit-wins, so a record write must not overlap a job of its guild (NEXT 0, 064): the job
function reloads right after it claims a job, and the web function refuses a guild record write with 409 while a job
of that guild runs (`job_running`), or undoes it and answers 409 when a job was claimed or finished during the write
(`job_started`, jobserver/app.py guild_write). Reads (`GET /policy`, `/records/layout`) are never held by a job. The jobs
themselves are not in a container: they are rows in `ingest_jobs` of the GuildOps database (030, the platform queues
them) and the uploaded workbook is read from `ingest_files`, so a restart loses no job.

Nothing secret is in this file. The secret is referenced by name (`SECRET_NAME`) and holds `GUILDOPS_JOB_TOKEN`,
`GUILDOPS_JOB_DB_DSN` and `ANTHROPIC_API_KEY`; a person puts the values in. The model pointer step (`rate_hypothesis`)
stays off: nothing here sets `GUILDOPS_RATE_HYPOTHESIS`.

The model of the graph is chosen at deploy time and baked into the image: `GUILDOPS_MODAL_PIPELINE_MODEL` (`api`, the
default, or `none`; `product/bin/guildops-modal deploy --no-model` sets `none`). With `none` the container starts
without `ANTHROPIC_API_KEY` and the graph runs rules only, so a sheet the rules cannot settle ends as `needs_review`
(the re-run of the classification step answers `model_off`). Modal cannot run `claude -p`; the model path without an
API key is the local job server (`product/bin/guildops-remote-run`).

This module imports without Modal installed: everything that does not need Modal is a plain function (and is tested),
and `build(modal)` is the only place that touches the Modal API. Deploy: `product/bin/guildops-modal deploy`.
"""

from __future__ import annotations

import os
from pathlib import Path

# The stale window's default lives with the worker (jobserver/worker.py STALE_MINUTES). This file is also run by Modal
# as `/root/modal_app.py`, where `jobserver` is importable from the mounted repo (PYTHONPATH /app/ax-agent).
try:
    from jobserver.worker import STALE_MINUTES as DEFAULT_STALE_MINUTES
except ModuleNotFoundError:  # a deploy machine without the pinned requirements: the same number, checked by a test
    DEFAULT_STALE_MINUTES = 70

def repo_root(here: Path) -> Path:
    """The repo on deploy (`ax-agent/jobserver/modal_app.py` is two folders down). Inside the container Modal runs this
    file as `/root/modal_app.py`, where there is no such parent; the mounted repo is `/app` there (MOUNTS below)."""
    parents = here.resolve().parents
    return parents[2] if len(parents) > 2 and (parents[2] / "VERSION").exists() else Path("/app")


REPO = repo_root(Path(__file__))
APP_NAME = "guildops-ax-agent"
SECRET_NAME = "guildops-ax-agent"
REQUIRED_SECRET_KEYS = ("GUILDOPS_JOB_TOKEN", "GUILDOPS_JOB_DB_DSN", "ANTHROPIC_API_KEY")
VOLUME_NAME = "guildops-ax-agent-work"
DATA = "/data"
APP_ROOT = "/app"
PYTHON_VERSION = "3.14"  # the pins in requirements-agent.txt were frozen on 3.14; change it if the image build refuses it
DEFAULT_REGION = "ap-southeast"  # near Singapore (GUILDOPS_MODAL_REGION overrides; empty = no pin); confirm the name in the Modal docs
REQUEST_TIMEOUT_SECONDS = 900  # one web request (a record write on a real sheet takes minutes); a graph run is never a request
SCALEDOWN_SECONDS = 600
MAX_INPUTS = 16
WEB_CPU = 1.0  # explicit (Modal's default is a fraction of a core): a record write recalculates the guild's calc store
WEB_MEMORY_MB = 2048
# The job function (2026-12-02): one graph run per call, never inside a web request.
JOB_TIMEOUT_SECONDS = 3600  # a Zeus-size real sheet took ~3 min of nodes before implement on the default CPU, then hung
JOB_CPU = 4.0  # reserved cores; the graph is one Python thread, so this buys a whole core plus psql and the OS
JOB_MEMORY_MB = 4096  # the big-book shape peaks near 2 GB in evidence/findings
JOB_SCALEDOWN_SECONDS = 60  # the next queued job is spawned right away; an idle job container need not linger
JOB_MAX_CONTAINERS = 1  # one job at a time on Modal, and one writer of the per-guild files
# requests that read or write the per-guild files on the Volume: the web function reloads the Volume before them
GUILD_FILE_ROUTES = ("/records", "/policy", "/recalc", "/showcase")  # /showcase: D107 reset reloads, then deletes
# The only files the server needs, repo path -> path in the image. Everything else (the face, the wiki, examples) stays out.
MOUNTS = (
    ("ax-agent", f"{APP_ROOT}/ax-agent"),
    ("product/__init__.py", f"{APP_ROOT}/product/__init__.py"),
    ("product/service", f"{APP_ROOT}/product/service"),
    # the worker's binding store maps sheet items to screens with this file (product/service/binding_view.py SCREEN_MAP)
    ("product/face/lib/binding/screen-map.json", f"{APP_ROOT}/product/face/lib/binding/screen-map.json"),
    ("check", f"{APP_ROOT}/check"),
    ("VERSION", f"{APP_ROOT}/VERSION"),
    ("requirements-agent.txt", f"{APP_ROOT}/requirements-agent.txt"),
)
IGNORE = ("**/__pycache__", "**/*.pyc", "**/*.sqlite", "**/.DS_Store")
APT = ("postgresql-client",)  # the job store talks to the database through psql
DEPLOY_MODELS = ("api", "none")  # what GUILDOPS_MODAL_PIPELINE_MODEL may say; local (`claude -p`) and cache do not run here


def deploy_model(env=None) -> str:
    """The graph's model for this deploy (`GUILDOPS_MODAL_PIPELINE_MODEL`, default `api`). Anything else is refused."""
    env = os.environ if env is None else env
    model = env.get("GUILDOPS_MODAL_PIPELINE_MODEL", "") or "api"
    if model not in DEPLOY_MODELS:
        raise ValueError(f"GUILDOPS_MODAL_PIPELINE_MODEL must be one of {', '.join(DEPLOY_MODELS)}")
    return model


def stale_minutes(env=None) -> int:
    """How long a running job's step may stand still before a wake requeues it (`GUILDOPS_JOB_STALE_MINUTES`, default
    worker.STALE_MINUTES). It must be longer than the job function's timeout: a shorter window would put a live job on
    a big sheet back in the queue while it still runs (the step column moves only between nodes)."""
    env = os.environ if env is None else env
    raw = str(env.get("GUILDOPS_JOB_STALE_MINUTES", "") or "").strip()
    minutes = int(raw) if raw else DEFAULT_STALE_MINUTES
    if minutes * 60 <= JOB_TIMEOUT_SECONDS:
        raise ValueError(f"GUILDOPS_JOB_STALE_MINUTES must be longer than the job timeout ({JOB_TIMEOUT_SECONDS // 60} min)")
    return minutes


def image_env(data: str = DATA, model: str = "api", stale: int | None = None) -> dict[str, str]:
    """Where the work folder lives inside the container (a Volume), never a repo path, and the graph's model."""
    if model not in DEPLOY_MODELS:
        raise ValueError(f"model must be one of {', '.join(DEPLOY_MODELS)}")
    return {
        "PYTHONPATH": f"{APP_ROOT}/ax-agent:{APP_ROOT}",
        "GUILDOPS_PIPELINE_WORK_DIR": f"{data}/pipeline",
        "GUILDOPS_PIPELINE_MODEL_CACHE": f"{data}/model-cache",
        "GUILDOPS_PIPELINE_REVIEW_STORE": f"{data}/reviews",
        "GUILDOPS_UPLOAD_ROOT": f"{data}/uploads",
        "GUILDOPS_PIPELINE_MODEL": model,
        "GUILDOPS_WORKER_POLL_SECONDS": "10",
        "GUILDOPS_JOB_RUNNER": "modal",  # job log lines and job rows say a job ran here, not on a local server
        "GUILDOPS_JOB_STALE_MINUTES": str(stale if stale is not None else stale_minutes({})),
    }


def deploy_config(env=None) -> dict:
    """Everything `build` hands to Modal, as plain data (so a test can read it without Modal)."""
    env = os.environ if env is None else env
    region = env.get("GUILDOPS_MODAL_REGION", DEFAULT_REGION)
    model = deploy_model(env)
    stale = stale_minutes(env)
    return {
        "app": APP_NAME,
        "python": PYTHON_VERSION,
        "region": region or None,
        "secret": SECRET_NAME,
        "volume": VOLUME_NAME,
        "mount_path": DATA,
        "timeout": REQUEST_TIMEOUT_SECONDS,
        "scaledown_window": SCALEDOWN_SECONDS,
        "min_containers": int(env.get("GUILDOPS_MODAL_MIN_CONTAINERS", "0")),
        "max_containers": 1,
        "max_inputs": MAX_INPUTS,
        "cpu": WEB_CPU,
        "memory": WEB_MEMORY_MB,
        "job": {  # the job function: one graph run per call, its own limits, never inside a web request
            "timeout": JOB_TIMEOUT_SECONDS,
            "cpu": JOB_CPU,
            "memory": JOB_MEMORY_MB,
            "scaledown_window": JOB_SCALEDOWN_SECONDS,
            "min_containers": 0,
            "max_containers": JOB_MAX_CONTAINERS,
            "retries": 0,  # a stopped run is requeued by the stale window, never run twice at once by a retry
        },
        "stale_minutes": stale,
        "apt": list(APT),
        "mounts": [list(item) for item in MOUNTS],
        "model": model,
        "env": image_env(model=model, stale=stale),
    }


def startup_problems(env=None) -> list[str]:
    """What the container refuses to start without. Names only, never values. A model other than `api` (the image env
    of a `--no-model` deploy says `none`) needs no ANTHROPIC_API_KEY."""
    env = os.environ if env is None else env
    missing = [key for key in REQUIRED_SECRET_KEYS if not env.get(key)]
    if env.get("GUILDOPS_PIPELINE_MODEL", "api") != "api":
        missing = [key for key in missing if key != "ANTHROPIC_API_KEY"]
    return [f"missing_secret:{key}" for key in missing]


def _settings_and_store(env=None):
    from jobserver.app import build_store, settings_from_env

    problems = startup_problems(env)
    if problems:
        raise RuntimeError(",".join(problems))
    settings = settings_from_env()
    for folder in (settings.work_dir, settings.model_cache_dir, settings.review_store, *settings.upload_roots):
        Path(folder).mkdir(parents=True, exist_ok=True)
    return settings, build_store(settings)


def make_asgi(commit=None, env=None, dispatch=None, refresh=None):
    """The FastAPI app of the work server. `commit` persists the work folder (a Volume commit).

    With `dispatch` (Modal: spawn `run_job`) the wake hands queued jobs to the job function and answers at once, and no
    job runs in this container (no worker thread). `refresh` (Modal: a Volume reload) runs before every guild-file
    request so the record routes see what a job committed. Without `dispatch` (a local start of this module) the app
    keeps its own worker thread and drains inside the wake, as the local server does."""
    from jobserver.app import create_app
    from jobserver.worker import Worker
    from jobserver import joblog

    settings, store = _settings_and_store(env)
    app = create_app(settings, store, on_change=commit, dispatch=dispatch, refresh=refresh, refresh_prefixes=GUILD_FILE_ROUTES)
    joblog.log("server_start", model=settings.model, runner=settings.runner, store="db" if hasattr(store, "read_file") else "sqlite",
               jobs="spawn" if dispatch is not None else "thread")
    if dispatch is None:
        worker = Worker(store, settings, after_job=commit, lock=app.state.job_lock)
        worker.start()
        app.state.worker = worker
    return app


def run_one(commit=None, refresh=None, env=None) -> dict | None:
    """The body of the job function: claim one queued job of this runner, run the graph, persist the work folder.
    `refresh` (a Volume reload) runs right after the claim so the run sees what the web function committed (064: not
    before the claim; a write committed between a reload and the claim would be overwritten by this job's commit).
    Returns a short line for the finished job, or None when nothing was queued (the chain of `run_job` calls ends)."""
    from jobserver import joblog
    from jobserver.worker import process_next

    settings, store = _settings_and_store(env)
    # 064: the Volume is reloaded right after the claim (process_next after_claim), not before it, so a guild record
    # write the web function committed before the claim is in this run, and one still running then is refused (409).
    result = process_next(store, settings, after_claim=refresh)
    if result is None:
        return None
    if commit is not None:
        try:
            commit()
        except Exception as exc:
            joblog.log("worker_error", where="commit", code=type(exc).__name__[:60])
    return {"status": result.get("status"), "fail_code": result.get("fail_code") or ""}


def build(modal, env=None, repo: Path = REPO):
    """Define the Modal app. Returns (app, serve, run_job): the web function and the job function."""
    cfg = deploy_config(env)
    app = modal.App(cfg["app"])
    image = modal.Image.debian_slim(python_version=cfg["python"]).apt_install(*cfg["apt"]).pip_install_from_requirements(str(repo / "requirements-agent.txt")).env(cfg["env"])
    for source, target in cfg["mounts"]:
        path = repo / source
        image = image.add_local_dir(str(path), target, ignore=list(IGNORE)) if path.is_dir() else image.add_local_file(str(path), target)
    volume = modal.Volume.from_name(cfg["volume"], create_if_missing=True)
    common = {
        "image": image,
        "secrets": [modal.Secret.from_name(cfg["secret"])],
        "volumes": {cfg["mount_path"]: volume},
    }
    if cfg["region"]:
        common["region"] = cfg["region"]
    options = {
        **common,
        "timeout": cfg["timeout"],
        "scaledown_window": cfg["scaledown_window"],
        "min_containers": cfg["min_containers"],
        "max_containers": cfg["max_containers"],
        "cpu": cfg["cpu"],
        "memory": cfg["memory"],
    }
    job_options = {**common, **cfg["job"]}
    functions: dict = {}

    def run_job():
        out = run_one(commit=volume.commit, refresh=volume.reload)
        if out is not None:
            functions["job"].spawn()  # the next queued job gets its own call (and the whole timeout); none queued ends the chain
        return out

    def serve():
        def commit() -> None:
            volume.commit()

        def dispatch() -> None:
            functions["job"].spawn()

        return make_asgi(commit, dispatch=dispatch, refresh=volume.reload)

    # Modal imports only functions it sees as module-level (no "<locals>" in the qualified name). The module assigns
    # the results to the globals `serve` and `run_job` below, in the container the same way as on deploy.
    serve.__qualname__ = "serve"
    run_job.__qualname__ = "run_job"
    functions["job"] = app.function(**job_options)(run_job)
    web = app.function(**options)(modal.concurrent(max_inputs=cfg["max_inputs"])(modal.asgi_app()(serve)))
    return app, web, functions["job"]


try:  # `modal deploy ax-agent/jobserver/modal_app.py` imports this file with Modal installed; the tests do not
    import modal as _modal
except ModuleNotFoundError:
    _modal = None
if _modal is not None:
    app, serve, run_job = build(_modal)
