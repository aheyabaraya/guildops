"""B1b core: a new record follows the sheet formula (synthetic workbooks, the real engine).

The expected draft is the engine's own full recalculation of a workbook that already contains the
record (loaded and verified by calc_runtime), not a second copy of the share formula.
"""

from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path

from product.service import calc_runtime as cr
from product.service import record_calc as rc
from product.service.test_sheet_inventory import write_xlsx

GUILD = "synth-record"


def _sheet(name: str, *, mark_b5=None, count=3, share=40) -> dict:
    cells = [
        {"r": "A1", "f": "SUM(B2:B6)", "v": str(count)},
        {"r": "C1", "v": "120"},
        {"r": "E2", "v": "synthetic-alpha"}, {"r": "E3", "v": "synthetic-bravo"}, {"r": "E4", "v": "synthetic-charlie"},
        {"r": "E5", "v": "synthetic-newcomer"},
        {"r": "B2", "v": "1"}, {"r": "B3", "v": "1"}, {"r": "B4", "v": "1"},
        {"r": "D2", "f": "B2*$C$1/$A$1", "v": str(share)}, {"r": "D3", "f": "B3*$C$1/$A$1", "v": str(share)},
        {"r": "D4", "f": "B4*$C$1/$A$1", "v": str(share)}, {"r": "D5", "f": "B5*$C$1/$A$1", "v": "0" if count == 3 else str(share)},
        {"r": "D6", "f": "B6*$C$1/$A$1", "v": "0"},
    ]
    if mark_b5 is not None:
        cells.append({"r": "B5", "v": str(mark_b5)})
    return {"name": name, "cells": cells}


# A grid: the member rows are already named on the sheet; a record only writes the mark in its row.
LAYOUT = {
    "writes": [{"field": "mark", "tab": "Synth", "cell": "B5"}],
    "amounts": [
        {"tab": "Synth", "name_cell": "E2", "amount_cell": "D2"},
        {"tab": "Synth", "name_cell": "E3", "amount_cell": "D3"},
        {"tab": "Synth", "name_cell": "E4", "amount_cell": "D4"},
        {"tab": "Synth", "name_cell": "E5", "amount_cell": "D5"},
    ],
}
ROSTER = ["synthetic-alpha", "synthetic-bravo", "synthetic-charlie", "synthetic-newcomer"]


class RecordCalcTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.db = self.dir / "calc.sqlite"
        self.xlsx = self.dir / "base.xlsx"
        write_xlsx(self.xlsx, [_sheet("Synth")])
        cr.cmd_load("zeus", GUILD, self.db, self.xlsx)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _value(self, tab: str, cell: str):
        from product.service.formula.values import parse_a1

        col, row = parse_a1(cell)
        conn = sqlite3.connect(str(self.db))
        try:
            for table in ("calc_results", "calc_inputs"):
                found = conn.execute(f"select kind, num, txt from {table} where tab = ? and row = ? and col = ?", (tab, row, col)).fetchone()
                if found:
                    return found
            return ("blank", None, None)
        finally:
            conn.close()

    def test_new_record_follows_sheet_formula(self):
        result = rc.apply_record(GUILD, self.db, "synth-actor", LAYOUT, {"mark": 1}, ROSTER)
        self.assertTrue(result["ok"], result)
        draft = {line["name"]: line["amount"] for line in result["lines"]}
        # The engine's own full recalculation of the same workbook with the record already in it.
        full = self.dir / "with_record.xlsx"
        write_xlsx(full, [_sheet("Synth", mark_b5=1, count=4, share=30)])
        full_db = self.dir / "full.sqlite"
        cr.cmd_load("zeus", GUILD, full_db, full)
        conn = sqlite3.connect(str(full_db))
        try:
            expected = conn.execute("select num from calc_results where tab = 'Synth' and row = 5 and col = 4").fetchone()[0]
        finally:
            conn.close()
        self.assertEqual(draft["synthetic-newcomer"], int(expected))

    def test_unresolved_layout_makes_no_draft_and_no_equal_split(self):
        before = self._value("Synth", "B5")
        result = rc.apply_record(GUILD, self.db, "synth-actor", LAYOUT, {"unknown_field": 1}, ROSTER)
        self.assertFalse(result["ok"])
        self.assertEqual(result["lines"], [])
        self.assertEqual(self._value("Synth", "B5"), before)

    def test_a_name_off_the_roster_is_unresolved_and_the_writes_are_undone(self):
        result = rc.apply_record(GUILD, self.db, "synth-actor", LAYOUT, {"mark": 1}, ROSTER[:3])
        self.assertFalse(result["ok"])
        self.assertEqual(result["unresolved"], ["name_not_on_roster"])
        self.assertEqual(result["lines"], [], "no partial draft")
        self.assertEqual(self._value("Synth", "B5")[0], "blank", "the mark is put back")
        self.assertEqual(self._value("Synth", "A1")[1], 3.0, "the count is back to the sheet's value")

    def test_rejected_draft_restores_inputs(self):
        before_b5 = self._value("Synth", "B5")
        result = rc.apply_record(GUILD, self.db, "synth-actor", LAYOUT, {"mark": 1}, ROSTER)
        self.assertTrue(result["ok"])
        self.assertEqual(self._value("Synth", "A1")[1], 4.0)
        rc._restore(GUILD, self.db, "synth-actor", {("Synth", "B5"): before_b5}, [("Synth", "B5")])
        self.assertEqual(self._value("Synth", "B5")[0], "blank")
        self.assertEqual(self._value("Synth", "A1")[1], 3.0)

    def test_a_fractional_share_is_unresolved_and_the_budget_and_mark_are_put_back(self):
        # budget 10 over 4 participants gives 2.5 each: the sheet's rounding is not ours to pick.
        layout = {**LAYOUT, "writes": [{"field": "budget", "tab": "Synth", "cell": "C1"}] + LAYOUT["writes"]}
        result = rc.apply_record(GUILD, self.db, "synth-actor", layout, {"budget": 10, "mark": 1}, ROSTER)
        self.assertFalse(result["ok"])
        self.assertEqual(result["unresolved"], ["amount_not_integer"])
        self.assertEqual(result["lines"], [])
        self.assertEqual(self._value("Synth", "C1")[1], 120.0, "the budget is back to the sheet's value")
        self.assertEqual(self._value("Synth", "B5")[0], "blank", "the mark is put back")

    def test_a_rejected_draft_is_put_back_from_the_apply_token(self):
        # The token from apply holds the values the record replaced; the restore command puts them back.
        import json as _json
        from argparse import Namespace

        folder_dir = self.dir / GUILD
        folder_dir.mkdir()
        db = folder_dir / "calc.sqlite"
        cr.cmd_load("zeus", GUILD, db, self.xlsx)
        before_a1 = self._value_in(db, "Synth", "A1")
        result = rc.apply_record(GUILD, db, "synth-actor", LAYOUT, {"mark": 1}, ROSTER)
        self.assertTrue(result["ok"], result)
        self.assertTrue(result["restore"], "apply returns the values it replaced")
        self.assertEqual(self._value_in(db, "Synth", "A1")[1], 4.0)
        import contextlib
        import io

        with contextlib.redirect_stdout(io.StringIO()):
            code = rc._cli_restore(Namespace(pipeline=str(self.dir), folder=GUILD, actor="synth-actor", restore=_json.dumps(result["restore"])))
        self.assertEqual(code, 0)
        self.assertEqual(self._value_in(db, "Synth", "A1"), before_a1, "the count is back to the sheet's value")
        self.assertEqual(self._value_in(db, "Synth", "B5")[0], "blank", "the mark is back to blank")

    def _value_in(self, db, tab, cell):
        from product.service.formula.values import parse_a1

        col, row = parse_a1(cell)
        conn = sqlite3.connect(str(db))
        try:
            for table in ("calc_results", "calc_inputs"):
                found = conn.execute(f"select kind, num, txt from {table} where tab = ? and row = ? and col = ?", (tab, row, col)).fetchone()
                if found:
                    return found
            return ("blank", None, None)
        finally:
            conn.close()

    def test_siege_record_goes_through_the_same_sheet_path(self):
        siege = self.dir / "siege.xlsx"
        write_xlsx(siege, [_sheet("Synth"), _sheet("Siege")])
        db = self.dir / "siege.sqlite"
        cr.cmd_load("zeus", GUILD, db, siege)
        layout = {**LAYOUT, "writes": [{**w, "tab": "Siege"} for w in LAYOUT["writes"]], "amounts": [{**a, "tab": "Siege"} for a in LAYOUT["amounts"]]}
        result = rc.apply_record(GUILD, db, "synth-actor", layout, {"mark": 1}, ROSTER)
        self.assertTrue(result["ok"], result)
        self.assertIn("synthetic-newcomer", [line["name"] for line in result["lines"]])


if __name__ == "__main__":
    unittest.main()
