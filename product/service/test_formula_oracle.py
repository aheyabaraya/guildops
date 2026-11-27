"""Oracle workbook tool and Google answer-vector tests. Synthetic values only."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from product.service.formula.functions import DISPLAY_ONLY, SUPPORTED
from product.service.test_sheet_inventory import write_xlsx

ROOT = Path(__file__).resolve().parents[2]
CASES = ROOT / "examples" / "ax-agent" / "oracle" / "cases.json"
GOOGLE_ORACLE = ROOT / "examples" / "ax-agent" / "oracle" / "google_oracle.json"
GOOGLE_ORACLE_V2 = ROOT / "examples" / "ax-agent" / "oracle" / "google_oracle_v2.json"
GOOGLE_ORACLE_V3 = ROOT / "examples" / "ax-agent" / "oracle" / "google_oracle_v3.json"
GOOGLE_ORACLE_V4 = ROOT / "examples" / "ax-agent" / "oracle" / "google_oracle_v4.json"
GOOGLE_ORACLE_V5 = ROOT / "examples" / "ax-agent" / "oracle" / "google_oracle_v5.json"
CASES_V2 = ROOT / "examples" / "ax-agent" / "oracle" / "cases_v2.json"
CASES_V3 = ROOT / "examples" / "ax-agent" / "oracle" / "cases_v3.json"
CASES_V4 = ROOT / "examples" / "ax-agent" / "oracle" / "cases_v4.json"
CASES_V5 = ROOT / "examples" / "ax-agent" / "oracle" / "cases_v5.json"
TOOL = ROOT / "check" / "formula_oracle.py"


def _run(args, cwd=ROOT):
    return subprocess.run(
        [sys.executable, str(TOOL), *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )


class FormulaOracleTest(unittest.TestCase):
    def test_cases_json_has_minimum_400_and_all_functions(self):
        data = json.loads(CASES.read_text(encoding="utf-8"))
        cases = data["cases"]
        self.assertGreaterEqual(len(cases), 400)
        ids = [item["id"] for item in cases]
        self.assertEqual(len(ids), len(set(ids)))
        needed = [name.lower() for name in SUPPORTED if name not in DISPLAY_ONLY]
        self.assertEqual(len(needed), 26)
        # Coverage counts every Google-verified case file (v1, v2, v5), by id prefix or by the formula calling it.
        all_cases = list(cases)
        for extra in ("cases_v2.json", "cases_v5.json"):
            path = CASES.with_name(extra)
            if path.is_file():
                all_cases += json.loads(path.read_text(encoding="utf-8"))["cases"]
        for name in needed:
            call = name.upper() + "("
            hits = [
                item["id"]
                for item in all_cases
                if item["id"] == name
                or item["id"].startswith(name + "-")
                or call in item["formula"].upper().replace("_XLFN.", "")
            ]
            self.assertGreaterEqual(len(hits), 2, name)
            self.assertTrue(any("err" in item for item in hits), name)

    def test_build_creates_formula_only_xlsx(self):
        data = json.loads(CASES.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "cases.xlsx"
            result = _run(["build", "--out", str(out)])
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertTrue(out.is_file())
            with zipfile.ZipFile(out) as book:
                names = set(book.namelist())
                self.assertIn("xl/workbook.xml", names)
                self.assertNotIn("docProps/app.xml", names)
                xml = book.read("xl/workbook.xml").decode("utf-8")
                self.assertIn('name="In"', xml)
                self.assertIn('name="Cases"', xml)
                cases_part = None
                for name in names:
                    if name.startswith("xl/worksheets/sheet") and name.endswith(".xml"):
                        payload = book.read(name).decode("utf-8")
                        if "<f>" in payload:
                            cases_part = payload
                            break
                self.assertIsNotNone(cases_part)
                self.assertIn("<f>", cases_part)
                self.assertNotIn("<v>", cases_part)
            self.assertGreaterEqual(len(data["cases"]), 400)

    def test_extract_and_verify_roundtrip_on_synth_google_export(self):
        mini = {
            "version": "1",
            "tabs": {"In": {"A1": 1, "A2": 2, "A3": 3}},
            "cases": [
                {"id": "sum-mini", "tab": "Cases", "cell": "A1", "formula": "=SUM(In!A1:A3)"},
                {"id": "empty-mini", "tab": "Cases", "cell": "A11", "formula": '=IF(TRUE,"","")'},
            ],
        }
        with tempfile.TemporaryDirectory() as folder:
            folder_p = Path(folder)
            cases_path = folder_p / "cases.json"
            cases_path.write_text(json.dumps(mini), encoding="utf-8")
            google = folder_p / "google.xlsx"
            write_xlsx(
                google,
                [
                    {
                        "name": "In",
                        "cells": [
                            {"r": "A1", "v": "1"},
                            {"r": "A2", "v": "2"},
                            {"r": "A3", "v": "3"},
                        ],
                    },
                    {
                        "name": "Cases",
                        "cells": [
                            {"r": "A1", "f": "SUM(In!A1:A3)", "v": "6"},
                            {"r": "A11", "f": 'IF(TRUE,"","")', "t": "str", "v": ""},
                        ],
                    },
                ],
            )
            oracle_path = folder_p / "oracle.json"
            extracted = _run(
                ["extract", str(google), "--out", str(oracle_path), "--cases", str(cases_path)]
            )
            self.assertEqual(extracted.returncode, 0, extracted.stdout + extracted.stderr)
            oracle = json.loads(oracle_path.read_text(encoding="utf-8"))
            by_id = {item["id"]: item for item in oracle["cases"]}
            self.assertEqual(by_id["sum-mini"]["expect"], 6)
            self.assertEqual(by_id["empty-mini"]["expect"], "")
            verified = _run(["verify", "--oracle", str(oracle_path), "--cases", str(cases_path)])
            self.assertEqual(verified.returncode, 0, verified.stdout + verified.stderr)
            self.assertIn("oracle: 2 cases, pass 2, fail 0, declined 0, unsupported 0", verified.stdout)

    def test_verify_fails_on_mismatch_and_unsupported(self):
        mini = {
            "version": "1",
            "tabs": {"In": {"A1": 1}},
            "cases": [
                {"id": "sum-bad", "tab": "Cases", "cell": "A1", "formula": "=SUM(In!A1)"},
                {"id": "index-bad", "tab": "Cases", "cell": "A11", "formula": "=INDEX(In!A1,1)"},
            ],
        }
        with tempfile.TemporaryDirectory() as folder:
            folder_p = Path(folder)
            cases_path = folder_p / "cases.json"
            cases_path.write_text(json.dumps(mini), encoding="utf-8")
            oracle_path = folder_p / "oracle.json"
            oracle_path.write_text(
                json.dumps(
                    {
                        "version": "1",
                        "cases": [
                            {"id": "sum-bad", "formula": "=SUM(In!A1)", "expect": 99},
                            {"id": "index-bad", "formula": "=INDEX(In!A1,1)", "expect": 1},
                        ],
                    }
                ),
                encoding="utf-8",
            )
            verified = _run(["verify", "--oracle", str(oracle_path), "--cases", str(cases_path)])
            self.assertEqual(verified.returncode, 1, verified.stdout + verified.stderr)
            self.assertRegex(verified.stdout, r"oracle: 2 cases, pass 0, fail 1, declined 0, unsupported 1")

    def test_google_oracle_present(self):
        self.assertTrue(
            GOOGLE_ORACLE.is_file(),
            "supervisor must add examples/ax-agent/oracle/google_oracle.json after Google recalc",
        )

    def test_extract_collects_native_spill(self):
        mini = {
            "version": "1",
            "tabs": {"In": {"A1": 1}},
            "cases": [
                {"id": "sort-spill", "tab": "Cases", "cell": "A1", "formula": "=SORT(In!A1:A4)"},
                {"id": "sum-next", "tab": "Cases", "cell": "A11", "formula": "=SUM(1,2)"},
            ],
        }
        with tempfile.TemporaryDirectory() as folder:
            folder_p = Path(folder)
            cases_path = folder_p / "cases.json"
            cases_path.write_text(json.dumps(mini), encoding="utf-8")
            google = folder_p / "google.xlsx"
            write_xlsx(
                google,
                [
                    {
                        "name": "In",
                        "cells": [
                            {"r": "A1", "v": "1"},
                            {"r": "A2", "v": "2"},
                            {"r": "A3", "v": "3"},
                            {"r": "A4", "v": "4"},
                        ],
                    },
                    {
                        "name": "Cases",
                        "cells": [
                            {"r": "A1", "f": "SORT(In!A1:A4)", "v": "1"},
                            {"r": "A2", "v": "2"},
                            {"r": "A3", "v": "3"},
                            {"r": "A4", "v": "4"},
                            {"r": "A11", "f": "SUM(1,2)", "v": "3"},
                        ],
                    },
                ],
            )
            oracle_path = folder_p / "oracle.json"
            extracted = _run(
                ["extract", str(google), "--out", str(oracle_path), "--cases", str(cases_path)]
            )
            self.assertEqual(extracted.returncode, 0, extracted.stdout + extracted.stderr)
            oracle = json.loads(oracle_path.read_text(encoding="utf-8"))
            by_id = {item["id"]: item for item in oracle["cases"]}
            self.assertEqual(by_id["sort-spill"]["expect"], {"array": [[1], [2], [3], [4]]})
            self.assertEqual(by_id["sum-next"]["expect"], 3)

    def test_engine_passes_google_oracle(self):
        self.assertTrue(GOOGLE_ORACLE.is_file())
        result = _run(["verify", "--oracle", str(GOOGLE_ORACLE)])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertRegex(
            result.stdout,
            r"oracle: \d+ cases, pass \d+, fail 0, declined \d+, unsupported 0",
        )

    def test_engine_passes_google_oracle_v2(self):
        self.assertTrue(
            GOOGLE_ORACLE_V2.is_file(),
            "supervisor must add examples/ax-agent/oracle/google_oracle_v2.json after Google recalc",
        )
        result = _run(["verify", "--oracle", str(GOOGLE_ORACLE_V2), "--cases", str(CASES_V2)])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertRegex(
            result.stdout,
            r"oracle: \d+ cases, pass \d+, fail 0, declined \d+, unsupported 0",
        )

    def test_engine_passes_google_oracle_v3(self):
        self.assertTrue(
            GOOGLE_ORACLE_V3.is_file(),
            "supervisor must add examples/ax-agent/oracle/google_oracle_v3.json after Google recalc",
        )
        result = _run(["verify", "--oracle", str(GOOGLE_ORACLE_V3), "--cases", str(CASES_V3)])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertRegex(
            result.stdout,
            r"oracle: \d+ cases, pass \d+, fail 0, declined \d+, unsupported 0",
        )

    def test_engine_passes_google_oracle_v4(self):
        self.assertTrue(
            GOOGLE_ORACLE_V4.is_file(),
            "supervisor must add examples/ax-agent/oracle/google_oracle_v4.json after Google recalc",
        )
        result = _run(["verify", "--oracle", str(GOOGLE_ORACLE_V4), "--cases", str(CASES_V4)])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertRegex(
            result.stdout,
            r"oracle: \d+ cases, pass \d+, fail 0, declined \d+, unsupported 0",
        )

    def test_engine_passes_google_oracle_v5_reference_functions(self):
        """INDIRECT, OFFSET and defined names match Google's answers (D78)."""
        self.assertTrue(GOOGLE_ORACLE_V5.is_file())
        result = _run(["verify", "--oracle", str(GOOGLE_ORACLE_V5), "--cases", str(CASES_V5)])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertRegex(
            result.stdout,
            r"oracle: \d+ cases, pass \d+, fail 0, declined \d+, unsupported 0",
        )

    def test_build_writes_defined_names(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "cases_v5.xlsx"
            result = _run(["build", "--out", str(out), "--cases", str(CASES_V5)])
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            with zipfile.ZipFile(out) as book:
                xml = book.read("xl/workbook.xml").decode("utf-8")
            self.assertIn('<definedName name="Rate">W!$D$1</definedName>', xml)


if __name__ == "__main__":
    unittest.main()
