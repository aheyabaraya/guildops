"""The shipped node checker accepts one good output and rejects three bad ones."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHECKER = Path(__file__).resolve().parent / "check_node_output.py"
FIXTURES = Path(__file__).resolve().parent / "fixtures"


def load_checker():
    spec = importlib.util.spec_from_file_location("ax_agent_check_node_output", CHECKER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class NodeOutputTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.check = load_checker()

    def test_graph_keeps_human_packet_before_implement(self):
        reasons = self.check.check_graph()
        self.assertEqual(reasons, [])
        graph = self.check.load_graph()
        self.assertLess(
            graph["order"].index("human_packet"),
            graph["order"].index("implement"),
        )

    def test_cli_accepts_one_good_output(self):
        result = subprocess.run(
            [sys.executable, "ax-agent/check_node_output.py", "ax-agent/fixtures/good-frame.json"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("ACCEPT", result.stdout)

    def test_missing_judgment_is_rejected(self):
        payload = json.loads((FIXTURES / "bad-missing-judgment.json").read_text(encoding="utf-8"))
        self.assertIn("missing_judgment", self.check.evaluate(payload))

    def test_missing_evidence_is_rejected(self):
        payload = json.loads((FIXTURES / "bad-missing-evidence.json").read_text(encoding="utf-8"))
        self.assertIn("missing_evidence", self.check.evaluate(payload))

    def test_approved_amount_status_is_rejected(self):
        payload = json.loads((FIXTURES / "bad-approved-amount.json").read_text(encoding="utf-8"))
        self.assertIn("approved_amount", self.check.evaluate(payload))


if __name__ == "__main__":
    unittest.main()
