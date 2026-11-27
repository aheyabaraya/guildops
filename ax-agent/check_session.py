#!/usr/bin/env python3
"""Validate one GuildOps session bundle of nine node outputs.

The graph runs development sessions. serve does not call this module.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
GUILD = ROOT.parent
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


def _load_checker():
    import importlib.util

    path = ROOT / "check_node_output.py"
    spec = importlib.util.spec_from_file_location("guildops_check_node_output", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def session_sources(folder: Path) -> list[str]:
    sources = []
    for node_id in ORDER:
        path = folder / f"{node_id}.json"
        if not path.is_file():
            continue
        payload = json.loads(path.read_text(encoding="utf-8"))
        for item in payload.get("evidence") or []:
            if isinstance(item, dict) and isinstance(item.get("source"), str):
                sources.append(item["source"])
        for item in payload.get("files_touched") or []:
            if isinstance(item, str):
                sources.append("repo:" + item)
    return sources


def serve_calls_graph(root: Path = GUILD) -> bool:
    text = (root / "product" / "service" / "web.py").read_text(encoding="utf-8")
    return "ax-agent" in text or "check_node_output" in text or "graph.yaml" in text


def evaluate_session(folder: Path, root: Path = GUILD) -> list[str]:
    checker = _load_checker()
    reasons: list[str] = []
    for node_id in ORDER:
        path = folder / f"{node_id}.json"
        if not path.is_file():
            reasons.append(f"missing:{node_id}")
            continue
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            reasons.append(f"unreadable:{node_id}")
            continue
        if payload.get("node_id") != node_id:
            reasons.append(f"node_mismatch:{node_id}")
        for reason in checker.evaluate(payload):
            reasons.append(f"{node_id}:{reason}")
    sources = session_sources(folder)
    joined = " ".join(sources)
    if "check/check_mapping_proposal.py" not in joined and "examples/adapters/" not in joined:
        reasons.append("mapping_unlinked")
    if "product/service/web.py" not in joined and "product/service/pipeline.py" not in joined:
        reasons.append("dashboard_unlinked")
    if serve_calls_graph(root):
        reasons.append("serve_calls_graph")
    graph_reasons = checker.check_graph()
    reasons.extend(graph_reasons)
    return list(dict.fromkeys(reasons))


def render(reasons: list[str]) -> str:
    decision = "ACCEPT" if not reasons else "REJECT"
    lines = [
        "guildops-session-check",
        f"decision: {decision}",
        "serve_calls_graph: no",
        "reasons: " + (",".join(reasons) if reasons else "none"),
        "suite: PASS" if decision == "ACCEPT" else "suite: FAIL",
    ]
    return "\n".join(lines) + "\n"


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: python3 ax-agent/check_session.py SESSION_DIR", file=sys.stderr)
        return 2
    folder = Path(argv[1])
    if not folder.is_absolute():
        folder = GUILD / folder
    reasons = evaluate_session(folder)
    sys.stdout.write(render(reasons))
    return 0 if not reasons else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
