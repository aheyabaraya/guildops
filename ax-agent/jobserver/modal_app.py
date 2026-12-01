"""The work server on Modal (D90): one container that serves the FastAPI app and runs the job worker.

It scales to zero (min 2026-11-30): the server is only needed when an operator first loads a sheet or an image, so
no container runs while nobody uses it. Any request wakes it (a cold start), and it stops `SCALEDOWN_SECONDS` after
the last request. A queued `ingest_jobs` row alone does not wake it, so the platform calls `POST /jobs/wake` after it
queues an upload (plan 23) and again when someone opens the intake panel of an unfinished job. The wake requeues stale
running jobs (`ingest_requeue_stale`), deletes expired uploads (`ingest_files_expire`) and then drains the queue inside
the request (`GUILDOPS_WAKE_DRAIN_SECONDS`, default 780, below `REQUEST_TIMEOUT_SECONDS`), so a run counts as an active
request. A run the host stops anyway (longer than that window, a crash) stays `running` and the next wake puts it back
in the queue once it has not moved for 10 minutes (three attempts, then `failed`). `GUILDOPS_MODAL_MIN_CONTAINERS=1`
keeps one container on (paid all day).

Why one container: the per-guild calc stores (SQLite files), the distribution policy and the record layout live in the
work folder, and both the worker (a sheet upload) and the record routes (`/records/calc`, `/policy/*`) read and write them.
Two containers on one Volume would race on those files, and the per-guild lock of `product/service/record_layout.py` is a
process lock. So `max_containers` is 1. The jobs themselves are not in the container: they are rows in `ingest_jobs` of the
GuildOps database (030, the platform queues them) and the uploaded workbook is read from `ingest_files`, so a restart loses
no job. The work folder is a Modal Volume (`/data`), committed after every finished job and every successful write request.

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
REQUEST_TIMEOUT_SECONDS = 900  # one request (a record write on a real sheet takes minutes); a graph run is a worker thread, not a request
SCALEDOWN_SECONDS = 600
MAX_INPUTS = 16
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


def image_env(data: str = DATA, model: str = "api") -> dict[str, str]:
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
    }


def deploy_config(env=None) -> dict:
    """Everything `build` hands to Modal, as plain data (so a test can read it without Modal)."""
    env = os.environ if env is None else env
    region = env.get("GUILDOPS_MODAL_REGION", DEFAULT_REGION)
    model = deploy_model(env)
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
        "apt": list(APT),
        "mounts": [list(item) for item in MOUNTS],
        "model": model,
        "env": image_env(model=model),
    }


def startup_problems(env=None) -> list[str]:
    """What the container refuses to start without. Names only, never values. A model other than `api` (the image env
    of a `--no-model` deploy says `none`) needs no ANTHROPIC_API_KEY."""
    env = os.environ if env is None else env
    missing = [key for key in REQUIRED_SECRET_KEYS if not env.get(key)]
    if env.get("GUILDOPS_PIPELINE_MODEL", "api") != "api":
        missing = [key for key in missing if key != "ANTHROPIC_API_KEY"]
    return [f"missing_secret:{key}" for key in missing]


def make_asgi(commit=None, env=None):
    """The FastAPI app of the work server plus its job worker. `commit` persists the work folder (a Volume commit)."""
    from jobserver.app import build_store, create_app, settings_from_env
    from jobserver.worker import Worker

    problems = startup_problems(env)
    if problems:
        raise RuntimeError(",".join(problems))
    settings = settings_from_env()
    for folder in (settings.work_dir, settings.model_cache_dir, settings.review_store, *settings.upload_roots):
        Path(folder).mkdir(parents=True, exist_ok=True)
    store = build_store(settings)
    app = create_app(settings, store, on_change=commit)
    from jobserver import joblog

    joblog.log("server_start", model=settings.model, runner=settings.runner, store="db" if hasattr(store, "read_file") else "sqlite")
    worker = Worker(store, settings, after_job=commit, lock=app.state.job_lock)
    worker.start()
    app.state.worker = worker
    return app


def build(modal, env=None, repo: Path = REPO):
    """Define the Modal app. Returns (app, serve) where `serve` is the web function."""
    cfg = deploy_config(env)
    app = modal.App(cfg["app"])
    image = modal.Image.debian_slim(python_version=cfg["python"]).apt_install(*cfg["apt"]).pip_install_from_requirements(str(repo / "requirements-agent.txt")).env(cfg["env"])
    for source, target in cfg["mounts"]:
        path = repo / source
        image = image.add_local_dir(str(path), target, ignore=list(IGNORE)) if path.is_dir() else image.add_local_file(str(path), target)
    volume = modal.Volume.from_name(cfg["volume"], create_if_missing=True)
    options = {
        "image": image,
        "secrets": [modal.Secret.from_name(cfg["secret"])],
        "volumes": {cfg["mount_path"]: volume},
        "timeout": cfg["timeout"],
        "scaledown_window": cfg["scaledown_window"],
        "min_containers": cfg["min_containers"],
        "max_containers": cfg["max_containers"],
    }
    if cfg["region"]:
        options["region"] = cfg["region"]

    def serve():
        def commit() -> None:
            volume.commit()

        return make_asgi(commit)

    # Modal imports only functions it sees as module-level (no "<locals>" in the qualified name). The module assigns
    # the result to the global `serve` below, in the container the same way as on deploy, so the name is the real one.
    serve.__qualname__ = "serve"
    web = app.function(**options)(modal.concurrent(max_inputs=cfg["max_inputs"])(modal.asgi_app()(serve)))
    return app, web


try:  # `modal deploy ax-agent/jobserver/modal_app.py` imports this file with Modal installed; the tests do not
    import modal as _modal
except ModuleNotFoundError:
    _modal = None
if _modal is not None:
    app, serve = build(_modal)
