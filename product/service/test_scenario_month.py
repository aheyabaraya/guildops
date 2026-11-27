"""The one-month synthetic scenario fits the draft schema and the posted-money rules."""

from __future__ import annotations

import unittest
from pathlib import Path

from product.service.store import connect

ROOT = Path(__file__).resolve().parents[2]
SCENARIO = ROOT / "examples" / "db" / "draft" / "scenario_month.sql"


class ScenarioMonthTest(unittest.TestCase):
    def setUp(self):
        self.conn = connect()
        self.conn.executescript(SCENARIO.read_text(encoding="utf-8"))

    def tearDown(self):
        self.conn.close()

    def test_month_uses_synthetic_names_and_three_guilds(self):
        guilds = self.conn.execute("SELECT COUNT(*) FROM guilds").fetchone()[0]
        self.assertEqual(guilds, 3)
        names = self.conn.execute(
            """SELECT display_name FROM users
               UNION ALL SELECT display_name FROM characters
               UNION ALL SELECT display_name FROM aliases
               UNION ALL SELECT item_name FROM items"""
        ).fetchall()
        self.assertTrue(names)
        for row in names:
            self.assertTrue(row[0].startswith("synthetic-"), row[0])
        span = self.conn.execute(
            "SELECT MIN(occurred_on), MAX(occurred_on) FROM events"
        ).fetchone()
        self.assertEqual(span[0], "2026-11-02")
        self.assertEqual(span[1], "2026-11-27")
        kinds = {
            row[0]
            for row in self.conn.execute("SELECT DISTINCT event_kind FROM events")
        }
        self.assertEqual(kinds, {"boss", "invasion", "fortress", "siege"})

    def test_posted_runs_keep_two_person_approval_and_remainder(self):
        runs = self.conn.execute(
            """SELECT run_id, guild_id, budget_minor, remainder_minor, created_by, approved_by
               FROM settlement_runs WHERE status = 'posted'"""
        ).fetchall()
        self.assertGreaterEqual(len(runs), 2)
        zeus = [run for run in runs if run["guild_id"] == "g-zeus"]
        self.assertEqual(len(zeus), 2)
        for run in runs:
            self.assertNotEqual(run["created_by"], run["approved_by"])
            line_sum = self.conn.execute(
                "SELECT COALESCE(SUM(amount_minor), 0) FROM settlement_lines WHERE run_id = ?",
                (run["run_id"],),
            ).fetchone()[0]
            self.assertEqual(line_sum + run["remainder_minor"], run["budget_minor"])
        remainder = self.conn.execute(
            """SELECT character_id, amount_minor FROM ledger_entries
               WHERE kind = 'remainder' AND run_id = 'run-zeus-w1'"""
        ).fetchone()
        self.assertIsNone(remainder["character_id"])
        self.assertEqual(remainder["amount_minor"], 1)

    def test_three_guilds_disagree_on_record_counts(self):
        counts = {}
        for guild_id in ("g-zeus", "g-lords", "g-hit"):
            counts[guild_id] = {
                "characters": self.conn.execute(
                    "SELECT COUNT(*) FROM characters WHERE guild_id = ?", (guild_id,)
                ).fetchone()[0],
                "items": self.conn.execute(
                    "SELECT COUNT(*) FROM items WHERE guild_id = ?", (guild_id,)
                ).fetchone()[0],
                "payouts": self.conn.execute(
                    """SELECT COUNT(*) FROM settlement_lines
                       JOIN settlement_runs ON settlement_runs.run_id = settlement_lines.run_id
                       WHERE settlement_runs.guild_id = ? AND settlement_runs.status = 'posted'""",
                    (guild_id,),
                ).fetchone()[0],
                "raids": self.conn.execute(
                    "SELECT COUNT(*) FROM events WHERE guild_id = ?", (guild_id,)
                ).fetchone()[0],
            }
        for key in ("characters", "items", "payouts", "raids"):
            values = [counts[guild][key] for guild in counts]
            self.assertEqual(len(set(values)), 3, (key, values))

    def test_tax_siege_formula_and_opening_balance_stay_unresolved(self):
        pools = self.conn.execute(
            "SELECT kind, character_id, amount_minor, status FROM payouts ORDER BY kind"
        ).fetchall()
        self.assertEqual(len(pools), 3)
        for row in pools:
            self.assertIn(row["kind"], {"tax", "siege_pool"})
            self.assertIsNone(row["character_id"])
            self.assertIsNone(row["amount_minor"])
            self.assertEqual(row["status"], "unresolved")
        trade = self.conn.execute("SELECT status, formula_text FROM trades").fetchone()
        self.assertEqual(trade["status"], "unresolved")
        self.assertIn("1.6*0.7", trade["formula_text"])
        openings = self.conn.execute(
            "SELECT amount_minor, status FROM opening_balances"
        ).fetchall()
        self.assertTrue(openings)
        for opening in openings:
            self.assertIsNone(opening["amount_minor"])
            self.assertEqual(opening["status"], "unresolved")
        hit_formula_ledger = self.conn.execute(
            """SELECT COUNT(*) FROM ledger_entries
               JOIN settlement_runs ON settlement_runs.run_id = ledger_entries.run_id
               JOIN trades ON trades.guild_id = ledger_entries.guild_id
               WHERE ledger_entries.guild_id = 'g-hit'
                 AND trades.formula_text LIKE '%1.6*0.7%'
                 AND ledger_entries.amount_minor IN (11, 12)"""
        ).fetchone()[0]
        self.assertEqual(hit_formula_ledger, 0)
        hit_posted = self.conn.execute(
            """SELECT COUNT(*) FROM ledger_entries
               JOIN settlement_runs ON settlement_runs.run_id = ledger_entries.run_id
               WHERE ledger_entries.guild_id = 'g-hit' AND settlement_runs.status = 'posted'"""
        ).fetchone()[0]
        self.assertGreater(hit_posted, 0)
        intakes = self.conn.execute(
            "SELECT COUNT(*) FROM import_batches WHERE sheet = 'intake'"
        ).fetchone()[0]
        self.assertEqual(intakes, 3)
