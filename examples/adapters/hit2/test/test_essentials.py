"""Drive the shipped Hit2 adapter and the mapping checker."""

from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

from examples.adapters.common import POWER_SHEETS, load_contract
from examples.adapters.hit2 import extract as extract_hit2
from product.service.pipeline import approve_mapping, stage_sheet
from product.service.samples import (
    HIT2_BANK,
    HIT2_BANK_SHEET,
    HIT2_ROSTER,
    HIT2_ROSTER_SHEET,
    HIT2_ROSTER_UNCONNECTED,
    HIT2_ROSTER_UNCONNECTED_SHEET,
    HIT2_TRADES,
    sheet_bytes,
)
from product.service.seed import seed
from product.service.store import connect

ROOT = Path(__file__).resolve().parents[4]
CHECK_PATH = ROOT / "check" / "check_mapping_proposal.py"


def load_checker():
    spec = importlib.util.spec_from_file_location("guildops_check_mapping_proposal", CHECK_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Hit2EssentialsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.contract = load_contract()
        cls.check = load_checker()

    def test_combat_sheets_are_found_by_sheet_name(self):
        self.assertIn("길드원 정보", POWER_SHEETS["hit2"])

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

    def test_approve_mapping_records_unconnected_without_ledger(self):
        conn = connect()
        seed(conn)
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
            "SELECT written_value, status, amount_effect FROM character_specs WHERE guild_id = 'guild-hit2'"
        ).fetchone()
        self.assertEqual(open_row["status"], "unconnected")
        self.assertEqual(open_row["written_value"], "")
        self.assertEqual(open_row["amount_effect"], "none")
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM ledger_entries").fetchone()[0], 0)
        conn.close()


if __name__ == "__main__":
    unittest.main()
