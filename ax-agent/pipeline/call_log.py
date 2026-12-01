"""Every model call of one job's run, for `model_usage_logs` (D64; SQL 057, 2026-12-01).

Before: the graph's model calls (structure, review, power column, rate hypothesis, repair; `claude -p` or the Anthropic
API) were only summed into the run's `cost` and appended to the local `model_usage.jsonl`; `model_usage_logs` held
only the operator chat's rows. Now the worker opens a collection around one run (`collect()`), every call that reaches
a runner's meter (`UsageMeter.add`, pipeline/models.py) is kept here with the node that made it, and the worker writes
the rows through `ingest_job_record_model_calls` (057) after the job is finished.

A row holds the node, backend, model, token counts, cost, latency, ok and a short error code. Never a prompt, an
answer, a cell value or a name. One job runs at a time per work server (the worker's lock), so one collection is open
at a time; the lock below only guards the list against the structure node's parallel bundle calls.
"""

from __future__ import annotations

import re
import threading
from contextlib import contextmanager

BACKENDS = frozenset({"claude_cli", "anthropic_api"})
MAX_CALLS = 500  # SQL 057 refuses more in one write
CODE_RE = re.compile(r"^[a-z0-9_.:-]{1,60}$")
MODEL_RE = re.compile(r"^[A-Za-z0-9._:/\[\]-]{1,80}$")

_LOCK = threading.Lock()
_STATE: dict = {"rows": None, "node": ""}


def set_node(name: str) -> None:
    """The graph node now running (nodes.timed); the calls it makes carry its name."""
    _STATE["node"] = str(name or "")


def _int(value) -> int:
    try:
        return max(int(value or 0), 0)
    except (TypeError, ValueError):
        return 0


def row_of(row: dict, node: str = "") -> dict | None:
    """One model_usage_logs row (057) from a runner's usage row; None for a row that names no backend or model."""
    backend = row.get("backend")
    model = str(row.get("model") or "")
    if backend not in BACKENDS or not MODEL_RE.match(model):
        return None
    cost = row.get("cost_usd")
    try:
        cost = None if cost is None else round(float(cost), 6)
    except (TypeError, ValueError):
        cost = None
    latency = row.get("latency_ms")
    error = str(row.get("error_kind") or "")
    return {
        "node": node if re.fullmatch(r"[a-z_]{1,40}", node or "") else None,
        "backend": backend,
        "model": model,
        "input_tokens": _int(row.get("input_tokens")),
        "output_tokens": _int(row.get("output_tokens")),
        "cache_read_tokens": _int(row.get("cache_read_tokens")),
        "cache_write_tokens": _int(row.get("cache_write_tokens")),
        "cost_usd": cost,
        "latency_ms": None if latency is None else _int(latency),
        "ok": bool(row.get("ok")),
        "error_kind": (error if CODE_RE.match(error) else "other") if error else None,
    }


def add(row: dict) -> None:
    """Called for every metered call. No collection open (a run outside the worker, a test) -> nothing kept."""
    if _STATE["rows"] is None:
        return
    out = row_of(row or {}, _STATE["node"])
    if out is None:
        return
    with _LOCK:
        if _STATE["rows"] is not None:
            _STATE["rows"].append(out)


@contextmanager
def collect():
    """with collect() as calls: run the graph; `calls` is the list of this run's rows, in call order."""
    rows: list[dict] = []
    with _LOCK:
        _STATE["rows"], _STATE["node"] = rows, ""
    try:
        yield rows
    finally:
        with _LOCK:
            _STATE["rows"], _STATE["node"] = None, ""
