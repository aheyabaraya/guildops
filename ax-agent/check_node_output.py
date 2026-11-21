"""Validate one AX node output and the reusable graph order."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
GRAPH = ROOT / "graph.yaml"
SCHEMAS = ROOT / "harness" / "nodes"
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
JUDGMENT = ("risk", "efficiency", "maintainability", "extensibility", "recommendation")
FORBIDDEN = {"approved", "posted", "locked"}


def load_graph(path: Path = GRAPH) -> dict:
    applications = []
    order = []
    phases = {}
    rule = ""
    section = ""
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
        if line.startswith("phases:"):
            section = "phases"
            continue
        if line.startswith("rule:"):
            rule = line.split(":", 1)[1].strip()
            section = ""
            continue
        if section in {"applications", "order"} and line.strip().startswith("- "):
            item = line.strip()[2:].strip()
            (applications if section == "applications" else order).append(item)
            continue
        if section == "phases" and ":" in line:
            key, value = line.strip().split(":", 1)
            phases[key.strip()] = value.strip()
    return {"applications": applications, "order": order, "phases": phases, "rule": rule}


def check_graph(graph: dict | None = None) -> list[str]:
    graph = graph if graph is not None else load_graph()
    reasons = []
    if graph.get("applications") != ["guildops-service"]:
        reasons.append("application_missing")
    if tuple(graph.get("order") or ()) != ORDER:
        reasons.append("graph_order")
    if graph.get("rule") != "human_packet_before_implement":
        reasons.append("human_packet_required")
    try:
        if graph["order"].index("implement") < graph["order"].index("human_packet"):
            reasons.append("human_packet_required")
    except (ValueError, KeyError):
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


def _walk_strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _walk_strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _walk_strings(item)


def _type_ok(value, schema: dict) -> bool:
    kind = schema.get("type")
    if kind == "object":
        return isinstance(value, dict)
    if kind == "string":
        return isinstance(value, str)
    if kind == "array":
        return isinstance(value, list)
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


def evaluate(payload: dict, schema: dict | None = None, graph: dict | None = None) -> list[str]:
    reasons = check_graph(graph)
    if not isinstance(payload, dict):
        return reasons + ["missing_judgment"]
    node_id = payload.get("node_id")
    if schema is None:
        if node_id not in ORDER:
            return reasons + ["missing_judgment"]
        schema = json.loads((SCHEMAS / f"{node_id}.schema.json").read_text(encoding="utf-8"))
    _validate(payload, schema, "", reasons)
    judgment = payload.get("ai_judgment")
    if not isinstance(judgment, dict) or any(not judgment.get(key) for key in JUDGMENT):
        reasons.append("missing_judgment")
    evidence = payload.get("evidence")
    if not isinstance(evidence, list) or not evidence or any(not item for item in evidence):
        reasons.append("missing_evidence")
    if payload.get("status") in FORBIDDEN or any(item in FORBIDDEN for item in _walk_strings(payload)):
        reasons.append("approved_amount")
    return list(dict.fromkeys(reasons))


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: python3 ax-agent/check_node_output.py OUTPUT.json", file=sys.stderr)
        return 2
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
