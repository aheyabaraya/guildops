"""Server context manifest: matches the renderer, never lists the feature tree, and goes stale loudly."""

from __future__ import annotations

import copy
import importlib.util
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def load(name: str):
    spec = importlib.util.spec_from_file_location(f"ax_agent_{name}_manifest_test", HERE / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ContextManifestTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = load("context_manifest")
        cls.ctx = load("context_for_node")
        cls.doc = cls.mod.build()

    def test_three_model_units_with_renderer_hashes(self):
        self.assertEqual({u["work_unit"] for u in self.doc["units"]}, {"feature_split", "agent_review", "missing_tab", "rate_hypothesis", "power_column"})
        for unit in self.doc["units"]:
            _text, digest = self.ctx.render_context(unit["node"], "guildops-service", unit["work_unit"])
            self.assertEqual(unit["context_hash"], digest, unit["work_unit"])

    def test_feature_tree_never_listed(self):
        self.assertEqual(self.mod.problems(self.doc), [])
        bad = copy.deepcopy(self.doc)
        bad["units"][0]["files"].append({"path": "ax-agent/feature-context/MODEL_CONTEXT.md", "sha256": "0", "bytes": 1})
        self.assertIn("feature_tree:ax-agent/feature-context/MODEL_CONTEXT.md", self.mod.problems(bad))

    def test_each_unit_pack_carries_its_output_schema(self):
        bad = copy.deepcopy(self.doc)
        bad["units"][0]["output_schema"] = "ax-agent/model-output/other.schema.json"
        self.assertTrue(any(r.startswith("schema_not_in_pack") for r in self.mod.problems(bad)))

    def test_committed_manifest_is_current(self):
        result = subprocess.run(
            [sys.executable, str(HERE / "context_manifest.py"), "--check"],
            capture_output=True, text=True, cwd=ROOT, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_changed_pack_text_changes_the_hash(self):
        first = copy.deepcopy(self.doc)
        first["units"][0]["context_hash"] = "x"
        self.assertNotEqual(self.mod.render(first), self.mod.render(self.doc))


if __name__ == "__main__":
    unittest.main()
