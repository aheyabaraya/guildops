"""Drive shipped adapters and the mapping checker for combat, points, and bank."""

from __future__ import annotations

import copy
import importlib.util
import unittest
from pathlib import Path

from adapters.common import POWER_SHEETS, REVIEW_LABELS, load_contract
from adapters.hit2 import extract as extract_hit2
from adapters.lordsnine import extract as extract_lordsnine
from adapters.zeus import extract as extract_zeus
from service.pipeline import approve_mapping, stage_sheet
from service.samples import (
    HIT2_BANK,
    HIT2_BANK_SHEET,
    HIT2_ROSTER,
    HIT2_ROSTER_SHEET,
    HIT2_ROSTER_UNCONNECTED,
    HIT2_ROSTER_UNCONNECTED_SHEET,
    HIT2_TRADES,
    LORDSNINE_BANK,
    LORDSNINE_BANK_SHEET,
    LORDSNINE_COMBAT,
    LORDSNINE_COMBAT_SHEET,
    LORDSNINE_MATRIX,
    LORDSNINE_POINTS,
    LORDSNINE_POINT_WEEK_SHEET,
    ZEUS_BANK,
    ZEUS_BANK_SHEET,
    ZEUS_CELLS,
    ZEUS_COMBAT,
    ZEUS_COMBAT_SHEET,
    sheet_bytes,
)
from service.seed import seed
from service.store import connect

ROOT = Path(__file__).resolve().parents[1]
CHECK_PATH = ROOT / "check" / "check_mapping_proposal.py"


def load_checker():
    spec = importlib.util.spec_from_file_location("guildops_check_mapping_proposal", CHECK_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class AdapterEssentialsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.contract = load_contract()
        cls.check = load_checker()

    def test_combat_sheets_are_found_by_sheet_name(self):
        review_labels = {label for labels in REVIEW_LABELS.values() for label in labels}
        self.assertNotIn("전투력", review_labels)
        self.assertNotIn("클래스별 전투력", review_labels)
        self.assertIn("클래스별 전투력", POWER_SHEETS["zeus"])
        self.assertIn("군단장 전투력 체크", POWER_SHEETS["lordsnine"])
        self.assertIn("길드원 정보", POWER_SHEETS["hit2"])

    def test_zeus_extracts_participation_combat_and_bank(self):
        week = extract_zeus(self.contract, "distribution_rows", ZEUS_CELLS, "sha256:synthetic-zeus-week")
        combat = extract_zeus(self.contract, ZEUS_COMBAT_SHEET, ZEUS_COMBAT, "sha256:synthetic-zeus-combat")
        named = extract_zeus(self.contract, "클래스별 전투력", ZEUS_COMBAT, "sha256:synthetic-zeus-combat-ko")
        bank = extract_zeus(self.contract, ZEUS_BANK_SHEET, ZEUS_BANK, "sha256:synthetic-zeus-bank")
        self.assertEqual(self.check.evaluate_proposal(week["proposal"], self.contract), [])
        self.assertEqual(self.check.evaluate_proposal(combat["proposal"], self.contract), [])
        self.assertEqual(self.check.evaluate_proposal(bank["proposal"], self.contract), [])
        self.assertTrue(week["payload"]["participations"])
        self.assertEqual(week["payload"]["merge"]["week"][0]["merge_destination"], "week")
        spec = combat["payload"]["specs"][0]
        self.assertEqual(spec["kind"], "combat_power")
        self.assertEqual(spec["display_name"], ZEUS_COMBAT["A2"])
        self.assertEqual(spec["written_value"], ZEUS_COMBAT["B2"])
        self.assertEqual(spec["merge_destination"], "roster")
        self.assertEqual(spec["status"], "recorded")
        self.assertEqual(named["payload"]["specs"][0]["written_value"], ZEUS_COMBAT["B2"])
        self.assertEqual(combat["proposal"]["amount_effect"], "none")
        self.assertEqual(combat["proposal"]["mappings"][0]["target_entity"], "characters")
        self.assertEqual(combat["proposal"]["mappings"][0]["transform"], "observe_only")
        bank_row = bank["payload"]["bank_candidates"][0]
        self.assertEqual(bank_row["written_value"], ZEUS_BANK["B2"])
        self.assertEqual(bank_row["merge_destination"], "bank")
        self.assertEqual(bank["proposal"]["mappings"][0]["target_entity"], "evidence")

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

    def test_hit2_roster_power_and_unconnected_and_bank(self):
        trades = extract_hit2(self.contract, "trade_rows", HIT2_TRADES, "sha256:synthetic-hit-trade")
        roster = extract_hit2(self.contract, HIT2_ROSTER_SHEET, HIT2_ROSTER, "sha256:synthetic-hit-roster")
        missing = extract_hit2(
            self.contract,
            HIT2_ROSTER_UNCONNECTED_SHEET,
            HIT2_ROSTER_UNCONNECTED,
            "sha256:synthetic-hit-unconnected",
        )
        named = extract_hit2(self.contract, "길드원 정보", HIT2_ROSTER, "sha256:synthetic-hit-roster-ko")
        bank = extract_hit2(self.contract, HIT2_BANK_SHEET, HIT2_BANK, "sha256:synthetic-hit-bank")
        self.assertEqual(self.check.evaluate_proposal(trades["proposal"], self.contract), [])
        self.assertEqual(self.check.evaluate_proposal(roster["proposal"], self.contract), [])
        self.assertEqual(self.check.evaluate_proposal(missing["proposal"], self.contract), [])
        self.assertEqual(self.check.evaluate_proposal(bank["proposal"], self.contract), [])
        spec = roster["payload"]["specs"][0]
        self.assertEqual(spec["written_value"], HIT2_ROSTER["C2"])
        self.assertEqual(spec["status"], "recorded")
        self.assertEqual(named["payload"]["specs"][0]["written_value"], HIT2_ROSTER["C2"])
        open_spec = missing["payload"]["specs"][0]
        self.assertEqual(open_spec["status"], "unconnected")
        self.assertEqual(open_spec["written_value"], "")
        self.assertNotEqual(open_spec["written_value"], "0")
        self.assertEqual(open_spec["merge_destination"], "roster")
        self.assertEqual(roster["proposal"]["amount_effect"], "none")
        self.assertTrue(trades["payload"]["merge"]["review"])
        self.assertEqual(bank["payload"]["bank_candidates"][0]["written_value"], HIT2_BANK["B2"])

    def test_combat_proposal_posted_as_ledger_is_rejected(self):
        extracted = extract_zeus(self.contract, ZEUS_COMBAT_SHEET, ZEUS_COMBAT, "sha256:synthetic-zeus-combat")
        self.assertEqual(self.check.evaluate_proposal(extracted["proposal"], self.contract), [])
        posted = copy.deepcopy(extracted["proposal"])
        posted["amount_effect"] = "post_ledger"
        posted["mapping_status"] = "posted"
        posted["mappings"][0]["target_entity"] = "ledger_entries"
        posted["mappings"][0]["transform"] = "post_ledger"
        reasons = self.check.evaluate_proposal(posted, self.contract)
        self.assertIn("proposal_treated_as_approved_posted_amount", reasons)

    def test_approve_mapping_records_specs_without_ledger(self):
        conn = connect()
        seed(conn)
        staged = stage_sheet(
            conn,
            guild_id="guild-zeus",
            game_key="zeus",
            sheet=ZEUS_COMBAT_SHEET,
            cells=ZEUS_COMBAT,
            actor_id="user-zeus-operator",
            file_bytes=sheet_bytes(ZEUS_COMBAT),
        )
        self.assertEqual(staged["status"], "review_required")
        approve_mapping(conn, staged["batch_id"], "user-zeus-approver")
        stored = conn.execute(
            "SELECT kind, written_value, merge_destination, status, amount_effect FROM character_specs"
        ).fetchall()
        self.assertTrue(stored)
        self.assertEqual(stored[0]["kind"], "combat_power")
        self.assertEqual(stored[0]["written_value"], ZEUS_COMBAT["B2"])
        self.assertEqual(stored[0]["merge_destination"], "roster")
        self.assertEqual(stored[0]["amount_effect"], "none")
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM ledger_entries").fetchone()[0], 0)
        missing = stage_sheet(
            conn,
            guild_id="guild-hit2",
            game_key="hit2",
            sheet=HIT2_ROSTER_UNCONNECTED_SHEET,
            cells=HIT2_ROSTER_UNCONNECTED,
            actor_id="user-hit2-operator",
            file_bytes=sheet_bytes(HIT2_ROSTER_UNCONNECTED),
        )
        approve_mapping(conn, missing["batch_id"], "user-hit2-approver")
        open_row = conn.execute(
            "SELECT written_value, status FROM character_specs WHERE guild_id = 'guild-hit2'"
        ).fetchone()
        self.assertEqual(open_row["status"], "unconnected")
        self.assertEqual(open_row["written_value"], "")
        conn.close()


if __name__ == "__main__":
    unittest.main()
