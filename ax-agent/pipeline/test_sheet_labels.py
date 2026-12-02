"""The text of the shown rows is never cut silently (2026-12-02, NEXT 2). Synthetic names and values only.

A real sheet passed the old cap of 50 000 text cells and the names of the later ranges were dropped, so those members
could not find their own row in 원본 보기. These books are above that cap.
"""

from __future__ import annotations

import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for extra in (ROOT, ROOT / "ax-agent"):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

from pipeline import issues as issue_mod  # noqa: E402
from pipeline import nodes  # noqa: E402
from pipeline import sheet_labels  # noqa: E402
from product.service.formula.workbook import load_prepared  # noqa: E402
from product.service.test_sheet_inventory import write_xlsx  # noqa: E402

ROWS = 9000  # per table; two tables of name + class + note text = 54 000 text cells with headers, above 50 000


def _table(tab: str) -> dict:
    cells = [{"r": "A1", "t": "str", "v": "닉네임"}, {"r": "B1", "t": "str", "v": "직업"}, {"r": "C1", "t": "str", "v": "비고"},
             {"r": "D1", "t": "str", "v": "점수"}]
    for i in range(2, ROWS + 2):
        cells += [
            {"r": f"A{i}", "t": "str", "v": f"{tab}합성원{i:05d}"},
            {"r": f"B{i}", "t": "str", "v": "합성직업"},
            {"r": f"C{i}", "t": "str", "v": "참"},
            {"r": f"D{i}", "v": str(i % 13)},
        ]
    return {"name": tab, "cells": cells}


class SheetLabelsBudgetTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.path = Path(cls.folder.name) / "big-labels.xlsx"
        write_xlsx(cls.path, [_table("기록가"), _table("기록나")])
        _raw, cls.prepared = load_prepared(cls.path)
        last = ROWS + 1
        cls.binding = {
            "definition_hash": "d" * 64,
            "items": [
                {"id": "a", "type": "input_range", "decision": "keep", "tab": "기록가", "cells": f"A2:D{last}"},
                {"id": "b", "type": "input_range", "decision": "keep", "tab": "기록나", "cells": f"A2:D{last}"},
            ],
        }
        cls.last_name = ["기록나", last, 1, f"기록나합성원{last:05d}"]

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def test_a_sheet_above_the_old_cap_keeps_the_last_members_row(self):
        doc = sheet_labels.collect(self.binding, self.prepared)
        self.assertGreater(len(doc["cells"]), 50000)
        self.assertIn(self.last_name, doc["cells"], "the last member of the later range must find their row")
        self.assertEqual(doc["skipped"]["over_cap"], 0)
        self.assertIsNone(sheet_labels.capped_issue(doc))

    def test_the_old_cap_would_have_dropped_it(self):
        doc = sheet_labels.collect(self.binding, self.prepared, max_cells=50000)
        self.assertNotIn(self.last_name, doc["cells"])
        self.assertGreater(doc["skipped"]["over_cap"], 0)

    def test_text_past_the_budget_is_a_visible_issue_from_the_node(self):
        with tempfile.TemporaryDirectory() as tmp, unittest.mock.patch.object(sheet_labels, "MAX_TEXT_BYTES", 1000):
            state = {"run_id": "labels-budget-test", "run_dir": str(Path(tmp) / "run"), "work_dir": str(Path(tmp) / "work"),
                     "guild": "g-labels", "workbook_path": str(self.path)}
            (Path(tmp) / "run").mkdir()
            (Path(tmp) / "work" / "g-labels").mkdir(parents=True)
            new_issues: list[dict] = []
            try:
                nodes._sheet_labels(state, self.binding, {}, new_issues)
            finally:
                nodes.release_memo(state["run_id"])
        self.assertEqual([row["kind"] for row in new_issues], ["labels_capped"])
        row = new_issues[0]
        self.assertEqual((row["severity"], row["guild_apply"]), ("warn", "applied"))
        self.assertGreater(row["count"], 50000)
        self.assertEqual(issue_mod.issue_reasons(row), [])
        self.assertFalse(issue_mod.blocks_confirm(new_issues))


if __name__ == "__main__":
    unittest.main()
