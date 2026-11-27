"""Calc definition extracts families and reference tables. Calls python3 -m product.service.calc_definition."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from product.service.test_sheet_inventory import write_xlsx

ROOT = Path(__file__).resolve().parents[2]
CHECKER = ROOT / "ax-agent" / "check_node_output.py"
PRIVATE = "SYNTH_PRIVATE_합성값"


def load_checker():
    spec = importlib.util.spec_from_file_location("guildops_check_node_output_calc_def", CHECKER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class CalcDefinitionTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.dir = Path(self.folder.name)

    def tearDown(self):
        self.folder.cleanup()

    def _run(self, path, game="zeus"):
        out = self.dir / "calc-definition.json"
        cmd = [
            sys.executable,
            "-m",
            "product.service.calc_definition",
            "--game",
            game,
            "--out",
            str(out),
            str(path),
        ]
        result = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, check=False)
        doc = None
        if out.is_file():
            doc = json.loads(out.read_text(encoding="utf-8"))
        return result, out, doc

    def test_definition_groups_copied_formulas_into_families(self):
        path = self.dir / "families.xlsx"
        write_xlsx(
            path,
            [
                {
                    "name": "SynthFam",
                    "cells": [
                        {"r": "A1", "v": "1"},
                        {"r": "A2", "v": "2"},
                        {"r": "A3", "v": "3"},
                        {
                            "r": "B1",
                            "f": "A1*2",
                            "f_t": "shared",
                            "f_si": "0",
                            "f_ref": "B1:B2",
                            "v": "2",
                        },
                        {"r": "B2", "f_t": "shared", "f_si": "0", "v": "4"},
                        {"r": "B3", "f": "A3*2", "v": "6"},
                    ],
                }
            ],
        )
        result, _, doc = self._run(path)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        families = doc["families"]
        self.assertEqual(len(families), 1)
        self.assertEqual(families[0]["cell_count"], 3)
        self.assertEqual(families[0]["anchor"], "B1")

    def test_definition_marks_reference_tables(self):
        path = self.dir / "reftables.xlsx"
        write_xlsx(
            path,
            [
                {
                    "name": "SynthRef",
                    "cells": [
                        {"r": "A2", "v": "1"},
                        {"r": "C2", "v": "1"},
                        {"r": "G2", "v": "1"},
                        {"r": "H2", "v": "10"},
                        {"r": "E2", "f": "VLOOKUP(A2,$G:$H,2,FALSE)", "v": "10"},
                        {"r": "F2", "f": "COUNTIF($C:$C,A2)", "v": "1"},
                    ],
                }
            ],
        )
        result, _, doc = self._run(path)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        tables = {(item["range"], item["role"]) for item in doc["reference_tables"]}
        self.assertIn(("$G:$H", "lookup"), tables)
        self.assertIn(("$C:$C", "criteria"), tables)

    def test_definition_has_no_literals_or_values(self):
        path = self.dir / "private.xlsx"
        write_xlsx(
            path,
            [
                {
                    "name": "SynthPrivate",
                    "cells": [
                        {"r": "A2", "v": "987654321"},
                        {"r": "C2", "t": "str", "v": PRIVATE},
                        {"r": "D2", "f": f'COUNTIF($C:$C,"{PRIVATE}")', "v": "1"},
                        {"r": "E2", "f": "A2+1", "v": "987654321"},
                    ],
                }
            ],
        )
        result, out, doc = self._run(path)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        blob = json.dumps(doc, ensure_ascii=False) + result.stdout + result.stderr + out.read_text(
            encoding="utf-8"
        )
        self.assertNotIn(PRIVATE, blob)
        self.assertNotIn("987654321", blob)
        self.assertEqual(load_checker().check_artifact("calc_definition", doc), [])

    def test_definition_adoptable_follows_strict(self):
        path = self.dir / "adoptable.xlsx"
        write_xlsx(
            path,
            [
                {
                    "name": "SynthOk",
                    "cells": [
                        {"r": "A1", "v": "1"},
                        {"r": "B1", "f": "A1+1", "v": "2"},
                    ],
                },
                {
                    "name": "SynthBad",
                    "cells": [
                        {"r": "A1", "v": "1"},
                        {"r": "B1", "f": "NoSuchTab!A1", "v": "1"},
                    ],
                },
                {
                    "name": "SynthFollow",
                    "cells": [
                        {"r": "A1", "f": "SynthBad!A1", "v": "1"},
                    ],
                },
            ],
        )
        result, _, doc = self._run(path)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        by_name = {tab["name"]: tab for tab in doc["tabs"]}
        self.assertTrue(by_name["SynthOk"]["adoptable"])
        self.assertFalse(by_name["SynthBad"]["adoptable"])
        self.assertFalse(by_name["SynthFollow"]["adoptable"])
        self.assertNotIn("missing_sheet", by_name["SynthBad"]["blocked_reasons"])
        self.assertIn("mismatch", by_name["SynthBad"]["blocked_reasons"])
        self.assertEqual((by_name["SynthBad"].get("notes") or {}).get("missing_sheet_refs"), 1)
        self.assertNotIn("notes", by_name["SynthOk"])
        self.assertIn("depends_on_blocked", by_name["SynthFollow"]["blocked_reasons"])

    def test_definition_hash_is_deterministic(self):
        path = self.dir / "hash.xlsx"
        write_xlsx(
            path,
            [
                {
                    "name": "SynthHash",
                    "cells": [
                        {"r": "A1", "v": "1"},
                        {"r": "B1", "f": "A1+1", "v": "2"},
                    ],
                }
            ],
        )
        first = self._run(path)
        self.assertEqual(first[0].returncode, 0, first[0].stdout + first[0].stderr)
        first_hash = first[2]["definition_hash"]
        first[1].unlink()
        second = self._run(path)
        self.assertEqual(second[0].returncode, 0, second[0].stdout + second[0].stderr)
        self.assertEqual(second[2]["definition_hash"], first_hash)
        self.assertEqual(second[2], first[2])


if __name__ == "__main__":
    unittest.main()
