"""Calc runtime load/set/verify. Calls python3 -m product.service.calc_runtime."""

from __future__ import annotations

import json
import random
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from product.service.calc_store import list_formulas, list_inputs
from product.service.formula.workbook import (
    input_value_map,
    load_prepared,
    reconstruct_prepared,
    values_match,
    work_ref_map,
)
from product.service.formula.values import a1
from product.service.sheet_fidelity import computed_by_addr
from product.service.test_sheet_inventory import write_xlsx

ROOT = Path(__file__).resolve().parents[2]
GUILD = "synth-guild"


class CalcRuntimeTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.dir = Path(self.folder.name)
        self.db = self.dir / "calc.sqlite"

    def tearDown(self):
        self.folder.cleanup()

    def _run(self, args):
        cmd = [sys.executable, "-m", "product.service.calc_runtime", *args]
        return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, check=False)

    def _load(self, path, game="zeus"):
        return self._run(
            ["load", "--game", game, "--guild", GUILD, "--db", str(self.db), str(path)]
        )

    def _set(self, tab, cell, value=None, actor="synth-actor", clear=False):
        args = [
            "set",
            "--guild",
            GUILD,
            "--db",
            str(self.db),
            "--actor",
            actor,
            "--tab",
            tab,
            "--cell",
            cell,
        ]
        if clear:
            args.append("--clear")
        else:
            args.extend(["--value", "" if value is None else str(value)])
        return self._run(args)

    def _dependents(self, tab: str, cell: str) -> set:
        from product.service.calc_store import connect as store_connect, current_definition as store_current, list_formulas as store_formulas, list_inputs as store_inputs
        from product.service.formula.values import parse_a1
        from product.service.formula.workbook import dependents_of_input, reconstruct_prepared

        conn = store_connect(self.db)
        try:
            row = store_current(conn, GUILD)
            definition = json.loads(row["definition_json"])
            prepared = reconstruct_prepared(definition, store_formulas(conn, int(row["id"])), store_inputs(conn, int(row["id"])))
        finally:
            conn.close()
        col, row_no = parse_a1(cell)
        return dependents_of_input(prepared, tab, col, row_no)

    def _verify(self):
        return self._run(["verify", "--guild", GUILD, "--db", str(self.db)])

    def _confirm(self, digest, actor="synth-actor"):
        return self._run(
            [
                "confirm",
                "--guild",
                GUILD,
                "--db",
                str(self.db),
                "--hash",
                digest,
                "--actor",
                actor,
            ]
        )

    def _conn(self):
        conn = sqlite3.connect(str(self.db))
        conn.row_factory = sqlite3.Row
        return conn

    def test_load_stores_results_matching_sheet_cache(self):
        path = self.dir / "match.xlsx"
        write_xlsx(
            path,
            [
                {
                    "name": "SynthOk",
                    "cells": [
                        {"r": "A1", "v": "1"},
                        {"r": "A2", "v": "2"},
                        {"r": "B1", "f": "SUM(A1:A2)", "v": "3"},
                    ],
                }
            ],
        )
        result = self._load(path)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("results ", result.stdout)
        self.assertNotIn("3", result.stdout.split("results", 1)[0])
        verify = self._verify()
        self.assertEqual(verify.returncode, 0, verify.stdout + verify.stderr)
        self.assertIn("verify: PASS", verify.stdout)

    def test_set_many_is_the_same_end_state_as_one_by_one_and_all_or_nothing(self):
        from product.service import calc_runtime as cr

        sheets = [{"name": "SynthMany", "cells": [
            {"r": "A1", "v": "1"}, {"r": "A2", "v": "2"}, {"r": "C1", "v": "10"},
            {"r": "B1", "f": "A1+C1", "v": "11"}, {"r": "B2", "f": "A2+C1", "v": "12"}, {"r": "D1", "f": "B1+B2", "v": "23"},
        ]}]
        one, many = self.dir / "one.xlsx", self.dir / "many.xlsx"
        write_xlsx(one, sheets)
        write_xlsx(many, sheets)
        self.db = self.dir / "one.sqlite"
        self.assertEqual(self._load(one).returncode, 0)
        for cell, value in (("A1", "5"), ("A2", "7"), ("C1", "20")):
            self.assertEqual(self._set("SynthMany", cell, value).returncode, 0)
        sequential = self._state()
        self.db = self.dir / "many.sqlite"
        self.assertEqual(self._load(many).returncode, 0)
        text = cr.cmd_set_many(GUILD, self.db, "synth-actor", [{"tab": "SynthMany", "cell": c, "raw_value": v} for c, v in (("A1", "5"), ("A2", "7"), ("C1", "20"))])
        self.assertTrue(text.startswith("recomputed "))
        self.assertEqual(self._state(), sequential)
        self.assertEqual(self._verify().returncode, 0)
        before = self._state()
        with self.assertRaises(cr.CalcRuntimeError):  # the second item is a formula cell: nothing of the first is written
            cr.cmd_set_many(GUILD, self.db, "synth-actor", [{"tab": "SynthMany", "cell": "A1", "raw_value": "99"}, {"tab": "SynthMany", "cell": "B1", "raw_value": "1"}])
        self.assertEqual(self._state(), before)
        with self.assertRaises(cr.CalcRuntimeError):
            cr.cmd_set_many(GUILD, self.db, "synth-actor", [])

    def _state(self):
        conn = self._conn()
        try:
            return (
                sorted(tuple(r) for r in conn.execute("SELECT tab, row, col, kind, num, txt FROM calc_inputs")),
                sorted(tuple(r) for r in conn.execute("SELECT tab, row, col, kind, num, txt FROM calc_results")),
            )
        finally:
            conn.close()

    def test_set_recomputes_only_dependents_and_equals_full(self):
        path = self.dir / "deps.xlsx"
        write_xlsx(
            path,
            [
                {
                    "name": "SynthDeps",
                    "cells": [
                        {"r": "A1", "v": "1"},
                        {"r": "C1", "v": "10"},
                        {"r": "B1", "f": "$A$1+1", "v": "2"},
                        {"r": "B2", "f": "$A$1+2", "v": "3"},
                        {"r": "D1", "f": "C1+1", "v": "11"},
                    ],
                }
            ],
        )
        load = self._load(path)
        self.assertEqual(load.returncode, 0, load.stdout + load.stderr)
        conn = self._conn()
        before = {
            (row["tab"], row["row"], row["col"]): (row["kind"], row["num"], row["txt"])
            for row in conn.execute("SELECT * FROM calc_results")
        }
        conn.close()
        result = self._set("SynthDeps", "A1", "5")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("recomputed 2", result.stdout)
        verify = self._verify()
        self.assertEqual(verify.returncode, 0, verify.stdout + verify.stderr)
        conn = self._conn()
        after = list(conn.execute("SELECT * FROM calc_results"))
        conn.close()
        independent = [row for row in after if row["tab"] == "SynthDeps" and row["col"] == 4 and row["row"] == 1]
        self.assertEqual(len(independent), 1)
        self.assertEqual(before[("SynthDeps", 1, 4)], (independent[0]["kind"], independent[0]["num"], independent[0]["txt"]))

    def test_set_chain_through_lookup_and_criteria(self):
        path = self.dir / "lookup.xlsx"
        write_xlsx(
            path,
            [
                {
                    "name": "SynthLookup",
                    "cells": [
                        {"r": "A2", "v": "1"},
                        {"r": "G2", "v": "1"},
                        {"r": "H2", "v": "10"},
                        {"r": "E2", "f": "VLOOKUP(A2,$G:$H,2,FALSE)", "v": "10"},
                        {"r": "F2", "f": "SUMIFS($H:$H,$G:$G,A2)", "v": "10"},
                    ],
                }
            ],
        )
        load = self._load(path)
        self.assertEqual(load.returncode, 0, load.stdout + load.stderr)
        conn = self._conn()
        before = {
            a1(row["col"], row["row"]): row["num"]
            for row in conn.execute(
                "SELECT col, row, num FROM calc_results WHERE tab = ?",
                ("SynthLookup",),
            )
        }
        conn.close()
        result = self._set("SynthLookup", "H2", "99")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("recomputed 2", result.stdout)
        conn = self._conn()
        after = {
            a1(row["col"], row["row"]): row["num"]
            for row in conn.execute(
                "SELECT col, row, num FROM calc_results WHERE tab = ?",
                ("SynthLookup",),
            )
        }
        conn.close()
        self.assertNotEqual(before["E2"], after["E2"])
        self.assertNotEqual(before["F2"], after["F2"])
        verify = self._verify()
        self.assertEqual(verify.returncode, 0, verify.stdout + verify.stderr)

    def test_set_rejects_formula_cell_and_unknown_tab(self):
        path = self.dir / "reject.xlsx"
        write_xlsx(
            path,
            [
                {
                    "name": "SynthReject",
                    "cells": [
                        {"r": "A1", "v": "1"},
                        {"r": "B1", "f": "A1+1", "v": "2"},
                    ],
                }
            ],
        )
        load = self._load(path)
        self.assertEqual(load.returncode, 0, load.stdout + load.stderr)
        formula = self._set("SynthReject", "B1", "9")
        self.assertEqual(formula.returncode, 1, formula.stdout + formula.stderr)
        self.assertIn("not_input", formula.stderr)
        unknown = self._set("NoSuchTab", "A1", "9")
        self.assertEqual(unknown.returncode, 1, unknown.stdout + unknown.stderr)
        self.assertIn("unknown_tab", unknown.stderr)

    def test_set_logs_old_and_new(self):
        path = self.dir / "log.xlsx"
        write_xlsx(
            path,
            [
                {
                    "name": "SynthLog",
                    "cells": [
                        {"r": "A1", "v": "1"},
                        {"r": "B1", "f": "A1+1", "v": "2"},
                    ],
                }
            ],
        )
        load = self._load(path)
        self.assertEqual(load.returncode, 0, load.stdout + load.stderr)
        first = self._set("SynthLog", "A1", "2")
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        second = self._set("SynthLog", "A1", "3")
        self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
        conn = self._conn()
        rows = list(conn.execute("SELECT old_num, new_num FROM calc_input_log ORDER BY id"))
        conn.close()
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["old_num"], 1)
        self.assertEqual(rows[0]["new_num"], 2)
        self.assertEqual(rows[1]["old_num"], 2)
        self.assertEqual(rows[1]["new_num"], 3)

    def test_verify_detects_tampered_result(self):
        path = self.dir / "tamper.xlsx"
        write_xlsx(
            path,
            [
                {
                    "name": "SynthTamper",
                    "cells": [
                        {"r": "A1", "v": "1"},
                        {"r": "B1", "f": "A1+1", "v": "2"},
                    ],
                }
            ],
        )
        load = self._load(path)
        self.assertEqual(load.returncode, 0, load.stdout + load.stderr)
        conn = self._conn()
        conn.execute(
            "UPDATE calc_results SET num = 999 WHERE tab = ? AND row = 1 AND col = 2",
            ("SynthTamper",),
        )
        conn.commit()
        conn.close()
        verify = self._verify()
        self.assertEqual(verify.returncode, 1, verify.stdout + verify.stderr)
        self.assertIn("SynthTamper!B1", verify.stdout)
        self.assertNotIn("999", verify.stdout)

    def test_confirm_requires_matching_hash(self):
        path = self.dir / "confirm.xlsx"
        write_xlsx(
            path,
            [
                {
                    "name": "Synth분배",
                    "cells": [
                        {"r": "A1", "v": "1"},
                        {"r": "B1", "f": "A1+1", "v": "2"},
                    ],
                }
            ],
        )
        load = self._load(path)
        self.assertEqual(load.returncode, 0, load.stdout + load.stderr)
        conn = self._conn()
        digest = conn.execute("SELECT definition_hash FROM calc_definitions").fetchone()[0]
        conn.close()
        bad = self._confirm("0" * 64)
        self.assertEqual(bad.returncode, 1, bad.stdout + bad.stderr)
        self.assertIn("hash_mismatch", bad.stderr)
        good = self._confirm(digest)
        self.assertEqual(good.returncode, 0, good.stdout + good.stderr)
        conn = self._conn()
        row = conn.execute("SELECT confirmed_by FROM calc_definitions").fetchone()
        conn.close()
        self.assertEqual(row["confirmed_by"], "synth-actor")

    def test_runtime_uses_same_engine_as_fidelity(self):
        path = self.dir / "engine.xlsx"
        write_xlsx(
            path,
            [
                {
                    "name": "SynthEngine",
                    "cells": [
                        {"r": "A1", "t": "str", "v": ""},
                        {"r": "B1", "f": 'IF(A1="","",1)', "t": "str", "v": ""},
                        {"r": "C1", "v": "1"},
                        {"r": "C2", "v": "2"},
                        {"r": "C3", "v": "3"},
                        {"r": "C4", "v": "4"},
                        {"r": "C5", "v": "5"},
                        {
                            "r": "D1",
                            "f": 'IFERROR(__xludf.DUMMYFUNCTION("FILTER(C1:C5,C1:C5>2)"),9)',
                            "v": "3",
                        },
                        {
                            "r": "D2",
                            "f": 'IFERROR(__xludf.DUMMYFUNCTION("""COMPUTED_VALUE"""),9)',
                            "v": "4",
                        },
                        {"r": "E1", "f": "1/0", "t": "e", "v": "#DIV/0!"},
                    ],
                }
            ],
        )
        load = self._load(path)
        self.assertEqual(load.returncode, 0, load.stdout + load.stderr)
        engine_vals, _statuses, _dialect = computed_by_addr(path)
        conn = self._conn()
        rows = list(conn.execute("SELECT tab, row, col, kind, num, txt, status FROM calc_results"))
        conn.close()
        self.assertTrue(rows)
        for row in rows:
            addr = a1(row["col"], row["row"])
            engine_val = engine_vals[(row["tab"], addr)]
            self.assertTrue(
                values_match(engine_val, row["kind"], row["num"], row["txt"], row["status"]),
                addr,
            )

    def test_runtime_performance_20k(self):
        path = self.dir / "perf.xlsx"
        cells = [{"r": "A1", "v": "1"}]
        for row in range(1, 101):
            cells.append({"r": f"B{row}", "f": "$A$1+1", "v": "2"})
        for row in range(1, 19901):
            cells.append({"r": f"C{row}", "f": "1+1", "v": "2"})
        write_xlsx(path, [{"name": "SynthPerf", "cells": cells}])
        started = time.perf_counter()
        load = self._load(path)
        load_elapsed = time.perf_counter() - started
        self.assertEqual(load.returncode, 0, load.stdout + load.stderr)
        self.assertLess(load_elapsed, 60)
        started = time.perf_counter()
        result = self._set("SynthPerf", "A1", "9")
        set_elapsed = time.perf_counter() - started
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("recomputed 100", result.stdout)
        self.assertLess(set_elapsed, 2)

    def _write_round_trip_book(self, path: Path) -> None:
        write_xlsx(
            path,
            [
                {
                    "name": "SynthMain",
                    "cells": [
                        {"r": "A1", "v": "10"},
                        {"r": "A2", "v": "20"},
                        {"r": "A3", "v": "30"},
                        {"r": "C1", "v": "10"},
                        {"r": "C2", "v": "20"},
                        {"r": "C3", "v": "30"},
                        {"r": "D1", "v": "1"},
                        {"r": "D2", "v": "2"},
                        {"r": "D3", "v": "3"},
                        {"r": "D4", "v": "4"},
                        {"r": "D5", "v": "5"},
                        {
                            "r": "E1",
                            "f": "A1*0.2*0.5",
                            "f_t": "shared",
                            "f_si": "0",
                            "f_ref": "E1:F3",
                            "v": "1",
                        },
                        {"r": "E2", "f_t": "shared", "f_si": "0", "v": "2"},
                        {"r": "E3", "f_t": "shared", "f_si": "0", "v": "3"},
                        {"r": "F1", "f_t": "shared", "f_si": "0", "v": "0"},
                        {"r": "F2", "f_t": "shared", "f_si": "0", "v": "0"},
                        {"r": "F3", "f_t": "shared", "f_si": "0", "v": "0"},
                        {
                            "r": "G1",
                            "f": "$A1*2",
                            "f_t": "shared",
                            "f_si": "1",
                            "f_ref": "G1:H2",
                            "v": "20",
                        },
                        {"r": "G2", "f_t": "shared", "f_si": "1", "v": "40"},
                        {"r": "H1", "f_t": "shared", "f_si": "1", "v": "20"},
                        {"r": "H2", "f_t": "shared", "f_si": "1", "v": "40"},
                        {
                            "r": "Z1",
                            "f": "SynthRef!H2",
                            "f_t": "shared",
                            "f_si": "2",
                            "f_ref": "Z1:Z2",
                            "v": "10",
                        },
                        {"r": "Z2", "f_t": "shared", "f_si": "2", "v": "20"},
                        {
                            "r": "N1",
                            "f": "SEQUENCE(3)",
                            "f_t": "array",
                            "f_ref": "N1:N3",
                            "v": "1",
                        },
                        {"r": "N2", "v": "2"},
                        {"r": "N3", "v": "3"},
                        {
                            "r": "P1",
                            "f": 'IFERROR(__xludf.DUMMYFUNCTION("FILTER(D1:D5,D1:D5>2)"),9)',
                            "v": "3",
                        },
                        {
                            "r": "P2",
                            "f": 'IFERROR(__xludf.DUMMYFUNCTION("""COMPUTED_VALUE"""),9)',
                            "v": "4",
                        },
                        {
                            "r": "P3",
                            "f": 'IFERROR(__xludf.DUMMYFUNCTION("""COMPUTED_VALUE"""),9)',
                            "v": "5",
                        },
                        {"r": "Q1", "f": "P1+1", "v": "4"},
                        {"r": "R1", "f": "1/0", "t": "e", "v": "#DIV/0!"},
                        {"r": "T1", "t": "str", "v": ""},
                        {"r": "S1", "f": 'IF(T1="","",1)', "t": "str", "v": ""},
                        {
                            "r": "AA1",
                            "f": 'IFERROR(__xludf.DUMMYFUNCTION("QUERY(D1:D3,""select D order by D desc"",0)"),1)',
                            "v": "3",
                        },
                        {
                            "r": "AA2",
                            "f": 'IFERROR(__xludf.DUMMYFUNCTION("""COMPUTED_VALUE"""),1)',
                            "v": "2",
                        },
                        {
                            "r": "AA3",
                            "f": 'IFERROR(__xludf.DUMMYFUNCTION("""COMPUTED_VALUE"""),1)',
                            "v": "1",
                        },
                        {"r": "AB1", "f": "AA1*10", "v": "30"},
                        {"r": "J1", "f": "SUMIFS($C:$C,$A:$A,A1)", "v": "10"},
                        {"r": "K1", "f": "COUNTIF($A:$A,A1)", "v": "1"},
                        {
                            "r": "L1",
                            "f": "VLOOKUP(A1,SynthRef!$G:$H,2,FALSE)",
                            "v": "10",
                        },
                    ],
                },
                {
                    "name": "SynthRef",
                    "cells": [
                        {"r": "G2", "v": "10"},
                        {"r": "H2", "v": "10"},
                        {"r": "G3", "v": "20"},
                        {"r": "H3", "v": "20"},
                        {"r": "G4", "v": "30"},
                        {"r": "H4", "v": "30"},
                        {"r": "I2", "f": "SynthMain!A1+1", "v": "11"},
                    ],
                },
            ],
        )

    def _reconstruct_from_db(self):
        conn = self._conn()
        row = conn.execute("SELECT id, definition_json FROM calc_definitions").fetchone()
        definition = json.loads(row["definition_json"])
        formulas = list_formulas(conn, int(row["id"]))
        inputs = list_inputs(conn, int(row["id"]))
        conn.close()
        return reconstruct_prepared(definition, formulas, inputs)

    def test_store_round_trip_equals_original(self):
        path = self.dir / "roundtrip.xlsx"
        self._write_round_trip_book(path)
        load = self._load(path)
        self.assertEqual(load.returncode, 0, load.stdout + load.stderr)
        _, original = load_prepared(path)
        reconstructed = self._reconstruct_from_db()
        self.assertEqual(work_ref_map(original), work_ref_map(reconstructed))
        self.assertEqual(input_value_map(original), input_value_map(reconstructed))
        verify = self._verify()
        self.assertEqual(verify.returncode, 0, verify.stdout + verify.stderr)
        self.assertIn("verify: PASS", verify.stdout)

    def test_set_fills_blank_cell_in_new_row_read_by_whole_column(self):
        path = self.dir / "newrow.xlsx"
        write_xlsx(
            path,
            [
                {
                    "name": "SynthFill",
                    "cells": [
                        {"r": "A2", "v": "1"},
                        {"r": "C2", "v": "10"},
                        {"r": "G2", "v": "1"},
                        {"r": "H2", "v": "10"},
                        {"r": "E2", "f": "SUMIFS($C:$C,$A:$A,A2)", "v": "10"},
                        {"r": "F2", "f": "COUNTIF($A:$A,A2)", "v": "1"},
                        {"r": "I2", "f": "VLOOKUP(9,$G:$H,2,FALSE)", "v": "0"},
                    ],
                }
            ],
        )
        load = self._load(path)
        self.assertEqual(load.returncode, 0, load.stdout + load.stderr)
        conn = self._conn()
        before = {
            a1(row["col"], row["row"]): row["num"]
            for row in conn.execute(
                "SELECT col, row, num FROM calc_results WHERE tab = ?",
                ("SynthFill",),
            )
        }
        conn.close()
        self.assertEqual(self._set("SynthFill", "A10", "1").returncode, 0)
        self.assertEqual(self._set("SynthFill", "C10", "7").returncode, 0)
        self.assertEqual(self._set("SynthFill", "G10", "9").returncode, 0)
        result = self._set("SynthFill", "H10", "99")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        conn = self._conn()
        after = {
            a1(row["col"], row["row"]): row["num"]
            for row in conn.execute(
                "SELECT col, row, num FROM calc_results WHERE tab = ?",
                ("SynthFill",),
            )
        }
        conn.close()
        self.assertNotEqual(before["E2"], after["E2"])
        self.assertNotEqual(before["F2"], after["F2"])
        self.assertNotEqual(before["I2"], after["I2"])
        verify = self._verify()
        self.assertEqual(verify.returncode, 0, verify.stdout + verify.stderr)

    def test_set_clear_cell(self):
        path = self.dir / "clear.xlsx"
        write_xlsx(
            path,
            [
                {
                    "name": "SynthClear",
                    "cells": [
                        {"r": "A1", "v": "5"},
                        {"r": "B1", "f": "A1+1", "v": "6"},
                    ],
                }
            ],
        )
        load = self._load(path)
        self.assertEqual(load.returncode, 0, load.stdout + load.stderr)
        filled = self._set("SynthClear", "A1", "9")
        self.assertEqual(filled.returncode, 0, filled.stdout + filled.stderr)
        cleared = self._set("SynthClear", "A1", clear=True)
        self.assertEqual(cleared.returncode, 0, cleared.stdout + cleared.stderr)
        conn = self._conn()
        remaining = conn.execute(
            "SELECT kind FROM calc_inputs WHERE tab = ? AND row = 1 AND col = 1",
            ("SynthClear",),
        ).fetchone()
        logs = list(conn.execute("SELECT old_kind, new_kind FROM calc_input_log ORDER BY id"))
        result_b1 = conn.execute(
            "SELECT kind, num FROM calc_results WHERE tab = ? AND row = 1 AND col = 2",
            ("SynthClear",),
        ).fetchone()
        conn.close()
        self.assertIsNone(remaining)
        self.assertGreaterEqual(len(logs), 2)
        self.assertEqual(logs[-1]["old_kind"], "number")
        self.assertEqual(logs[-1]["new_kind"], "blank")
        self.assertEqual(result_b1["kind"], "number")
        self.assertEqual(result_b1["num"], 1)
        verify = self._verify()
        self.assertEqual(verify.returncode, 0, verify.stdout + verify.stderr)

    def test_set_rejects_spill_and_array_region(self):
        path = self.dir / "protected.xlsx"
        write_xlsx(
            path,
            [
                {
                    "name": "SynthProtect",
                    "cells": [
                        {"r": "C1", "f": "SEQUENCE(3)", "f_t": "array", "f_ref": "C1:C3", "v": "1"},
                        {"r": "C2", "v": "2"},
                        {"r": "C3", "v": "3"},
                        {
                            "r": "P1",
                            "f": 'IFERROR(__xludf.DUMMYFUNCTION("FILTER(C1:C3,C1:C3>0)"),9)',
                            "v": "1",
                        },
                        {
                            "r": "P2",
                            "f": 'IFERROR(__xludf.DUMMYFUNCTION("""COMPUTED_VALUE"""),9)',
                            "v": "2",
                        },
                    ],
                }
            ],
        )
        load = self._load(path)
        self.assertEqual(load.returncode, 0, load.stdout + load.stderr)
        array_cell = self._set("SynthProtect", "C2", "9")
        self.assertEqual(array_cell.returncode, 1, array_cell.stdout + array_cell.stderr)
        self.assertIn("not_input", array_cell.stderr)
        spill_cell = self._set("SynthProtect", "P2", "9")
        self.assertEqual(spill_cell.returncode, 1, spill_cell.stdout + spill_cell.stderr)
        self.assertIn("not_input", spill_cell.stderr)

    def test_random_edits_always_equal_full_recompute(self):
        path = self.dir / "random.xlsx"
        self._write_round_trip_book(path)
        load = self._load(path)
        self.assertEqual(load.returncode, 0, load.stdout + load.stderr)
        conn = self._conn()
        protected = {
            (row["tab"], row["addr"])
            for row in conn.execute("SELECT tab, addr FROM calc_formulas")
        }
        inputs = [
            (row["tab"], a1(row["col"], row["row"]))
            for row in conn.execute("SELECT tab, col, row FROM calc_inputs")
        ]
        conn.close()
        blanks = [
            ("SynthMain", "A20"),
            ("SynthMain", "C20"),
            ("SynthMain", "F20"),
            ("SynthMain", "G20"),
            ("SynthMain", "H20"),
            ("SynthRef", "G10"),
            ("SynthRef", "H10"),
        ]
        new_rows = [
            ("SynthMain", "A40"),
            ("SynthMain", "C40"),
            ("SynthMain", "F40"),
            ("SynthMain", "A41"),
            ("SynthMain", "F41"),
            ("SynthRef", "G20"),
            ("SynthRef", "H20"),
        ]
        rng = random.Random(20261126)
        values = ["0", "1", "2", "3", "7", "11", "TRUE", "FALSE", "x", "y"]
        for index in range(60):
            kind = rng.choice(["change", "fill", "new", "clear", "type"])
            if kind == "clear" and inputs:
                tab, cell = rng.choice(inputs)
                result = self._set(tab, cell, clear=True)
            elif kind == "fill":
                tab, cell = rng.choice(blanks)
                result = self._set(tab, cell, rng.choice(values))
            elif kind == "new":
                tab, cell = rng.choice(new_rows)
                result = self._set(tab, cell, rng.choice(values))
            else:
                tab, cell = rng.choice(inputs)
                if kind == "type":
                    result = self._set(tab, cell, rng.choice(["TRUE", "FALSE", "z", "4"]))
                else:
                    result = self._set(tab, cell, rng.choice(values))
            if result.returncode != 0 and result.stderr.strip() == "not_calc_input":
                # D91: a blank cell no formula reads is not a calc input; it must really be unread.
                self.assertIn(kind, {"fill", "new"}, f"edit {index} {kind} {tab}!{cell}")
                self.assertEqual(self._dependents(tab, cell), set(), f"edit {index} {tab}!{cell}")
                continue
            self.assertEqual(
                result.returncode,
                0,
                f"edit {index} {kind} {tab}!{cell}: {result.stdout}{result.stderr}",
            )
            self.assertNotIn((tab, cell), protected)
            verify = self._verify()
            self.assertEqual(
                verify.returncode,
                0,
                f"edit {index} {kind} {tab}!{cell} verify: {verify.stdout}{verify.stderr}",
            )

    def test_load_does_not_store_blank_inputs(self):
        path = self.dir / "blanks.xlsx"
        write_xlsx(
            path,
            [
                {
                    "name": "SynthBlank",
                    "cells": [
                        {"r": "A1", "v": "1"},
                        {"r": "B1"},
                        {"r": "C1", "t": "str", "v": ""},
                        {"r": "D1", "f": "A1+1", "v": "2"},
                        {"r": "Z100"},
                    ],
                }
            ],
        )
        load = self._load(path)
        self.assertEqual(load.returncode, 0, load.stdout + load.stderr)
        conn = self._conn()
        kinds = [row["kind"] for row in conn.execute("SELECT kind FROM calc_inputs")]
        rows = list(conn.execute("SELECT row, col, kind, txt FROM calc_inputs"))
        conn.close()
        self.assertNotIn("blank", kinds)
        stored = {(row["row"], row["col"], row["kind"]) for row in rows}
        self.assertIn((1, 1, "number"), stored)
        self.assertIn((1, 3, "text"), stored)
        self.assertNotIn((1, 2, "blank"), stored)
        self.assertNotIn((100, 26, "blank"), stored)

    def test_runtime_performance_100k_inputs(self):
        path = self.dir / "perf100k.xlsx"
        cells = []
        for row in range(1, 10001):
            for col in range(1, 11):
                cells.append({"r": a1(col, row), "v": "1"})
        for row in range(1, 201):
            cells.append({"r": f"K{row}", "f": "$A$1+1", "v": "2"})
        merges = [f"Z{i}:AA{i}" for i in range(1, 9001)]
        write_xlsx(path, [{"name": "SynthPerfBig", "cells": cells, "merges": merges}])
        started = time.perf_counter()
        load = self._load(path)
        elapsed = time.perf_counter() - started
        self.assertEqual(load.returncode, 0, load.stdout + load.stderr)
        conn = self._conn()
        n_inputs = conn.execute("SELECT COUNT(*) FROM calc_inputs").fetchone()[0]
        n_blank = conn.execute("SELECT COUNT(*) FROM calc_inputs WHERE kind = 'blank'").fetchone()[0]
        conn.close()
        self.assertEqual(n_inputs, 100000)
        self.assertEqual(n_blank, 0)
        self.assertLess(elapsed, 15)

    def test_runtime_performance_24k_formulas(self):
        path = self.dir / "perf24k.xlsx"
        cells = [{"r": "A1", "v": "1"}]
        for row in range(1, 101):
            cells.append({"r": f"B{row}", "f": "$A$1+1", "v": "2"})
        for row in range(1, 23901):
            cells.append({"r": f"C{row}", "f": "1+1", "v": "2"})
        write_xlsx(path, [{"name": "SynthPerf24k", "cells": cells}])
        started = time.perf_counter()
        load = self._load(path)
        elapsed = time.perf_counter() - started
        self.assertEqual(load.returncode, 0, load.stdout + load.stderr)
        self.assertLess(elapsed, 60)


if __name__ == "__main__":
    unittest.main()
