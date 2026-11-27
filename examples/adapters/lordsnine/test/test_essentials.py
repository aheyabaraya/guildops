"""Drive the shipped Lordsnine adapter and the mapping checker."""

from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

from examples.adapters.common import POWER_SHEETS, load_contract
from examples.adapters.lordsnine import extract as extract_lordsnine
from product.service.samples import (
    LORDSNINE_BANK,
    LORDSNINE_BANK_SHEET,
    LORDSNINE_COMBAT,
    LORDSNINE_COMBAT_SHEET,
    LORDSNINE_MATRIX,
    LORDSNINE_POINTS,
    LORDSNINE_POINT_WEEK_SHEET,
)

ROOT = Path(__file__).resolve().parents[4]
CHECK_PATH = ROOT / "check" / "check_mapping_proposal.py"


def load_checker():
    spec = importlib.util.spec_from_file_location("guildops_check_mapping_proposal", CHECK_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class LordsnineEssentialsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.contract = load_contract()
        cls.check = load_checker()

    def test_combat_sheets_are_found_by_sheet_name(self):
        self.assertIn("군단장 전투력 체크", POWER_SHEETS["lordsnine"])

    def test_lordsnine_extracts_participation_points_combat_and_bank(self):
        week = extract_lordsnine(
            self.contract, "participation_matrix", LORDSNINE_MATRIX, "sha256:synthetic-lords-week"
        )
        points = extract_lordsnine(
            self.contract, LORDSNINE_POINT_WEEK_SHEET, LORDSNINE_POINTS, "sha256:synthetic-lords-points"
        )
        combat = extract_lordsnine(
            self.contract, LORDSNINE_COMBAT_SHEET, LORDSNINE_COMBAT, "sha256:synthetic-lords-combat"
        )
        bank = extract_lordsnine(
            self.contract, LORDSNINE_BANK_SHEET, LORDSNINE_BANK, "sha256:synthetic-lords-bank"
        )
        self.assertEqual(self.check.evaluate_proposal(week["proposal"], self.contract), [])
        self.assertEqual(self.check.evaluate_proposal(points["proposal"], self.contract), [])
        self.assertEqual(self.check.evaluate_proposal(combat["proposal"], self.contract), [])
        self.assertEqual(self.check.evaluate_proposal(bank["proposal"], self.contract), [])
        unmarked = [row for row in week["payload"]["participations"] if row["status"] == "unmarked"]
        self.assertTrue(unmarked)
        point = points["payload"]["points"][0]
        self.assertEqual(point["kind"], "points")
        self.assertEqual(point["written_value"], LORDSNINE_POINTS["B2"])
        self.assertEqual(point["merge_destination"], "contribution")
        spec = combat["payload"]["specs"][0]
        self.assertEqual(spec["written_value"], LORDSNINE_COMBAT["B2"])
        self.assertEqual(spec["merge_destination"], "roster")
        self.assertEqual(combat["proposal"]["mappings"][0]["target_entity"], "characters")
        self.assertEqual(bank["payload"]["bank_candidates"][0]["merge_destination"], "bank")


if __name__ == "__main__":
    unittest.main()
