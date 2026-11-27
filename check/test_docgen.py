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
        counts = {"app": 3, "app/lib": 2, "newdir": 1}
        errors = self.mod.validate_tree(counts, {"app": "a", "app/lib": "b", "gone": "c"})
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


    def test_site_pages_and_mermaid_escaping(self):
        docs = self.mod.build()
        self.assertEqual(sorted(docs), sorted(self.mod.GENERATED))
        flows_html = docs["site/flows.html"]
        flows = json.loads(self.mod.FLOWS.read_text(encoding="utf-8"))
        for flow in flows["flows"]:
            self.assertIn(f'id="{flow["id"]}"', flows_html)
        self.assertIn('<pre class="mermaid">flowchart LR', flows_html)
        self.assertIn("&lt;br/&gt;", flows_html)
        self.assertNotIn("<br/><small>", flows_html)
        self.assertIn('<pre class="mermaid">erDiagram', docs["site/db.html"])
        for name in ("index", "functional", "flows", "db", "tree"):
            page = docs[f"site/{name}.html"]
            self.assertIn('href="site.css"', page)
            self.assertIn(f'href="{name}.html" aria-current="page"', page)

    def test_stray_file_in_generated_folder_is_stale(self):
        stray = self.mod.OUT / "site" / "hand-made.html"
        try:
            stray.write_text("hand", encoding="utf-8")
            result = subprocess.run([sys.executable, str(CHECK), "--check"], cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(result.returncode, 1)
            self.assertIn("hand-made.html (not generated)", result.stderr)
        finally:
            stray.unlink(missing_ok=True)


    def test_tree_top_folder_must_be_in_order(self):
        counts = {"app": 3, "app/lib": 2, "docs": 1, "extra": 1}
        notes = {k: "n" for k in counts}
        grouped, errors = self.mod.group_tree(counts, notes, ["app", "docs", "gone"])
        self.assertIn("tree top folder not in order: extra", errors)
        self.assertIn("tree order names missing folder: gone", errors)
        self.assertEqual([g["top"]["path"] for g in grouped], ["app", "docs"])
        self.assertEqual(grouped[0]["nodes"][0]["label"], "lib/")

    def test_tree_goes_one_level_deeper_under_deep_folders(self):
        files = ["app/web/lib/a.js", "tools/x/y/b.py"]
        counts = self.mod.tree_dirs(files, ("app",))
        self.assertIn("app/web/lib", counts)
        self.assertNotIn("tools/x/y", counts)

    def test_shipped_tree_order_is_complete(self):
        spec = json.loads(self.mod.TREE_NOTES.read_text(encoding="utf-8"))
        files = [f for f in self.mod.tracked_files() if not f.startswith("wiki/sources/docs/generated/")]
        counts = self.mod.tree_dirs(files + ["wiki/sources/docs/generated/" + n for n in self.mod.GENERATED], tuple(spec["deep"]))
        self.assertEqual(self.mod.validate_tree(counts, spec["notes"], spec["order"]), [])
        self.assertEqual(spec["order"][:3], ["product", "ax-agent", "examples"])

    def test_overview_diagrams_open_flows_and_db_pages(self):
        docs = self.mod.build()
        flows_html = docs["site/flows.html"]
        first = flows_html.index('<pre class="mermaid">')
        self.assertTrue(flows_html[first:].startswith('<pre class="mermaid">flowchart TB'))
        db_html = docs["site/db.html"]
        first = db_html.index('<pre class="mermaid">')
        self.assertTrue(db_html[first:].startswith('<pre class="mermaid">flowchart LR'))
        self.assertLess(docs["USER_FLOWS.md"].index("## 한눈에"), docs["USER_FLOWS.md"].index("## 공동 콘텐츠"))
        self.assertLess(docs["DB_SCHEMA.md"].index("## 한눈에"), docs["DB_SCHEMA.md"].index("## 관계"))


if __name__ == "__main__":
    unittest.main()
