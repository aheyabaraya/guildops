"""Sheet names for roster candidates (2026-12-01, pipeline/roster_names.py). Synthetic tabs only.

Bad cases that must fail: the roster slot used when the power column's per-member table was found (D94), a discarded
roster tab read, a name over 40 characters or a second copy proposed, a total row taken as a name, a power row without
any number proposed, a label repeated on many rows (a guild name) or a group label (창고, 길드) proposed, and names in
the summary.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
for extra in (str(HERE.parents[1]), str(HERE.parent)):
    if extra not in sys.path:
        sys.path.insert(0, extra)

from pipeline import roster_names as rn  # noqa: E402


def tab(name: str, rows: list[list]) -> dict:
    cells = {}
    for r, row in enumerate(rows, start=1):
        for c, value in enumerate(row, start=1):
            if value is not None:
                cells[f"{chr(64 + c)}{r}"] = {"cache": value, "has_formula": False}
    return {"name": name, "cells": cells, "max_row": len(rows), "max_col": max(len(r) for r in rows)}


PREPARED = [
    tab("명단", [["비고", None], ["캐릭터명", "직업"], ["합성-가", "A"], ["합성-나", "B"], ["합성-가", "C"], ["가" * 41, "D"], ["합계", None]]),
    tab("점수", [["닉네임", "전투력"], ["합성-다", 10], ["합성-라", 20]]),
]
POWER = {"status": "found", "tab": "점수", "name_column": "A", "rows": [{"name": "합성-다", "cell": "B2", "value": 10}, {"name": "합성-라", "cell": "B3", "value": 20}]}


def binding(decision: str = "keep", **item) -> dict:
    return {"items": [{"id": "tab:명단", "tab": "명단", "type": "tab", "decision": decision, **item}]}


EMPTY = {"too_long": 0, "duplicate": 0, "over_cap": 0, "no_value": 0, "repeated": 0, "group_label": 0}


class RosterNamesTest(unittest.TestCase):
    def test_the_roster_slot_is_used_when_no_power_column_was_found(self):
        doc = rn.propose(binding(slot="guild.roster"), PREPARED, None)
        self.assertEqual(doc["source"], "roster_slot")
        self.assertEqual([(n["name"], n["tab"], n["cell"]) for n in doc["names"]], [("합성-가", "명단", "A3"), ("합성-나", "명단", "A4")])
        self.assertEqual(doc["skipped"], {**EMPTY, "too_long": 1, "duplicate": 1})  # 합계 ends the list, not a name

    def test_a_roster_feature_counts_as_the_roster(self):
        self.assertEqual(rn.propose(binding("combine", feature="roster", part="input"), PREPARED, None)["source"], "roster_slot")

    def test_the_power_columns_table_wins_over_the_roster_slot(self):
        for item in ({"slot": "guild.roster"}, {"slot": "guild.source"}):
            doc = rn.propose(binding(**item), PREPARED, POWER)
            self.assertEqual(doc["source"], "power_column", item)
            self.assertEqual([(n["name"], n["cell"]) for n in doc["names"]], [("합성-다", "A2"), ("합성-라", "A3")])  # the name cells

    def test_a_discarded_roster_tab_is_not_read(self):
        self.assertEqual(rn.propose(binding("discard", slot="guild.roster"), PREPARED, None)["source"], "none")

    def test_power_rows_without_a_number_repeated_labels_and_group_labels_are_not_members(self):
        rows = [{"name": "합성-마", "cell": "B2", "value": 10},
                {"name": "합성-바", "cell": "B3", "value": None, "reason": "blank", "support": True},  # took part: a member
                {"name": "합성-사", "cell": "B4", "value": None, "reason": "blank"},  # nothing at all: a blank slot
                {"name": "합성-아", "cell": "B5", "value": None, "reason": "blank", "support": False}]
        rows += [{"name": "합성연합-가", "cell": f"B{6 + i}", "value": 100 + i} for i in range(3)]  # one label on many rows
        rows += [{"name": "합성창고", "cell": "B9", "value": 5}, {"name": "합성길드 본대", "cell": "B10", "value": 6}]
        power = {"status": "found", "tab": "점수", "name_column": "A", "rows": rows}
        doc = rn.propose({}, PREPARED, power)
        self.assertEqual([n["name"] for n in doc["names"]], ["합성-마", "합성-바"])
        self.assertEqual(doc["skipped"], {**EMPTY, "no_value": 2, "repeated": 3, "group_label": 2})

    def test_a_power_table_with_nothing_left_falls_back_to_the_roster_slot(self):
        power = {"status": "found", "tab": "점수", "name_column": "A", "rows": [{"name": "합성-사", "cell": "B2", "value": None, "reason": "blank"}]}
        self.assertEqual(rn.propose(binding(slot="guild.roster"), PREPARED, power)["source"], "roster_slot")

    def test_the_summary_and_payload(self):
        doc = rn.propose(binding(slot="guild.roster"), PREPARED, None)
        summary = rn.summary(doc)
        self.assertEqual(summary, {"source": "roster_slot", "names": 2, **EMPTY, "too_long": 1, "duplicate": 1})
        self.assertNotIn("합성", str(summary))  # counts only
        self.assertIsNone(rn.store_payload(rn.propose(binding(slot="guild.source"), PREPARED, None)))
        self.assertEqual(rn.store_payload(doc)["names"][0], {"name": "합성-가", "tab": "명단", "cell": "A3"})


if __name__ == "__main__":
    unittest.main()
