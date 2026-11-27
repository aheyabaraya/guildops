#!/usr/bin/env python3
"""Fail-closed check for the GuildOps sheets MCP schema.

Accepts the four ops tools. Rejects amount posting tools. This process
does not call Google APIs or put tokens in the repository.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "ax-agent" / "mcp" / "sheets.json"
REQUIRED_TOOLS = ("connect_sheet", "pull_sheet", "record_participation", "record_sale")
FORBIDDEN_MARKERS = ("post_ledger", "post_amount", "write_bank_total", "merge_identity", "post_settlement")


def load_schema(path: Path = SCHEMA_PATH) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def evaluate(schema: dict) -> list[str]:
    reasons: list[str] = []
    tools = schema.get("tools")
    if not isinstance(tools, list):
        return ["schema_unreadable"]
    names = [tool.get("name") for tool in tools if isinstance(tool, dict)]
    if tuple(names) != REQUIRED_TOOLS:
        reasons.append("tools_disagree")
    forbidden = schema.get("forbidden_tools")
    if not isinstance(forbidden, list) or not forbidden:
        reasons.append("forbidden_tools_missing")
    joined = " ".join(str(name) for name in names)
    for marker in FORBIDDEN_MARKERS:
        if marker in joined:
            reasons.append("posting_tool_present")
            break
        if isinstance(forbidden, list) and marker in forbidden:
            continue
    if "post_ledger" not in (forbidden or []):
        reasons.append("posting_not_forbidden")
    if schema.get("name") != "guildops-sheets":
        reasons.append("schema_name_mismatch")
    return reasons


def render(reasons: list[str]) -> str:
    decision = "ACCEPT" if not reasons else "REJECT"
    lines = [
        "guildops-sheets-mcp-check",
        f"decision: {decision}",
        "posting: refused",
        "reasons: " + (",".join(reasons) if reasons else "none"),
        "suite: PASS" if decision == "ACCEPT" else "suite: FAIL",
    ]
    return "\n".join(lines) + "\n"


def main() -> int:
    try:
        schema = load_schema()
    except (OSError, json.JSONDecodeError):
        sys.stdout.write("guildops-sheets-mcp-check\nsuite: FAIL\nreasons: schema_unreadable\n")
        return 1
    reasons = evaluate(schema)
    sys.stdout.write(render(reasons))
    return 0 if not reasons else 1


if __name__ == "__main__":
    sys.exit(main())
