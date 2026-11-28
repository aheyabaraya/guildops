"""Service plan (D91): only what the confirmed calculation needs reaches the DB, proven equal.

Bad cases that must fail: unread cells stored, cells stored before the classification, a rule that
does not reproduce its cells, an engine-missing function confirmed inside a needed calculation, an
external value left blocking, a missing-tab fix applied although it changes results.
"""

from __future__ import annotations

import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for extra in (str(ROOT), str(HERE.parent)):
    if extra not in sys.path:
        sys.path.insert(0, extra)

try:
    import langgraph  # noqa: F401
except ModuleNotFoundError:
    raise unittest.SkipTest("needs .venv with requirements-agent.txt; run product/bin/ax-pipeline test")

from pipeline import models, run_pipeline  # noqa: E402
from pipeline.review import store_review  # noqa: E402

from product.service.calc_runtime import CalcRuntimeError, cmd_set, cmd_verify  # noqa: E402
from product.service.calc_store import connect, current_definition, list_formulas  # noqa: E402
from product.service.formula.workbook import expand_rule, load_prepared, split_rule_cells  # noqa: E402
from product.service.test_sheet_inventory import write_xlsx  # noqa: E402

GUILD = "synth-plan"
PRIVATE = "비공개값"


def rows(db: Path) -> dict[str, int]:
    conn = sqlite3.connect(db)
    try:
        return {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("calc_rules", "calc_formulas", "calc_inputs", "calc_results")}
    finally:
        conn.close()


def dist_tab(n: int = 20, extra_unread: int = 30, formula=None) -> dict:
    cells = [{"r": "A1", "t": "str", "v": "분배"}, {"r": "B1", "t": "str", "v": "합계"}]
    for row in range(2, n + 2):
        cells.append({"r": f"A{row}", "v": str(row)})
        f = formula(row) if formula else f"A{row}*2"
        v = str(row * 2) if not formula else "0"
        cells.append({"r": f"B{row}", "f": f, "v": v})
    for row in range(100, 100 + extra_unread):
        cells.append({"r": f"D{row}", "v": str(row)})
    return {"name": "Synth분배", "cells": cells}


class PlanTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        models.CLIENT_OVERRIDE["client"] = None
        self.tmp.cleanup()

    @property
    def db(self) -> Path:
        return self.dir / "work" / GUILD / "calc.sqlite"

    def request(self, xlsx: Path, **extra) -> dict:
        base = {
            "guild": GUILD,
            "game": "zeus",
            "workbook_ref": str(xlsx),
            "model": "none",
            "work_dir": str(self.dir / "work"),
            "model_cache_dir": str(self.dir / "cache"),
            "review_store": str(self.dir / "reviews"),
        }
        base.update(extra)
        return base

    def confirm(self, xlsx: Path, discard_tabs: tuple[str, ...] = ()) -> dict:
        """First run stops for review (no cells stored); a review discarding unknown tabs confirms."""
        first = run_pipeline(self.request(xlsx))
        if first["status"] == "confirmed":
            return first
        self.assertEqual(rows(self.db), {"calc_rules": 0, "calc_formulas": 0, "calc_inputs": 0, "calc_results": 0})
        packet = json.loads((self.dir / "work" / GUILD / "packets" / GUILD / f"{first['packet_hash']}.json").read_text(encoding="utf-8"))
        changes = []
        for item in packet["items"]:
            if item["decision"] != "unresolved":
                continue
            if item.get("tab") in discard_tabs and not item.get("money_chain"):
                change = {"decision": "discard", "slot": None, "feature": None, "part": None}
            elif item.get("money_chain") or item.get("money_candidate"):
                change = {"decision": "keep", "slot": "bank.settlements", "feature": None, "part": None}
            else:
                change = {"decision": "discard", "slot": None, "feature": None, "part": None}
            change.update({"id": item["id"], "reason": "scratch", "evidence": "synthetic"})
            changes.append(change)
        store_review(self.dir / "reviews", {"packet_hash": first["packet_hash"], "reviewer": "agent-review", "changes": changes})
        return run_pipeline(self.request(xlsx))

    def test_only_cells_the_calculation_reads_reach_the_db(self):
        xlsx = self.dir / "b.xlsx"
        write_xlsx(xlsx, [dist_tab(n=20, extra_unread=30), {"name": "SynthMemo", "cells": [{"r": f"A{r}", "v": str(r)} for r in range(1, 41)]}])
        result = self.confirm(xlsx)
        self.assertEqual(result["status"], "confirmed", result["issue_summary"])
        stored = rows(self.db)
        self.assertEqual(stored["calc_inputs"], 20)  # A2:A21 only; D100:D129 and the memo tab stay in the file
        self.assertEqual(stored["calc_rules"], 1)  # B2:B21 filled down = one rule
        self.assertEqual(stored["calc_formulas"], 0)
        self.assertEqual(stored["calc_results"], 20)
        plan = result["plan"]
        self.assertTrue(plan["proof"])
        self.assertEqual(plan["before"]["inputs"], 2 + 20 + 30 + 40)  # headers, A2:A21, D100:D129, memo
        self.assertEqual(plan["after"]["inputs"], 20)
        self.assertEqual(cmd_verify(GUILD, self.db)[0], 0)

    def flag_grid(self, path: Path, criterion: str) -> tuple[Path, int, int]:
        """40 rows x 30 checkbox columns (FALSE unless every 7th cell) and a per-row count formula."""
        from product.service.formula.values import a1

        cells = [{"r": "A1", "t": "str", "v": "참여"}]
        true_count = 0
        for row in range(2, 42):
            cells.append({"r": f"A{row}", "t": "str", "v": f"행{row}"})
            marks = 0
            for col in range(2, 32):
                on = (row * 31 + col) % 7 == 0
                marks += on
                cells.append({"r": a1(col, row), "t": "b", "v": "1" if on else "0"})
            true_count += marks
            wanted = marks if criterion == "TRUE" else 30 - marks
            cells.append({"r": f"AF{row}", "f": f"COUNTIF(B{row}:AE{row},{criterion})", "v": str(wanted)})
        write_xlsx(path, [{"name": "Synth분배", "cells": cells}])
        self.assertGreaterEqual(40 * 30 - true_count, 1000)  # big enough for the trim to be tried
        return path, true_count, 40 * 30 - true_count

    def plan_keep(self, result: dict) -> dict:
        path = self.dir / "work" / GUILD / "runs" / result["run_id"] / "service_plan.json"
        return json.loads(path.read_text(encoding="utf-8"))["keep"]

    def test_false_checkbox_grid_is_not_stored_when_counting_true_proves_equal(self):
        xlsx, true_count, false_count = self.flag_grid(self.dir / "g.xlsx", "TRUE")
        result = self.confirm(xlsx)
        self.assertEqual(result["status"], "confirmed", result["issue_summary"])
        keep = self.plan_keep(result)
        self.assertEqual(keep["false_flags_dropped"], false_count)
        self.assertEqual(rows(self.db)["calc_inputs"], true_count)
        self.assertEqual(cmd_verify(GUILD, self.db)[0], 0)
        # a dropped FALSE cell is still an input: setting it to TRUE recomputes the one row that counts it
        self.assertEqual(cmd_set(GUILD, self.db, "operator", "Synth분배", "B2", "TRUE"), "recomputed 1\n")
        self.assertEqual(cmd_verify(GUILD, self.db)[0], 0)

    def test_false_checkbox_grid_stays_when_a_formula_counts_the_false_ones(self):
        xlsx, true_count, false_count = self.flag_grid(self.dir / "g.xlsx", "FALSE")
        result = self.confirm(xlsx)
        self.assertEqual(result["status"], "confirmed", result["issue_summary"])
        self.assertEqual(self.plan_keep(result)["false_flags_dropped"], 0)
        self.assertEqual(rows(self.db)["calc_inputs"], true_count + false_count)  # trimming would change the counts
        self.assertEqual(cmd_verify(GUILD, self.db)[0], 0)

    def test_rule_cells_recompute_and_unread_cell_is_refused(self):
        xlsx = self.dir / "b.xlsx"
        write_xlsx(xlsx, [dist_tab(n=5, extra_unread=3)])
        self.assertEqual(self.confirm(xlsx)["status"], "confirmed")
        self.assertEqual(cmd_set(GUILD, self.db, "operator", "Synth분배", "A4", "10"), "recomputed 1\n")
        conn = connect(self.db)
        try:
            def_id = int(current_definition(conn, GUILD)["id"])
            result = conn.execute("SELECT num FROM calc_results WHERE definition_id=? AND tab=? AND row=4 AND col=2", (def_id, "Synth분배")).fetchone()
        finally:
            conn.close()
        self.assertEqual(result[0], 20.0)
        with self.assertRaises(CalcRuntimeError) as caught:
            cmd_set(GUILD, self.db, "operator", "Synth분배", "D100", "1")
        self.assertEqual(str(caught.exception), "not_calc_input")

    def test_inputs_read_through_indirect_are_kept_and_proven(self):
        xlsx = self.dir / "b.xlsx"
        cells = [{"r": "A1", "t": "str", "v": "분배"}, {"r": "A2", "v": "3"}, {"r": "A3", "v": "4"}, {"r": "A9", "v": "100"},
                 {"r": "B2", "f": 'SUM(INDIRECT("A2:A3"))*2', "v": "14"}]
        write_xlsx(xlsx, [{"name": "Synth분배", "cells": cells}])
        result = self.confirm(xlsx)
        self.assertEqual(result["status"], "confirmed", result["issue_summary"])
        self.assertTrue(result["plan"]["proof"])
        conn = connect(self.db)
        try:
            kept = sorted((r, c) for r, c in conn.execute("SELECT row, col FROM calc_inputs"))
        finally:
            conn.close()
        self.assertEqual(kept, [(2, 1), (3, 1)])  # A9 is not read
        self.assertEqual(cmd_set(GUILD, self.db, "operator", "Synth분배", "A3", "6"), "recomputed 1\n")

    def test_rule_split_keeps_a_cell_that_does_not_fit_as_exception(self):
        cells = [(2, row, f"A{row}*2") for row in range(2, 6)] + [(2, 6, "A6*3")]
        rule, exceptions = split_rule_cells("A2*2", "B2", cells)
        self.assertEqual(len(rule), 4)
        self.assertEqual(exceptions, [(2, 6, "A6*3")])
        mixed = [(3, row, f"$A$1+B{row}+SUM(D:D)") for row in range(2, 5)]
        rule, exceptions = split_rule_cells("$A$1+B2+SUM(D:D)", "C2", mixed)
        self.assertEqual((len(rule), exceptions), (3, []))
        expanded = expand_rule({"tab": "T", "family_id": "f1", "anchor": "C2", "formula_text": "$A$1+B2+SUM(D:D)", "cells": "C2:C4"})
        self.assertEqual([row["formula_text"] for row in expanded], ["$A$1+B2+SUM(D:D)", "$A$1+B3+SUM(D:D)", "$A$1+B4+SUM(D:D)"])

    def test_external_value_is_frozen_and_guided_not_blocking(self):
        xlsx = self.dir / "b.xlsx"
        write_xlsx(
            xlsx,
            [
                {"name": "Synth분배", "cells": [{"r": "A1", "t": "str", "v": "분배"}, {"r": "B1", "f": "SynthXYZ!B1*2", "v": "14"}]},
                {"name": "SynthXYZ", "cells": [{"r": "A1", "t": "str", "v": "가격"}, {"r": "B1", "f": "GOOGLEFINANCE(A1)", "v": "7"}]},
            ],
        )
        result = self.confirm(xlsx)
        self.assertEqual(result["status"], "confirmed", result["issue_summary"])
        ext = [row for row in result["issues"] if row["kind"] == "external_value"]
        self.assertEqual([(row["code"], row["cells"]) for row in ext], [("frozen_input", ["B1"])])
        self.assertNotIn("rejected_function", result["issue_summary"]["by_kind"])
        conn = connect(self.db)
        try:
            frozen = conn.execute("SELECT num FROM calc_inputs WHERE tab='SynthXYZ' AND row=1 AND col=2").fetchone()
        finally:
            conn.close()
        self.assertEqual(frozen[0], 7.0)
        guide = json.loads((self.dir / "work" / GUILD / "runs" / result["run_id"] / "operator_guide.json").read_text(encoding="utf-8"))
        prompts = [row["fix_prompt"] for row in guide["issues"] if row["kind"] == "external_value"]
        self.assertTrue(prompts and "은행관리 시세" in prompts[0])

    def test_engine_missing_function_blocks_only_when_the_calculation_needs_it(self):
        xlsx = self.dir / "b.xlsx"
        unused = {"name": "SynthXYZ", "cells": [{"r": "A1", "t": "str", "v": "메모"}, {"r": "B1", "f": "NOTAFUNCTION(A1)", "t": "str", "v": "메모"}]}
        write_xlsx(xlsx, [dist_tab(n=3, extra_unread=0), unused])
        result = self.confirm(xlsx, discard_tabs=("SynthXYZ",))
        self.assertFalse(result["strict_pass"])
        self.assertEqual(result["status"], "confirmed", result["issue_summary"])
        self.assertIn("rejected_function", result["issue_summary"]["by_kind"])
        needed = self.dir / "c.xlsx"
        write_xlsx(needed, [dist_tab(n=3, extra_unread=0, formula=lambda r: f"NOTAFUNCTION(A{r})")])
        refused = run_pipeline(self.request(needed, guild="synth-plan-2"))
        self.assertNotEqual(refused["status"], "confirmed")

    def missing_book(self, path: Path, has_key: bool) -> Path:
        price = [{"r": "A1", "t": "str", "v": "품목"}, {"r": "B1", "t": "str", "v": "단가"}]
        if has_key:
            price += [{"r": "A2", "v": "2"}, {"r": "B2", "v": "50"}]
        write_xlsx(
            path,
            [
                {
                    "name": "Synth분배",
                    "cells": [
                        {"r": "A1", "t": "str", "v": "분배"},
                        {"r": "A2", "v": "2"},
                        {"r": "B2", "f": "IFERROR(VLOOKUP(A2,'Synth단가 표'!A:B,2,0),0)", "v": "0"},
                    ],
                },
                {"name": "Synth단가표", "cells": price},
            ],
        )
        return path

    def test_missing_tab_fix_applies_only_when_needed_results_stay(self):
        result = self.confirm(self.missing_book(self.dir / "b.xlsx", has_key=False))
        self.assertEqual(result["status"], "confirmed", result["issue_summary"])
        outcome = [row for row in result["issues"] if row["kind"] == "missing_tab_ref" and row["node"] == "implement"]
        self.assertEqual([row["code"] for row in outcome], ["applied"])
        conn = connect(self.db)
        try:
            texts = [row["formula_text"] for row in list_formulas(conn, int(current_definition(conn, GUILD)["id"]))]
        finally:
            conn.close()
        self.assertTrue(any("Synth단가표!" in text for text in texts), texts)
        self.assertFalse(any("Synth단가 표" in text for text in texts))

    def test_found_notice_is_dropped_once_the_plan_reports_each_missing_tab(self):
        from pipeline.nodes import dedupe_missing_tab_notice

        result = self.confirm(self.missing_book(self.dir / "b.xlsx", has_key=False))
        codes = [row["code"] for row in result["issues"] if row["kind"] == "missing_tab_ref"]
        self.assertEqual(codes, ["applied"])  # the book-wide count (code found) would repeat the same cells
        found = {"kind": "missing_tab_ref", "code": "found"}
        detail = {"kind": "missing_tab_ref", "code": "no_candidate"}
        self.assertEqual(dedupe_missing_tab_notice([found, detail]), [detail])
        self.assertEqual(dedupe_missing_tab_notice([found]), [found])  # not confirmed: the notice is all there is

    def test_missing_tab_fix_that_changes_results_goes_to_a_person(self):
        result = self.confirm(self.missing_book(self.dir / "b.xlsx", has_key=True))
        outcome = [row for row in result["issues"] if row["kind"] == "missing_tab_ref" and row["node"] == "implement"]
        self.assertEqual([(row["code"], row["count"]) for row in outcome], [("needs_approval", 1)])
        guide = json.loads((self.dir / "work" / GUILD / "runs" / result["run_id"] / "operator_guide.json").read_text(encoding="utf-8"))
        prompt = [row["fix_prompt"] for row in guide["issues"] if row["kind"] == "missing_tab_ref" and row["fix_prompt"]]
        self.assertTrue(prompt and "‘Synth단가표’" in prompt[0], prompt)
        conn = connect(self.db)
        try:
            texts = [row["formula_text"] for row in list_formulas(conn, int(current_definition(conn, GUILD)["id"]))]
        finally:
            conn.close()
        self.assertTrue(any("Synth단가 표" in text for text in texts))  # the sheet's own formula stays

    def test_model_picks_the_missing_tab_from_labels_only(self):
        from pipeline import repair

        path = self.dir / "m.xlsx"
        write_xlsx(
            path,
            [
                {"name": "Synth분배", "cells": [{"r": "A2", "t": "str", "v": PRIVATE}, {"r": "B2", "f": "IFERROR(VLOOKUP(A2,Old!A:B,2,0),0)", "v": "0"}]},
                {"name": "SynthA", "cells": [{"r": "A1", "t": "str", "v": "품목"}, {"r": "B1", "t": "str", "v": "단가"}]},
                {"name": "SynthB", "cells": [{"r": "A1", "t": "str", "v": "이름"}, {"r": "B1", "t": "str", "v": "참여"}]},
            ],
        )
        _raw, prepared = load_prepared(path)
        sent = []

        class Messages:
            def create(self, **kwargs):
                sent.append(kwargs)
                body = {"items": [{"id": "m1", "tab_ref": "T3", "evidence": ["headers"], "reason": "renamed"}]}
                return SimpleNamespace(
                    content=[SimpleNamespace(type="text", text=json.dumps(body))],
                    usage=SimpleNamespace(input_tokens=10, output_tokens=5, cache_read_input_tokens=0, cache_creation_input_tokens=0),
                    model=kwargs["model"],
                    stop_reason="end_turn",
                )

        messages = Messages()
        models.CLIENT_OVERRIDE["client"] = SimpleNamespace(messages=messages, beta=SimpleNamespace(messages=messages))
        state = {"model": "api", "model_cache_dir": str(self.dir / "cache"), "work_dir": str(self.dir / "work"), "guild": GUILD}
        (self.dir / "work" / GUILD).mkdir(parents=True)
        chosen, cost, codes = repair.choose(state, prepared, {})
        self.assertEqual(chosen["Old"], {"id": "m1", "target": "SynthB", "source": "model"})
        self.assertEqual(codes, [])
        text = json.dumps(sent[0], ensure_ascii=False, default=str)
        self.assertIn("Old", text)
        self.assertNotIn(PRIVATE, text)
        again, _cost, _codes = repair.choose(state, prepared, {})
        self.assertEqual(len(sent), 1)  # cached by input hash
        self.assertEqual(again, chosen)


class MissingTabPackTest(unittest.TestCase):
    def test_pack_headings_and_examples_match_the_answer_schema(self):
        import importlib.util

        spec = importlib.util.spec_from_file_location("check_context", ROOT / "ax-agent" / "check_context.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        text = module.pack_path("missing_tab").read_text(encoding="utf-8")
        self.assertEqual(module.check_headings(text), [])
        schema = json.loads(module.schema_path("missing_tab").read_text(encoding="utf-8"))
        payloads = module.parse_example_payloads(text)
        self.assertTrue(payloads)
        for payload in payloads:
            bad: list[str] = []
            module._checker()._validate(payload, schema, "example", bad)
            self.assertEqual(bad, [])
        bad: list[str] = []
        module._checker()._validate({"items": [{"id": "m1", "tab_ref": "T1", "evidence": ["guess"], "reason": "x"}]}, schema, "bad", bad)
        self.assertTrue(bad)


if __name__ == "__main__":
    unittest.main()
