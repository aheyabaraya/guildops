"""ax-agent sheet pipeline as one LangGraph run (D83).

`run_pipeline(request)` is the single call the job server, the operator chat (stream C) and a
later MCP server use. Input: {guild, game, workbook_ref, actor}. Output: a value-free summary
with status, hashes, issues (ingest_issues rows) and cost.
"""

from __future__ import annotations

import json
import secrets
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DEFAULT_WORK_DIR = ROOT / "var" / "ax-pipeline"
DEFAULT_MODEL_CACHE = ROOT / "var" / "ax-runs"
DEFAULT_REVIEW_STORE = ROOT / "var" / "ax-runs" / "review"
MODES = ("none", "cache", "api", "local")
SUMMARY_KEYS = (
    "run_id",
    "guild",
    "game",
    "workbook_sha256",
    "reupload",
    "status",
    "failed_node",
    "fail_code",
    "strict_pass",
    "definition_hash",
    "packet_hash",
    "review_source",
    "model_profile",
    "fresh_classify",
    "origin",
    "job_id",
    "rerun_of",
    "confirmed_hash",
    "verify_pass",
    "confirmed_ok",
    "cost",
    "retries",
    "bundle_first",
    "bundles",
    "plan",
    "policy",
    "power",
    "roster",
    "decisions",
    "guide",
    "node_log",
)


def new_run_id() -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f"{stamp}-{secrets.token_hex(3)}"


def initial_state(request: dict) -> dict:
    mode = request.get("model") or "none"
    if mode not in MODES:
        raise ValueError("bad_model_mode")
    return {
        "run_id": request.get("run_id") or new_run_id(),
        "guild": str(request.get("guild") or ""),
        "game": str(request.get("game") or ""),
        "workbook_path": str(request.get("workbook_ref") or request.get("workbook_path") or ""),
        "actor": str(request.get("actor") or "agent-review"),
        "model": mode,
        "model_profile": str(request.get("model_profile") or ""),
        "fresh_classify": bool(request.get("fresh_classify")),
        # who started the run: a job of the work server (job_id; rerun_of when a person re-ran the model step)
        # or a direct call such as the CLI (origin "cli", no job_id: there is no job to hang a button on)
        "origin": "job" if request.get("job_id") else "cli",
        "job_id": str(request.get("job_id") or ""),
        "rerun_of": str(request.get("rerun_of") or ""),
        "work_dir": str(request.get("work_dir") or DEFAULT_WORK_DIR),
        "model_cache_dir": str(request.get("model_cache_dir") or DEFAULT_MODEL_CACHE),
        "review_store": str(request.get("review_store") or DEFAULT_REVIEW_STORE),
        "artifacts": {},
        "issues": [],
        "cost": {},
        "node_log": [],
        "status": "running",
    }


def summarize(state: dict) -> dict:
    from pipeline import issues as issue_mod

    out = {key: state.get(key) for key in SUMMARY_KEYS if key in state}
    out["artifacts"] = {
        name: {"sha256": item.get("sha256"), "file": Path(item.get("path") or "").name}
        for name, item in sorted((state.get("artifacts") or {}).items())
    }
    out["issues"] = list(state.get("issues") or [])
    out["issue_summary"] = issue_mod.summary(out["issues"])
    return out


def run_pipeline(request: dict, *, on_step=None) -> dict:
    """Run the nine nodes once. on_step(node_name, summary) is called after each node."""
    from pipeline.graph import build_graph
    from pipeline.nodes import release_memo

    state = initial_state(request)
    graph = build_graph()
    current = dict(state)
    try:
        for update in graph.stream(state, stream_mode="updates"):
            for node, delta in update.items():
                current.update(delta or {})
                if on_step is not None:
                    on_step(node, summarize(current))
    finally:
        release_memo(state["run_id"])
    if current.get("status") == "failed":
        from pipeline.nodes import failure_files

        current.update(failure_files(current))  # a stopped run still leaves the issue rows and the operator guide
    result = summarize(current)
    run_dir = current.get("run_dir")
    if run_dir:
        path = Path(run_dir) / "run.json"
        path.write_text(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return result
