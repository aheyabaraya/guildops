#!/usr/bin/env python3
"""Drive the shipped sheets MCP schema check, including its CLI."""

from __future__ import annotations

import copy
import importlib.util
import json
import subprocess
import sys
import unittest
from pathlib import Path

CHECK_PATH = Path(__file__).resolve().parent / "check_sheets_mcp.py"
ROOT = CHECK_PATH.parents[1]


def load_checker():
    spec = importlib.util.spec_from_file_location("guildops_check_sheets_mcp", CHECK_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {CHECK_PATH}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class SheetsMcpCheckTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = load_checker()

    def test_cli_accepts_ops_tools_and_refuses_posting(self):
        result = subprocess.run(
            [sys.executable, str(CHECK_PATH)],
            cwd=ROOT,
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("decision: ACCEPT", result.stdout)
        self.assertIn("posting: refused", result.stdout)

    def test_posting_tool_in_schema_is_rejected(self):
        schema = json.loads((ROOT / "ax-agent" / "mcp" / "sheets.json").read_text(encoding="utf-8"))
        broken = copy.deepcopy(schema)
        broken["tools"].append({"name": "post_ledger", "description": "no"})
        reasons = self.mod.evaluate(broken)
        self.assertIn("tools_disagree", reasons)
        self.assertIn("posting_tool_present", reasons)


if __name__ == "__main__":
    unittest.main()
