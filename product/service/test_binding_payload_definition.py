"""2026-12-02 (SQL 060): a guild's later upload sends only its own definition's calc rows.

Preview g-syn-web3 got three synthetic workbooks in a row; the third job confirmed but its binding store failed with a
unique violation. The guild's work folder keeps one calc.sqlite with every definition it ran, and build_payload read
every row of it: the second payload already carried the first book's cells, and once two books shared a tab, one payload
held the same cell twice. Synthetic rows only; no database.

    python3 -m unittest product.service.test_binding_payload_definition
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from product.service import binding_load, calc_store

TAB = "합성 분배"
FIRST, SECOND = "1" * 64, "2" * 64
SCREENS = {"slots": {}, "features": {"distribution": "bank/split"}}


def confirmed(definition_hash: str) -> dict:
    return {"definition_hash": definition_hash, "items": [
        {"id": "fam-share", "type": "family", "decision": "combine", "tab": TAB, "cells": "B2:B4", "feature": "distribution", "part": "result"},
    ]}


class BuildPayloadDefinitionTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.calc = Path(self.tmp.name) / "calc.sqlite"
        conn = calc_store.connect(self.calc)
        # the earlier upload: three rows; the later one: the same tab, four rows with other values
        first = calc_store.replace_definition(conn, "g-syn", FIRST, "{}")
        calc_store.insert_results(conn, first, [(first, TAB, r, 2, "number", 100.0 * r, None, "match") for r in (2, 3, 4)])
        calc_store.insert_inputs(conn, first, [(first, TAB, r, 1, "number", float(r), None) for r in (2, 3, 4)])
        second = calc_store.replace_definition(conn, "g-syn", SECOND, "{}")
        calc_store.insert_results(conn, second, [(second, TAB, r, 2, "number", 7.0 * r, None, "match") for r in (2, 3, 4, 5)])
        calc_store.insert_inputs(conn, second, [(second, TAB, r, 1, "number", 9.0, None) for r in (2, 3, 4, 5)])
        conn.commit()
        conn.close()

    def tearDown(self):
        self.tmp.cleanup()

    def test_the_payload_holds_only_the_confirmed_definitions_rows(self):
        later = binding_load.build_payload(confirmed(SECOND), self.calc, screen_map=SCREENS)
        self.assertEqual([(r[0], r[1], r[4]) for r in later["results"]], [(TAB, r, 7.0 * r) for r in (2, 3, 4, 5)])
        self.assertEqual({r[4] for r in later["inputs"]}, {9.0})
        cells = [tuple(r[:3]) for r in later["results"]]
        self.assertEqual(len(cells), len(set(cells)))  # never one cell twice (the unique key SQL 060 now names)
        earlier = binding_load.build_payload(confirmed(FIRST), self.calc, screen_map=SCREENS)
        self.assertEqual([r[4] for r in earlier["results"]], [200.0, 300.0, 400.0])

    def test_a_definition_the_folder_never_ran_is_refused(self):
        with self.assertRaises(ValueError) as refused:
            binding_load.build_payload(confirmed("3" * 64), self.calc, screen_map=SCREENS)
        self.assertEqual(str(refused.exception), "definition_missing")


if __name__ == "__main__":
    unittest.main()
