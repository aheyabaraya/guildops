"""Node/work-unit context renderer: order, hash, exclusions, belonging."""

from __future__ import annotations

import importlib.util
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONTEXT = Path(__file__).resolve().parent / "context_for_node.py"
RENDER_PATHS = [
    "ax-agent/model-context/SHARED.md",
    "ax-agent/model-context/applications/guildops-service.md",
    "ax-agent/model-context/nodes/structure.md",
    "ax-agent/model-context/work_units/feature_split.md",
    "ax-agent/model-output/feature_split.schema.json",
]
OTHER_NODES = (
    "frame",
    "evidence",
    "findings",
    "options",
    "human_packet",
    "implement",
    "judge_result",
    "handoff",
)


def load_context():
    spec = importlib.util.spec_from_file_location("ax_agent_context_for_node_test", CONTEXT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ContextForNodeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ctx = load_context()

    def test_render_context_order_and_hash(self):
        text1, hash1 = self.ctx.render_context(
            "structure", "guildops-service", "feature_split"
        )
        text2, hash2 = self.ctx.render_context(
            "structure", "guildops-service", "feature_split"
        )
        self.assertEqual(hash1, hash2)
        self.assertEqual(text1, text2)
        headers = [line[4:].strip() for line in text1.splitlines() if line.startswith("### ")]
        self.assertEqual(headers, RENDER_PATHS)
        self.assertTrue(text1.endswith(f"context_hash: {hash1}\n"))
        pack = ROOT / "ax-agent" / "model-context" / "work_units" / "feature_split.md"
        original = pack.read_text(encoding="utf-8")
        try:
            pack.write_text(original + "x", encoding="utf-8")
            text3, hash3 = self.ctx.render_context(
                "structure", "guildops-service", "feature_split"
            )
            self.assertNotEqual(hash1, hash3)
            self.assertNotEqual(text1, text3)
        finally:
            pack.write_text(original, encoding="utf-8")

    def test_render_context_excludes_other_packs(self):
        text, _digest = self.ctx.render_context(
            "structure", "guildops-service", "feature_split"
        )
        headers = [line[4:].strip() for line in text.splitlines() if line.startswith("### ")]
        self.assertEqual(headers, RENDER_PATHS)
        joined = "\n".join(headers)
        self.assertNotIn("ax-agent/feature-context/features/", joined)
        self.assertNotIn("var/", joined)
        self.assertNotIn("AGENTS.md", joined)
        for node_id in OTHER_NODES:
            self.assertFalse(any(f"nodes/{node_id}.md" in header for header in headers))
        self.assertNotIn("### AGENTS.md", text)
        self.assertNotIn("### ax-agent/AGENTS.md", text)

    def test_work_unit_must_belong_to_node(self):
        result = subprocess.run(
            [
                sys.executable,
                "ax-agent/context_for_node.py",
                "options",
                "guildops-service",
                "--work-unit",
                "feature_split",
            ],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("work unit does not belong to node", result.stderr)
        ok = subprocess.run(
            [
                sys.executable,
                "ax-agent/context_for_node.py",
                "structure",
                "guildops-service",
                "--work-unit",
                "feature_split",
            ],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
        self.assertIn("ax-agent/model-context/work_units/feature_split.md", ok.stdout)
        self.assertIn("ax-agent/model-output/feature_split.schema.json", ok.stdout)


if __name__ == "__main__":
    unittest.main()
