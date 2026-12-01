"""Model runners for the graph's model nodes (classification proposal, agent review).

Modes:
  none   rules only, no model
  cache  hash cache only; a miss is a model failure (used to replay a fixed run)
  api    Anthropic API (key from the environment only, never stored)
  local  `claude -p` (the earlier local runner, kept as the fallback)

Every runner returns text that product.service.triage_model.parse_model_stdout accepts, so the
proposal checks, opaque ids and hash cache stay the same for every backend. Before any
send, the prompt payload passes the allowlist guard (pipeline/prompt_guard.py).
"""

from __future__ import annotations

import json
import re
import subprocess
import tempfile
import time
from pathlib import Path

from pipeline import call_log
from pipeline.prompt_guard import guard_prompt

from product.service.triage_model import (
    DEFAULT_MODEL,
    JSON_ONLY_PROMPT,
    PROMPT_SEPARATOR,
    ModelTriageError,
    _try_load_json,
    clip_error_detail,
)
from product.service.usage_log import record_model_call

# USD per million tokens, prompts up to 100K (claude-api skill table cached 2026-11-03).
# Cache read/write follow the usual 0.1x / 1.25x of input. An estimate for the cost column only.
PRICES = {
    "claude-haiku-5-5": {"input": 0.10, "output": 0.50, "cache_read": 0.1},
    "claude-sonnet-5-5": {"input": 2.00, "output": 10.00, "cache_read": 0.05},
    "claude-opus-5-5": {"input": 4.00, "output": 20.00, "cache_read": 0.05},
}
# Model profiles for the model nodes (D89 picks the default by measurement).
PROFILES = {
    "haiku": ("claude-haiku-5-5", "low"),
    "sonnet-high": ("claude-sonnet-5-5", "high"),
    "opus-low": ("claude-opus-5-5", "low"),
}
DEFAULT_PROFILE = "sonnet-high"  # D89: better than opus-low on the three guilds (wiki/findings.md)
# Server-side refusal fallback (claude-api guidance for Sonnet 5.5 / Opus 5.5).
FALLBACK_MODELS = frozenset({"claude-sonnet-5-5", "claude-opus-5-5"})
FALLBACK_BETA = "server-side-fallback-2026-07-01"
LOCAL_TIMEOUT_SECONDS = 1200


def profile(name: str | None) -> tuple[str, str]:
    return PROFILES.get(name or DEFAULT_PROFILE) or PROFILES[DEFAULT_PROFILE]
UNSUPPORTED_SCHEMA_KEYS = frozenset(
    {"minLength", "maxLength", "minimum", "maximum", "multipleOf", "pattern", "minItems", "maxItems", "title"}
)


def estimate_cost(model: str, usage: dict) -> float | None:
    price = PRICES.get(model)
    if not price:
        return None
    per = 1_000_000.0
    return round(
        usage.get("input_tokens", 0) * price["input"] / per
        + usage.get("output_tokens", 0) * price["output"] / per
        + usage.get("cache_read_input_tokens", 0) * price["input"] * price.get("cache_read", 0.1) / per
        + usage.get("cache_creation_input_tokens", 0) * price["input"] * 1.25 / per,
        6,
    )


def api_schema(schema):
    """Structured-output schema: drop constraints the API does not take, spell nullables as anyOf.

    The dropped constraints are still enforced after the call by the proposal checks.
    """
    if isinstance(schema, list):
        return [api_schema(item) for item in schema]
    if not isinstance(schema, dict):
        return schema
    out = {}
    for key, value in schema.items():
        if key in UNSUPPORTED_SCHEMA_KEYS or key == "$defs":
            continue
        out[key] = api_schema(value)
    enum = out.get("enum")
    if isinstance(enum, list) and None in enum and len(enum) > 1:
        rest = [item for item in enum if item is not None]
        out.pop("enum")
        out["anyOf"] = [{"type": "string", "enum": rest}, {"type": "null"}]
    kinds = out.get("type")
    if isinstance(kinds, list):
        out.pop("type")
        out["anyOf"] = [{"type": kind} for kind in kinds]
    return out


class UsageMeter:
    """Counts what the runner actually sent. Cache hits never reach the runner."""

    def __init__(self):
        self.calls = 0
        self.errors = 0
        self.input_tokens = 0
        self.output_tokens = 0
        self.cost_usd = 0.0

    def add(self, row: dict) -> None:
        call_log.add(row)  # D64 (057): the worker writes each call of a job's run to model_usage_logs
        self.calls += 1
        if not row.get("ok"):
            self.errors += 1
        self.input_tokens += int(row.get("input_tokens") or 0)
        self.output_tokens += int(row.get("output_tokens") or 0)
        self.cost_usd += float(row.get("cost_usd") or 0.0)

    def merge_into(self, cost: dict) -> dict:
        out = dict(cost or {})
        out["calls"] = int(out.get("calls") or 0) + self.calls
        out["errors"] = int(out.get("errors") or 0) + self.errors
        out["cache_hits"] = int(out.get("cache_hits") or 0) + (1 if self.calls == 0 else 0)
        out["input_tokens"] = int(out.get("input_tokens") or 0) + self.input_tokens
        out["output_tokens"] = int(out.get("output_tokens") or 0) + self.output_tokens
        out["cost_usd"] = round(float(out.get("cost_usd") or 0.0) + self.cost_usd, 6)
        return out


def jsonl_sink(path: Path):
    def write(row: dict) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")

    return write


class AnthropicJsonRunner:
    """One Messages API call whose output is forced to a JSON schema (output_config.format)."""

    def __init__(
        self,
        schema: dict,
        *,
        model: str = DEFAULT_MODEL,
        client=None,
        system: str = JSON_ONLY_PROMPT,
        max_tokens: int = 16000,
        effort: str = "low",
        sink=None,
        meter: UsageMeter | None = None,
        feature: str = "mapping",
        guild_id=None,
    ):
        self.schema = api_schema(schema)
        self.model = model
        self.client = client
        self.system = system
        self.max_tokens = max_tokens
        self.effort = effort
        self.sink = sink
        self.meter = meter
        self.feature = feature
        self.guild_id = guild_id

    def _client(self):
        if self.client is not None:
            return self.client
        import anthropic

        try:
            self.client = anthropic.Anthropic()
        except Exception as exc:  # missing credentials surface here or on the first call
            raise ModelTriageError("runner", "no_credentials") from exc
        return self.client

    def _log(self, *, ok: bool, usage: dict, latency_ms: int, error_kind: str | None, model: str) -> None:
        row = record_model_call(
            None,
            feature=self.feature,
            backend="anthropic_api",
            model=model or self.model,
            guild_id=self.guild_id,
            input_tokens=int(usage.get("input_tokens") or 0),
            output_tokens=int(usage.get("output_tokens") or 0),
            cache_read_tokens=int(usage.get("cache_read_input_tokens") or 0),
            cache_write_tokens=int(usage.get("cache_creation_input_tokens") or 0),
            cost_usd=estimate_cost(model or self.model, usage),
            latency_ms=latency_ms,
            ok=ok,
            error_kind=error_kind,
        )
        if self.sink is not None:
            self.sink(row)
        if self.meter is not None:
            self.meter.add(row)

    def __call__(self, prompt: str) -> str:
        guard_prompt(prompt)
        import anthropic

        client = self._client()
        started = time.monotonic()
        # The context pack (rules, node and work-unit packs, schema) is the same for every call of a
        # node, so it is a cached system prefix; only the sheet payload after the separator varies.
        context, sep, payload = prompt.partition(PROMPT_SEPARATOR)
        system = [{"type": "text", "text": self.system}]
        if sep and context.strip():
            system.append({"type": "text", "text": context.rstrip(), "cache_control": {"type": "ephemeral"}})
            user = payload.strip()
        else:
            user = prompt
        request = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "system": system,
            "messages": [{"role": "user", "content": user}],
            "output_config": {
                "effort": self.effort,
                "format": {"type": "json_schema", "schema": self.schema},
            },
        }
        try:
            if self.model in FALLBACK_MODELS:
                response = client.beta.messages.create(betas=[FALLBACK_BETA], fallbacks="default", **request)
            else:
                response = client.messages.create(**request)
        except anthropic.RateLimitError as exc:
            self._log(ok=False, usage={}, latency_ms=_ms(started), error_kind="rate_limit", model=self.model)
            raise ModelTriageError("runner", "rate_limit") from exc
        except anthropic.APIStatusError as exc:
            self._log(ok=False, usage={}, latency_ms=_ms(started), error_kind=f"http_{exc.status_code}", model=self.model)
            raise ModelTriageError("runner", f"http_{exc.status_code}") from exc
        except anthropic.APIConnectionError as exc:
            self._log(ok=False, usage={}, latency_ms=_ms(started), error_kind="connection", model=self.model)
            raise ModelTriageError("runner", "connection") from exc
        except TypeError as exc:
            # the SDK reports a missing API key on the first request, not when the client is built
            if "authentication" not in str(exc).lower():
                raise
            self._log(ok=False, usage={}, latency_ms=_ms(started), error_kind="no_credentials", model=self.model)
            raise ModelTriageError("runner", "no_credentials") from exc
        usage = _usage_dict(getattr(response, "usage", None))
        model = str(getattr(response, "model", "") or self.model)
        stop = getattr(response, "stop_reason", None)
        if stop in {"refusal", "max_tokens"}:
            self._log(ok=False, usage=usage, latency_ms=_ms(started), error_kind=str(stop), model=model)
            raise ModelTriageError("runner", str(stop))
        text = next((block.text for block in response.content if getattr(block, "type", "") == "text"), "")
        try:
            payload = json.loads(text)
        except json.JSONDecodeError as exc:
            self._log(ok=False, usage=usage, latency_ms=_ms(started), error_kind="parse", model=model)
            raise ModelTriageError("parse") from exc
        self._log(ok=True, usage=usage, latency_ms=_ms(started), error_kind=None, model=model)
        return json.dumps(
            {
                "model": model,
                "structured_output": payload,
                "total_cost_usd": estimate_cost(model, usage),
                "usage": usage,
            },
            ensure_ascii=False,
        )


def _ms(started: float) -> int:
    return int((time.monotonic() - started) * 1000)


def _usage_dict(usage) -> dict:
    if usage is None:
        return {}
    if isinstance(usage, dict):
        data = usage
    else:
        data = {
            key: getattr(usage, key, 0)
            for key in ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")
        }
    return {key: int(value or 0) for key, value in data.items() if key in {
        "input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"
    }}


def claude_cli_runner(schema: dict, model: str, effort: str):
    """`claude -p` with model, effort and the node's own output schema. Tools and MCP off, empty cwd."""

    def run(prompt: str) -> str:
        cmd = [
            "claude", "-p", "--model", model, "--effort", effort,
            "--output-format", "json", "--json-schema", json.dumps(schema, ensure_ascii=False),
            "--tools", "", "--strict-mcp-config", "--append-system-prompt", JSON_ONLY_PROMPT,
        ]
        with tempfile.TemporaryDirectory() as tmp:
            try:
                result = subprocess.run(
                    cmd, input=prompt, capture_output=True, text=True, encoding="utf-8",
                    check=False, cwd=tmp, timeout=LOCAL_TIMEOUT_SECONDS,
                )
            except subprocess.TimeoutExpired as exc:
                raise ModelTriageError("runner", "timeout") from exc
            except OSError as exc:
                raise ModelTriageError("runner", clip_error_detail(str(exc)) or "runner") from exc
        stdout = result.stdout or ""
        loaded = _try_load_json(stdout.strip())
        failed = result.returncode != 0 or (isinstance(loaded, dict) and loaded.get("is_error") is True)
        if failed:
            detail = loaded.get("result") if isinstance(loaded, dict) and isinstance(loaded.get("result"), str) else ""
            raise ModelTriageError("runner", clip_error_detail(result.stderr or "", detail) or "runner")
        if not stdout.strip():
            raise ModelTriageError("parse")
        return stdout

    return run


def guarded_local_runner(meter: UsageMeter, sink=None, *, schema: dict | None = None, model: str = DEFAULT_MODEL, effort: str = "low", cli=None):
    base = cli or claude_cli_runner(schema or {}, model, effort)

    def run(prompt: str) -> str:
        guard_prompt(prompt)
        started = time.monotonic()
        try:
            out = base(prompt)
        except ModelTriageError as exc:
            # a failed `claude -p` is still a call: counted, and logged with its short code (never stderr text)
            detail = exc.detail if re.fullmatch(r"[a-z0-9_]{1,40}", exc.detail or "") else ""
            meter.add({"ok": False, "backend": "claude_cli", "model": model, "latency_ms": _ms(started),
                       "error_kind": detail or exc.code})
            raise
        try:
            meta = json.loads(out)
        except json.JSONDecodeError:
            meta = {}
        usage = meta.get("usage") or {}
        model_usage = meta.get("modelUsage") or {}
        used = str(next(iter(model_usage))) if model_usage else model
        row = record_model_call(
            None,
            feature="mapping",
            backend="claude_cli",
            model=used,
            input_tokens=int(usage.get("input_tokens") or 0),
            output_tokens=int(usage.get("output_tokens") or 0),
            cache_read_tokens=int(usage.get("cache_read_input_tokens") or 0),
            cache_write_tokens=int(usage.get("cache_creation_input_tokens") or 0),
            cost_usd=meta.get("total_cost_usd"),
            latency_ms=_ms(started),
            ok=not meta.get("is_error"),
            error_kind="claude_error" if meta.get("is_error") else None,
        )
        if sink is not None:
            sink(row)
        meter.add(row)
        return out

    return run


def cache_only_runner(_prompt: str) -> str:
    raise ModelTriageError("cache_miss", "cache_miss")


def build_runner(mode: str, schema: dict, *, meter: UsageMeter, sink=None, client=None, profile_name: str | None = None):
    model, effort = profile(profile_name)
    if mode == "api":
        return AnthropicJsonRunner(schema, model=model, effort=effort, client=client, sink=sink, meter=meter)
    if mode == "local":
        return guarded_local_runner(meter, sink, schema=schema, model=model, effort=effort, cli=CLI_OVERRIDE["cli"])
    if mode == "cache":
        return cache_only_runner
    raise ModelTriageError("runner", f"mode_{mode}")


# Tests inject a fake Anthropic client or a fake `claude -p` here (never a real key in tests).
CLIENT_OVERRIDE = {"client": None}
CLI_OVERRIDE = {"cli": None}


def triage_runner(state) -> tuple:
    from product.service.triage_model import schema_text

    meter = UsageMeter()
    sink = jsonl_sink(Path(state["work_dir"]) / state["guild"] / "model_usage.jsonl")
    schema = json.loads(schema_text())
    runner = build_runner(
        state.get("model") or "none",
        schema,
        meter=meter,
        sink=sink,
        client=CLIENT_OVERRIDE["client"],
        profile_name=state.get("model_profile"),
    )
    return runner, meter
