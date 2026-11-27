"""Print the read paths for one AX node. This command does not call a model."""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent


def _checker():
    spec = importlib.util.spec_from_file_location(
        "ax_agent_check_node_output",
        ROOT / "check_node_output.py",
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def work_unit_belongs_to_node(node_id: str, work_unit: str) -> bool:
    graph = _checker().load_graph()
    if work_unit not in (graph.get("work_units") or []):
        return False
    mapping = graph.get("work_unit_nodes") or {}
    return mapping.get(work_unit) == node_id


def read_paths(
    node_id: str, application: str, work_unit: str | None = None
) -> list[str] | None:
    checker = _checker()
    if node_id not in checker.ORDER:
        return None
    graph = checker.load_graph()
    if application not in graph.get("applications", []):
        return None
    if work_unit is not None and not work_unit_belongs_to_node(node_id, work_unit):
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
    if work_unit is not None:
        paths.extend(
            [
                f"ax-agent/model-context/work_units/{work_unit}.md",
                f"ax-agent/model-output/{work_unit}.schema.json",
            ]
        )
    guild = checker.GUILD
    if any(not (guild / path).is_file() for path in paths):
        return None
    return paths


def render_paths(node_id: str, application: str, work_unit: str) -> list[str] | None:
    checker = _checker()
    if node_id not in checker.ORDER:
        return None
    graph = checker.load_graph()
    if application not in graph.get("applications", []):
        return None
    if not work_unit_belongs_to_node(node_id, work_unit):
        return None
    paths = [
        "ax-agent/model-context/SHARED.md",
        f"ax-agent/model-context/applications/{application}.md",
        f"ax-agent/model-context/nodes/{node_id}.md",
        f"ax-agent/model-context/work_units/{work_unit}.md",
        f"ax-agent/model-output/{work_unit}.schema.json",
    ]
    guild = checker.GUILD
    if any(not (guild / path).is_file() for path in paths):
        return None
    return paths


def render_context(node: str, application: str, work_unit: str) -> tuple[str, str]:
    paths = render_paths(node, application, work_unit)
    if paths is None:
        raise ValueError("unknown node, application, or work unit")
    chunks = []
    for rel in paths:
        content = (REPO / rel).read_text(encoding="utf-8")
        if not content.endswith("\n"):
            content += "\n"
        chunks.append(f"### {rel}\n{content}")
    body = "\n".join(chunks).rstrip("\n") + "\n"
    digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
    text = f"{body}context_hash: {digest}\n"
    return text, digest


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="context_for_node.py",
        description="Print read paths or the rendered model header for one AX node.",
    )
    parser.add_argument("node")
    parser.add_argument("application")
    parser.add_argument("--work-unit", dest="work_unit", default=None)
    parser.add_argument("--render", action="store_true")
    try:
        args = parser.parse_args(argv[1:])
    except SystemExit as exc:
        code = exc.code
        if code is None:
            return 2
        return int(code)
    if args.render and not args.work_unit:
        print("work unit required for --render", file=sys.stderr)
        return 2
    if args.work_unit and not work_unit_belongs_to_node(args.node, args.work_unit):
        print("work unit does not belong to node", file=sys.stderr)
        return 2
    if args.render:
        try:
            text, _digest = render_context(args.node, args.application, args.work_unit)
        except ValueError:
            print("unknown node or application", file=sys.stderr)
            return 2
        sys.stdout.write(text)
        return 0
    paths = read_paths(args.node, args.application, args.work_unit)
    if paths is None:
        print("unknown node or application", file=sys.stderr)
        return 2
    sys.stdout.write("".join(f"{path}\n" for path in paths))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
