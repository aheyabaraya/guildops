"""Print the read paths for one AX node. This command does not call a model."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def _checker():
    spec = importlib.util.spec_from_file_location(
        "ax_agent_check_node_output",
        ROOT / "check_node_output.py",
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def read_paths(node_id: str, application: str) -> list[str] | None:
    checker = _checker()
    if node_id not in checker.ORDER:
        return None
    graph = checker.load_graph()
    if application not in graph.get("applications", []):
        return None
    pack_path = ROOT / "model-context" / "applications" / f"{application}.json"
    prose_path = ROOT / "model-context" / "applications" / f"{application}.md"
    if not pack_path.is_file() or not prose_path.is_file():
        return None
    pack = json.loads(pack_path.read_text(encoding="utf-8"))
    product_rules = pack.get("product_rules")
    if not isinstance(product_rules, str) or not product_rules:
        return None
    paths = [
        product_rules,
        "ax-agent/AGENTS.md",
        "ax-agent/model-context/SHARED.md",
        f"ax-agent/model-context/applications/{application}.md",
        f"ax-agent/model-context/nodes/{node_id}.md",
        f"ax-agent/harness/nodes/{node_id}.schema.json",
    ]
    guild = checker.GUILD
    if any(not (guild / path).is_file() for path in paths):
        return None
    return paths


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(
            "usage: python3 ax-agent/context_for_node.py NODE APPLICATION",
            file=sys.stderr,
        )
        return 2
    paths = read_paths(argv[1], argv[2])
    if paths is None:
        print("unknown node or application", file=sys.stderr)
        return 2
    sys.stdout.write("".join(f"{path}\n" for path in paths))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
