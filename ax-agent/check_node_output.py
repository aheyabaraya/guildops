"""Validate one AX node output and the reusable graph order."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
GUILD = ROOT.parent
GRAPH = ROOT / "graph.yaml"
SCHEMAS = ROOT / "harness" / "nodes"
DEPTH = ROOT / "model-context" / "depth.json"
PACKS = ROOT / "model-context" / "applications"
NODES = ROOT / "model-context" / "nodes"
ORDER = (
    "frame",
    "evidence",
    "findings",
    "options",
    "structure",
    "human_packet",
    "implement",
    "judge_result",
    "handoff",
)


def load_graph(path: Path = GRAPH) -> dict:
    applications = []
    order = []
    work_units = []
    phases = {}
    rule = ""
    section = ""
    lists = {
        "applications": applications,
        "order": order,
        "work_units": work_units,
    }
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].rstrip()
        if not line.strip():
            continue
        if line.startswith("applications:"):
            section = "applications"
            continue
        if line.startswith("order:"):
            section = "order"
            continue
        if line.startswith("work_units:"):
            section = "work_units"
            continue
        if line.startswith("phases:"):
            section = "phases"
            continue
        if line.startswith("rule:"):
            rule = line.split(":", 1)[1].strip()
            section = ""
            continue
        if section in lists and line.strip().startswith("- "):
            lists[section].append(line.strip()[2:].strip())
            continue
        if section == "phases" and ":" in line:
            key, value = line.strip().split(":", 1)
            phases[key.strip()] = value.strip()
    return {
        "applications": applications,
        "order": order,
        "phases": phases,
        "rule": rule,
        "work_units": work_units,
    }


def load_depth(path: Path = DEPTH) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def check_graph(graph: dict | None = None) -> list[str]:
    graph = graph if graph is not None else load_graph()
    reasons = []
    applications = graph.get("applications")
    if not isinstance(applications, list) or not applications:
        reasons.append("application_missing")
    if tuple(graph.get("order") or ()) != ORDER:
        reasons.append("graph_order")
    if graph.get("rule") != "human_packet_before_implement":
        reasons.append("human_packet_required")
    try:
        if graph["order"].index("implement") < graph["order"].index("human_packet"):
            reasons.append("human_packet_required")
    except (ValueError, KeyError, AttributeError):
        reasons.append("human_packet_required")
    phases = graph.get("phases") or {}
    expected = {
        "frame": "analyze",
        "evidence": "analyze",
        "findings": "analyze",
        "options": "design",
        "structure": "design",
        "human_packet": "design",
        "implement": "build",
        "judge_result": "build",
        "handoff": "build",
    }
    if phases != expected:
        reasons.append("graph_order")
    return list(dict.fromkeys(reasons))


def check_prose_headings(text: str, headings: list[str] | None = None) -> list[str]:
    if headings is None:
        headings = list(load_depth().get("headings") or [])
    lines = text.splitlines()
    positions = []
    for heading in headings:
        found = None
        for index, line in enumerate(lines):
            if line.strip() == heading:
                found = index
                break
        if found is None:
            return ["context_heading"]
        positions.append(found)
    for index in range(len(positions) - 1):
        if positions[index] >= positions[index + 1]:
            return ["context_heading"]
    return []


def _walk_strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _walk_strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _walk_strings(item)


def _walk_keys(value):
    if isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from _walk_keys(item)
    elif isinstance(value, list):
        for item in value:
            yield from _walk_keys(item)


def _type_ok(value, schema: dict) -> bool:
    kind = schema.get("type")
    if kind == "object":
        return isinstance(value, dict)
    if kind == "string":
        return isinstance(value, str)
    if kind == "array":
        return isinstance(value, list)
    if kind == "boolean":
        return isinstance(value, bool)
    if kind == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    return True


def _validate(value, schema: dict, path: str, reasons: list[str]) -> None:
    if not _type_ok(value, schema):
        reasons.append(f"type:{path or 'root'}")
        return
    if "const" in schema and value != schema["const"]:
        reasons.append(f"const:{path}")
    if "enum" in schema and value not in schema["enum"]:
        reasons.append(f"enum:{path or 'value'}")
    if schema.get("type") == "string" and isinstance(value, str):
        if len(value) < schema.get("minLength", 0):
            reasons.append(f"minLength:{path}")
    if schema.get("type") == "array" and isinstance(value, list):
        if len(value) < schema.get("minItems", 0):
            reasons.append(f"minItems:{path}")
        item_schema = schema.get("items")
        if item_schema:
            for index, item in enumerate(value):
                _validate(item, item_schema, f"{path}[{index}]", reasons)
    if schema.get("type") == "object" and isinstance(value, dict):
        for key in schema.get("required", []):
            if key not in value:
                reasons.append(f"missing:{key}")
        props = schema.get("properties", {})
        if schema.get("additionalProperties") is False:
            for key in value:
                if key not in props:
                    reasons.append(f"additional:{key}")
        for key, item in value.items():
            if key in props:
                _validate(item, props[key], key, reasons)


def _load_pack(application: str) -> dict | None:
    path = PACKS / f"{application}.json"
    if not path.is_file():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else None


def _load_pack_prose(application: str) -> str:
    path = PACKS / f"{application}.md"
    if not path.is_file():
        return ""
    return path.read_text(encoding="utf-8")


def _heading_exists(markdown: str, title: str) -> bool:
    target = title.strip()
    if not target:
        return False
    for line in markdown.splitlines():
        stripped = line.strip()
        if not stripped.startswith("#"):
            continue
        if stripped.lstrip("#").strip() == target:
            return True
    return False


def _repo_reason(path: str, prefixes: list[str], *, must_exist: bool) -> str | None:
    if not isinstance(path, str) or not path.strip():
        return "source_missing"
    if path.startswith("/") or path.startswith("~") or path.startswith("\\"):
        return "source_missing"
    parts = path.replace("\\", "/").split("/")
    if any(part == ".." for part in parts):
        return "source_missing"
    if not any(path.startswith(prefix) for prefix in prefixes):
        return "source_missing"
    guild = GUILD.resolve()
    candidate = (guild / path).resolve()
    try:
        candidate.relative_to(guild)
    except ValueError:
        return "source_missing"
    if must_exist and not candidate.is_file():
        return "source_missing"
    return None


def _prior_ok(prior: str, node_id: str, order: list[str]) -> bool:
    if node_id not in order or prior not in order:
        return False
    return order.index(prior) < order.index(node_id)


def _judgment_keys(depth: dict) -> tuple[str, ...]:
    keys = depth.get("judgment_keys") or []
    return tuple(keys)


def _field_text(value) -> str | None:
    if not isinstance(value, dict):
        return None
    text = value.get("text")
    if not isinstance(text, str) or not text.strip():
        return None
    return text


def _evidence_ids(value) -> list[str] | None:
    if not isinstance(value, dict):
        return None
    ids = value.get("evidence_ids")
    if not isinstance(ids, list) or not ids:
        return None
    if any(not isinstance(item, str) or not item for item in ids):
        return None
    return ids


FORBIDDEN_ARTIFACT_KEYS = {
    "value",
    "values",
    "formula",
    "formula_text",
    "text",
    "amount",
    "nickname",
    "cells",
}
FIDELITY_FORBIDDEN_KEYS = FORBIDDEN_ARTIFACT_KEYS | {"cached", "computed"}
CALC_FORBIDDEN_KEYS = {
    "value",
    "values",
    "formula",
    "formula_text",
    "text",
    "amount",
    "nickname",
    "cells_values",
    "cached",
    "computed",
    "literal",
}
R1C1_STRING_RE = re.compile(r'"([^"]*)"')
MASKED_LITERAL = "…"
COUNT_MAP_KEYS = {"functions", "error_cells", "unsupported_reasons", "mismatch_by_function", "coverage"}
CELL_ADDR_RE = re.compile(r"^[A-Z]{1,3}[0-9]{1,7}$")
STATUS_COUNT_KEYS = ("match", "mismatch", "unsupported", "uncomparable", "display_only", "spill_of")


def _check_count_maps(value, reasons: list[str], parent_key: str = "") -> None:
    if isinstance(value, dict):
        if parent_key in COUNT_MAP_KEYS:
            for key, item in value.items():
                if not isinstance(key, str) or not key:
                    reasons.append(f"count:{parent_key}")
                if not isinstance(item, int) or isinstance(item, bool) or item < 0:
                    reasons.append(f"count:{parent_key}")
            return
        for key, item in value.items():
            if isinstance(item, int) and not isinstance(item, bool) and item < 0:
                reasons.append(f"count:{key}")
            _check_count_maps(item, reasons, key)
    elif isinstance(value, list):
        for item in value:
            _check_count_maps(item, reasons, parent_key)


def _check_placement(value, reasons: list[str]) -> None:
    if isinstance(value, dict):
        placement = value.get("placement")
        if "placement" in value and placement is not None:
            if not isinstance(placement, dict):
                reasons.append("type:placement")
            else:
                extra = [key for key in placement if key not in {"cluster", "destination"}]
                if extra:
                    reasons.append("additional:placement")
                for key in ("cluster", "destination"):
                    item = placement.get(key)
                    if not isinstance(item, str) or not item:
                        reasons.append(f"type:placement.{key}")
        for item in value.values():
            _check_placement(item, reasons)
    elif isinstance(value, list):
        for item in value:
            _check_placement(item, reasons)


def _check_mismatch_cells(value, reasons: list[str]) -> None:
    if isinstance(value, dict):
        cells = value.get("mismatch_cells")
        if "mismatch_cells" in value:
            if not isinstance(cells, list):
                reasons.append("mismatch_cells")
            else:
                for item in cells:
                    if not isinstance(item, str) or not CELL_ADDR_RE.match(item):
                        reasons.append("mismatch_cells")
                        break
        for item in value.values():
            _check_mismatch_cells(item, reasons)
    elif isinstance(value, list):
        for item in value:
            _check_mismatch_cells(item, reasons)


def _check_by_function(value, reasons: list[str]) -> None:
    if isinstance(value, dict):
        by_function = value.get("by_function")
        if isinstance(by_function, dict):
            for fn, counts in by_function.items():
                if not isinstance(fn, str) or not fn:
                    reasons.append("count:by_function")
                if not isinstance(counts, dict):
                    reasons.append("count:by_function")
                    continue
                for status, count in counts.items():
                    if status not in STATUS_COUNT_KEYS:
                        reasons.append("count:by_function")
                    if not isinstance(count, int) or isinstance(count, bool) or count < 0:
                        reasons.append("count:by_function")
        for item in value.values():
            if item is by_function:
                continue
            _check_by_function(item, reasons)
    elif isinstance(value, list):
        for item in value:
            _check_by_function(item, reasons)


def _check_r1c1_masked(value, reasons: list[str]) -> None:
    if isinstance(value, dict):
        r1c1 = value.get("r1c1")
        if isinstance(r1c1, str):
            for match in R1C1_STRING_RE.finditer(r1c1):
                if match.group(1) != MASKED_LITERAL:
                    reasons.append("unmasked_literal")
                    break
        for item in value.values():
            if item is r1c1:
                continue
            _check_r1c1_masked(item, reasons)
    elif isinstance(value, list):
        for item in value:
            _check_r1c1_masked(item, reasons)


def check_artifact(kind: str, doc: dict) -> list[str]:
    if kind not in {"sheet_inventory", "fidelity_report", "calc_definition"}:
        return ["unknown_artifact"]
    path = SCHEMAS / f"{kind}.schema.json"
    schema = json.loads(path.read_text(encoding="utf-8"))
    reasons: list[str] = []
    if not isinstance(doc, dict):
        return ["type:root"]
    _validate(doc, schema, "", reasons)
    if kind == "calc_definition":
        forbidden = CALC_FORBIDDEN_KEYS
    elif kind == "fidelity_report":
        forbidden = FIDELITY_FORBIDDEN_KEYS
    else:
        forbidden = FORBIDDEN_ARTIFACT_KEYS
    for key in _walk_keys(doc):
        if key in forbidden:
            reasons.append(f"forbidden_key:{key}")
    _check_count_maps(doc, reasons)
    if kind in {"sheet_inventory", "calc_definition"}:
        _check_placement(doc, reasons)
    if kind == "fidelity_report":
        _check_mismatch_cells(doc, reasons)
        _check_by_function(doc, reasons)
    if kind == "calc_definition":
        _check_r1c1_masked(doc, reasons)
    return list(dict.fromkeys(reasons))


def evaluate(payload: dict, schema: dict | None = None, graph: dict | None = None) -> list[str]:
    graph = graph if graph is not None else load_graph()
    depth = load_depth()
    reasons = check_graph(graph)
    if not isinstance(payload, dict):
        return reasons + ["missing_judgment"]
    node_id = payload.get("node_id")
    order = list(graph.get("order") or ORDER)
    if node_id not in ORDER:
        return reasons + ["missing_judgment"]
    prose_path = NODES / f"{node_id}.md"
    if prose_path.is_file():
        reasons.extend(check_prose_headings(prose_path.read_text(encoding="utf-8"), list(depth.get("headings") or [])))
    else:
        reasons.append("context_heading")
    if schema is None:
        schema = json.loads((SCHEMAS / f"{node_id}.schema.json").read_text(encoding="utf-8"))
    _validate(payload, schema, "", reasons)
    applications = graph.get("applications") or []
    application = payload.get("application")
    if application not in applications:
        reasons.append("application_unknown")
    pack = _load_pack(application) if isinstance(application, str) else None
    if pack is not None and pack.get("id") != application:
        reasons.append("application_unknown")
    prefixes = list(pack.get("evidence_repo_prefixes") or []) if pack else []
    pack_prose = _load_pack_prose(application) if isinstance(application, str) else ""

    link = payload.get("purpose_link")
    if not isinstance(link, dict) or any(key not in link for key in ("harm", "ax_goal", "evidence_ids")):
        reasons.append("purpose_unlinked")
    elif not isinstance(link.get("harm"), str) or not link.get("harm").strip():
        reasons.append("purpose_unlinked")
    elif not isinstance(link.get("ax_goal"), str) or not link.get("ax_goal").strip():
        reasons.append("purpose_unlinked")
    elif not isinstance(link.get("evidence_ids"), list) or not link.get("evidence_ids"):
        reasons.append("purpose_unlinked")

    judgment_keys = _judgment_keys(depth)
    judgment = payload.get("ai_judgment")
    judgment_ok = isinstance(judgment, dict)
    texts = []
    if judgment_ok:
        for key in judgment_keys:
            value = judgment.get(key)
            text = _field_text(value)
            ids = _evidence_ids(value)
            if text is None or ids is None:
                judgment_ok = False
            else:
                texts.append(text)
    if not judgment_ok:
        reasons.append("missing_judgment")
    elif len(texts) == len(judgment_keys) and len(set(texts)) == 1:
        reasons.append("duplicate_judgment")

    minimum = int((depth.get("evidence_minimum") or {}).get(node_id, 1))
    evidence = payload.get("evidence")
    if (
        not isinstance(evidence, list)
        or len(evidence) < minimum
        or any(not item for item in evidence)
    ):
        reasons.append("missing_evidence")
    if isinstance(evidence, str) or (
        isinstance(evidence, list) and any(isinstance(item, str) for item in evidence)
    ):
        reasons.append("shallow_evidence")
    known_ids = set()
    sources = []
    if isinstance(evidence, list):
        for item in evidence:
            if isinstance(item, str):
                continue
            if not isinstance(item, dict):
                reasons.append("shallow_evidence")
                continue
            item_id = item.get("id")
            if isinstance(item_id, str) and item_id:
                known_ids.add(item_id)
            source = item.get("source")
            if not isinstance(source, str):
                reasons.append("shallow_evidence")
                continue
            sources.append(source)
            matched = next(
                (prefix for prefix in depth.get("source_prefixes") or [] if source.startswith(prefix)),
                "",
            )
            if matched == "repo:":
                reason = _repo_reason(source[len("repo:") :], prefixes, must_exist=True)
                if reason:
                    reasons.append(reason)
            elif matched == "command:":
                if not source[len("command:") :].strip():
                    reasons.append("shallow_evidence")
            elif matched == "prior-node:":
                prior = source[len("prior-node:") :]
                if not _prior_ok(prior, node_id, order):
                    reasons.append("prior_node")
            elif matched == "application:":
                title = source[len("application:") :]
                if not _heading_exists(pack_prose, title):
                    reasons.append("source_missing")
            else:
                reasons.append("shallow_evidence")
    if node_id == "evidence":
        if len(set(sources)) < 2:
            reasons.append("shallow_evidence")

    def _refs(ids) -> None:
        if not isinstance(ids, list):
            return
        for item in ids:
            if not isinstance(item, str) or item not in known_ids:
                reasons.append("evidence_ref")
                return

    if isinstance(link, dict):
        _refs(link.get("evidence_ids"))
    if isinstance(judgment, dict):
        for key in judgment_keys:
            value = judgment.get(key)
            if isinstance(value, dict):
                _refs(value.get("evidence_ids"))

    unresolved = payload.get("unresolved")
    if isinstance(unresolved, list) and len(unresolved) == 0:
        note = payload.get("unresolved_note")
        if not isinstance(note, str) or not note.strip():
            reasons.append("missing:unresolved_note")

    forbidden = set(depth.get("forbidden_status") or [])
    if payload.get("status") in forbidden or any(item in forbidden for item in _walk_strings(payload)):
        reasons.append("approved_amount")

    if node_id == "findings":
        banned = set(depth.get("findings_forbidden_keys") or [])
        for key in _walk_keys(payload):
            if key in banned:
                reasons.append(f"additional:{key}")

    if node_id == "options":
        options = payload.get("options")
        ids = []
        if isinstance(options, list):
            for item in options:
                if isinstance(item, dict) and isinstance(item.get("id"), str) and item.get("id"):
                    ids.append(item["id"])
        recommendation = judgment.get("recommendation") if isinstance(judgment, dict) else None
        text = recommendation.get("text") if isinstance(recommendation, dict) else ""
        if not isinstance(text, str) or not any(item and item in text for item in ids):
            reasons.append("option_choice")

    if node_id == "structure":
        allowed = pack.get("structure_amount_effect") if pack else None
        if payload.get("amount_effect") != allowed:
            reasons.append("amount_effect")

    if node_id == "human_packet":
        if payload.get("asks_human_to_lock") is True and payload.get("status") != "needs_human":
            reasons.append("lock_needs_human")

    if node_id == "implement":
        touched = payload.get("files_touched")
        if isinstance(touched, list):
            for item in touched:
                if _repo_reason(item, prefixes, must_exist=False):
                    reasons.append("source_missing")
                    break

    if node_id == "judge_result":
        exit_status = payload.get("exit_status")
        if isinstance(exit_status, int) and not isinstance(exit_status, bool) and exit_status != 0:
            if payload.get("purpose_met") is not False or payload.get("status") != "rejected":
                reasons.append("test_result_mismatch")

    return list(dict.fromkeys(reasons))


def main(argv: list[str]) -> int:
    if len(argv) >= 2 and argv[1] == "--artifact":
        if len(argv) != 4:
            print(
                "usage: python3 ax-agent/check_node_output.py --artifact KIND FILE.json",
                file=sys.stderr,
            )
            return 2
        payload = json.loads(Path(argv[3]).read_text(encoding="utf-8"))
        reasons = check_artifact(argv[2], payload)
    elif len(argv) != 2:
        print("usage: python3 ax-agent/check_node_output.py OUTPUT.json", file=sys.stderr)
        return 2
    else:
        payload = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
        reasons = evaluate(payload)
    if reasons:
        print("REJECT")
        for reason in reasons:
            print(reason)
        return 1
    print("ACCEPT")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
