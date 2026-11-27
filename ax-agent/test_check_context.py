"""Work-unit pack lists and examples must match schema and triage constants."""

from __future__ import annotations

import importlib.util
import json
import unittest
from pathlib import Path

CHECKER = Path(__file__).resolve().parent / "check_context.py"


def load_check_context():
    spec = importlib.util.spec_from_file_location("ax_agent_check_context", CHECKER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class WorkUnitPackTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = load_check_context()

    def test_work_unit_pack_lists_match_constants_and_schema(self):
        reasons = self.mod.check_allowed_lists("feature_split")
        self.assertEqual(reasons, [])
        heading_reasons = self.mod.check_headings(
            self.mod.pack_path("feature_split").read_text(encoding="utf-8")
        )
        self.assertEqual(heading_reasons, [])

    def test_work_unit_examples_pass_output_schema(self):
        reasons = self.mod.check_examples("feature_split")
        self.assertEqual(reasons, [])

    def test_output_schema_is_cli_compatible(self):
        schema = json.loads(
            self.mod.schema_path("feature_split").read_text(encoding="utf-8")
        )
        self.assertEqual(schema.get("type"), "object")
        self.assertNotIn("$schema", schema)
        items = (schema.get("properties") or {}).get("items") or {}
        self.assertEqual(items.get("type"), "array")
        self.assertIn("items", schema.get("required") or [])
        self.assertIsInstance(items.get("items"), dict)


if __name__ == "__main__":
    unittest.main()
