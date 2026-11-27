"""Re-upload and service-input drift (A4) through the shipped graph."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for extra in (str(ROOT), str(HERE.parent)):
    if extra not in sys.path:
        sys.path.insert(0, extra)

try:
    import langgraph  # noqa: F401
except ModuleNotFoundError:
    raise unittest.SkipTest("needs .venv with requirements-agent.txt; run product/bin/ax-pipeline test")

from pipeline import run_pipeline  # noqa: E402
from pipeline.review import store_review  # noqa: E402
from pipeline.test_graph import GUILD  # noqa: E402
from product.service.calc_runtime import cmd_set  # noqa: E402
from product.service.calc_store import connect, current_definition, get_input, list_results  # noqa: E402
from product.service.test_sheet_inventory import write_xlsx  # noqa: E402


def book(path: Path, a2="1", a3="2", extra_formula=False, a2_formula=False, memo=True) -> Path:
    cells = [
        {"r": "A1", "t": "str", "v": "분배"},
        {"r": "B1", "t": "str", "v": "합계"},
        {"r": "A3", "v": a3},
        {"r": "B2", "f": "A2+A3", "v": str(float(a2) + float(a3)).rstrip("0").rstrip(".")},
    ]
    if a2_formula:
        cells.append({"r": "A2", "f": "1+0", "v": "1"})
        cells[3]["v"] = str(1 + int(a3))
    else:
        cells.append({"r": "A2", "v": a2})
    if extra_formula:
        cells.append({"r": "C2", "f": "B2*2", "v": str(2 * (float(a2) + float(a3))).rstrip("0").rstrip(".")})
    sheets = []
    if memo:
        sheets.append({"name": "Synth메모", "cells": [{"r": "A1", "t": "str", "v": "메모"}, {"r": "A2", "v": "1"}, {"r": "B2", "f": "A2*1", "v": "1"}]})
    sheets.append({"name": "SynthXYZ", "cells": cells})
    write_xlsx(path, sheets)
    return path


class HistoryTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.db = self.dir / "work" / GUILD / "calc.sqlite"

    def tearDown(self):
        self.tmp.cleanup()

    def request(self, xlsx: Path) -> dict:
        return {
            "guild": GUILD,
            "game": "zeus",
            "workbook_ref": str(xlsx),
            "model": "none",
            "work_dir": str(self.dir / "work"),
            "model_cache_dir": str(self.dir / "cache"),
            "review_store": str(self.dir / "reviews"),
        }

    def confirm(self, xlsx: Path) -> dict:
        """First run waits for review; the agent review (stored) resolves; second run confirms."""
        first = run_pipeline(self.request(xlsx))
        if first["status"] == "confirmed":
            return first
        packet = json.loads((self.dir / "work" / GUILD / "packets" / GUILD / f"{first['packet_hash']}.json").read_text(encoding="utf-8"))
        changes = []
        for item in packet["items"]:
            if item["decision"] != "unresolved":
                continue
            if item.get("money_chain") or item.get("money_candidate"):
                change = {"decision": "combine", "slot": None, "feature": "distribution", "part": "calc"}
            else:
                change = {"decision": "keep", "slot": "memo", "feature": None, "part": None}
            changes.append(dict(change, id=item["id"], reason="human_decision", evidence="synthetic"))
        store_review(self.dir / "reviews", {"packet_hash": first["packet_hash"], "reviewer": "agent-review", "changes": changes})
        second = run_pipeline(self.request(xlsx))
        self.assertEqual(second["status"], "confirmed", second["issue_summary"])
        return second

    def stored_input(self, tab: str, row: int, col: int):
        conn = connect(self.db)
        try:
            def_id = int(current_definition(conn, GUILD)["id"])
            found = get_input(conn, def_id, tab, row, col)
            return None if found is None else (found["kind"], found["num"])
        finally:
            conn.close()

    def stored_result(self, tab: str, row: int, col: int):
        conn = connect(self.db)
        try:
            def_id = int(current_definition(conn, GUILD)["id"])
            for item in list_results(conn, def_id):
                if item["tab"] == tab and int(item["row"]) == row and int(item["col"]) == col:
                    return item["num"]
        finally:
            conn.close()
        return None

    def test_unchanged_reupload_reloads_nothing_and_keeps_service_input(self):
        xlsx = book(self.dir / "v1.xlsx")
        self.confirm(xlsx)
        cmd_set(GUILD, self.db, "operator", "SynthXYZ", "A2", "5")
        again = run_pipeline(self.request(xlsx))
        self.assertEqual(again["status"], "unchanged")
        self.assertEqual(again["reupload"], "unchanged")
        skipped = [row["node"] for row in again["node_log"] if row.get("skipped")]
        self.assertEqual(skipped, ["evidence", "findings", "options", "structure", "human_packet", "implement"])
        self.assertTrue(again["verify_pass"])
        self.assertIn("reupload_unchanged", again["issue_summary"]["by_kind"])
        self.assertEqual(self.stored_input("SynthXYZ", 2, 1), ("number", 5.0))

    def test_value_only_reupload_carries_decisions_and_service_input_wins(self):
        self.confirm(book(self.dir / "v1.xlsx"))
        cmd_set(GUILD, self.db, "operator", "SynthXYZ", "A2", "5")
        result = run_pipeline(self.request(book(self.dir / "v2.xlsx", a3="4")))
        self.assertEqual(result["reupload"], "changed")
        kinds = result["issue_summary"]["by_kind"]
        self.assertNotIn("reupload_changed_tab", kinds)
        self.assertNotIn("unresolved_item", kinds)
        self.assertIn("service_input_drift", kinds)
        drift = [row for row in result["issues"] if row["kind"] == "service_input_drift"][0]
        self.assertEqual(drift["cells"], ["A2"])
        self.assertEqual(drift["tab_index"], 2)
        self.assertEqual(result["status"], "confirmed", result["issue_summary"])
        self.assertTrue(result["verify_pass"])
        self.assertEqual(self.stored_input("SynthXYZ", 2, 1), ("number", 5.0))
        self.assertEqual(self.stored_result("SynthXYZ", 2, 2), 9.0)  # 5 (service) + 4 (new sheet)

    def test_structure_change_sends_only_that_tab_to_review(self):
        self.confirm(book(self.dir / "v1.xlsx"))
        result = run_pipeline(self.request(book(self.dir / "v2.xlsx", extra_formula=True)))
        changed = [row for row in result["issues"] if row["kind"] == "reupload_changed_tab"]
        self.assertEqual([row["tab_index"] for row in changed], [2])
        unresolved_tabs = {row["tab_index"] for row in result["issues"] if row["kind"] == "unresolved_item"}
        self.assertTrue(unresolved_tabs <= {2}, unresolved_tabs)
        self.assertNotEqual(result["status"], "confirmed")

    def test_service_input_on_cell_that_became_formula_is_reported_not_forced(self):
        self.confirm(book(self.dir / "v1.xlsx"))
        cmd_set(GUILD, self.db, "operator", "SynthXYZ", "A2", "5")
        result = run_pipeline(self.request(book(self.dir / "v2.xlsx", a2_formula=True)))
        lost = [row for row in result["issues"] if row["kind"] == "service_input_drift" and row["code"] == "input_lost"]
        self.assertEqual(len(lost), 1)
        self.assertEqual(lost[0]["cells"], ["A2"])


if __name__ == "__main__":
    unittest.main()
