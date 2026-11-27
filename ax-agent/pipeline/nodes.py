"""The nine graph nodes. Each wraps an existing service component and its artifact check.

Node order is ax-agent/graph.yaml: frame, evidence, findings, options, structure,
human_packet, implement, judge_result, handoff. Deterministic nodes never call a model.
A failed artifact check stops the graph (status failed). Sheet problems are issues, not crashes.
"""

from __future__ import annotations

import hashlib
import json
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from pipeline import history
from pipeline import issues as issue_mod
from pipeline.state import PipelineState

from service.calc_runtime import CalcRuntimeError, cmd_load, cmd_set, cmd_verify
from service.calc_store import connect, current_definition, get_input, list_input_log
from service.formula.values import a1
from service.formula.workbook import load_prepared
from service.packet import (
    PacketError,
    build_packet,
    check_binding,
    refresh_packet,
    cmd_apply_review,
    load_packet_file,
    packet_hash,
    write_packet,
    _checker,
)
from service.sheet_fidelity import FidelityError, fidelity_document, fidelity_workbook
from service.sheet_inventory import GAMES, InventoryError, inventory_document, inventory_workbook
from service.triage import bind_definition, dumps_binding

ROOT = Path(__file__).resolve().parents[2]
ACTOR_REVIEW = "agent-review"


class NodeStop(Exception):
    """A node could not produce a checked artifact. The graph ends with status failed."""

    def __init__(self, kind: str, code: str):
        super().__init__(code)
        self.kind = kind
        self.code = code


def sha256_file(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _write_json(path: Path, doc: dict) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(doc, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    path.write_text(text, encoding="utf-8")
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _record(state: PipelineState, name: str, path: Path, digest: str) -> dict:
    artifacts = dict(state.get("artifacts") or {})
    artifacts[name] = {"path": str(path), "sha256": digest}
    return artifacts


def _check(kind: str, doc: dict, definition: dict | None = None) -> None:
    reasons = _checker().check_artifact(kind, doc, definition)
    if reasons:
        raise NodeStop("artifact_rejected", f"{kind}:{reasons[0]}")


def _run_dir(state: PipelineState) -> Path:
    return Path(state["run_dir"])


def _guild_dir(state: PipelineState) -> Path:
    return Path(state["work_dir"]) / state["guild"]


def db_path(state: PipelineState) -> Path:
    return _guild_dir(state) / "calc.sqlite"


def packets_dir(state: PipelineState) -> Path:
    return _guild_dir(state) / "packets"


def tab_positions(prepared_or_tabs: list[dict]) -> dict[str, int]:
    return {tab["name"]: index for index, tab in enumerate(prepared_or_tabs, start=1)}


# Runtime caches that must not enter the LangGraph state (state stays JSON-sized).
_MEMO: dict[str, dict] = {}


def _memo(state: PipelineState) -> dict:
    return _MEMO.setdefault(state["run_id"], {})


def release_memo(run_id: str) -> None:
    _MEMO.pop(run_id, None)


# 1. frame: request, workbook hash, run folder.
def frame(state: PipelineState) -> dict:
    guild = state.get("guild") or ""
    if not guild or "/" in guild or "\\" in guild or guild in {".", ".."} or len(guild) > 80:
        raise NodeStop("artifact_rejected", "frame:bad_guild")
    if state.get("game") not in GAMES:
        raise NodeStop("artifact_rejected", "frame:bad_game")
    path = Path(state.get("workbook_path") or "")
    if not path.is_file():
        raise NodeStop("workbook_unreadable", "missing_workbook")
    if not zipfile.is_zipfile(path):
        raise NodeStop("workbook_unreadable", "not_xlsx")
    digest = sha256_file(path)
    run_dir = _guild_dir(state) / "runs" / state["run_id"]
    run_dir.mkdir(parents=True, exist_ok=True)
    update = {"workbook_sha256": digest, "run_dir": str(run_dir), "reupload": "first"}
    last = history.load_last(state["work_dir"], guild)
    if last is not None:
        update["reupload"] = "changed"
        binding = Path(last.get("confirmed_binding") or "")
        if last.get("workbook_sha256") == digest and binding.is_file() and db_path(state).is_file():
            update["reupload"] = "unchanged"
            update["confirmed_hash"] = last["confirmed_hash"]
            update["definition_hash"] = last.get("definition_hash") or ""
            update["strict_pass"] = True
            artifacts = dict(state.get("artifacts") or {})
            artifacts["confirmed_binding"] = {"path": str(binding), "sha256": sha256_file(binding)}
            update["artifacts"] = artifacts
    return update


# 2. evidence: F0 inventory.
def evidence(state: PipelineState) -> dict:
    path = Path(state["workbook_path"])
    try:
        book = inventory_workbook(path, state["game"], 1)
    except InventoryError as exc:
        raise NodeStop("workbook_unreadable", "inventory") from exc
    doc = inventory_document([book])
    _check("sheet_inventory", doc)
    out = _run_dir(state) / "sheet_inventory.json"
    digest = _write_json(out, doc)
    return {"artifacts": _record(state, "sheet_inventory", out, digest)}


def _fidelity_issues(book: dict, positions: dict[str, int]) -> list[dict]:
    found: list[dict] = []
    reasons = book.get("unsupported_reasons") or {}
    reason_code = next(iter(reasons)) if len(reasons) == 1 else "unsupported"
    for tab in book.get("tabs") or []:
        totals = tab.get("totals") or {}
        index = positions.get(tab.get("name"))
        if totals.get("mismatch"):
            found.append(
                issue_mod.make_issue(
                    "wrong_cell",
                    "findings",
                    tab_index=index,
                    cells=list(tab.get("mismatch_cells") or []),
                    count=int(totals["mismatch"]),
                )
            )
        if totals.get("unsupported"):
            found.append(
                issue_mod.make_issue(
                    "rejected_function",
                    "findings",
                    code=str(reason_code)[:80].lower(),
                    tab_index=index,
                    count=int(totals["unsupported"]),
                )
            )
        if totals.get("uncomparable"):
            found.append(
                issue_mod.make_issue(
                    "uncomparable_cell",
                    "findings",
                    tab_index=index,
                    count=int(totals["uncomparable"]),
                )
            )
        if not tab.get("complete"):
            found.append(issue_mod.make_issue("view_only_tab", "findings", tab_index=index))
    if book.get("missing_sheet_refs"):
        found.append(
            issue_mod.make_issue(
                "missing_tab_ref", "findings", count=int(book["missing_sheet_refs"])
            )
        )
    return found


# 3. findings: F1 fidelity checker (strict gate recorded, not raised).
def findings(state: PipelineState) -> dict:
    path = Path(state["workbook_path"])
    try:
        book = fidelity_workbook(path, state["game"], 1)
        _raw, prepared = load_prepared(path)
    except FidelityError as exc:
        raise NodeStop("workbook_unreadable", "fidelity") from exc
    doc = fidelity_document([book])
    _check("fidelity_report", doc)
    out = _run_dir(state) / "fidelity_report.json"
    digest = _write_json(out, doc)
    memo = _memo(state)
    memo["report"] = book
    memo["prepared"] = prepared
    positions = tab_positions(prepared)
    new_issues = list(state.get("issues") or []) + _fidelity_issues(book, positions)
    return {
        "artifacts": _record(state, "fidelity_report", out, digest),
        "strict_pass": bool(book.get("complete")),
        "issues": new_issues,
    }


def _load_definition(state: PipelineState) -> dict:
    conn = connect(db_path(state))
    try:
        row = current_definition(conn, state["guild"])
    finally:
        conn.close()
    if row is None:
        raise NodeStop("artifact_rejected", "calc_definition:missing")
    return json.loads(row["definition_json"])


# 4. options: F2a calc definition, stored per guild (deterministic engine, D80).
def options(state: PipelineState) -> dict:
    path = Path(state["workbook_path"])
    db = db_path(state)
    db.parent.mkdir(parents=True, exist_ok=True)
    kept = _service_inputs(state) if state.get("reupload") == "changed" else {}
    try:
        cmd_load(state["game"], state["guild"], db, path)
    except CalcRuntimeError as exc:
        raise NodeStop("artifact_rejected", "calc_definition:load") from exc
    drift_issues = _carry_service_inputs(state, kept) if kept else []
    definition = _load_definition(state)
    _check("calc_definition", definition)
    out = _run_dir(state) / "calc_definition.json"
    digest = _write_json(out, definition)
    _memo(state)["definition"] = definition
    return {
        "artifacts": _record(state, "calc_definition", out, digest),
        "definition_hash": definition.get("definition_hash") or "",
        "issues": list(state.get("issues") or []) + drift_issues,
    }


def _service_inputs(state: PipelineState) -> dict:
    """Inputs the service changed on the current definition, read before the new sheet replaces it."""
    if not db_path(state).is_file():
        return {}
    conn = connect(db_path(state))
    try:
        row = current_definition(conn, state["guild"])
        if row is None:
            return {}
        return history.service_inputs(list_input_log(conn, int(row["id"])))
    finally:
        conn.close()


def _carry_service_inputs(state: PipelineState, kept: dict) -> list[dict]:
    """Service input wins over the new sheet value (the sheet stays as history)."""
    positions = tab_positions(_prepared(state))
    conn = connect(db_path(state))
    try:
        row = current_definition(conn, state["guild"])
        def_id = int(row["id"])
        current = {key: get_input(conn, def_id, key[0], key[1], key[2]) for key in kept}
    finally:
        conn.close()
    drift: dict[int | None, list[str]] = {}
    lost: dict[int | None, list[str]] = {}
    for (tab, row_no, col), value in sorted(kept.items()):
        now = current.get((tab, row_no, col))
        now_value = (now["kind"], now["num"], now["txt"]) if now is not None else ("blank", None, None)
        if tuple(now_value) == tuple(value):
            continue
        cell = a1(col, row_no)
        try:
            cmd_set(state["guild"], db_path(state), history.CARRY_INPUT_ACTOR, tab, cell, None, encoded=tuple(value))
        except CalcRuntimeError:
            lost.setdefault(positions.get(tab), []).append(cell)
            continue
        drift.setdefault(positions.get(tab), []).append(cell)
    rows = [
        issue_mod.make_issue("service_input_drift", "options", tab_index=index, cells=cells, count=len(cells))
        for index, cells in sorted(drift.items(), key=lambda pair: (pair[0] is None, pair[0] or 0))
    ]
    rows += [
        issue_mod.make_issue("service_input_drift", "options", code="input_lost", tab_index=index, cells=cells, count=len(cells))
        for index, cells in sorted(lost.items(), key=lambda pair: (pair[0] is None, pair[0] or 0))
    ]
    return rows


def _definition(state: PipelineState) -> dict:
    memo = _memo(state)
    if "definition" not in memo:
        memo["definition"] = _load_definition(state)
    return memo["definition"]


def _prepared(state: PipelineState) -> list[dict]:
    memo = _memo(state)
    if "prepared" not in memo:
        _raw, memo["prepared"] = load_prepared(Path(state["workbook_path"]))
    return memo["prepared"]


def _model_issues(binding: dict) -> list[dict]:
    found = []
    failed = None
    rejected = 0
    for item in binding.get("items") or []:
        proposed = str(item.get("proposed_by") or "")
        if proposed.startswith("rule(model_failed:"):
            failed = proposed[len("rule(model_failed:") : -1]
        elif proposed.startswith("model_rejected"):
            rejected += 1
    if failed:
        found.append(issue_mod.make_issue("model_failed", "structure", code=failed))
    if rejected:
        found.append(issue_mod.make_issue("model_rejected", "structure", count=rejected))
    return found


# 5. structure: F4 keep/combine/discard (rules, then model proposal with hash cache).
def structure(state: PipelineState) -> dict:
    from pipeline.models import triage_runner

    definition = _definition(state)
    prepared = _prepared(state)
    merges_by_tab = {tab["name"]: list(tab.get("merges") or []) for tab in prepared}
    binding = bind_definition(definition, merges_by_tab)
    cost = dict(state.get("cost") or {})
    mode = state.get("model") or "none"
    if mode != "none":
        from service.triage_model import ModelTriageError, apply_model_proposals, mark_model_failed

        runner, meter = triage_runner(state)
        try:
            binding = apply_model_proposals(
                binding,
                definition,
                prepared,
                runner=runner,
                cache_dir=Path(state["model_cache_dir"]) / "triage",
                merges_by_tab=merges_by_tab,
            )
        except ModelTriageError as exc:
            binding = mark_model_failed(binding, exc.code)
        cost = meter.merge_into(cost)
    reasons = check_binding(binding, definition)
    if reasons:
        raise NodeStop("artifact_rejected", f"service_binding:{reasons[0]}")
    out = _run_dir(state) / "service_binding.json"
    out.write_text(dumps_binding(binding), encoding="utf-8")
    digest = sha256_file(out)
    return {
        "artifacts": _record(state, "service_binding", out, digest),
        "issues": list(state.get("issues") or []) + _model_issues(binding),
        "cost": cost,
    }


# 6. human_packet: the single stop point, reviewed by the agent (D82).
def human_packet(state: PipelineState) -> dict:
    from pipeline.review import agent_review

    memo = _memo(state)
    binding_path = Path(state["artifacts"]["service_binding"]["path"])
    try:
        packet = build_packet(
            game=state["game"],
            guild=state["guild"],
            db_path=db_path(state),
            binding_path=binding_path,
            xlsx=Path(state["workbook_path"]),
            report=memo.get("report"),
            prepared=_prepared(state),
        )
    except PacketError as exc:
        raise NodeStop("artifact_rejected", f"packet:{exc}") from exc
    memo["signatures"] = history.tab_signatures(_definition(state), packet.get("items") or [])
    reupload_issues = _carry_decisions(state, packet, memo["signatures"])
    pdir = packets_dir(state)
    folder = pdir / state["guild"]
    working = folder / "working.json"
    if working.is_file():
        working.unlink()
    path, digest = write_packet(packet, pdir)
    artifacts = _record(state, "packet", path, digest)
    review, review_source, cost, codes = agent_review(state, packet, _definition(state))
    review_path = _run_dir(state) / "review.json"
    review_digest = _write_json(review_path, review)
    artifacts["review"] = {"path": str(review_path), "sha256": review_digest}
    new_issues = list(state.get("issues") or []) + reupload_issues
    for kind, code, count in codes:
        new_issues.append(issue_mod.make_issue(kind, "human_packet", code=code, count=count))
    if review_source == "missing":
        positions = tab_positions(_prepared(state))
        for item in packet.get("items") or []:
            if item.get("decision") == "unresolved":
                new_issues.append(
                    issue_mod.make_issue(
                        "unresolved_item",
                        "human_packet",
                        tab_index=positions.get(item.get("tab")),
                    )
                )
        new_issues.append(issue_mod.make_issue("review_missing", "human_packet"))
    return {
        "artifacts": artifacts,
        "packet_hash": digest,
        "review_source": review_source,
        "issues": new_issues,
        "cost": cost,
    }


def _carry_decisions(state: PipelineState, packet: dict, signatures: dict[str, str]) -> list[dict]:
    """Re-upload: unchanged tabs keep the last confirmed decisions; changed tabs go to review."""
    if state.get("reupload") != "changed":
        return []
    last = history.load_last(state["work_dir"], state["guild"]) or {}
    binding_path = Path(last.get("confirmed_binding") or "")
    previous_items = []
    if binding_path.is_file():
        previous_items = json.loads(binding_path.read_text(encoding="utf-8")).get("items") or []
    changed = history.changed_tabs(last.get("tab_signatures") or {}, signatures)
    unchanged = set(signatures) - set(changed)
    history.carry_over(packet.get("items") or [], previous_items, unchanged)
    refresh_packet(packet)
    positions = tab_positions(_prepared(state))
    return [
        issue_mod.make_issue("reupload_changed_tab", "human_packet", tab_index=positions.get(name))
        for name in changed
    ]


# 7. implement: apply the review through the same server validation, then confirm.
def implement(state: PipelineState) -> dict:
    new_issues = list(state.get("issues") or [])
    if state.get("review_source") == "missing":
        return {"confirmed_hash": ""}
    if not state.get("strict_pass"):
        new_issues.append(issue_mod.make_issue("confirm_refused", "implement", code="strict_fail"))
        return {"issues": new_issues, "confirmed_hash": ""}
    review_path = Path(state["artifacts"]["review"]["path"])
    try:
        text = cmd_apply_review(
            state["guild"],
            review_path,
            ACTOR_REVIEW,
            db_path(state),
            packets_dir(state),
        )
    except PacketError as exc:
        reason = "review_rejected"
        try:
            reason = json.loads(str(exc)).get("reason") or reason
        except (json.JSONDecodeError, AttributeError):
            pass
        kind = "review_rejected" if reason in {"review_invalid", "bad_review", "stale_packet_hash"} else "confirm_refused"
        new_issues.append(issue_mod.make_issue(kind, "implement", code=str(reason)[:80]))
        return {"issues": new_issues, "confirmed_hash": ""}
    confirmed = ""
    for line in text.splitlines():
        if line.startswith("confirmed "):
            confirmed = line.split(" ", 1)[1].strip()
    folder = packets_dir(state) / state["guild"]
    binding_path = folder / f"confirmed-{confirmed}.json"
    artifacts = dict(state.get("artifacts") or {})
    if binding_path.is_file():
        artifacts["confirmed_binding"] = {"path": str(binding_path), "sha256": sha256_file(binding_path)}
    review_log = folder / f"review-{confirmed}.json"
    if review_log.is_file():
        artifacts["review_log"] = {"path": str(review_log), "sha256": sha256_file(review_log)}
    return {"confirmed_hash": confirmed, "artifacts": artifacts}


# 8. judge_result: chain check (stored = engine full recompute) and confirmed binding check.
def judge_result(state: PipelineState) -> dict:
    new_issues = list(state.get("issues") or [])
    try:
        code, text = cmd_verify(state["guild"], db_path(state))
    except CalcRuntimeError as exc:
        raise NodeStop("artifact_rejected", "verify:missing_definition") from exc
    verify_pass = code == 0
    if not verify_pass:
        count = 0
        for line in text.splitlines():
            if line.startswith("mismatched "):
                count = int(line.split(" ", 1)[1].strip() or 0)
        new_issues.append(issue_mod.make_issue("chain_mismatch", "judge_result", count=count))
    confirmed_ok = False
    if state.get("confirmed_hash"):
        confirmed = json.loads(Path(state["artifacts"]["confirmed_binding"]["path"]).read_text(encoding="utf-8"))
        reasons = check_binding(confirmed, _definition(state))
        if reasons:
            raise NodeStop("artifact_rejected", f"confirmed_binding:{reasons[0]}")
        confirmed_ok = not any(item.get("decision") == "unresolved" for item in confirmed.get("items") or [])
    return {"verify_pass": verify_pass, "confirmed_ok": confirmed_ok, "issues": new_issues}


# 9. handoff: issues file (ingest_issues rows) and run summary.
def handoff(state: PipelineState) -> dict:
    rows = list(state.get("issues") or [])
    bad = [reason for row in rows for reason in issue_mod.issue_reasons(row)]
    if bad:
        raise NodeStop("artifact_rejected", f"ingest_issues:{bad[0]}")
    out = _run_dir(state) / "ingest_issues.json"
    digest = _write_json(out, {"issues": rows, "kind": "ingest_issues", "schema_version": "1"})
    artifacts = _record(state, "ingest_issues", out, digest)
    if state.get("reupload") == "unchanged":
        rows.append(issue_mod.make_issue("reupload_unchanged", "handoff"))
        digest = _write_json(out, {"issues": rows, "kind": "ingest_issues", "schema_version": "1"})
        artifacts = _record(state, "ingest_issues", out, digest)
        return {"artifacts": artifacts, "issues": rows, "status": "unchanged" if state.get("verify_pass") else "needs_review"}
    confirmed = bool(state.get("confirmed_hash")) and state.get("verify_pass") and state.get("confirmed_ok")
    status = "confirmed" if confirmed else "needs_review"
    if confirmed:
        memo = _memo(state)
        history.save_last(
            state["work_dir"],
            state["guild"],
            {
                "confirmed_binding": state["artifacts"]["confirmed_binding"]["path"],
                "confirmed_hash": state["confirmed_hash"],
                "definition_hash": state.get("definition_hash") or "",
                "run_id": state["run_id"],
                "tab_signatures": memo.get("signatures") or {},
                "workbook_sha256": state.get("workbook_sha256") or "",
            },
        )
    return {"artifacts": artifacts, "status": status}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def timed(name: str, fn):
    """Wrap a node: time it, turn NodeStop into a failed state, never swallow it."""

    def run(state: PipelineState) -> dict:
        started = time.monotonic()
        log = list(state.get("node_log") or [])
        if state.get("reupload") == "unchanged" and name in SKIP_WHEN_UNCHANGED:
            log.append({"node": name, "ok": True, "seconds": 0.0, "skipped": True})
            return {"node_log": log}
        try:
            update = fn(state) or {}
        except NodeStop as exc:
            log.append({"node": name, "ok": False, "seconds": round(time.monotonic() - started, 2)})
            rows = list(state.get("issues") or [])
            rows.append(issue_mod.make_issue(exc.kind, name, code=exc.code[:80]))
            return {
                "status": "failed",
                "failed_node": name,
                "fail_code": exc.code,
                "issues": rows,
                "node_log": log,
            }
        log.append({"node": name, "ok": True, "seconds": round(time.monotonic() - started, 2)})
        update["node_log"] = log
        return update

    return run


# Same bytes as the last confirmed workbook: nothing to reload, review or confirm again.
SKIP_WHEN_UNCHANGED = frozenset({"evidence", "findings", "options", "structure", "human_packet", "implement"})

NODE_FUNCS = {
    "frame": frame,
    "evidence": evidence,
    "findings": findings,
    "options": options,
    "structure": structure,
    "human_packet": human_packet,
    "implement": implement,
    "judge_result": judge_result,
    "handoff": handoff,
}
