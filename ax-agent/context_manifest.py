"""Manifest of the model context a work server reads (the files to ship when it moves to Modal).

Five model units go through the graph: `feature_split` (node structure), `agent_review` (node
human_packet), `missing_tab` (node findings), `rate_hypothesis` and `power_column` (node implement). For each, the rendered context header
(`context_for_node.render_context`) is what the model gets; the manifest lists its files with
sha256 and the header's `context_hash`. The product feature tree (`ax-agent/feature-context`) is a
different tree and never appears here.

  python3 ax-agent/context_manifest.py            print the manifest
  python3 ax-agent/context_manifest.py --write    write ax-agent/jobserver/context_manifest.json
  python3 ax-agent/context_manifest.py --check    exit 1 if the committed file differs

No names, no values: file paths and hashes only.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent
MANIFEST = ROOT / "jobserver" / "context_manifest.json"
APPLICATION = "guildops-service"
FORBIDDEN_TREE = "ax-agent/feature-context/"
# Code that must run beside the packs: it renders them and gates the prompt.
RUNTIME_FILES = (
    "ax-agent/context_for_node.py",
    "ax-agent/check_node_output.py",
    "ax-agent/graph.yaml",
    "ax-agent/pipeline/prompt_guard.py",
)


def _context_for_node():
    spec = importlib.util.spec_from_file_location("ax_agent_context_for_node_manifest", ROOT / "context_for_node.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(repo: Path = REPO) -> dict:
    ctx = _context_for_node()
    graph = ctx._checker().load_graph()
    nodes = graph.get("work_unit_nodes") or {}
    units = []
    for unit in sorted(nodes):
        node = nodes[unit]
        paths = ctx.render_paths(node, APPLICATION, unit)
        if paths is None:
            raise ValueError(f"no pack for {node}/{unit}")
        _text, digest = ctx.render_context(node, APPLICATION, unit)
        units.append({
            "work_unit": unit,
            "node": node,
            "context_hash": digest,
            "files": [{"path": rel, "sha256": _sha(repo / rel), "bytes": (repo / rel).stat().st_size} for rel in paths],
            "output_schema": f"ax-agent/model-output/{unit}.schema.json",
        })
    files = sorted({row["path"] for unit in units for row in unit["files"]})
    return {
        "kind": "model_context_manifest",
        "schema_version": "1",
        "application": APPLICATION,
        "units": units,
        "files": [{"path": rel, "sha256": _sha(repo / rel)} for rel in files],
        "runtime_files": [{"path": rel, "sha256": _sha(repo / rel)} for rel in RUNTIME_FILES],
    }


def problems(doc: dict) -> list[str]:
    """Shape rules the manifest must keep, independent of the committed copy."""
    bad = []
    seen = set()
    for unit in doc.get("units") or []:
        for row in unit["files"]:
            seen.add(row["path"])
            if row["path"].startswith(FORBIDDEN_TREE):
                bad.append(f"feature_tree:{row['path']}")
        if not unit.get("context_hash"):
            bad.append(f"no_hash:{unit['work_unit']}")
        schemas = [row["path"] for row in unit["files"] if row["path"].endswith(".schema.json") and "/model-output/" in row["path"]]
        if schemas != [unit["output_schema"]]:
            bad.append(f"schema_not_in_pack:{unit['work_unit']}")
    if {row["path"] for row in doc.get("files") or []} != seen:
        bad.append("files_not_union_of_units")
    return bad


def render(doc: dict) -> str:
    return json.dumps(doc, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="context_manifest.py")
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv[1:])
    doc = build()
    bad = problems(doc)
    if bad:
        sys.stderr.write("REJECT " + " ".join(bad) + "\n")
        return 1
    text = render(doc)
    if args.write:
        MANIFEST.write_text(text, encoding="utf-8")
        sys.stdout.write(f"wrote {MANIFEST.relative_to(REPO)}\n")
        return 0
    if args.check:
        if not MANIFEST.is_file() or MANIFEST.read_text(encoding="utf-8") != text:
            sys.stderr.write("REJECT stale context_manifest.json (run --write)\n")
            return 1
        sys.stdout.write("ACCEPT\n")
        return 0
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
