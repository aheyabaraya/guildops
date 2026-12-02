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
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from pipeline import bundles as bundle_mod
from pipeline import call_log
from pipeline import history
from pipeline import issues as issue_mod
from pipeline import policy as policy_mod
from pipeline import power_column as power_mod
from pipeline import rate_hypothesis as rate_hypothesis_mod
from pipeline import roster_names as roster_mod
from pipeline import sheet_labels as labels_mod
from pipeline import record_layout as layout_mod
from pipeline.state import PipelineState

from product.service.calc_runtime import CalcRuntimeError, build_definition, cmd_load_plan, cmd_register, cmd_set, cmd_verify
from product.service import calc_plan as plan_mod
from product.service.calc_store import connect, current_definition, get_input, list_input_log
from product.service.formula.values import a1, parse_a1
from product.service.formula.workbook import formula_graph, load_prepared
from product.service.packet import (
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
from product.service.sheet_fidelity import FidelityError, fidelity_document, fidelity_workbook
from product.service.sheet_inventory import GAMES, InventoryError, inventory_document, inventory_workbook
from product.service.triage import bind_definition, dumps_binding

ROOT = Path(__file__).resolve().parents[2]
ACTOR_REVIEW = "agent-review"
# D88: the same problem is handled automatically at most twice more (3 attempts), then the operator.
MAX_ATTEMPTS = 3
NO_RETRY_CODES = frozenset({"cache_miss", "prompt_guard"})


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
    try:
        _raw, prepared = load_prepared(path)
    except FidelityError as exc:
        raise NodeStop("workbook_unreadable", "prepare") from exc
    memo = _memo(state)
    memo["prepared"] = prepared
    # findings computes from this same read (same file, same process); a resumed run without it reads again
    memo["loaded"] = (_raw, prepared, state.get("workbook_sha256"))
    memo["first_bundles"] = bundle_mod.first_pass({"tabs": book.get("tabs") or []}, prepared)
    counts: dict[str, int] = {}
    for info in memo["first_bundles"].values():
        counts[info["bundle"]] = counts.get(info["bundle"], 0) + 1
    counts["guess"] = sum(1 for info in memo["first_bundles"].values() if info["source"] == "guess")
    return {"artifacts": _record(state, "sheet_inventory", out, digest), "bundle_first": counts}


def _fidelity_issues(book: dict, positions: dict[str, int], external: dict | None = None, computed: dict | None = None,
                     prepared: list[dict] | None = None) -> list[dict]:
    found: list[dict] = []
    reasons = book.get("unsupported_reasons") or {}
    external = external or {}
    covered = plan_mod.external_covered(external, computed or {}, prepared or []) if external else set()
    covered_by_tab: dict[str, int] = {}
    for key in covered:
        covered_by_tab[key[0]] = covered_by_tab.get(key[0], 0) + 1
    ext_by_tab: dict[tuple, list[str]] = {}
    for key, info in sorted(external.items()):
        ext_by_tab.setdefault((key[0], info["provider"]), []).append(a1(key[1], key[2]))
    other_reasons = [r for r in reasons if not any(r.endswith(":" + fn.lower()) or r.endswith(":" + fn) for fn in plan_mod.EXTERNAL_PROVIDERS)]
    reason_code = other_reasons[0] if len(other_reasons) == 1 else "unsupported"
    for tab in book.get("tabs") or []:
        totals = tab.get("totals") or {}
        index = positions.get(tab.get("name"))
        unsupported = int(totals.get("unsupported") or 0) - covered_by_tab.get(tab.get("name"), 0)
        for (tab_name, provider), cells in sorted(ext_by_tab.items()):
            if tab_name == tab.get("name"):
                found.append(
                    issue_mod.make_issue("external_value", "findings", code=provider, tab_index=index, cells=cells[:20], count=len(cells))
                )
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
        if unsupported > 0:
            found.append(
                issue_mod.make_issue(
                    "rejected_function",
                    "findings",
                    code=str(reason_code)[:80].lower(),
                    tab_index=index,
                    count=unsupported,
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
        if not tab.get("complete") and (unsupported > 0 or totals.get("mismatch") or totals.get("uncomparable")):
            found.append(issue_mod.make_issue("view_only_tab", "findings", tab_index=index))
    if book.get("missing_sheet_refs"):
        found.append(
            issue_mod.make_issue(
                "missing_tab_ref", "findings", code="found", count=int(book["missing_sheet_refs"])
            )
        )
    return found


# 3. findings: F1 fidelity checker (strict gate recorded, not raised).
def findings(state: PipelineState) -> dict:
    path = Path(state["workbook_path"])
    memo = _memo(state)
    loaded = memo.pop("loaded", None)
    if loaded is not None and loaded[2] and loaded[2] == state.get("workbook_sha256") == loaded[0].get("sha256"):
        loaded = loaded[:2]
    else:
        loaded = None
    try:
        built = build_definition(state["game"], path, loaded=loaded)
        book = fidelity_workbook(path, state["game"], 1, built=built)
    except (FidelityError, CalcRuntimeError) as exc:
        raise NodeStop("workbook_unreadable", "fidelity") from exc
    memo["built"] = built
    memo["prepared"] = built["prepared"]
    memo["computed"] = built["computed"]
    memo["dialect"] = built["dialect"]
    prepared = _prepared(state)
    doc = fidelity_document([book])
    _check("fidelity_report", doc)
    out = _run_dir(state) / "fidelity_report.json"
    digest = _write_json(out, doc)
    memo["report"] = book
    positions = tab_positions(prepared)
    external = plan_mod.external_cells(prepared)
    memo["external"] = external
    new_issues = list(state.get("issues") or []) + _fidelity_issues(book, positions, external, built["computed"], prepared)
    from pipeline import repair as repair_mod

    repairs, cost, codes = repair_mod.choose(state, prepared, dict(state.get("cost") or {}))
    memo["repairs"] = repairs
    for kind, code, count in codes:
        new_issues.append(issue_mod.make_issue(kind, "findings", code=code, count=count))
    return {
        "artifacts": _record(state, "fidelity_report", out, digest),
        "strict_pass": bool(book.get("complete")),
        "issues": new_issues,
        "cost": cost,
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


# 4. options: F2a calc definition (deterministic engine, D80). Only the definition is stored here;
# no cell goes to the DB before the classification decides what the service needs (D91).
def options(state: PipelineState) -> dict:
    path = Path(state["workbook_path"])
    db = db_path(state)
    db.parent.mkdir(parents=True, exist_ok=True)
    memo = _memo(state)
    carry = _service_inputs(state) if state.get("reupload") == "changed" else {}
    try:
        built = memo.get("built") or build_definition(state["game"], path)
        cmd_register(state["guild"], db, built["definition"])
    except CalcRuntimeError as exc:
        raise NodeStop("artifact_rejected", "calc_definition:load") from exc
    carry, lost_issues = _precheck_carry(state, carry, built["prepared"])
    memo["carry_inputs"] = carry
    definition = built["definition"]
    _check("calc_definition", definition)
    out = _run_dir(state) / "calc_definition.json"
    digest = _write_json(out, definition)
    memo["definition"] = definition
    memo["prepared"] = built["prepared"]
    memo["computed"] = built["computed"]
    memo["dialect"] = built["dialect"]
    return {
        "artifacts": _record(state, "calc_definition", out, digest),
        "definition_hash": definition.get("definition_hash") or "",
        "issues": list(state.get("issues") or []) + lost_issues,
    }


def _precheck_carry(state: PipelineState, carry: dict, prepared: list[dict]) -> tuple[dict, list[dict]]:
    """A service-entered input whose cell became a formula in the new sheet is reported, not forced."""
    if not carry:
        return carry, []
    positions = tab_positions(prepared)
    formula_cells = {(tab["name"], info["item"]["row"], info["item"]["col"]) for tab in prepared for info in tab["work"].values()}
    lost: dict[int | None, list[str]] = {}
    kept = {}
    for key, value in carry.items():
        if key in formula_cells:
            lost.setdefault(positions.get(key[0]), []).append(a1(key[2], key[1]))
        else:
            kept[key] = value
    rows = [
        issue_mod.make_issue("service_input_drift", "options", code="input_lost", tab_index=index, cells=cells, count=len(cells))
        for index, cells in sorted(lost.items(), key=lambda pair: (pair[0] is None, pair[0] or 0))
    ]
    return kept, rows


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


# 5. structure: F4 keep/combine/discard. Rules first, then the model per bundle in parallel (D87).
def structure(state: PipelineState) -> dict:
    definition = _definition(state)
    prepared = _prepared(state)
    memo = _memo(state)
    first = memo.get("first_bundles") or bundle_mod.first_pass(definition, prepared)
    merges_by_tab = {tab["name"]: list(tab.get("merges") or []) for tab in prepared}
    binding = bind_definition(definition, merges_by_tab)
    cost = dict(state.get("cost") or {})
    retries = dict(state.get("retries") or {})
    new_issues = list(state.get("issues") or [])
    if (state.get("model") or "none") != "none":
        binding, cost, extra, failures, groups = _overlay_by_bundle(state, binding, definition, prepared, merges_by_tab, first, cost)
        if extra:
            retries["structure"] = retries.get("structure", 0) + extra
        for code in failures:
            new_issues.append(issue_mod.make_issue("model_failed", "structure", code=code))
        if groups and len(failures) == groups:
            # every bundle's model call failed: rules alone stay as the proposal, but a person decides
            # (and can re-run this step) before anything is confirmed
            new_issues.append(issue_mod.make_issue("classification_failed", "structure", code=failures[0].split(":", 1)[-1]))
    reasons = check_binding(binding, definition)
    if reasons:
        raise NodeStop("artifact_rejected", f"service_binding:{reasons[0]}")
    out = _run_dir(state) / "service_binding.json"
    out.write_text(dumps_binding(binding), encoding="utf-8")
    artifacts = _record(state, "service_binding", out, sha256_file(out))
    bundles_doc, summary = _bundles_doc(state, first, binding.get("items") or [])
    bad = bundle_mod.bundle_reasons(bundles_doc, [tab["name"] for tab in definition.get("tabs") or []])
    if bad:
        raise NodeStop("artifact_rejected", f"bundles:{bad[0]}")
    bundles_path = _run_dir(state) / "bundles.json"
    artifacts["bundles"] = {"path": str(bundles_path), "sha256": _write_json(bundles_path, bundles_doc)}
    memo["bundles"] = bundles_doc
    rejected = sum(1 for item in binding.get("items") or [] if str(item.get("proposed_by") or "").startswith("model_rejected"))
    if rejected:
        new_issues.append(issue_mod.make_issue("model_rejected", "structure", count=rejected))
    power, cost = _find_power(state, binding, prepared, cost, new_issues)
    if power["status"] == "found":
        path = _run_dir(state) / power_mod.FILE
        artifacts["combat_power"] = {"path": str(path), "sha256": _write_json(path, power)}
    return {"artifacts": artifacts, "issues": new_issues, "cost": cost, "retries": retries, "bundles": summary,
            "power": power_mod.summary(power)}


def _find_power(state: PipelineState, binding: dict, prepared: list[dict], cost: dict, new_issues: list[dict]) -> tuple[dict, dict]:
    """D94: the first analysis answers which column is the members' combat power (the column the distribution formula
    weights by 전투력 비중, else a power header, else the model on headers only). A guild sheet always has one, so
    not finding it is an operator item (`power_unresolved`), never a quiet `none`. The implement node and the roster
    candidates read this answer."""
    doc, cost, codes = power_mod.propose(state, binding, prepared, cost)
    for kind, code, count in codes:
        new_issues.append(issue_mod.make_issue(kind, "structure", code=code, count=count))
    if doc["status"] != "found":
        # `empty`: the sheet has the column (its tab and header cells go on the row) but its cells are empty
        tab_index, cells, _words = power_mod.issue_place(doc)
        new_issues.append(issue_mod.make_issue("power_unresolved", "structure", code=doc["status"], tab_index=tab_index, cells=cells))
    _memo(state)["power_doc"] = doc
    return doc, cost


def _triage_cache_dir(state: PipelineState) -> Path:
    """A person's re-run of the model step reads no earlier answer: it gets its own empty cache folder."""
    base = Path(state["model_cache_dir"]) / "triage"
    return base / "fresh" / state["run_id"] if state.get("fresh_classify") else base


def _overlay_by_bundle(state, binding, definition, prepared, merges_by_tab, first, cost):
    """Model proposals per bundle, groups in parallel threads, each group retried at most twice."""
    from pipeline.models import triage_runner
    from product.service.triage import finalize_binding
    from product.service.triage_model import ModelTriageError, apply_model_proposals, mark_model_failed

    groups: dict[str, list[dict]] = {}
    for item in binding.get("items") or []:
        bundle = (first.get(item.get("tab") or "") or {}).get("bundle", "other")
        groups.setdefault(bundle, []).append(item)
    digest = binding.get("definition_hash") or ""

    def run_group(bundle: str, items: list[dict]):
        runner, meter = triage_runner(state)
        sub = {"definition_hash": digest, "items": items}
        error = "runner"
        attempts = 0
        while attempts < MAX_ATTEMPTS:
            attempts += 1
            try:
                out = apply_model_proposals(
                    sub, definition, prepared, runner=runner,
                    cache_dir=_triage_cache_dir(state), merges_by_tab=merges_by_tab,
                )
                return out["items"], meter, attempts, None
            except ModelTriageError as exc:
                error = exc.code
                if exc.code in NO_RETRY_CODES:
                    break
        return mark_model_failed(sub, error)["items"], meter, attempts, f"{bundle}:{error}"

    with ThreadPoolExecutor(max_workers=max(1, len(groups))) as pool:
        futures = {bundle: pool.submit(run_group, bundle, items) for bundle, items in sorted(groups.items())}
        results = {bundle: future.result() for bundle, future in futures.items()}
    by_id = {}
    extra = 0
    failures = []
    for bundle in sorted(results):
        items, meter, attempts, failure = results[bundle]
        by_id.update({item["id"]: item for item in items})
        cost = meter.merge_into(cost)
        extra = max(extra, attempts - 1)  # per bundle: the D88 limit (2) is per group, not summed
        if failure:
            failures.append(failure)
    merged = [by_id[item["id"]] for item in binding.get("items") or []]
    return finalize_binding(merged, digest), cost, extra, failures, len(groups)


def _bundles_doc(state: PipelineState, first: dict, items: list[dict]) -> tuple[dict, dict]:
    final = bundle_mod.final_bundles(first, items)
    positions = tab_positions(_prepared(state))
    rows = []
    for name, info in final.items():
        rows.append(dict(info, tab_index=positions.get(name), name=name))
    rows.sort(key=lambda row: row["tab_index"] or 0)
    counts = {key: sum(1 for row in rows if row["final"] == key) for key in bundle_mod.BUNDLES}
    summary = dict(counts, changed=sum(1 for row in rows if row["changed"]), guess=sum(1 for row in rows if row["source"] == "guess"))
    return {"kind": "bundles", "schema_version": "1", "tabs": rows, "counts": counts}, summary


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
            blocked_families=_blocked_scope(state),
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
        "retries": dict(state.get("retries") or {}),
    }


def _computed(state: PipelineState) -> tuple[dict, str]:
    memo = _memo(state)
    if "computed" not in memo:
        built = build_definition(state["game"], Path(state["workbook_path"]))
        memo["prepared"] = built["prepared"]
        memo["computed"] = built["computed"]
        memo["dialect"] = built["dialect"]
    return memo["computed"], memo.get("dialect") or "excel"


def _graph(state: PipelineState) -> tuple:
    """`formula_graph` of this run's prepared tabs, built once per run and shared by the store plan, the record layout
    and the distribution policy of the implement node (2026-12-02: it was built three times; on a sheet whose rows each
    read a whole column the graph has one edge per (row, cell of that column), so each build was the slow part). The
    graph is only read by those steps. Held with the prepared list it was built from, so another list rebuilds it."""
    from product.service.formula.workbook import formula_graph

    memo = _memo(state)
    prepared = _prepared(state)
    held = memo.get("graph")
    if held is None or held[0] is not prepared:
        held = (prepared, formula_graph(prepared))
        memo["graph"] = held
    return held[1]


def _blocked_scope(state: PipelineState) -> dict | None:
    """Only when the whole-workbook strict check fails: which families block, and what reads them."""
    if state.get("strict_pass"):
        return None
    computed, _dialect = _computed(state)
    prepared = _prepared(state)
    return plan_mod.blocked_families(_definition(state), prepared, computed, plan_mod.external_cells(prepared))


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
    update = {"confirmed_hash": confirmed, "artifacts": artifacts}
    if binding_path.is_file():
        try:
            update.update(_store_plan(state, json.loads(binding_path.read_text(encoding="utf-8")), artifacts, new_issues))
        finally:
            _memo(state).pop("graph", None)  # the shared graph is for this node only; later nodes do not hold its memory
    return update


def _store_plan(state: PipelineState, binding: dict, artifacts: dict, new_issues: list[dict]) -> dict:
    """D91: keep only what the confirmed features need, prove it, then store just that."""
    computed, dialect = _computed(state)
    prepared = _prepared(state)
    definition = _definition(state)
    plan, rows = plan_mod.build_plan(definition, binding, prepared, computed, dialect, repairs=_memo(state).get("repairs"),
                                     graph=_graph(state))
    for row in plan.get("repairs") or []:
        count = row["changed_results"] if row["status"] == "needs_approval" else row["cells"]
        new_issues.append(
            issue_mod.make_issue("missing_tab_ref", "implement", code=row["status"], tab_index=row.get("target_tab_index"), count=count)
        )
    bad = plan_mod.plan_reasons(plan)
    if bad:
        raise NodeStop("artifact_rejected", f"service_plan:{bad[0]}")
    power, power_cost = _power_column(state, binding, artifacts, new_issues)
    plan["feature_inputs"] = [power_mod.plan_entry(power)]  # H1: combat power is read from this column of the sheet
    roster = _roster_names(state, binding, power, artifacts)
    _sheet_labels(state, binding, artifacts, new_issues)
    out = _run_dir(state) / "service_plan.json"
    artifacts["service_plan"] = {"path": str(out), "sha256": _write_json(out, plan)}
    _memo(state)["plan"] = plan
    if not plan["proof"]["pass"]:
        new_issues.append(issue_mod.make_issue("chain_mismatch", "implement", code="plan_proof", count=plan["proof"]["engine_diff"] + plan["proof"]["sheet_diff"]))
        return {"issues": new_issues, "plan": _plan_summary(plan, None)}
    try:
        stored = cmd_load_plan(state["guild"], db_path(state), definition["definition_hash"], rows)
    except CalcRuntimeError as exc:
        raise NodeStop("artifact_rejected", "service_plan:load") from exc
    policy = _propose_policy(state, binding, definition, new_issues)
    kept = _memo(state).get("carry_inputs") or {}
    if kept:
        new_issues.extend(_carry_service_inputs(state, kept))
    proposal, rate_issues, rate_cost = _explain_rates(state, definition, binding, new_issues, base_cost=power_cost)
    if policy is not None:
        policy_mod.attach_cuts(policy, proposal, _prepared(state))
        policy_mod.carry_cuts(policy, _memo(state).get("prior_policy"))
    policy_summary = _publish_policy(state, policy, artifacts) if policy is not None else None
    layout_mod.save(state["work_dir"], state["guild"], proposal, _run_dir(state))
    layout_out = _run_dir(state) / layout_mod.PROPOSAL_FILE
    artifacts["record_layout"] = {"path": str(layout_out), "sha256": sha256_file(layout_out)}
    if policy_summary is not None:
        policy_summary["record_layout"] = proposal["status"]
    out = {"issues": new_issues, "plan": _plan_summary(plan, stored), "power": power_mod.summary(power), "roster": roster_mod.summary(roster)}
    if rate_cost is not None:
        out["cost"] = rate_cost
    elif power_cost is not None:
        out["cost"] = power_cost
    if policy_summary is not None:
        out["policy"] = policy_summary
    return out


def _power_column(state: PipelineState, binding: dict, artifacts: dict, new_issues: list[dict]) -> tuple[dict, dict | None]:
    """The members' combat power column, as the first analysis (structure, D94) answered it, read by code. The rows
    (names, values) go only to the local run folder; the worker stores them for a confirmed job. Only when that answer
    is not in memory (a node run on its own) is it found again here, the same way."""
    base = dict(state.get("cost") or {})
    doc, cost = _memo(state).get("power_doc"), base
    if doc is None:
        doc, cost = _find_power(state, binding, _prepared(state), base, new_issues)
    if doc["status"] == "found":
        path = _run_dir(state) / power_mod.FILE
        artifacts["combat_power"] = {"path": str(path), "sha256": _write_json(path, doc)}
    return doc, (cost if cost != base else None)


def _roster_names(state: PipelineState, binding: dict, power: dict, artifacts: dict) -> dict:
    """The sheet's member names (roster slot, else the power column's names) for roster candidates (048). The rows go
    only to the local run folder; the worker stores them for a confirmed job. The AI never creates a character."""
    doc = roster_mod.propose(binding, _prepared(state), power)
    if doc["names"]:
        path = _run_dir(state) / roster_mod.FILE
        artifacts["roster_names"] = {"path": str(path), "sha256": _write_json(path, doc)}
    return doc


def _sheet_labels(state: PipelineState, binding: dict, artifacts: dict, new_issues: list[dict] | None = None) -> dict:
    """The text cells of the rows the confirmed binding shows (names, headers, totals, provisional notes; SQL 056), so
    the screens show a table's names and a member finds their own row (D96). Only to the run folder and the guild
    folder (the newest, for the local loader and view); the worker stores them for a confirmed job."""
    doc = labels_mod.collect(binding, _prepared(state))
    capped = labels_mod.capped_issue(doc)  # text past the budget is told to the operator, never dropped silently
    if capped is not None and new_issues is not None:
        new_issues.append(capped)
    path = _run_dir(state) / labels_mod.FILE
    artifacts["sheet_labels"] = {"path": str(path), "sha256": _write_json(path, doc)}
    _write_json(_guild_dir(state) / labels_mod.FILE, doc)
    return doc


def _explain_rates(state: PipelineState, definition: dict, binding: dict, new_issues: list[dict], base_cost: dict | None = None):
    """The record layout, with the evidence for each rate group (patterns, then what an earlier run proved again, then the
    model's pointers proved the same way). A relation that held before and no longer holds is an issue, not a quiet
    replacement; a group nothing explains is told to the operator through the usual issue rows."""
    prepared = _prepared(state)
    prior = layout_mod.load_prior(state["work_dir"], state["guild"])
    graph = _graph(state)
    proposal = layout_mod.propose_layout(definition, binding, prepared, guild=state["guild"], game=state["game"], prior=prior, graph=graph)
    cost = None
    if (state.get("model") or "none") != "none" and rate_hypothesis_mod.enabled() and rate_hypothesis_mod.asked_groups(proposal):
        hints, cost, codes = rate_hypothesis_mod.choose(state, proposal, prepared, dict(base_cost or state.get("cost") or {}))
        for kind, code, count in codes:
            new_issues.append(issue_mod.make_issue(kind, "implement", code=code, count=count))
        if hints:
            proposal = layout_mod.propose_layout(definition, binding, prepared, guild=state["guild"], game=state["game"], prior=prior, hints=hints,
                                                 graph=graph)
            adopted = sum(1 for g in (proposal.get("layout") or {}).get("groups") or [] if (g.get("derived") or {}).get("source") == "model_hypothesis")
            proposal["rate_hypothesis"] = {"pointers": len(hints), "adopted": adopted, "dropped": len(hints) - adopted}
            if len(hints) > adopted:
                new_issues.append(issue_mod.make_issue("model_rejected", "implement", code="rate_hypothesis", count=len(hints) - adopted))
    groups = [g for g in (proposal.get("layout") or {}).get("groups") or [] if g["shape"] == "rate_rows"]
    drift = sum(1 for g in groups if (g.get("rate") or {}).get("reason") == "rate_drift")
    open_ = sum(1 for g in groups if not g.get("derived") and (g.get("rate") or {}).get("reason") not in {None, "rate_drift"})
    if drift:
        new_issues.append(issue_mod.make_issue("policy_unresolved", "implement", code="rate_drift", count=drift))
    if open_:
        new_issues.append(issue_mod.make_issue("policy_unresolved", "implement", code="rate_unexplained", count=open_))
    return proposal, new_issues, cost


def _stored_ratio_inputs(state: PipelineState, policy: dict) -> dict:
    """(tab_index, cell) -> stored number for the ratio cells of this policy, read from the calc store."""
    want = {(r["source"]["tab_index"], r["source"]["cell"]) for r in policy.get("ratios") or [] if r.get("source", {}).get("kind") == "input_cell"}
    if not want:
        return {}
    positions = tab_positions(_prepared(state))
    names = {index: name for name, index in positions.items()}
    conn = connect(db_path(state))
    try:
        row = current_definition(conn, state["guild"])
        def_id = int(row["id"])
        out = {}
        for tab_index, cell in want:
            loc = parse_a1(cell)
            got = get_input(conn, def_id, names[tab_index], loc[1], loc[0])
            if got is not None and got["kind"] == "number":
                out[(tab_index, cell)] = float(got["num"])
        return out
    finally:
        conn.close()


def _propose_policy(state: PipelineState, binding: dict, definition: dict, new_issues: list[dict]) -> dict | None:
    """The guild's distribution policy as the sheet has it (proposal), proven equal to what was just stored."""
    prior_path = policy_mod.current_path(state["work_dir"], state["guild"])
    _memo(state)["prior_policy"] = json.loads(prior_path.read_text(encoding="utf-8")) if prior_path.is_file() else None
    policy = policy_mod.extract_policy(definition, binding, _prepared(state), guild=state["guild"], game=state["game"], graph=_graph(state))
    policy["proof"] = policy_mod.prove_default(policy, _stored_ratio_inputs(state, policy))
    bad = policy_mod.policy_reasons(policy)
    if bad:
        raise NodeStop("artifact_rejected", f"distribution_policy:{bad[0]}")
    if not policy["proof"]["pass"]:
        new_issues.append(issue_mod.make_issue("chain_mismatch", "implement", code="policy_proof", count=policy["proof"]["diff"]))
    if policy["unresolved"]:
        new_issues.append(issue_mod.make_issue("policy_unresolved", "implement", code=policy["unresolved"][0]["reason"], count=len(policy["unresolved"])))
    for conflict in policy["text_conflicts"]:
        new_issues.append(
            issue_mod.make_issue(
                "policy_text_conflict", "implement", tab_index=conflict["text_cell"]["tab_index"], cells=[conflict["text_cell"]["cell"]]
            )
        )
    return policy


def _publish_policy(state: PipelineState, policy: dict, artifacts: dict) -> dict:
    """After service inputs were carried over: the policy shows the values the guild runs on (input wins, D91)."""
    stored = _stored_ratio_inputs(state, policy)
    for ratio in policy["ratios"]:
        key = (ratio["source"].get("tab_index"), ratio["source"].get("cell"))
        if ratio.get("adjustable") and key in stored and abs(stored[key] - float(ratio["value"])) > 1e-9:
            ratio["sheet_value"] = ratio["value"]
            ratio["value"], ratio["pct"] = stored[key], round(stored[key] * 100, 6)
    policy["params"] = {
        policy_mod.PARAM_BY_ROLE[r["role"]]: r["value"] for r in policy["ratios"] if r.get("adjustable") and r["role"] in policy_mod.PARAM_BY_ROLE
    } or policy["params"]
    out = _run_dir(state) / "distribution_policy.json"
    current = policy_mod.current_path(state["work_dir"], state["guild"])
    policy_mod.save(current, policy)
    if policy_mod.reapply_lifts(state["work_dir"], state["guild"], _memo(state).get("prior_policy")):
        policy = json.loads(current.read_text(encoding="utf-8"))  # the numbers a person approved lifting are inputs again
    policy_mod.save(out, policy)
    artifacts["distribution_policy"] = {"path": str(out), "sha256": sha256_file(out)}
    return {
        "method": policy["method"],
        "origin": policy["origin"],
        "ratios": len(policy["ratios"]),
        "adjustable": sum(1 for r in policy["ratios"] if r.get("adjustable")),
        "unresolved": len(policy["unresolved"]),
        "text_conflicts": len(policy["text_conflicts"]),
        "proof": bool(policy["proof"].get("pass")),
    }


def _plan_summary(plan: dict, stored: dict | None) -> dict:
    return {
        "before": dict(plan["load"]["before"]),
        "after": dict(plan["load"]["after"]),
        "stored": dict(stored or {}),
        "records": sum(int(rec["cells"]) for rec in plan.get("records") or []),
        "external": len(plan.get("external") or []),
        "proof": bool(plan["proof"]["pass"]),
    }


# 8. judge_result: chain check (stored = engine full recompute) and confirmed binding check.
def judge_result(state: PipelineState) -> dict:
    new_issues = list(state.get("issues") or [])
    try:
        code, text = cmd_verify(state["guild"], db_path(state))
    except CalcRuntimeError as exc:
        raise NodeStop("artifact_rejected", "verify:missing_definition") from exc
    plan = _memo(state).get("plan")
    verify_pass = code == 0 and (plan is None or bool(plan["proof"]["pass"]))
    if code != 0:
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
        for group in bundle_mod.sibling_mismatches(confirmed.get("items") or [], _prepared(state)):
            new_issues.append(
                issue_mod.make_issue("sibling_slot_mismatch", "judge_result", tab_index=group["tabs"][0], count=len(group["tabs"]))
            )
    return {"verify_pass": verify_pass, "confirmed_ok": confirmed_ok, "issues": new_issues}


# 9. handoff: issues file (ingest_issues rows) and run summary.
def dedupe_missing_tab_notice(rows: list[dict]) -> list[dict]:
    """`found` (findings) counts the book's distinct formula cells that point at any missing tab. Once the
    plan has said what it did per missing tab (implement rows), that notice only repeats the same cells."""
    detailed = any(row["kind"] == "missing_tab_ref" and row["code"] != "found" for row in rows)
    if not detailed:
        return rows
    return [row for row in rows if not (row["kind"] == "missing_tab_ref" and row["code"] == "found")]


def handoff(state: PipelineState) -> dict:
    rows = dedupe_missing_tab_notice(list(state.get("issues") or []))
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
        status = "unchanged" if state.get("verify_pass") else "needs_review"
        guide_files, guide = _write_guide(state, status, rows)
        artifacts.update(guide_files)
        return {"artifacts": artifacts, "issues": rows, "status": status, "guide": guide, "decisions": binding_decisions(artifacts)}
    classified = not any(row["kind"] in {"classification_failed", "sibling_slot_mismatch"} for row in rows)  # a person decides first
    confirmed = bool(state.get("confirmed_hash")) and state.get("verify_pass") and state.get("confirmed_ok") and classified
    status = "confirmed" if confirmed else "needs_review"
    guide_files, guide = _write_guide(state, status, rows)
    artifacts.update(guide_files)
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
    return {"artifacts": artifacts, "issues": rows, "status": status, "guide": guide, "decisions": binding_decisions(artifacts)}


def failure_files(state: dict) -> dict:
    """A run that stopped before `handoff` still gets ingest_issues.json and operator_guide.json (status failed),
    so the platform reads one place for every outcome. Skipped when the guild id is not a safe folder name."""
    guild = state.get("guild") or ""
    if not guild or "/" in guild or "\\" in guild or guild in {".", ".."} or len(guild) > 80:
        return {}
    run_dir = Path(state.get("run_dir") or _guild_dir(state) / "runs" / state["run_id"])
    run_dir.mkdir(parents=True, exist_ok=True)
    state = dict(state, run_dir=str(run_dir))
    rows = list(state.get("issues") or [])
    artifacts = dict(state.get("artifacts") or {})
    update: dict = {}
    try:
        out = run_dir / "ingest_issues.json"
        digest = _write_json(out, {"issues": rows, "kind": "ingest_issues", "schema_version": "1"})
        artifacts["ingest_issues"] = {"path": str(out), "sha256": digest}
        guide_files, guide = _write_guide(state, "failed", rows)
        artifacts.update(guide_files)
        update["guide"] = guide
    except NodeStop:
        pass  # the original failure stays the answer; the files are a convenience
    update["decisions"] = binding_decisions(artifacts)
    return {"run_dir": str(run_dir), "artifacts": artifacts, **update}


def _guide_items(state: PipelineState) -> list[dict]:
    artifacts = state.get("artifacts") or {}
    if "confirmed_binding" in artifacts and Path(artifacts["confirmed_binding"]["path"]).is_file():
        return json.loads(Path(artifacts["confirmed_binding"]["path"]).read_text(encoding="utf-8")).get("items") or []
    if state.get("packet_hash"):
        from pipeline.compare import effective_items

        return effective_items(_run_dir(state), packets_dir(state), state["guild"], state["packet_hash"])
    return []


def compact_guide(guide: dict) -> dict:
    """The part of the operator guide the job row carries (ingest_jobs.summary.guide), so the intake panel shows the
    same headline and next steps for a hosted (Postgres) run as for a local run folder. Tenant data like the guide file
    itself (the guild's own tab names in `fix_prompt`), never cell values or member names. Sizes are capped."""
    issues = []
    for row in (guide.get("issues") or [])[:50]:
        issues.append({
            "kind": str(row.get("kind") or ""),
            "tab_index": row.get("tab_index") if isinstance(row.get("tab_index"), int) else None,
            "tab_name": str(row.get("tab_name") or "")[:100] or None,
            "label": str(row.get("label") or "")[:20],
            "fix_prompt": str(row.get("fix_prompt") or "")[:400],
        })
    tabs = []
    for section in guide.get("bundles") or []:
        for tab in section.get("tabs") or []:
            if isinstance(tab.get("tab_index"), int) and len(tabs) < 200:
                tabs.append({"tab_index": tab["tab_index"], "area": str(section.get("area") or "")[:20],
                             "screens": [str(screen)[:60] for screen in (tab.get("screens") or [])[:5]]})
    return {
        "status": str(guide.get("status") or ""),
        "headline": str(guide.get("headline") or "")[:200],
        "next_steps": [str(step)[:200] for step in (guide.get("next_steps") or [])[:10]],
        "issues": issues,
        "tabs": tabs,  # where each tab went (area, GuildOps screens), so an item can open that screen
    }


def _decision_counts(items: list[dict]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for item in items:
        key = str(item.get("decision") or "unresolved")
        counts[key] = counts.get(key, 0) + 1
    return dict(sorted(counts.items()))


def _read_items(artifacts: dict, name: str, field: str) -> list[dict] | None:
    entry = artifacts.get(name) or {}
    path = Path(entry.get("path") or "")
    if not entry.get("path") or not path.is_file():
        return None
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    rows = doc.get(field) if isinstance(doc, dict) else None
    return [row for row in rows if isinstance(row, dict)] if isinstance(rows, list) else None


def binding_decisions(artifacts: dict) -> dict:
    """Where each classification decision stands, so the three files are read in order and not as a conflict:
    `service_binding.json` is the rules/model proposal written by `structure` (before review); `review.json` lists the
    changes the agent review made to it (`human_packet`); the confirmed binding (`implement`) is the proposal with those
    changes applied, and only it reaches the guild. Counts only."""
    proposed = _read_items(artifacts, "service_binding", "items")
    changes = _read_items(artifacts, "review", "changes")
    confirmed = _read_items(artifacts, "confirmed_binding", "items")
    return {
        "proposed": _decision_counts(proposed) if proposed is not None else None,
        "review_changes": len(changes) if changes is not None else None,
        "review_decisions": _decision_counts(changes) if changes is not None else None,
        "confirmed": _decision_counts(confirmed) if confirmed is not None else None,
    }


def _write_guide(state: PipelineState, status: str, rows: list[dict]) -> tuple[dict, dict]:
    """Operator guide (D88): tenant data in the run folder; JSON for the platform, HTML as a preview.
    Returns (artifact entries, compact guide for the job row)."""
    from pipeline import guide as guide_mod

    memo = _memo(state)
    bundles_doc = memo.get("bundles")
    tab_names: dict[int, str] = {}
    if "prepared" in memo:
        tab_names = {index: name for name, index in tab_positions(memo["prepared"]).items()}
    if state.get("reupload") == "unchanged":
        last = history.load_last(state["work_dir"], state["guild"]) or {}
        previous = _guild_dir(state) / "runs" / str(last.get("run_id") or "") / "operator_guide.json"
        if previous.is_file():
            old = json.loads(previous.read_text(encoding="utf-8"))
            guide = dict(old, status=status, headline=guide_mod.HEADLINES["unchanged"], issues=[], next_steps=[])
        else:
            guide = guide_mod.build_guide(guild=state["guild"], status=status, bundles_doc=None, items=[], issues=[], retries={}, tab_names={})
    else:
        power_doc = memo.get("power_doc") or {}
        guide = guide_mod.build_guide(
            guild=state["guild"], status=status, bundles_doc=bundles_doc, items=_guide_items(state),
            issues=rows, retries=state.get("retries") or {}, tab_names=tab_names,
            words={"power_unresolved": power_mod.issue_place(power_doc)[2]},
        )
    bad = guide_mod.guide_reasons(guide)
    if bad:
        raise NodeStop("artifact_rejected", f"operator_guide:{bad[0]}")
    json_path = _run_dir(state) / "operator_guide.json"
    html_path = _run_dir(state) / "operator_guide.html"
    digest = _write_json(json_path, guide)
    html_path.write_text(guide_mod.render_html(guide), encoding="utf-8")
    return {
        "operator_guide": {"path": str(json_path), "sha256": digest},
        "operator_guide_html": {"path": str(html_path), "sha256": sha256_file(html_path)},
    }, compact_guide(guide)


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _calls(cost) -> int:
    try:
        return int((cost or {}).get("calls") or 0)
    except (TypeError, ValueError, AttributeError):
        return 0


def timed(name: str, fn):
    """Wrap a node: time it, count the model calls it made (the change in the running `cost.calls`), turn NodeStop
    into a failed state, never swallow it."""

    def run(state: PipelineState) -> dict:
        started = time.monotonic()
        call_log.set_node(name)  # D64 (057): the model calls of this node carry its name
        log = list(state.get("node_log") or [])
        if state.get("reupload") == "unchanged" and name in SKIP_WHEN_UNCHANGED:
            log.append({"node": name, "ok": True, "seconds": 0.0, "skipped": True, "model_calls": 0})
            return {"node_log": log}
        before = _calls(state.get("cost"))
        try:
            update = fn(state) or {}
        except NodeStop as exc:
            log.append({"node": name, "ok": False, "seconds": round(time.monotonic() - started, 3), "model_calls": 0})
            rows = list(state.get("issues") or [])
            rows.append(issue_mod.make_issue(exc.kind, name, code=exc.code[:80]))
            return {
                "status": "failed",
                "failed_node": name,
                "fail_code": exc.code,
                "issues": rows,
                "node_log": log,
            }
        calls = max(_calls(update["cost"]) - before, 0) if "cost" in update else 0
        log.append({"node": name, "ok": True, "seconds": round(time.monotonic() - started, 3), "model_calls": calls})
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
