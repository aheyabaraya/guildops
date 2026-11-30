"""Map a model-call result into one model_usage_logs row. Never store content."""

from __future__ import annotations

CONTENT_FIELDS = frozenset({"prompt", "image", "result", "text"})
FEATURES = frozenset({"screenshot_read", "dashboard_ask", "mapping", "operator_chat", "other"})
BACKENDS = frozenset({"claude_cli", "anthropic_api", "grok_cli"})
ROW_FIELDS = (
    "feature",
    "backend",
    "model",
    "guild_id",
    "user_id",
    "input_tokens",
    "output_tokens",
    "cache_read_tokens",
    "cache_write_tokens",
    "cost_usd",
    "latency_ms",
    "ok",
    "error_kind",
)


def map_claude_json(payload: dict | None) -> dict:
    data = payload or {}
    usage = data.get("usage") or {}
    model_usage = data.get("modelUsage") or {}
    model = ""
    if isinstance(model_usage, dict) and model_usage:
        model = str(next(iter(model_usage)))
    is_error = bool(data.get("is_error"))
    return {
        "input_tokens": int(usage.get("input_tokens") or 0),
        "output_tokens": int(usage.get("output_tokens") or 0),
        "cache_read_tokens": int(usage.get("cache_read_input_tokens") or 0),
        "cache_write_tokens": int(usage.get("cache_creation_input_tokens") or 0),
        "cost_usd": data.get("total_cost_usd"),
        "latency_ms": data.get("duration_ms"),
        "ok": not is_error,
        "error_kind": "claude_error" if is_error else None,
        "model": model,
    }


def record_model_call(conn_or_runner, **fields) -> dict:
    blocked = CONTENT_FIELDS.intersection(fields)
    if blocked:
        raise ValueError("content_field_refused")
    mapped = map_claude_json(fields.get("claude_json"))
    row = {
        "feature": fields.get("feature"),
        "backend": fields.get("backend"),
        "model": fields.get("model") or mapped.get("model") or "",
        "guild_id": fields.get("guild_id"),
        "user_id": fields.get("user_id"),
        "input_tokens": fields.get("input_tokens", mapped["input_tokens"]),
        "output_tokens": fields.get("output_tokens", mapped["output_tokens"]),
        "cache_read_tokens": fields.get("cache_read_tokens", mapped["cache_read_tokens"]),
        "cache_write_tokens": fields.get("cache_write_tokens", mapped["cache_write_tokens"]),
        "cost_usd": fields.get("cost_usd", mapped["cost_usd"]),
        "latency_ms": fields.get("latency_ms", mapped["latency_ms"]),
        "ok": fields.get("ok", mapped["ok"]),
        "error_kind": fields.get("error_kind", mapped["error_kind"]),
    }
    if row["feature"] not in FEATURES:
        raise ValueError("feature_not_allowed")
    if row["backend"] not in BACKENDS:
        raise ValueError("backend_not_allowed")
    if not row["model"]:
        raise ValueError("model_missing")
    _persist(conn_or_runner, row)
    return row


def _persist(conn_or_runner, row: dict) -> None:
    if conn_or_runner is None:
        return
    if callable(conn_or_runner) and not hasattr(conn_or_runner, "execute"):
        conn_or_runner(row)
        return
    columns = ", ".join(ROW_FIELDS)
    placeholders = ", ".join("?" for _ in ROW_FIELDS)
    sql = f"insert into guildops_v07.model_usage_logs ({columns}) values ({placeholders})"
    values = tuple(row[name] for name in ROW_FIELDS)
    conn_or_runner.execute(sql, values)
