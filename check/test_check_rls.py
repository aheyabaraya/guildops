#!/usr/bin/env python3
"""Drive the shipped RLS check."""

from __future__ import annotations

import importlib.util
import subprocess
import sys
import unittest
from pathlib import Path

CHECK_PATH = Path(__file__).resolve().parent / "check_rls.py"
ROOT = CHECK_PATH.parents[1]


def load_checker():
    spec = importlib.util.spec_from_file_location("guildops_check_rls", CHECK_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class RlsCheckTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = load_checker()

    def test_cli_accepts_rls_file(self):
        result = subprocess.run(
            [sys.executable, str(CHECK_PATH)],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("decision: ACCEPT", result.stdout)
        self.assertIn("anon: revoked", result.stdout)

    def test_missing_enable_is_rejected(self):
        apply_sql = (ROOT / "examples" / "db" / "review" / "apply.sql").read_text(encoding="utf-8")
        rls_sql = (ROOT / "examples" / "db" / "review" / "rls.sql").read_text(encoding="utf-8")
        broken = rls_sql.replace("ALTER TABLE games ENABLE ROW LEVEL SECURITY;", "")
        reasons = self.mod.evaluate(apply_sql, broken)
        self.assertIn("rls_table_missing", reasons)


if __name__ == "__main__":
    unittest.main()
