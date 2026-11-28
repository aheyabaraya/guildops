"""FastAPI surface: POST /jobs, GET /jobs/{id}, POST /jobs/{id}/rerun-classify, GET /policy/{guild}, POST /policy/apply, POST /policy/lift, POST /recalc, GET /health. Server-to-server only."""

from __future__ import annotations

import hmac
import json
import os
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from jobserver.store import SqliteJobStore
from jobserver.worker import RerunRefused, Settings, rerun_classify
from pipeline import policy as policy_mod
from pipeline import ROOT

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


def create_app(settings: Settings | None = None, store=None) -> FastAPI:
    settings = settings or settings_from_env()
    if store is None:
        dsn = os.environ.get("GUILDOPS_JOB_DB_DSN", "")  # set: jobs live in Postgres (030); else the local SQLite file
        if dsn:
            from jobserver.pgstore import PostgresJobStore, PsqlRunner

            store = PostgresJobStore(PsqlRunner(dsn, local_only=os.environ.get("GUILDOPS_JOB_DB_LOCAL_ONLY") == "1"))
        else:
            store = SqliteJobStore(Path(settings.work_dir) / "jobs.sqlite")
    app = FastAPI(title="guildops ax-agent jobs", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.settings = settings
    app.state.store = store

    def require_token(x_job_token: str = Header(default="")) -> None:
        if not settings.token:
            raise HTTPException(status_code=503, detail="job_token_unset")
        if not hmac.compare_digest(x_job_token.encode(), settings.token.encode()):
            raise HTTPException(status_code=401, detail="bad_token")

    @app.get("/health")
    def health() -> dict:
        return {"ok": True}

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
        try:
            return policy_mod.apply_adjustment(settings.work_dir, _safe_guild(body.guild), changes, body.actor)
        except policy_mod.PolicyError as exc:
            code = str(exc)
            raise HTTPException(status_code=404 if code in {"no_policy", "no_calc_store"} else 400, detail=code) from exc

    @app.post("/policy/lift", dependencies=[Depends(require_token)])
    def lift_policy(body: PolicyLiftIn) -> dict:
        """Give numbers written inside formulas their own input cells (D91 stays: the sheet is untouched). The
        approver must differ from the requester; `dry_run` shows the proof first. AI never calls this."""
        try:
            return policy_mod.apply_lift(
                settings.work_dir, _safe_guild(body.guild), body.keys, body.actor, body.approved_by, dry_run=body.dry_run
            )
        except policy_mod.PolicyError as exc:
            code = str(exc)
            status = 404 if code in {"no_policy", "no_calc_store"} else 409 if code == "proof_diff" else 400
            raise HTTPException(status_code=status, detail=code) from exc

    @app.post("/recalc", dependencies=[Depends(require_token)])
    def recalc(body: RecalcIn) -> dict:
        db = Path(settings.work_dir) / _safe_guild(body.guild) / "calc.sqlite"
        if not db.is_file():
            raise HTTPException(status_code=404, detail="missing_definition")
        try:
            text = cmd_set(body.guild, db, body.actor, body.tab, body.cell.upper(), body.value, clear=body.clear)
        except CalcRuntimeError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"recomputed": int(text.split()[1]) if text.startswith("recomputed ") else 0}

    return app
