"""POST /chat/turn: the operator chat's model call, inside the job server (plan 22, D92).

The face (Vercel or local Next) keeps the session, the guild role, the conversation and the buttons; it forwards one turn
here with the job token: guild slug, conversation id, the job id of the attached sheet (optional), the masked messages and
the face's own structural context (ids, masked labels, counts). This router

1. checks the per-guild turn rate and daily token budget (one container, `max_containers` 1, so the counts are whole);
2. builds the read-only `<sheet_structure>` from the job of this server when there is one (status, step, issue rows,
   the run's `bundles.json`), else from the face's context, re-validated (`chat_guard`);
3. masks the operator text again, scans the final prompt for workbook words (refused before any call);
4. calls the model once (`local` = `claude -p` with no tools, no MCP, no session, an empty temp folder; `api` = Anthropic
   API; `none` = a fixed "model is off" sentence; `fake` = tests), Haiku 5.5, effort low;
5. checks the whole reply (`chat_guard.check_reply`) before anything leaves; a failure is the fixed safe sentence and a
   check code, never the raw reply;
6. writes one `model_usage_logs` row per model call (feature `operator_chat`, the norms pack hash as `context_hash`;
   `input_tokens` is the whole prompt, cache read and cache creation included, with the two cache parts in their own
   columns; the cost includes them too) and
   appends the masked turn to the conversation file in the chat folder (local `var/operator-chat/server`, Modal Volume
   `/data/operator-chat/server`; never Vercel, never the database);
7. streams SSE back: `meta`, then `delta` chunks of the checked text, then `done` (suggestions from the fixed action
   list that the state allows, the check code, suspicious-label issues, token counts) or `error`.

The model writes text only. It has no tools and never changes state: actions are buttons the face draws from state.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from jobserver import chat_guard as guard
from product.service.usage_log import record_model_call

CHAT_MODEL = os.environ.get("GUILDOPS_CHAT_MODEL", "claude-haiku-5-5")
BACKENDS = ("local", "api", "none", "fake")
GUILD_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
CONV_RE = re.compile(r"^[a-f0-9-]{36}$")
JOB_RE = re.compile(r"^[A-Za-z0-9-]{1,64}$")
RUN_RE = re.compile(r"^[A-Za-z0-9-]{1,64}$")
HASH_RE = re.compile(r"^[0-9a-f]{64}$")
LOCAL_TIMEOUT_SECONDS = 180
API_MAX_TOKENS = 2000
CHUNK = 24


class ChatMessage(BaseModel):
    role: str = Field(pattern="^(user|assistant)$")
    content: str = Field(max_length=8000)


class TurnIn(BaseModel):
    guild: str = Field(min_length=1, max_length=64)
    conversation_id: str = Field(min_length=36, max_length=36)
    job_id: str | None = Field(default=None, max_length=64)
    # 2026-12-01: the guild's newest confirmed job (the face looks it up) when no sheet is attached to this conversation.
    # The server reads it again by guild; it only says "the sheet is in" (status, masked tab ids, counts), never cells.
    sheet_job_id: str | None = Field(default=None, max_length=64)
    messages: list[ChatMessage] = Field(min_length=1, max_length=40)
    context: dict | None = None
    # sha256 of the workbook words the face found in the attached sheet (never the words): reply and prompt leak scans
    secret_hashes: list[str] = Field(default_factory=list, max_length=20000)


@dataclass
class Reply:
    text: str = ""
    ok: bool = True
    error_kind: str | None = None
    refusal: bool = False
    usage: dict = field(default_factory=dict)
    cost_usd: float | None = None
    latency_ms: int = 0
    model: str = ""


# ---- backends ---------------------------------------------------------------------------------------------------


def render_transcript(messages: list[dict]) -> str:
    return "\n\n".join(f"{'총무' if m['role'] == 'user' else '도우미'}: {m['content']}" for m in messages) + "\n\n도우미:"


def claude_cli_argv(system: str, model: str = CHAT_MODEL) -> list[str]:
    """The local call: no tools, no MCP servers (strict config with none given), no session file, the norms by flag."""
    return [
        "claude", "-p", "--model", model, "--output-format", "json",
        "--no-session-persistence", "--strict-mcp-config", "--tools", "",
        "--system-prompt", system,
    ]


class LocalBackend:
    name = "local"
    log_backend = "claude_cli"

    def __init__(self, model: str = CHAT_MODEL, argv=claude_cli_argv):
        self.model = model
        self.argv = argv

    async def reply(self, system: str, messages: list[dict], max_tokens: int | None = None) -> Reply:
        started = time.monotonic()
        cwd = tempfile.mkdtemp(prefix="guildops-chat-")  # an empty folder: nothing to read even if a tool slipped in
        proc = None
        try:
            proc = await asyncio.create_subprocess_exec(
                *self.argv(system, self.model), cwd=cwd,
                stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
            )
            out, err = await asyncio.wait_for(proc.communicate(render_transcript(messages).encode("utf-8")), LOCAL_TIMEOUT_SECONDS)
        except asyncio.TimeoutError:
            return Reply(ok=False, error_kind="timeout", latency_ms=_ms(started), model=self.model)
        except OSError:
            return Reply(ok=False, error_kind="runner", latency_ms=_ms(started), model=self.model)
        finally:
            if proc is not None and proc.returncode is None:
                try:
                    proc.kill()
                except ProcessLookupError:
                    pass
            shutil.rmtree(cwd, ignore_errors=True)
        try:
            data = json.loads((out or b"").decode("utf-8").strip().splitlines()[-1])
        except (IndexError, json.JSONDecodeError):
            data = {}
        usage = cli_usage(data)
        model = next(iter(data.get("modelUsage") or {}), self.model)
        if proc.returncode != 0 or data.get("is_error") or not isinstance(data.get("result"), str):
            text = (err or b"").decode("utf-8", "replace") + str(data.get("result") or "")
            kind = "login_required" if re.search(r"not logged in|login", text, re.I) else "runner"
            return Reply(ok=False, error_kind=kind, usage=usage, latency_ms=_ms(started), model=model)
        return Reply(
            text=data["result"], usage=usage, cost_usd=cli_cost(data, model, usage),
            latency_ms=int(data.get("duration_ms") or _ms(started)), model=model,
        )


class ApiBackend:
    """Anthropic Messages API (deploy). Haiku 5.5 has no server-side refusal fallback: a refusal is the safe sentence."""

    name = "api"
    log_backend = "anthropic_api"

    def __init__(self, model: str = CHAT_MODEL, client=None):
        self.model = model
        self.client = client

    async def reply(self, system: str, messages: list[dict], max_tokens: int | None = None) -> Reply:
        import anthropic

        started = time.monotonic()
        client = self.client or anthropic.AsyncAnthropic()
        try:
            response = await client.messages.create(
                model=self.model, max_tokens=int(max_tokens) if max_tokens else API_MAX_TOKENS, system=system, messages=messages,
                output_config={"effort": "low"},
            )
        except anthropic.RateLimitError:
            return Reply(ok=False, error_kind="rate_limit", latency_ms=_ms(started), model=self.model)
        except anthropic.APIStatusError as exc:
            return Reply(ok=False, error_kind=f"http_{exc.status_code}", latency_ms=_ms(started), model=self.model)
        except anthropic.APIConnectionError:
            return Reply(ok=False, error_kind="connection", latency_ms=_ms(started), model=self.model)
        except TypeError as exc:  # the SDK reports a missing key on the first request
            if "authentication" not in str(exc).lower():
                raise
            return Reply(ok=False, error_kind="no_credentials", latency_ms=_ms(started), model=self.model)
        usage = _usage_dict(getattr(response, "usage", None))
        model = str(getattr(response, "model", "") or self.model)
        if getattr(response, "stop_reason", None) == "refusal":
            return Reply(refusal=True, usage=usage, latency_ms=_ms(started), model=model)
        text = "".join(getattr(b, "text", "") for b in response.content if getattr(b, "type", "") == "text")
        return Reply(text=text, usage=usage, cost_usd=api_cost(model, self.model, usage), latency_ms=_ms(started), model=model)


class FakeBackend:
    """Deterministic replies for tests and CI. `reply` is a string or a function (system, messages) -> str."""

    name = "fake"
    log_backend = "claude_cli"

    DEFAULT = "그 일은 제가 하지 않아요. 시트를 공통 기준으로 옮기는 일과 미정 탭 고르기를 도와드릴게요."

    def __init__(self, reply=None):
        self._reply = reply
        self.model = "fake-chat"
        self.calls: list[dict] = []

    async def reply(self, system: str, messages: list[dict], max_tokens: int | None = None) -> Reply:
        self.calls.append({"system": system, "messages": messages, "max_tokens": max_tokens})
        text = self._reply(system, messages) if callable(self._reply) else (self._reply or self.DEFAULT)
        return Reply(text=text, usage={"input_tokens": 10, "output_tokens": 5}, model=self.model)


USAGE_KEYS = ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")
# `claude -p --output-format json` also reports per model, in camelCase
MODEL_USAGE_KEYS = {
    "inputTokens": "input_tokens", "outputTokens": "output_tokens",
    "cacheReadInputTokens": "cache_read_input_tokens", "cacheCreationInputTokens": "cache_creation_input_tokens",
}


def _int(value) -> int:
    try:
        return max(int(value or 0), 0)
    except (TypeError, ValueError):
        return 0


def _usage_dict(usage) -> dict:
    """Anthropic API `response.usage` (an object or a dict) -> the four counts. `input_tokens` here is the uncached part."""
    if usage is None:
        return {}
    get = usage.get if isinstance(usage, dict) else (lambda key, default=0: getattr(usage, key, default))
    return {key: _int(get(key, 0)) for key in USAGE_KEYS}


def cli_usage(data: dict) -> dict:
    """`claude -p` json -> the four counts. `usage` is the main source; when the per-model `modelUsage` adds up to more
    prompt tokens (more than one model call in the run), its sums are used, so no call goes unlogged."""
    data = data if isinstance(data, dict) else {}
    top = _usage_dict(data.get("usage") or {})
    summed = {key: 0 for key in USAGE_KEYS}
    for per in (data.get("modelUsage") or {}).values() if isinstance(data.get("modelUsage"), dict) else []:
        if isinstance(per, dict):
            for camel, key in MODEL_USAGE_KEYS.items():
                summed[key] += _int(per.get(camel))
    return summed if total_input(summed) > total_input(top) else top


def total_input(usage: dict) -> int:
    """Every prompt token the model read: uncached + cache read + cache creation. With prompt caching the uncached part
    alone is a handful of tokens (the 2026-12-01 rows said `input_tokens: 2` for a prompt of thousands)."""
    usage = usage or {}
    return _int(usage.get("input_tokens")) + _int(usage.get("cache_read_input_tokens")) + _int(usage.get("cache_creation_input_tokens"))


def token_counts(usage: dict) -> dict:
    """The counts a usage row, the daily budget and the face see. `input_tokens` is the whole prompt (total_input)."""
    usage = usage or {}
    return {
        "input_tokens": total_input(usage),
        "output_tokens": _int(usage.get("output_tokens")),
        "cache_read_tokens": _int(usage.get("cache_read_input_tokens")),
        "cache_write_tokens": _int(usage.get("cache_creation_input_tokens")),
    }


def _estimate(model: str, usage: dict) -> float | None:
    from pipeline.models import estimate_cost

    return estimate_cost(model, usage) if model else None


def api_cost(model: str, asked: str, usage: dict) -> float | None:
    """Estimated from the price table, cache read and creation included; a dated model id falls back to the asked id."""
    cost = _estimate(model, usage)
    return cost if cost is not None else _estimate(asked, usage)


def cli_cost(data: dict, model: str, usage: dict) -> float | None:
    """`total_cost_usd` as the CLI reports it; else the per-model `costUSD` sum; else the price-table estimate."""
    try:
        if data.get("total_cost_usd") is not None:
            return round(float(data["total_cost_usd"]), 6)
    except (TypeError, ValueError):
        pass
    costs = [per.get("costUSD") for per in (data.get("modelUsage") or {}).values() if isinstance(per, dict)]
    numbers = [float(c) for c in costs if isinstance(c, (int, float))]
    if numbers:
        return round(sum(numbers), 6)
    return _estimate(model, usage)


def _ms(started: float) -> int:
    return int((time.monotonic() - started) * 1000)


def backend_name(settings, env=None) -> str:
    env = os.environ if env is None else env
    forced = env.get("GUILDOPS_CHAT_BACKEND", "")
    if forced in BACKENDS:
        return forced
    model = getattr(settings, "model", "none")
    if model == "local":
        return "local"
    if model == "api":
        return "api" if env.get("ANTHROPIC_API_KEY") else "none"  # no key yet on Modal: the chat says the model is off
    return "none"


def make_backend(name: str):
    if name == "local":
        return LocalBackend()
    if name == "api":
        return ApiBackend()
    if name == "fake":
        return FakeBackend()
    return None


# ---- limits, transcript, usage ------------------------------------------------------------------------------------


def chat_dir_for(settings, env=None) -> Path:
    env = os.environ if env is None else env
    if env.get("GUILDOPS_CHAT_STORE_DIR"):
        return Path(env["GUILDOPS_CHAT_STORE_DIR"])
    return Path(settings.work_dir).parent / "operator-chat" / "server"


class Limits:
    """Per guild: at most `turns_per_minute` turns in any 60 s, and `daily_tokens` model tokens per UTC day."""

    def __init__(self, folder: Path, turns_per_minute: int = 6, daily_tokens: int = 200_000):
        self.folder = folder
        self.turns_per_minute = turns_per_minute
        self.daily_tokens = daily_tokens
        self.lock = threading.Lock()
        self.turns: dict[str, deque] = defaultdict(deque)

    def _day_file(self) -> Path:
        return self.folder / f"budget-{datetime.now(timezone.utc):%Y%m%d}.json"

    def _spent(self) -> dict:
        path = self._day_file()
        try:
            return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
        except (OSError, json.JSONDecodeError):
            return {}

    def admit(self, guild: str) -> str | None:
        with self.lock:
            now = time.monotonic()
            window = self.turns[guild]
            while window and now - window[0] > 60:
                window.popleft()
            if len(window) >= self.turns_per_minute:
                return "chat_rate_limited"
            if int(self._spent().get(guild, 0)) >= self.daily_tokens:
                return "chat_budget_spent"
            window.append(now)
            return None

    def spend(self, guild: str, tokens: int) -> None:
        if tokens <= 0:
            return
        with self.lock:
            spent = self._spent()
            spent[guild] = int(spent.get(guild, 0)) + int(tokens)
            path = self._day_file()
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(spent, sort_keys=True), encoding="utf-8")
            tmp.replace(path)


def append_transcript(folder: Path, guild: str, conv: str, rows: list[dict]) -> None:
    path = folder / "conversations" / guild / f"{conv}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")


def log_usage(store, folder: Path, *, guild: str, backend, reply: Reply, pack, check: str | None) -> dict:
    """One model_usage_logs row (counts only). DB store: the worker function of SQL 039; local: a JSONL file."""
    error_kind = reply.error_kind or ("refusal" if reply.refusal else None) or (f"check_{check}" if check else None)
    counts = token_counts(reply.usage)
    row = record_model_call(
        None, feature="operator_chat", backend=backend.log_backend, model=reply.model or backend.model,
        input_tokens=counts["input_tokens"], output_tokens=counts["output_tokens"],
        cache_read_tokens=counts["cache_read_tokens"], cache_write_tokens=counts["cache_write_tokens"],
        cost_usd=reply.cost_usd, latency_ms=reply.latency_ms, ok=reply.ok and not reply.refusal, error_kind=error_kind,
    )
    row["context_hash"] = pack.sha256
    db = getattr(store, "db", None)
    if db is not None:
        db.execute(
            "select guildops_v07.model_usage_record_worker(:'guild', :'feature', :'backend', :'model', :'inp'::int, :'outp'::int, "
            ":'cr'::int, :'cw'::int, nullif(:'cost', '')::numeric, nullif(:'lat', '')::int, :'ok'::boolean, nullif(:'err', ''), :'hash');",
            guild=guild, feature=row["feature"], backend=row["backend"], model=row["model"],
            inp=str(row["input_tokens"]), outp=str(row["output_tokens"]), cr=str(row["cache_read_tokens"]),
            cw=str(row["cache_write_tokens"]), cost="" if row["cost_usd"] is None else str(row["cost_usd"]),
            lat="" if row["latency_ms"] is None else str(row["latency_ms"]), ok="true" if row["ok"] else "false",
            err=row["error_kind"] or "", hash=row["context_hash"],
        )
    else:
        folder.mkdir(parents=True, exist_ok=True)
        with (folder / "model_usage.jsonl").open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(dict(row, guild=guild, at=datetime.now(timezone.utc).isoformat()), ensure_ascii=False, sort_keys=True) + "\n")
    return row


def read_job(store, guild: str, job_id: str) -> dict | None:
    """The job only when it belongs to this guild (another guild's job id reads as unknown)."""
    db = getattr(store, "db", None)
    if db is not None:
        rows = db.rows("select coalesce(json_agg(guildops_v07.ingest_job_read_for_guild(:'job'::uuid, :'guild')), '[]')", job=job_id, guild=guild)
        return rows[0] if rows and rows[0] else None
    job = store.get(job_id)
    return job if job and job.get("guild") == guild else None


def read_sheet_job(store, guild: str, job_id: str) -> dict | None:
    """The guild's confirmed sheet for a conversation with nothing attached. Not this guild's, not confirmed, a bad id or
    a store that does not answer: None, and the turn goes on with the face's context (it is background, not the subject)."""
    if not JOB_RE.match(job_id):
        return None
    try:
        job = read_job(store, guild, job_id)
    except Exception:
        return None
    return job if job and job.get("status") == "confirmed" else None


def sse(event: str, data: dict) -> bytes:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n".encode("utf-8")


# ---- router -----------------------------------------------------------------------------------------------------


def chat_router(settings, store, require_token, *, backend=None, pack=None, limits=None, env=None) -> APIRouter:
    """`backend`, `pack`, `limits` and `env` are for tests; the server reads them from the environment."""
    env = os.environ if env is None else env
    pack = pack or guard.load_pack()
    folder = chat_dir_for(settings, env)
    if limits is None:
        limits = Limits(
            folder,
            turns_per_minute=int(env.get("GUILDOPS_CHAT_TURNS_PER_MINUTE", "6") or 6),
            daily_tokens=int(env.get("GUILDOPS_CHAT_DAILY_TOKENS", "200000") or 200000),
        )
    name = getattr(backend, "name", None) or backend_name(settings, env)
    model_backend = backend if backend is not None else make_backend(name)
    router = APIRouter()

    @router.get("/chat/info", dependencies=[Depends(require_token)])
    def info() -> dict:
        return {"backend": name if model_backend is not None else "none", "model": CHAT_MODEL, "pack_version": pack.version, "pack_sha256": pack.sha256}

    @router.post("/chat/turn", dependencies=[Depends(require_token)])
    async def turn(body: TurnIn):
        if not GUILD_RE.match(body.guild):
            raise HTTPException(status_code=400, detail="bad_guild")
        if not CONV_RE.match(body.conversation_id):
            raise HTTPException(status_code=400, detail="bad_conversation")
        job = None
        if body.job_id:
            if not JOB_RE.match(body.job_id):
                raise HTTPException(status_code=400, detail="bad_job")
            try:
                job = await asyncio.to_thread(read_job, store, body.guild, body.job_id)
            except Exception as exc:
                raise HTTPException(status_code=503, detail="store_unavailable") from exc
            if job is None:
                raise HTTPException(status_code=404, detail="unknown_job")
        hashes = frozenset(h for h in body.secret_hashes if HASH_RE.match(h))
        face_ctx, face_suspicious = guard.context_from_face(body.context, pack)
        secrets: list[str] = []
        suspicious = face_suspicious
        sheet_job = None
        if job is None and body.sheet_job_id and not face_ctx.get("workbook"):
            sheet_job = await asyncio.to_thread(read_sheet_job, store, body.guild, body.sheet_job_id)
        if job is not None or sheet_job is not None:
            source = job if job is not None else sheet_job
            run_id = str(source.get("run_id") or "")
            run_dir = Path(settings.work_dir) / body.guild / "runs" / run_id if RUN_RE.match(run_id) else None
            ctx, job_suspicious, secrets = guard.context_from_job(source, run_dir, pack, face_ctx)
            suspicious = guard._dedupe(face_suspicious + job_suspicious)
            if sheet_job is not None:
                ctx = guard.guild_sheet_context(ctx, sheet_job)
        else:
            ctx = face_ctx
        stage = guard.stage_of(job, ctx)
        ctx["stage"] = stage
        try:
            messages = guard.model_messages([m.model_dump() for m in body.messages], secrets, pack)
            system = guard.system_prompt(pack, ctx)
            guard.assert_no_leak(system, messages, secrets, ctx, hashes)
        except guard.ChatRefused as exc:
            raise HTTPException(status_code=422, detail=exc.code) from exc
        refused = limits.admit(body.guild) if model_backend is not None else None
        if refused:
            raise HTTPException(status_code=429, detail=refused)

        async def stream():
            yield sse("meta", {"backend": name if model_backend is not None else "none", "model": CHAT_MODEL, "pack_version": pack.version, "stage": stage})
            check = None
            usage = {}
            if model_backend is None:
                text = pack.boundary["model_off_sentence"]
                check = "model_off"
                ok = True
            else:
                reply = await model_backend.reply(system, messages)
                usage = reply.usage
                if not reply.ok:
                    text, check, ok = "", reply.error_kind or "model_failed", False
                elif reply.refusal:
                    text, check, ok = pack.boundary["safe_sentence"], "refusal", True
                else:
                    body_text, ids = guard.split_suggestions(reply.text)
                    check = guard.check_reply(body_text, ctx, secrets, pack, hashes)
                    if check:
                        text, ids = pack.boundary["safe_sentence"], []
                    else:
                        text = body_text
                    ok = True
                try:
                    log_usage(store, folder, guild=body.guild, backend=model_backend, reply=reply, pack=pack, check=check if ok else None)
                except Exception as exc:  # logging must not break the turn; the code goes to the server log
                    print(f"chat usage log failed: {type(exc).__name__}", file=sys.stderr)
                counts = token_counts(usage)
                limits.spend(body.guild, counts["input_tokens"] + counts["output_tokens"])
                if check:
                    print(f"chat check guild_turn {check}", file=sys.stderr)
            if not ok:
                yield sse("error", {"code": "model_login_required" if check == "login_required" else "model_failed", "check": check})
                return
            picked = [] if model_backend is None or check else guard.suggestions(ids, ctx, stage, pack)
            append_transcript(folder, body.guild, body.conversation_id, [
                {"at": datetime.now(timezone.utc).isoformat(), "role": "user", "text": messages[-1]["content"]},
                {"at": datetime.now(timezone.utc).isoformat(), "role": "assistant", "text": text, "check": check, "pack": pack.version},
            ])
            for start in range(0, len(text), CHUNK):
                yield sse("delta", {"text": text[start : start + CHUNK]})
            yield sse("done", {
                "ok": True, "check": check, "suggestions": picked, "issues": suspicious, "stage": stage,
                "usage": token_counts(usage),
            })

        return StreamingResponse(stream(), media_type="text/event-stream", headers={"cache-control": "no-store", "x-accel-buffering": "no"})

    return router
