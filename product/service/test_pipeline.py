"""Call the shipped pipeline and the demo walk. Expected totals come from those calls."""

from __future__ import annotations

import json
import subprocess
import sys
import threading
import unittest
import urllib.request
from http.server import HTTPServer
from pathlib import Path

from product.service.pipeline import (
    ServiceError,
    approve_mapping,
    approve_settlement,
    correct_posted,
    create_equal_split,
    post_settlement,
    read_guild,
    split_even,
    stage_sheet,
)
from product.service.samples import HIT2_TRADES, LORDSNINE_MATRIX, LORDSNINE_POINTS, ZEUS_CELLS, sheet_bytes
from product.service.seed import seed
from product.service.store import connect

ROOT = Path(__file__).resolve().parents[2]


class PipelineTest(unittest.TestCase):
    def setUp(self):
        self.conn = connect()
        self.roster = seed(self.conn)

    def tearDown(self):
        self.conn.close()

    def test_even_split_keeps_the_remainder(self):
        lines, remainder = split_even(100, ["a", "b", "c"])
        self.assertEqual(sum(amount for _, amount in lines) + remainder, 100)
        self.assertEqual(remainder, 1)

    def test_non_integer_and_negative_amounts_fail(self):
        with self.assertRaises(ServiceError) as negative:
            split_even(-1, ["a"])
        self.assertEqual(negative.exception.code, "amount_negative")
        with self.assertRaises(ServiceError) as fractional:
            split_even(1.5, ["a"])  # type: ignore[arg-type]
        self.assertEqual(fractional.exception.code, "amount_not_integer")

    def test_unknown_sheet_is_rejected_and_writes_no_events(self):
        result = stage_sheet(
            self.conn,
            guild_id="guild-zeus",
            game_key="zeus",
            sheet="not-a-known-sheet",
            cells={"A1": "text"},
            actor_id="user-zeus-operator",
            file_bytes=b"not-a-known-sheet",
        )
        self.assertEqual(result["status"], "rejected")
        self.assertIn("missing_source_provenance", result["reasons"])
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM events").fetchone()[0], 0)
        again = stage_sheet(
            self.conn,
            guild_id="guild-zeus",
            game_key="zeus",
            sheet="not-a-known-sheet",
            cells={"A1": "text"},
            actor_id="user-zeus-operator",
            file_bytes=b"not-a-known-sheet",
        )
        self.assertTrue(again["idempotent"])
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM import_batches").fetchone()[0], 1)

    def test_member_cannot_stage_or_approve_their_own_import(self):
        with self.assertRaises(ServiceError) as denied:
            stage_sheet(
                self.conn,
                guild_id="guild-zeus",
                game_key="zeus",
                sheet="distribution_rows",
                cells=ZEUS_CELLS,
                actor_id="user-zeus-member",
                file_bytes=sheet_bytes(ZEUS_CELLS),
            )
        self.assertEqual(denied.exception.code, "forbidden")

    def test_zeus_conflict_is_not_used_as_the_new_policy(self):
        staged = stage_sheet(
            self.conn,
            guild_id="guild-zeus",
            game_key="zeus",
            sheet="distribution_rows",
            cells=ZEUS_CELLS,
            actor_id="user-zeus-operator",
            file_bytes=sheet_bytes(ZEUS_CELLS),
        )
        with self.assertRaises(ServiceError) as operator_denied:
            approve_mapping(self.conn, staged["batch_id"], "user-zeus-operator")
        self.assertEqual(operator_denied.exception.code, "forbidden")
        self.conn.execute(
            "UPDATE import_batches SET created_by = 'user-zeus-approver' WHERE batch_id = ?",
            (staged["batch_id"],),
        )
        with self.assertRaises(ServiceError) as same_person:
            approve_mapping(self.conn, staged["batch_id"], "user-zeus-approver")
        self.assertEqual(same_person.exception.code, "approver_must_differ")
        self.conn.execute(
            "UPDATE import_batches SET created_by = 'user-zeus-operator' WHERE batch_id = ?",
            (staged["batch_id"],),
        )
        approve_mapping(self.conn, staged["batch_id"], "user-zeus-approver")
        active = self.conn.execute(
            "SELECT policy_type FROM policy_versions WHERE guild_id = 'guild-zeus' AND status = 'active_for_new_events'"
        ).fetchall()
        self.assertEqual([row["policy_type"] for row in active], ["equal_split"])
        adopted = self.conn.execute(
            "SELECT params_json, note FROM policy_versions WHERE policy_type = 'weighted_power_attendance'"
        ).fetchone()
        params = json.loads(adopted["params_json"])
        self.assertEqual(params["adopted_from"], "input_cells")
        self.assertEqual(params["adopted_power"], "0.5")
        self.assertEqual(params["adopted_attendance"], "0.5")
        self.assertIn("Input cells", adopted["note"])
        self.assertEqual(
            self.conn.execute(
                "SELECT COUNT(*) FROM validation_issues WHERE code = 'policy_parameter_mismatch'"
            ).fetchone()[0],
            1,
        )

    def test_false_stays_unmarked_and_formula_is_not_evaluated(self):
        matrix = stage_sheet(
            self.conn,
            guild_id="guild-lordsnine",
            game_key="lordsnine",
            sheet="participation_matrix",
            cells=LORDSNINE_MATRIX,
            actor_id="user-lordsnine-operator",
            file_bytes=sheet_bytes(LORDSNINE_MATRIX),
        )
        approve_mapping(self.conn, matrix["batch_id"], "user-lordsnine-approver")
        unmarked = self.conn.execute(
            "SELECT COUNT(*) FROM participations WHERE status = 'unmarked'"
        ).fetchone()[0]
        self.assertGreater(unmarked, 0)
        points = stage_sheet(
            self.conn,
            guild_id="guild-lordsnine",
            game_key="lordsnine",
            sheet="point_rows",
            cells=LORDSNINE_POINTS,
            actor_id="user-lordsnine-operator",
            file_bytes=sheet_bytes(LORDSNINE_POINTS),
        )
        approve_mapping(self.conn, points["batch_id"], "user-lordsnine-approver")
        detail = self.conn.execute(
            "SELECT detail FROM validation_issues WHERE code = 'source_total_mismatch'"
        ).fetchone()["detail"]
        self.assertIn("100", detail)
        self.assertIn("90", detail)
        trade = stage_sheet(
            self.conn,
            guild_id="guild-hit2",
            game_key="hit2",
            sheet="trade_rows",
            cells=HIT2_TRADES,
            actor_id="user-hit2-operator",
            file_bytes=sheet_bytes(HIT2_TRADES),
        )
        approve_mapping(self.conn, trade["batch_id"], "user-hit2-approver")
        stored = self.conn.execute("SELECT written_amount_text, formula_text, status FROM trades").fetchone()
        self.assertEqual(stored["written_amount_text"], "11")
        self.assertIn("1.6", stored["formula_text"])
        self.assertEqual(stored["status"], "unresolved")
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM ledger_entries").fetchone()[0], 0)

    def test_ambiguous_name_is_not_merged(self):
        self.conn.execute(
            "INSERT INTO characters (character_id, guild_id, display_name) VALUES ('char-extra', 'guild-zeus', 'synthetic-alpha')"
        )
        staged = stage_sheet(
            self.conn,
            guild_id="guild-zeus",
            game_key="zeus",
            sheet="distribution_rows",
            cells=ZEUS_CELLS,
            actor_id="user-zeus-operator",
            file_bytes=sheet_bytes(ZEUS_CELLS),
        )
        approve_mapping(self.conn, staged["batch_id"], "user-zeus-approver")
        linked = self.conn.execute(
            """SELECT COUNT(*) FROM participations
               JOIN characters ON characters.character_id = participations.character_id
               WHERE characters.display_name = 'synthetic-alpha'"""
        ).fetchone()[0]
        self.assertEqual(linked, 0)
        self.assertEqual(
            self.conn.execute("SELECT COUNT(*) FROM validation_issues WHERE code = 'ambiguous_name'").fetchone()[0],
            1,
        )

    def test_settlement_posts_once_and_correction_keeps_the_original(self):
        participants = list(self.roster["characters"]["zeus"].values())
        created = create_equal_split(
            self.conn,
            guild_id="guild-zeus",
            event_name="sample new event",
            participant_ids=participants,
            budget_minor=100,
            currency="SAMPLE",
            actor_id="user-zeus-operator",
        )
        lines, remainder = split_even(100, participants)
        self.assertEqual(created["remainder_minor"], remainder)
        self.assertEqual(created["line_count"], len(lines))
        with self.assertRaises(ServiceError) as early:
            post_settlement(self.conn, created["run_id"], "user-zeus-operator", "key-1")
        self.assertEqual(early.exception.code, "settlement_not_approved")
        with self.assertRaises(ServiceError) as operator_denied:
            approve_settlement(self.conn, created["run_id"], "user-zeus-operator")
        self.assertEqual(operator_denied.exception.code, "approver_must_differ")
        self.conn.execute(
            "UPDATE settlement_runs SET created_by = 'user-zeus-approver' WHERE run_id = ?",
            (created["run_id"],),
        )
        with self.assertRaises(ServiceError) as same:
            approve_settlement(self.conn, created["run_id"], "user-zeus-approver")
        self.assertEqual(same.exception.code, "approver_must_differ")
        self.conn.execute(
            "UPDATE settlement_runs SET created_by = 'user-zeus-operator' WHERE run_id = ?",
            (created["run_id"],),
        )
        approve_settlement(self.conn, created["run_id"], "user-zeus-approver")
        member_before = read_guild(self.conn, "user-zeus-member", "guild-zeus")
        self.assertEqual(member_before["settlements"], [])
        self.assertEqual(member_before["drafts"], [])
        first = post_settlement(self.conn, created["run_id"], "user-zeus-operator", "key-1")
        second = post_settlement(self.conn, created["run_id"], "user-zeus-operator", "other-key")
        self.assertEqual(first["entry_count"], 4)
        self.assertEqual(second["entry_count"], 4)
        self.assertTrue(second["idempotent"])
        original = self.conn.execute(
            "SELECT entry_id, amount_minor FROM ledger_entries WHERE kind = 'credit' ORDER BY entry_id"
        ).fetchall()
        correct_posted(self.conn, created["run_id"], "user-zeus-approver", "sample correction")
        kept = self.conn.execute(
            "SELECT entry_id, amount_minor FROM ledger_entries WHERE kind = 'credit' ORDER BY entry_id"
        ).fetchall()
        self.assertEqual([tuple(row) for row in kept], [tuple(row) for row in original])
        view = read_guild(self.conn, "user-zeus-member", "guild-zeus")
        self.assertEqual(view["settlements"][0]["policy_type"], "equal_split")
        self.assertEqual(view["settlements"][0]["budget_minor"], 100)
        self.assertFalse(read_guild(self.conn, "user-outsider", "guild-zeus")["allowed"])
        self.assertNotIn("issues", read_guild(self.conn, "user-lordsnine-member", "guild-zeus"))

    def test_walk_entry_point(self):
        completed = subprocess.run(
            [sys.executable, "-m", "product.service.cli"],
            cwd=ROOT,
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertIn("policy_parameter_mismatch", completed.stdout)
        self.assertIn("source_total_mismatch", completed.stdout)
        self.assertIn("formula_not_applied", completed.stdout)
        self.assertIn("remainder_minor: 1", completed.stdout)
        self.assertIn("post_count: 4", completed.stdout)
        self.assertIn("repost_count: 4", completed.stdout)
        self.assertIn("outsider: denied", completed.stdout)
        self.assertIn("other_guild: denied", completed.stdout)
        self.assertIn("correction: original_kept", completed.stdout)


def _html_table(document: str, table_id: str) -> str:
    marker = f'id="{table_id}"'
    start = document.find(marker)
    if start < 0:
        return ""
    end = document.find("</table>", start)
    if end < 0:
        return document[start:]
    return document[start:end]


class WebTest(unittest.TestCase):
    def test_local_pages(self):
        from product.service import web
        from product.service.web import Handler, reset_scenario

        reset_scenario()
        server = HTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        port = server.server_address[1]
        try:
            health = urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=5)
            self.assertEqual(health.read(), b"ok\n")
            home = urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=5).read().decode("utf-8")
            for game in ("zeus", "lordsnine", "hit2"):
                self.assertIn(game, home)
            self.assertIn('id="entry"', home)
            self.assertIn("총무", home)
            self.assertNotIn("예산 100", home)
            self.assertNotIn('id="mine-table"', home)
            member = urllib.request.urlopen(
                f"http://127.0.0.1:{port}/g/g-zeus?actor=u-zeus-mem",
                timeout=5,
            ).read().decode("utf-8")
            self.assertIn('id="mine-table"', member)
            self.assertIn('id="week-table"', member)
            self.assertIn('id="month-table"', member)
            self.assertIn('id="review-table"', member)
            self.assertIn('id="combat"', member)
            self.assertNotIn('id="tonight"', member)
            self.assertNotIn("sheet-grid", member)
            posted = web.CONN.execute(
                """SELECT budget_minor, remainder_minor FROM settlement_runs
                   WHERE event_id = 'e-zeus-w1-mon' AND status = 'posted'"""
            ).fetchone()
            month = _html_table(member, "month-table")
            self.assertIn(f"<td>{posted['budget_minor']}</td>", month)
            self.assertIn(f"<td>{posted['remainder_minor']}</td>", month)
            self.assertNotIn('id="tonight"', member)
            self.assertIn('id="chat-form"', member)
            self.assertNotIn("synthetic-lordsnine", member)
            outsider = urllib.request.urlopen(
                f"http://127.0.0.1:{port}/g/g-zeus?actor=user-outsider",
                timeout=5,
            ).read().decode("utf-8")
            self.assertIn("이 세션은 g-zeus 를 볼 수 없다.", outsider)
            self.assertNotIn("예산 100", outsider)
            self.assertNotIn('id="mine-table"', outsider)
            other = urllib.request.urlopen(
                f"http://127.0.0.1:{port}/g/g-zeus?actor=u-lords-mem",
                timeout=5,
            ).read().decode("utf-8")
            self.assertIn("이 세션은 g-zeus 를 볼 수 없다.", other)
            self.assertNotIn("예산 100", other)
            self.assertNotIn('id="month-table"', other)
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
