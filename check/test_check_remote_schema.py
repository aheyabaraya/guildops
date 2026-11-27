#!/usr/bin/env python3
"""Drive the shipped remote-schema check, including its CLI."""

from __future__ import annotations

import importlib.util
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

CHECK_PATH = Path(__file__).resolve().parent / "check_remote_schema.py"
ROOT = CHECK_PATH.parents[1]


def load_checker():
    spec = importlib.util.spec_from_file_location("guildops_check_remote_schema", CHECK_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {CHECK_PATH}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run_cli(cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(CHECK_PATH)],
        cwd=cwd,
        check=False,
        capture_output=True,
        text=True,
    )


class RemoteSchemaCheckTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = load_checker()

    def test_cli_accepts_aligned_packet_and_does_not_apply(self):
        result = run_cli(ROOT)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("decision: ACCEPT", result.stdout)
        self.assertIn("applied: no", result.stdout)
        self.assertIn("source_of_truth: sqlite", result.stdout)
        self.assertIn("project: ax-guildops", result.stdout)

    def test_sqlite_prisma_and_apply_share_table_names(self):
        sqlite_names = self.mod.table_names(
            (ROOT / "examples" / "db" / "draft" / "schema.sql").read_text(encoding="utf-8")
        )
        apply_names = self.mod.table_names(
            (ROOT / "examples" / "db" / "review" / "apply.sql").read_text(encoding="utf-8")
        )
        prisma_names = self.mod.prisma_tables(
            (ROOT / "product" / "db" / "prisma" / "schema.prisma").read_text(encoding="utf-8")
        )
        self.assertEqual(sqlite_names, apply_names)
        self.assertEqual(set(sqlite_names), set(prisma_names))
        self.assertIn("source_workbooks", sqlite_names)
        self.assertIn("character_specs", sqlite_names)
        self.assertEqual(len(sqlite_names), len(set(sqlite_names)))

    def test_wrong_project_and_missing_human_are_refused(self):
        forbidden = self.mod.apply_remote("aheyabaraya_prod", True)
        self.assertFalse(forbidden["applied"])
        self.assertIn("forbidden_project", forbidden["reasons"])
        unapproved = self.mod.apply_remote("ax-guildops", False)
        self.assertFalse(unapproved["applied"])
        self.assertIn("human_packet_required", unapproved["reasons"])
        other = self.mod.apply_remote("some-other-project", True)
        self.assertFalse(other["applied"])
        self.assertIn("project_not_allowed", other["reasons"])

    def test_open_gate_still_does_not_apply(self):
        allowed = self.mod.apply_remote("ax-guildops", True)
        self.assertFalse(allowed["applied"])
        self.assertTrue(allowed["allowed"])
        self.assertIn("apply_is_human_action", allowed["reasons"])

    def test_apply_sql_has_no_insert(self):
        sql = (ROOT / "examples" / "db" / "review" / "apply.sql").read_text(encoding="utf-8")
        self.assertIsNone(self.mod.INSERT_STMT.search(sql))
        self.assertIn("ax-guildops", sql)
        self.assertIn("aheyabaraya_prod", sql)

    def test_security_gaps_stay_open(self):
        text = (ROOT / "wiki" / "sources" / "docs" / "SERVICE_GAPS.md").read_text(encoding="utf-8")
        self.assertEqual(self.mod.gap_reasons(text), [])
        for gap_id in ("G1", "G2", "G3", "G4"):
            self.assertRegex(text, rf"\| {gap_id} \|.*\| 열림")

    def test_token_filename_in_tree_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "ok.txt").write_text("note", encoding="utf-8")
            self.assertEqual(self.mod.token_file_reasons(root), [])
            secret = root / "supabase.token"
            secret.write_text("nope", encoding="utf-8")
            self.assertEqual(self.mod.token_file_reasons(root), ["secret_file_in_repo"])

    def test_table_name_drift_is_rejected(self):
        sqlite_sql = (ROOT / "examples" / "db" / "draft" / "schema.sql").read_text(encoding="utf-8")
        prisma_text = (ROOT / "product" / "db" / "prisma" / "schema.prisma").read_text(encoding="utf-8")
        apply_sql = (ROOT / "examples" / "db" / "review" / "apply.sql").read_text(encoding="utf-8")
        packet = (ROOT / "examples" / "db" / "review" / "PACKET.md").read_text(encoding="utf-8")
        drifted = apply_sql.replace("CREATE TABLE games", "CREATE TABLE games_other", 1)
        reasons = self.mod.alignment_reasons(sqlite_sql, prisma_text, drifted, packet)
        self.assertIn("table_names_disagree", reasons)

    def test_thin_packet_is_rejected(self):
        sqlite_sql = (ROOT / "examples" / "db" / "draft" / "schema.sql").read_text(encoding="utf-8")
        prisma_text = (ROOT / "product" / "db" / "prisma" / "schema.prisma").read_text(encoding="utf-8")
        apply_sql = (ROOT / "examples" / "db" / "review" / "apply.sql").read_text(encoding="utf-8")
        thin = "Phase 0. ax-guildops. aheyabaraya_prod.\n"
        reasons = self.mod.alignment_reasons(sqlite_sql, prisma_text, apply_sql, thin)
        self.assertIn("packet_too_thin", reasons)

    def test_store_stays_sqlite(self):
        from product.service.store import active_backend, connect, remote_project, source_of_truth

        self.assertEqual(active_backend({}), "sqlite")
        self.assertEqual(source_of_truth({}), "sqlite")
        self.assertEqual(active_backend({"GUILDOPS_STORE": "remote"}), "remote")
        self.assertEqual(remote_project("ax-guildops"), "ax-guildops")
        with self.assertRaises(ValueError):
            remote_project("aheyabaraya_prod")
        conn = connect()
        try:
            self.assertIsInstance(conn, sqlite3.Connection)
            row = conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'source_workbooks'"
            ).fetchone()
            self.assertIsNotNone(row)
        finally:
            conn.close()


if __name__ == "__main__":
    unittest.main()
