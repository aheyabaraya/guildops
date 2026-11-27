#!/usr/bin/env python3
"""Drive check/docgen.py. Bad flows, missing tree notes and stale files must fail."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

CHECK = Path(__file__).resolve().parent / "docgen.py"
ROOT = CHECK.parents[1]


def load():
    spec = importlib.util.spec_from_file_location("guildops_docgen", CHECK)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class DocgenTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = load()
        cls.query = cls.mod.face_query()
        cls.routes = cls.mod.scan_routes()

    def _flow(self, step):
        return {"flows": [{"id": "x", "title": "x", "steps": [step]}]}

    def test_shipped_docs_are_current(self):
        result = subprocess.run([sys.executable, str(CHECK), "--check"], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_flow_with_unknown_route_fails(self):
        errors = self.mod.validate_flows(
            self._flow({"actor": "operator", "call": {"route": "/g/[guild]/nope"}, "label": "x"}), self.query, self.routes
        )
        self.assertTrue(any("unknown route" in e for e in errors))

    def test_flow_with_unknown_action_fails(self):
        errors = self.mod.validate_flows(
            self._flow({"actor": "operator", "call": {"route": "/g/[guild]/roster", "action": "delete_all"}, "label": "x"}),
            self.query,
            self.routes,
        )
        self.assertTrue(any("no action" in e for e in errors))

    def test_flow_with_wrong_role_for_action_fails(self):
        errors = self.mod.validate_flows(
            self._flow({"actor": "member", "call": {"route": "/g/[guild]/withdrawals", "action": "process"}, "label": "x"}),
            self.query,
            self.routes,
        )
        self.assertTrue(any("cannot run" in e for e in errors))

    def test_flow_with_area_the_role_cannot_open_fails(self):
        errors = self.mod.validate_flows(
            self._flow({"actor": "member", "screen": {"area": "tasks"}, "label": "x"}), self.query, self.routes
        )
        self.assertTrue(any("cannot open area" in e for e in errors))

    def test_flow_with_wrong_method_fails(self):
        errors = self.mod.validate_flows(
            self._flow({"actor": "member", "call": {"route": "/invite/[token]"}, "label": "x"}), self.query, self.routes
        )
        self.assertTrue(any("has no POST" in e for e in errors))

    def test_tree_note_missing_and_stale_fail(self):
        counts = {"face": 3, "face/lib": 2, "newdir": 1}
        errors = self.mod.validate_tree(counts, {"face": "a", "face/lib": "b", "gone": "c"})
        self.assertIn("tree note missing: newdir", errors)
        self.assertIn("tree note for missing folder: gone", errors)

    def test_route_scan_reads_action_roles(self):
        by_path = {r["path"]: r for r in self.routes}
        withdrawals = by_path["/g/[guild]/withdrawals"]["actions"]
        self.assertEqual(withdrawals["process"], ["operator"])
        self.assertEqual(withdrawals["confirm"], ["approver"])
        roster = by_path["/g/[guild]/roster"]["actions"]
        self.assertEqual(roster["candidate"], ["operator", "approver"])

    def test_db_parse_sees_later_alters_and_drops(self):
        db = self.mod.parse_v07()
        events = {c["name"]: c for c in db["tables"]["events"]["columns"]}
        self.assertEqual(events["roster_status"]["file"], "024")
        self.assertIn("approve_settlement", db["functions"])
        self.assertIn("request_withdrawal", db["grants"])
        self.assertNotIn("personal_balance", db["grants"])
        names = {t["name"] for t in db["triggers"]}
        self.assertIn("settlement_roster_confirmed", names)

    def test_check_reports_stale_file(self):
        target = self.mod.OUT / "CODE_TREE.md"
        original = target.read_text(encoding="utf-8")
        try:
            target.write_text(original + "\nhand edit\n", encoding="utf-8")
            result = subprocess.run([sys.executable, str(CHECK), "--check"], cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(result.returncode, 1)
            self.assertIn("STALE CODE_TREE.md", result.stderr)
        finally:
            target.write_text(original, encoding="utf-8")


if __name__ == "__main__":
    unittest.main()
