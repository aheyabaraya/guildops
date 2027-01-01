"""POST /assistant/step: role chat's model call, inside the job server (plan 24).

The face keeps the session, the guild role and the face_read lookups (D62). This router

1. loads the role-assistant pack (`norms.md` + `boundary.json`) and builds a system prompt with
   the common norms, that role's section, and a data-free `<assistant_context>`;
2. on step 0 checks the last user turn's length, the guild per-minute window, the guild daily
   token budget (same Limits as /chat/turn) and the person-per-day question count;
3. calls the same chat backends (`local` / `api` / `none` / `fake`) with that role's max_tokens;
4. parses `[[조회: …]]` lines, drops ones outside that role's lookup list, and either returns
   `{kind: lookup}` for the face to read or `{kind: answer}` after check_answer;
5. writes one `model_usage_logs` row per model call (feature `operator_chat`, SQL 039 as-is, the
   role pack hash as `context_hash`) and adds tokens to the guild daily budget.

The model writes text only. It has no tools. The face never sends a write. Transcripts are not
stored here.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from jobserver.chat import (
    CHAT_MODEL,
    GUILD_RE,
    Limits,
    backend_name,
    chat_dir_for,
    log_usage,
    make_backend,
    token_counts,
)
from jobserver.chat_guard import ECHO_WINDOW, LONG_NUMBER_RE

PACK_DIR = Path(__file__).resolve().parents[1] / "feature-context" / "features" / "role-assistant"
ROLES = ("member", "approver", "operator")
USER_KEY_RE = re.compile(r"^[A-Za-z0-9:_-]{1,80}$")
TODAY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
LOOKUP_RE = re.compile(r"\[\[조회:\s*([^\]]+)\]\]")
ECHO_MARKERS = ("<assistant_context>", "<lookup_result>", "[[조회")
LAST_STEP_NOTE = "이번에는 조회하지 말고 지금 있는 조회 결과로 답한다."
NONE_TABS = frozenset({"", "-", "none", "null"})
DAILY_ENV = {
    "member": "GUILDOPS_ASSISTANT_DAILY_MEMBER",
    "approver": "GUILDOPS_ASSISTANT_DAILY_APPROVER",
    "operator": "GUILDOPS_ASSISTANT_DAILY_OPERATOR",
}


class StepMessage(BaseModel):
    role: str = Field(pattern="^(user|assistant)$")
    content: str = Field(max_length=16000)


class StepIn(BaseModel):
    guild: str = Field(min_length=1, max_length=64)
    role: str = Field(pattern="^(member|approver|operator)$")
    user_key: str = Field(min_length=1, max_length=80)
    step: int = Field(ge=0, le=20)
    today: str = Field(min_length=10, max_length=10)
    messages: list[StepMessage] = Field(min_length=1, max_length=40)


@dataclass(frozen=True)
class RolePack:
    version: str
    sha256: str
    norms: str
    norms_common: str
    norms_by_role: dict[str, str]
    boundary: dict


def load_role_pack(pack_dir: Path = PACK_DIR) -> RolePack:
    norms = (pack_dir / "norms.md").read_bytes()
    boundary_raw = (pack_dir / "boundary.json").read_bytes()
    boundary = json.loads(boundary_raw)
    digest = hashlib.sha256(b"norms.md\0" + norms + b"\0boundary.json\0" + boundary_raw).hexdigest()
    text = norms.decode("utf-8").strip()
    common, by_role = _split_norms(text)
    return RolePack(
        version=str(boundary["version"]),
        sha256=digest,
        norms=text,
        norms_common=common,
        norms_by_role=by_role,
        boundary=boundary,
    )


def _split_norms(text: str) -> tuple[str, dict[str, str]]:
    parts = text.split("\n## ")
    common = parts[0].strip()
    by_role: dict[str, str] = {}
    for part in parts[1:]:
        heading, _, rest = part.partition("\n")
        role = heading.strip()
        if role:
            by_role[role] = rest.strip()
    return common, by_role


def _role_cfg(pack: RolePack, role: str) -> dict:
    cfg = pack.boundary.get("roles", {}).get(role)
    if not isinstance(cfg, dict):
        raise HTTPException(status_code=422, detail="bad_role")
    return cfg


def system_prompt(pack: RolePack, role: str, today: str, *, last_step: bool = False) -> str:
    cfg = _role_cfg(pack, role)
    common = pack.norms_common.replace("{assistant_name}", str(cfg.get("assistant_name") or "")).replace(
        "{role_label}", str(cfg.get("role_label") or "")
    )
    section = pack.norms_by_role.get(role, "")
    body = f"{common}\n\n## {role}\n{section}".strip()
    context = {
        "role": role,
        "today": today,
        "lookups": cfg.get("lookups") or {},
        "areas": pack.boundary.get("areas") or {},
        "tabs": pack.boundary.get("tabs") or {},
        "periods": pack.boundary.get("periods") or [],
    }
    prompt = f"{body}\n\n<assistant_context>{json.dumps(context, ensure_ascii=False, sort_keys=True)}</assistant_context>"
    if last_step:
        prompt = f"{prompt}\n\n{LAST_STEP_NOTE}"
    return prompt


def _parse_spec(raw: str, allowed: dict, periods: list, max_weeks: int) -> dict | None:
    fields: dict[str, str] = {}
    for token in str(raw or "").split():
        if "=" not in token:
            continue
        key, _, value = token.partition("=")
        fields[key.strip().lower()] = value.strip()
    area = fields.get("area")
    if area not in allowed:
        return None
    tabs = allowed[area]
    raw_tab = fields.get("tab", "")
    tab = None if raw_tab.lower() in NONE_TABS else raw_tab
    if tab not in tabs:
        return None
    period = fields.get("period") or "7d"
    if period not in periods:
        return None
    try:
        weeks = int(fields.get("weeks_ago") or "0")
    except (TypeError, ValueError):
        return None
    if weeks < 0 or weeks > max_weeks:
        return None
    return {"area": area, "tab": tab, "period": period, "weeks_ago": weeks}


def parse_lookups(text: str, pack: RolePack, role: str) -> tuple[str, list[dict]]:
    cfg = _role_cfg(pack, role)
    allowed = cfg.get("lookups") or {}
    periods = list(pack.boundary.get("periods") or [])
    max_weeks = int(pack.boundary.get("max_weeks_ago") or 26)
    max_n = int(pack.boundary.get("max_lookups_per_step") or 3)
    lookups: list[dict] = []
    seen: set[tuple] = set()

    def keep(match: re.Match) -> str:
        spec = _parse_spec(match.group(1), allowed, periods, max_weeks)
        if spec:
            key = (spec["area"], spec["tab"], spec["period"], spec["weeks_ago"])
            if key not in seen and len(lookups) < max_n:
                seen.add(key)
                lookups.append(spec)
        return ""

    rest = LOOKUP_RE.sub(keep, text or "")
    return rest.strip(), lookups


def _echo_windows(pack: RolePack, role: str) -> list[str]:
    texts = [pack.norms, pack.norms_common, pack.norms_by_role.get(role, "")]
    out: list[str] = []
    for text in texts:
        for line in str(text or "").splitlines():
            line = line.strip()
            if not line:
                continue
            for start in range(0, max(1, len(line) - ECHO_WINDOW + 1), 8):
                window = line[start : start + ECHO_WINDOW]
                if len(window) == ECHO_WINDOW:
                    out.append(window)
    return out


def _message_numbers(messages) -> set[str]:
    blob = "\n".join(str(m.get("content") or "") for m in messages or [])
    return {re.sub(r"[,._]", "", m) for m in LONG_NUMBER_RE.findall(blob)}


def check_answer(text: str, messages, pack: RolePack, role: str) -> str | None:
    body = str(text or "")
    refusal = str(pack.boundary.get("refusal_sentence") or "")
    if body.strip() == refusal:
        return None
    if not body.strip():
        return "empty_reply"
    cfg = _role_cfg(pack, role)
    if len(body) > int(cfg.get("max_reply_chars") or 600):
        return "too_long"
    if any(mark in body for mark in ECHO_MARKERS) or any(window in body for window in _echo_windows(pack, role)):
        return "prompt_echo"
    allowed = _message_numbers(messages)
    for number in LONG_NUMBER_RE.findall(body):
        if re.sub(r"[,._]", "", number) not in allowed:
            return "stray_number"
    for pattern in pack.boundary.get("claim_patterns") or []:
        if re.search(pattern, body):
            return "action_claim"
    return None


def daily_turn_limit(pack: RolePack, role: str, env) -> int:
    raw = env.get(DAILY_ENV[role]) if hasattr(env, "get") else None
    if raw not in (None, ""):
        try:
            return max(0, int(raw))
        except (TypeError, ValueError):
            pass
    return int(_role_cfg(pack, role).get("daily_turns") or 0)


class DailyTurns:
    """Person-per-UTC-day question counts. Key: guild|role|user_key. Step 0 only."""

    def __init__(self, folder: Path):
        self.folder = folder
        self.lock = threading.Lock()

    def _path(self) -> Path:
        return self.folder / f"assistant-turns-{datetime.now(timezone.utc):%Y%m%d}.json"

    def _load(self) -> dict:
        path = self._path()
        try:
            return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
        except (OSError, json.JSONDecodeError):
            return {}

    def admit(self, guild: str, role: str, user_key: str, limit: int) -> bool:
        key = f"{guild}|{role}|{user_key}"
        with self.lock:
            data = self._load()
            if int(data.get(key, 0)) >= limit:
                return False
            data[key] = int(data.get(key, 0)) + 1
            path = self._path()
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(data, sort_keys=True), encoding="utf-8")
            tmp.replace(path)
            return True


def _last_user_text(messages: list[StepMessage]) -> str:
    for message in reversed(messages):
        if message.role == "user":
            return message.content
    return ""


def _as_dicts(messages: list[StepMessage]) -> list[dict]:
    return [{"role": m.role, "content": m.content} for m in messages]


async def _call_backend(backend, system: str, messages: list[dict], max_tokens: int):
    try:
        return await backend.reply(system, messages, max_tokens=max_tokens)
    except TypeError:
        return await backend.reply(system, messages)


def assistant_router(settings, store, require_token, *, backend=None, pack=None, limits=None, env=None) -> APIRouter:
    """`backend`, `pack`, `limits` and `env` are for tests; the server reads them from the environment."""
    env = os.environ if env is None else env
    pack = pack or load_role_pack()
    folder = chat_dir_for(settings, env)
    if limits is None:
        limits = Limits(
            folder,
            turns_per_minute=int(env.get("GUILDOPS_CHAT_TURNS_PER_MINUTE", "6") or 6),
            daily_tokens=int(env.get("GUILDOPS_CHAT_DAILY_TOKENS", "200000") or 200000),
        )
    turns = DailyTurns(limits.folder if getattr(limits, "folder", None) is not None else folder)
    name = getattr(backend, "name", None) or backend_name(settings, env)
    model_backend = backend if backend is not None else make_backend(name)
    router = APIRouter()
    max_steps = int(pack.boundary.get("max_steps") or 3)

    def _daily_turns() -> dict:
        return {role: daily_turn_limit(pack, role, env) for role in ROLES}

    def _out(kind: str, **extra) -> dict:
        payload = {"kind": kind, "pack_version": pack.version, "model": CHAT_MODEL, **extra}
        return payload

    @router.get("/assistant/info", dependencies=[Depends(require_token)])
    def info() -> dict:
        return {
            "backend": name if model_backend is not None else "none",
            "model": CHAT_MODEL,
            "pack_version": pack.version,
            "pack_sha256": pack.sha256,
            "daily_turns": _daily_turns(),
        }

    @router.post("/assistant/step", dependencies=[Depends(require_token)])
    async def step(body: StepIn):
        if not GUILD_RE.match(body.guild):
            raise HTTPException(status_code=400, detail="bad_guild")
        if not USER_KEY_RE.match(body.user_key):
            raise HTTPException(status_code=422, detail="bad_user_key")
        if not TODAY_RE.match(body.today):
            raise HTTPException(status_code=422, detail="bad_today")
        if body.step >= max_steps:
            raise HTTPException(status_code=422, detail="bad_step")
        cfg = _role_cfg(pack, body.role)
        last_user = _last_user_text(body.messages)
        if body.step == 0 and len(last_user) > int(cfg.get("max_user_chars") or 300):
            raise HTTPException(status_code=422, detail="question_too_long")

        if model_backend is None:
            return _out(
                "answer",
                text=pack.boundary["model_off_sentence"],
                check="model_off",
                usage=token_counts({}),
            )

        if body.step == 0:
            limit = daily_turn_limit(pack, body.role, env)
            if not turns.admit(body.guild, body.role, body.user_key, limit):
                return JSONResponse(status_code=429, content={"detail": "assistant_daily_spent", "limit": limit})
            refused = limits.admit(body.guild)
            if refused:
                raise HTTPException(status_code=429, detail=refused)

        last_step = body.step == max_steps - 1
        system = system_prompt(pack, body.role, body.today, last_step=last_step)
        messages = _as_dicts(body.messages)
        reply = await _call_backend(model_backend, system, messages, int(cfg.get("max_tokens") or 700))
        usage = token_counts(reply.usage)
        limits.spend(body.guild, usage["input_tokens"] + usage["output_tokens"])

        kind = "answer"
        lookups = []
        say = None
        check = None
        text = pack.boundary["safe_sentence"]
        if not reply.ok:
            check = reply.error_kind or "model_failed"
            try:
                log_usage(store, folder, guild=body.guild, backend=model_backend, reply=reply, pack=pack, check=check)
            except Exception as exc:
                print(f"assistant usage log failed: {type(exc).__name__}", file=sys.stderr)
            detail = "model_login_required" if reply.error_kind == "login_required" else "model_failed"
            raise HTTPException(status_code=502, detail=detail)
        if reply.refusal:
            text, check = pack.boundary["refusal_sentence"], "refusal"
        else:
            raw = reply.text or ""
            had_line = bool(LOOKUP_RE.search(raw))
            rest, lookups = parse_lookups(raw, pack, body.role)
            if last_step and had_line:
                text, check = pack.boundary["safe_sentence"], "lookup_exhausted"
            elif had_line and not lookups:
                text, check = pack.boundary["safe_sentence"], "lookup_refused"
            elif lookups:
                kind, say, text = "lookup", pack.boundary["looking_sentence"], ""
            else:
                check = check_answer(rest, messages, pack, body.role)
                text = pack.boundary["safe_sentence"] if check else rest
        try:
            log_usage(store, folder, guild=body.guild, backend=model_backend, reply=reply, pack=pack, check=check)
        except Exception as exc:
            print(f"assistant usage log failed: {type(exc).__name__}", file=sys.stderr)
        extra = {"usage": usage, "model": reply.model or CHAT_MODEL}
        if kind == "lookup":
            return _out("lookup", lookups=lookups, say=say, **extra)
        return _out("answer", text=text, check=check, **extra)

    return router
