#!/usr/bin/env python3
"""Drive the shipped PR docs/version check."""

from __future__ import annotations

import importlib.util
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

CHECK_PATH = Path(__file__).resolve().parent / "check_pr_docs.py"
ROOT = CHECK_PATH.parents[1]


def load_checker():
    spec = importlib.util.spec_from_file_location("guildops_check_pr_docs", CHECK_PATH)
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


class PrDocsCheckTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = load_checker()

    def test_cli_accepts_current_tree(self):
        result = run_cli(ROOT)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("decision: ACCEPT", result.stdout)

    def test_version_mismatch_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            dest = Path(folder)
            self._copy_tree(dest)
            (dest / "VERSION").write_text(
                re.sub(r"foundation_version=\S+", "foundation_version=0.9.9", (ROOT / "VERSION").read_text(encoding="utf-8")),
                encoding="utf-8",
            )
            reasons = self.mod.evaluate(dest)
            self.assertIn("version_sources_disagree", reasons)

    def test_stale_next_claim_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            dest = Path(folder)
            self._copy_tree(dest)
            next_path = dest / "NEXT.md"
            next_path.write_text(
                next_path.read_text(encoding="utf-8") + "\n챗봇 안내는 아직 없다\n",
                encoding="utf-8",
            )
            reasons = self.mod.evaluate(dest)
            self.assertIn("next_stale_current_claim", reasons)

    def test_unapproved_claim_after_approval_is_rejected(self):
        # D106: VERSION says approved, so NEXT/STATUS may not still say the contract is not min-approved.
        with tempfile.TemporaryDirectory() as folder:
            dest = Path(folder)
            self._copy_tree(dest)
            self.assertNotIn("contract_approval_stale", self.mod.evaluate(dest))
            next_path = dest / "NEXT.md"
            next_path.write_text(
                next_path.read_text(encoding="utf-8") + "\n매핑 계약은 `0.1.0-unapproved`이고 min 승인이 아니다.\n",
                encoding="utf-8",
            )
            self.assertIn("contract_approval_stale", self.mod.evaluate(dest))

    def test_missing_current_versions_section_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            dest = Path(folder)
            self._copy_tree(dest)
            (dest / "wiki" / "versions.md").write_text("# 버전\n\n표 없음\n", encoding="utf-8")
            reasons = self.mod.evaluate(dest)
            self.assertIn("versions_missing_current_section", reasons)

    def _copy_tree(self, dest: Path) -> None:
        for rel in (
            "VERSION",
            "STATUS.md",
            "NEXT.md",
            "AGENTS.md",
            "CHANGELOG.md",
            "wiki/INDEX.md",
            "wiki/decisions.md",
            "wiki/status.md",
            "wiki/versions.md",
            "wiki/sources/vision/PURPOSE.md",
            "wiki/sources/docs/FUNCTIONAL_SPEC.md",
            "wiki/sources/docs/REQUIREMENTS.md",
            "wiki/sources/docs/ARCHITECTURE.md",
            "wiki/sources/docs/DASHBOARD_SPEC.md",
            "wiki/sources/docs/SHEET_MERGE.md",
            "wiki/sources/docs/SERVICE_GAPS.md",
            "ax-agent/feature-context/MODEL_CONTEXT.md",
            "ax-agent/feature-context/contracts/mapping-proposal.v0.1.unapproved.json",
            "ax-agent/feature-context/contracts/mapping-proposal.foundation-0.3.0.json",
            "ax-agent/feature-context/contracts/mapping-proposal.foundation-0.3.1.json",
            "ax-agent/feature-context/contracts/mapping-proposal.foundation-0.4.0.json",
            "ax-agent/model-context/SHARED.md",
            "goals/archive/README.md",
            "check/check_mapping_proposal.py",
            "wiki/sources/implementation/GuildOps_AX_Data_Architecture_Implementation_Plan_v0.4.md",
            "wiki/sources/implementation/GuildOps_AX_Service_Face_and_Graph_v0.5.md",
        ):
            src = ROOT / rel
            target = dest / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(src, target)
        for rel in (
            "ax-agent/feature-context/features",
            "ax-agent/model-context/nodes",
            "goals/archive/plans",
        ):
            (dest / rel).mkdir(parents=True, exist_ok=True)
            marker = dest / rel / ".keep"
            marker.write_text("keep\n", encoding="utf-8")


if __name__ == "__main__":
    unittest.main()
