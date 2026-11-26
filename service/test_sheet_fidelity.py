"""Sheet fidelity recomputes formulas. Calls python3 -m service.sheet_fidelity."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from service.test_sheet_inventory import write_xlsx

ROOT = Path(__file__).resolve().parents[1]
CHECKER = ROOT / "ax-agent" / "check_node_output.py"
PRIVATE = "SYNTH_PRIVATE_합성값"


def load_checker():
    spec = importlib.util.spec_from_file_location("guildops_check_node_output_fidelity", CHECKER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class SheetFidelityTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.dir = Path(self.folder.name)

    def tearDown(self):
        self.folder.cleanup()

    def _book(self, name="synth.xlsx"):
        return self.dir / name

    def _run(self, files, game="zeus"):
        out = self.dir / "sheet-fidelity.json"
        cmd = [sys.executable, "-m", "service.sheet_fidelity"]
        games = [game] if isinstance(game, str) else list(game)
        for item in games:
            cmd.extend(["--game", item])
        cmd.extend(["--out", str(out)])
        cmd.extend(str(path) for path in files)
        result = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, check=False)
        doc = None
        if out.is_file():
            doc = json.loads(out.read_text(encoding="utf-8"))
        return result, out, doc

    def test_fidelity_matches_when_cache_is_correct(self):
        path = self._book()
        write_xlsx(
            path,
            [
                {
                    "name": "SynthOk",
                    "cells": [
                        {"r": "A1", "v": "1"},
                        {"r": "A2", "v": "2"},
                        {"r": "B1", "f": "SUM(A1:A2)", "v": "3"},
                        {"r": "B2", "f": "A1*2", "v": "2"},
                    ],
                }
            ],
        )
        result, _, doc = self._run([path])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        book = doc["workbooks"][0]
        self.assertEqual(book["totals"]["mismatch"], 0)
        self.assertEqual(book["totals"]["match"], 2)
        self.assertTrue(book["tabs"][0]["fully_matched"])

    def test_fidelity_detects_tampered_cache(self):
        path = self._book()
        write_xlsx(
            path,
            [
                {
                    "name": "SynthBad",
                    "cells": [
                        {"r": "A1", "v": "1"},
                        {"r": "B1", "f": "A1*2", "v": "99"},
                    ],
                }
            ],
        )
        result, _, doc = self._run([path])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        tab = doc["workbooks"][0]["tabs"][0]
        self.assertEqual(doc["workbooks"][0]["totals"]["mismatch"], 1)
        self.assertEqual(tab["mismatch_cells"], ["B1"])
        self.assertFalse(tab["fully_matched"])

    def test_fidelity_recomputes_chained_formulas_not_cache(self):
        path = self._book()
        write_xlsx(
            path,
            [
                {
                    "name": "SynthChain",
                    "cells": [
                        {"r": "A1", "v": "3"},
                        {"r": "B1", "f": "A1*2", "v": "99"},
                        {"r": "C1", "f": "B1+1", "v": "7"},
                    ],
                }
            ],
        )
        result, _, doc = self._run([path])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        tab = doc["workbooks"][0]["tabs"][0]
        self.assertEqual(tab["mismatch_cells"], ["B1"])
        self.assertEqual(doc["workbooks"][0]["totals"]["mismatch"], 1)
        self.assertEqual(doc["workbooks"][0]["totals"]["match"], 1)

    def test_fidelity_unsupported_and_dependents(self):
        path = self._book()
        write_xlsx(
            path,
            [
                {
                    "name": "SynthQuery",
                    "cells": [
                        {"r": "A1", "v": "1"},
                        {"r": "B1", "f": 'QUERY(A1:A1,"select A")', "v": "1"},
                        {"r": "C1", "f": "B1+1", "v": "2"},
                    ],
                }
            ],
        )
        result, _, doc = self._run([path])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        totals = doc["workbooks"][0]["totals"]
        self.assertEqual(totals["unsupported"], 2)
        self.assertEqual(totals["match"], 0)
        reasons = doc["workbooks"][0]["unsupported_reasons"]
        self.assertEqual(reasons.get("function:QUERY"), 1)
        self.assertEqual(reasons.get("depends_on_unsupported"), 1)

    def test_fidelity_uncomparable_without_cache(self):
        path = self._book()
        write_xlsx(
            path,
            [
                {
                    "name": "SynthNoCache",
                    "cells": [
                        {"r": "A1", "v": "1"},
                        {"r": "B1", "f": "A1+1"},
                    ],
                }
            ],
        )
        result, _, doc = self._run([path])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(doc["workbooks"][0]["totals"]["uncomparable"], 1)
        self.assertEqual(doc["workbooks"][0]["totals"]["match"], 0)
        self.assertEqual(doc["workbooks"][0]["totals"]["mismatch"], 0)

    def test_fidelity_display_only_sparkline(self):
        path = self._book()
        write_xlsx(
            path,
            [
                {
                    "name": "SynthSpark",
                    "cells": [
                        {"r": "A1", "v": "1"},
                        {"r": "B1", "f": "SPARKLINE(A1)", "v": "1"},
                    ],
                }
            ],
        )
        result, _, doc = self._run([path])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(doc["workbooks"][0]["totals"]["display_only"], 1)
        self.assertEqual(doc["workbooks"][0]["totals"]["match"], 0)

    def test_fidelity_circular_reference(self):
        path = self._book()
        write_xlsx(
            path,
            [
                {
                    "name": "SynthCirc",
                    "cells": [
                        {"r": "A1", "f": "B1+1", "v": "1"},
                        {"r": "B1", "f": "A1+1", "v": "2"},
                    ],
                }
            ],
        )
        result, _, doc = self._run([path])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(doc["workbooks"][0]["totals"]["unsupported"], 2)
        self.assertEqual(doc["workbooks"][0]["unsupported_reasons"].get("circular"), 2)

    def test_fidelity_google_dummyfunction_and_spill(self):
        path = self._book()
        write_xlsx(
            path,
            [
                {
                    "name": "SynthDummy",
                    "cells": [
                        {"r": "A1", "v": "1"},
                        {"r": "A2", "v": "2"},
                        {"r": "A3", "v": "3"},
                        {"r": "A4", "v": "4"},
                        {"r": "A5", "v": "5"},
                        {
                            "r": "B1",
                            "f": 'IFERROR(__xludf.DUMMYFUNCTION("FILTER(A1:A5,A1:A5>2)"),9)',
                            "v": "3",
                        },
                        {
                            "r": "B2",
                            "f": 'IFERROR(__xludf.DUMMYFUNCTION("""COMPUTED_VALUE"""),9)',
                            "v": "4",
                        },
                    ],
                }
            ],
        )
        result, _, doc = self._run([path])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        totals = doc["workbooks"][0]["totals"]
        self.assertEqual(totals["match"], 1)
        self.assertEqual(totals["spill_of"], 1)
        self.assertEqual(totals["mismatch"], 0)
        path2 = self._book("synth-spill-bad.xlsx")
        write_xlsx(
            path2,
            [
                {
                    "name": "SynthDummyBad",
                    "cells": [
                        {"r": "A1", "v": "1"},
                        {"r": "A2", "v": "2"},
                        {"r": "A3", "v": "3"},
                        {"r": "A4", "v": "4"},
                        {"r": "A5", "v": "5"},
                        {
                            "r": "B1",
                            "f": 'IFERROR(__xludf.DUMMYFUNCTION("FILTER(A1:A5,A1:A5>2)"),9)',
                            "v": "3",
                        },
                        {
                            "r": "B2",
                            "f": 'IFERROR(__xludf.DUMMYFUNCTION("""COMPUTED_VALUE"""),9)',
                            "v": "8",
                        },
                    ],
                }
            ],
        )
        result2, _, doc2 = self._run([path2])
        self.assertEqual(result2.returncode, 0, result2.stdout + result2.stderr)
        self.assertEqual(doc2["workbooks"][0]["totals"]["match"], 1)
        self.assertEqual(doc2["workbooks"][0]["totals"]["mismatch"], 1)
        self.assertEqual(doc2["workbooks"][0]["tabs"][0]["mismatch_cells"], ["B2"])

    def test_fidelity_array_formula_ref_range(self):
        path = self._book()
        write_xlsx(
            path,
            [
                {
                    "name": "SynthArray",
                    "cells": [
                        {"r": "C1", "f": "SEQUENCE(3)", "f_t": "array", "f_ref": "C1:C3", "v": "1"},
                        {"r": "C2", "v": "2"},
                        {"r": "C3", "v": "3"},
                    ],
                }
            ],
        )
        result, _, doc = self._run([path])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        totals = doc["workbooks"][0]["totals"]
        self.assertEqual(totals["formula_cells"], 3)
        self.assertEqual(totals["match"], 3)
        self.assertEqual(totals["mismatch"], 0)

    def test_fidelity_shared_formula_children(self):
        path = self._book()
        write_xlsx(
            path,
            [
                {
                    "name": "SynthShared",
                    "cells": [
                        {"r": "A1", "v": "3"},
                        {"r": "A2", "v": "4"},
                        {
                            "r": "B1",
                            "f": "A1*2",
                            "f_t": "shared",
                            "f_si": "0",
                            "f_ref": "B1:B2",
                            "v": "6",
                        },
                        {"r": "B2", "f_t": "shared", "f_si": "0", "v": "8"},
                    ],
                }
            ],
        )
        result, _, doc = self._run([path])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        totals = doc["workbooks"][0]["totals"]
        self.assertEqual(totals["match"], 2)
        self.assertEqual(totals["mismatch"], 0)

    def test_fidelity_output_has_no_values(self):
        path = self._book()
        write_xlsx(
            path,
            [
                {
                    "name": "SynthPrivate",
                    "cells": [
                        {"r": "A1", "t": "str", "v": PRIVATE},
                        {"r": "B1", "f": f'IF(A1="{PRIVATE}",1,0)', "v": "987654321"},
                    ],
                }
            ],
        )
        result, out, doc = self._run([path])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        blob = json.dumps(doc, ensure_ascii=False) + result.stdout + result.stderr + out.read_text(
            encoding="utf-8"
        )
        self.assertNotIn(PRIVATE, blob)
        self.assertNotIn("987654321", blob)

    def test_fidelity_is_deterministic(self):
        path = self._book()
        write_xlsx(
            path,
            [{"name": "SynthOnce", "cells": [{"r": "A1", "f": "SUM(1,2)", "v": "3"}]}],
        )
        first = self._run([path])
        self.assertEqual(first[0].returncode, 0, first[0].stdout + first[0].stderr)
        first_bytes = first[1].read_bytes()
        first[1].unlink()
        second = self._run([path])
        self.assertEqual(second[0].returncode, 0, second[0].stdout + second[0].stderr)
        self.assertEqual(first[2]["report_hash"], second[2]["report_hash"])
        self.assertEqual(first_bytes, second[1].read_bytes())

    def test_fidelity_output_passes_artifact_check(self):
        path = self._book()
        write_xlsx(
            path,
            [
                {
                    "name": "SynthCheck",
                    "cells": [
                        {"r": "A1", "v": "1"},
                        {"r": "B1", "f": "SUM(A1)", "v": "1"},
                    ],
                }
            ],
        )
        result, _, doc = self._run([path])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        reasons = load_checker().check_artifact("fidelity_report", doc)
        self.assertEqual(reasons, [])
        self.assertIn("cell_values_written: no", result.stdout)
        self.assertRegex(
            result.stdout,
            r"workbook 1: formula_cells \d+, match \d+, mismatch \d+, unsupported \d+, uncomparable \d+, display_only \d+, spill \d+, match_rate_comparable ",
        )

    def test_fidelity_error_text_cache_matches_engine_error(self):
        path = self._book()
        write_xlsx(
            path,
            [
                {
                    "name": "SynthErrText",
                    "cells": [
                        {"r": "A1", "f": "1/0", "t": "str", "v": "#DIV/0!"},
                        {"r": "A2", "f": "1/0", "t": "str", "v": "#N/A"},
                        {"r": "A3", "f": "1/0", "t": "str", "v": "#DIV/0"},
                    ],
                }
            ],
        )
        result, _, doc = self._run([path])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        book = doc["workbooks"][0]
        self.assertEqual(book["totals"]["match"], 1)
        self.assertEqual(book["totals"]["mismatch"], 2)
        self.assertEqual(book["tabs"][0]["mismatch_cells"], ["A2", "A3"])

    def test_fidelity_missing_sheet_is_unsupported(self):
        path = self._book()
        write_xlsx(
            path,
            [
                {
                    "name": "SynthHere",
                    "cells": [
                        {"r": "A1", "v": "1"},
                        {"r": "B1", "f": "NoSuchTab!A1", "v": "1"},
                        {"r": "C1", "f": "B1+1", "v": "2"},
                        {"r": "D1", "f": "SynthHere!A1", "v": "1"},
                        {"r": "E1", "f": "synthhere!A1", "v": "1"},
                    ],
                }
            ],
        )
        result, _, doc = self._run([path])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        book = doc["workbooks"][0]
        self.assertEqual(book["totals"]["unsupported"], 2)
        self.assertEqual(book["totals"]["match"], 2)
        self.assertEqual(book["unsupported_reasons"].get("missing_sheet"), 1)
        self.assertEqual(book["unsupported_reasons"].get("depends_on_unsupported"), 1)
        self.assertEqual(load_checker().check_artifact("fidelity_report", doc), [])

    def test_fidelity_performance_20k_cells(self):
        path = self._book("synth-20k.xlsx")
        cells = [{"r": "A1", "v": "1"}]
        cells.append(
            {
                "r": "B1",
                "f": "COUNTIF(A:A,1)",
                "f_t": "shared",
                "f_si": "0",
                "f_ref": "B1:B20000",
                "v": "1",
            }
        )
        for row in range(2, 20001):
            cells.append({"r": f"B{row}", "f_t": "shared", "f_si": "0", "v": "1"})
        write_xlsx(path, [{"name": "SynthPerf", "cells": cells}])
        started = time.perf_counter()
        result, _, doc = self._run([path])
        elapsed = time.perf_counter() - started
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertGreaterEqual(doc["workbooks"][0]["totals"]["formula_cells"], 20000)
        self.assertLess(elapsed, 60)


if __name__ == "__main__":
    unittest.main()
