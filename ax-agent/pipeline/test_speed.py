"""Speed (2026-12-01): the findings node computes from the workbook the evidence node already read.

Run: product/bin/ax-pipeline test. Synthetic workbooks only.
Bad cases that must fail: findings reading the workbook XML again (on a real book that cost minutes), and a
findings without the evidence read (a resumed run) giving a different fidelity report than one with it.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for extra in (str(ROOT), str(HERE.parent)):
    if extra not in sys.path:
        sys.path.insert(0, extra)

try:
    import langgraph  # noqa: F401
except ModuleNotFoundError:
    raise unittest.SkipTest("needs .venv with requirements-agent.txt; run product/bin/ax-pipeline test")

from pipeline import run_pipeline  # noqa: E402
from pipeline import nodes as node_mod  # noqa: E402
from pipeline import test_graph as tg  # noqa: E402  (module import: its GraphTest must not be collected twice)
from product.service.formula import workbook as workbook_mod  # noqa: E402


class FindingsReusesEvidenceTest(unittest.TestCase):
    setUp = tg.GraphTest.setUp
    tearDown = tg.GraphTest.tearDown
    request = tg.GraphTest.request

    def test_evidence_and_findings_read_the_workbook_once(self):
        real = workbook_mod.read_xlsx
        reads: list[str] = []
        at: dict[str, int] = {}

        def counting(path, index):
            reads.append(str(path))
            return real(path, index)

        def on_step(node, _summary):
            at[node] = len(reads)

        with mock.patch.object(workbook_mod, "read_xlsx", counting):
            result = run_pipeline(self.request(tg.simple_book(self.dir / "book.xlsx")), on_step=on_step)
        self.assertEqual(result["status"], "confirmed", result["issue_summary"])
        self.assertEqual(at["evidence"], 1)
        self.assertEqual(at["findings"], 1, "findings read the workbook again")

    def _report(self, *, drop_memo: bool) -> tuple[str, bool]:
        from pipeline import initial_state

        state = initial_state(self.request(tg.simple_book(self.dir / "book.xlsx")))
        state.update(node_mod.frame(state))
        state.update(node_mod.evidence(state))
        if drop_memo:
            node_mod.release_memo(state["run_id"])
        out = node_mod.findings(state)
        node_mod.release_memo(state["run_id"])
        return out["artifacts"]["fidelity_report"]["sha256"], out["strict_pass"]

    def test_a_resumed_findings_gives_the_same_report(self):
        self.assertEqual(self._report(drop_memo=False), self._report(drop_memo=True))


if __name__ == "__main__":
    unittest.main()
