"""H1: the members' combat power column comes from the sheet (pipeline/power_column.py, work unit power_column).

Bad cases that must fail: an equipment-score column that is not mapped, a blank (or 0, or text) cell read as 0, a
lookup copy chosen over the column people type in, a ratio column taken as the power, two equal candidates decided
without anyone, a model pointer to a header it was not given or to a column without numbers, and a model input that
carries a number from the column. Synthetic workbooks only (examples/ax-agent/workbooks/zeus_power.py).
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for extra in (str(ROOT), str(HERE.parent)):
    if extra not in sys.path:
        sys.path.insert(0, extra)

from pipeline import models  # noqa: E402
from pipeline import power_column as power  # noqa: E402
from pipeline import run_pipeline  # noqa: E402
from pipeline.test_models import FakeClient  # noqa: E402

from product.service.formula.workbook import load_prepared  # noqa: E402
from product.service.test_sheet_inventory import write_xlsx  # noqa: E402
from product.service.triage_model import PROMPT_SEPARATOR  # noqa: E402

sys.path.insert(0, str(ROOT / "examples" / "ax-agent" / "workbooks"))
import zeus_power  # noqa: E402

SCORES = [str(score) for _name, _job, score in zeus_power.MEMBERS]


def roster_tab(name: str, header: str, values: list, *, names=None, extra=None) -> dict:
    names = names or [f"synthetic-power-{i}" for i in range(1, len(values) + 1)]
    cells = [{"r": "A1", "t": "str", "v": "닉네임"}, {"r": "B1", "t": "str", "v": header}]
    for key, text in (extra or {}).items():
        cells.append({"r": key, "t": "str", "v": text})
    for row, (who, value) in enumerate(zip(names, values), start=2):
        cells.append({"r": f"A{row}", "t": "str", "v": who})
        if value is None:
            continue
        if isinstance(value, str):
            cells.append({"r": f"B{row}", "t": "str", "v": value})
        else:
            cells.append({"r": f"B{row}", "v": str(value)})
    return {"name": name, "cells": cells}


class PowerColumnTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.rules = power.load_rules()

    def tearDown(self):
        models.CLIENT_OVERRIDE["client"] = None
        self.tmp.cleanup()

    def prepared(self, sheets: list[dict]) -> list[dict]:
        path = self.dir / "book.xlsx"
        write_xlsx(path, sheets)
        return load_prepared(path)[1]

    def state(self, mode: str = "none") -> dict:
        return {"model": mode, "work_dir": str(self.dir / "work"), "guild": "synth-guild", "model_cache_dir": str(self.dir / "cache")}

    def propose(self, sheets, mode="none", binding=None):
        doc, _cost, codes = power.propose(self.state(mode), binding or {}, self.prepared(sheets), {}, self.rules)
        return doc, codes

    def test_equipment_score_headers_are_the_power_column(self):
        for header in ("장비 점수", "장비점수", "전투력", "CP", "총 전투력", "Combat Power"):
            doc, _codes = self.propose([roster_tab("합성명단", header, [100, 200])])
            self.assertEqual((doc["status"], doc["source"], doc["column"], doc["header_cell"]), ("found", "rule", "B", "B1"), header)
            self.assertEqual([r["value"] for r in doc["rows"]], [100, 200])

    def test_the_generator_book_maps_its_equipment_score_column(self):
        path = zeus_power.write(self.dir / "zeus.xlsx")
        doc, _cost, _codes = power.propose(self.state(), {}, load_prepared(path)[1], {}, self.rules)
        self.assertEqual((doc["status"], doc["tab"], doc["column"], doc["header"]), ("found", "길드원", "C", "장비 점수"))
        self.assertEqual({r["name"]: r["value"] for r in doc["rows"]}, {n: s for n, _j, s in zeus_power.MEMBERS})

    def test_headers_that_are_not_a_power_are_not_mapped(self):
        for header in ("전투력 비율", "전투력 순위", "전투력 합계", "참여", "직업", "포인트"):
            doc, _codes = self.propose([roster_tab("합성명단", header, [100, 200])])
            self.assertEqual(doc["status"], "none", header)

    def test_blank_zero_text_negative_and_fraction_are_reasons_never_zero(self):
        doc, _codes = self.propose([roster_tab("합성명단", "장비 점수", [None, 0, "없음", -5, 12.5, "1,500", 700])])
        got = [(r["value"], r["reason"]) for r in doc["rows"]]
        self.assertEqual(got, [(None, "blank"), (None, "zero"), (None, "not_number"), (None, "negative"), (None, "not_whole"), (1500, None), (700, None)])
        self.assertNotIn(0, [r["value"] for r in doc["rows"]])
        self.assertEqual(power.summary(doc)["gaps"], 5)
        sent = power.store_payload(doc)["rows"]
        self.assertEqual([r["value"] for r in sent][:5], [None] * 5)

    def test_a_lookup_copy_loses_to_the_column_people_type_in(self):
        roster = roster_tab("합성명단", "전투력", [100, 200])
        copy = {"name": "합성분배", "cells": [
            {"r": "A1", "t": "str", "v": "닉네임"}, {"r": "B1", "t": "str", "v": "전투력"},
            {"r": "A2", "t": "str", "v": "synthetic-power-1"}, {"r": "B2", "f": "합성명단!B2", "v": "100"},
            {"r": "A3", "t": "str", "v": "synthetic-power-2"}, {"r": "B3", "f": "합성명단!B3", "v": "200"},
        ]}
        doc, _codes = self.propose([copy, roster])
        self.assertEqual((doc["status"], doc["tab"]), ("found", "합성명단"))

    def test_two_equal_candidates_stay_unresolved_without_a_model(self):
        doc, codes = self.propose([roster_tab("합성A", "전투력", [1, 2]), roster_tab("합성B", "장비 점수", [3, 4])])
        self.assertEqual((doc["status"], doc["source"]), ("ambiguous", ""))
        self.assertNotIn("rows", doc)
        self.assertEqual(codes, [])
        self.assertIsNone(power.store_payload(doc))

    def model_client(self, pick):
        seen = []

        def responder(prompt, _kind):
            seen.append(prompt)
            items = json.loads(prompt.partition(PROMPT_SEPARATOR)[2])
            return {"items": [{"id": it["id"], "column_header": pick(it), "reason": "equipment_score_on_roster"} for it in items]}

        client = FakeClient(responder=responder)
        client.seen = seen
        return client

    def test_the_model_picks_a_header_the_rules_do_not_know_from_headers_only(self):
        sheet = roster_tab("길드원", "템점", [4100, 5200, 6300], extra={"C1": "직업"})
        client = self.model_client(lambda it: "템점" if it["tab"] == "길드원" else None)
        models.CLIENT_OVERRIDE["client"] = client
        doc, codes = self.propose([sheet], mode="api")
        self.assertEqual((doc["status"], doc["source"], doc["column"]), ("found", "model", "B"))
        self.assertEqual([r["value"] for r in doc["rows"]], [4100, 5200, 6300])
        self.assertEqual(codes, [])
        self.assertEqual(len(client.seen), 1)
        body = client.seen[0].partition(PROMPT_SEPARATOR)[2]
        self.assertIn("템점", body)
        for value in ("4100", "5200", "6300", "synthetic-power-1"):
            self.assertNotIn(value, body)  # headers only: no number from the column, no data row

    def test_a_pointer_to_an_unknown_header_or_a_column_without_numbers_is_dropped(self):
        sheet = roster_tab("길드원", "템점", [4100, 5200], extra={"C1": "직업"})
        sheet["cells"] += [{"r": "C2", "t": "str", "v": "합성직업"}, {"r": "C3", "t": "str", "v": "합성직업"}]
        for pick in ("지어낸 머리글", "직업"):
            models.CLIENT_OVERRIDE["client"] = self.model_client(lambda it, p=pick: p)
            doc, codes = self.propose([sheet], mode="api")
            self.assertEqual(doc["status"], "none", pick)
            self.assertIn(("model_rejected", "power_column", 1), codes)

    def test_the_model_input_never_carries_a_number_from_the_column(self):
        path = zeus_power.write(self.dir / "zeus.xlsx", header="템점")  # no rule header: the model would be asked
        prepared = load_prepared(path)[1]
        items, _ids = power.model_payload(prepared, self.rules)
        prompt, _key = power.prompt_for(items)
        body = prompt.partition(PROMPT_SEPARATOR)[2]
        self.assertIn("템점", body)
        for value in SCORES:
            self.assertNotIn(value, body)
        for name, _job, _score in zeus_power.MEMBERS:
            self.assertNotIn(name, body)
        # The check bites: a payload that leaks a data row is caught by the same assertion.
        leaked = json.dumps(items + [{"id": "x", "headers": [SCORES[0]]}], ensure_ascii=False)
        self.assertIn(SCORES[0], leaked)

    def test_a_cache_miss_or_no_model_asks_nobody(self):
        sheet = roster_tab("길드원", "템점", [4100, 5200])
        client = self.model_client(lambda it: "템점")
        models.CLIENT_OVERRIDE["client"] = client
        for mode in ("none", "cache"):
            doc, codes = self.propose([sheet], mode=mode)
            self.assertEqual((doc["status"], codes), ("none", []), mode)
        self.assertEqual(client.seen, [])


class PowerColumnRunTest(unittest.TestCase):
    """The whole graph on the synthetic g-zeus book: the column is in the service plan as a confirmed feature input."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def run_book(self, **kw) -> tuple[dict, Path]:
        path = zeus_power.write(self.dir / "zeus.xlsx", **kw)
        result = run_pipeline({
            "guild": "synth-zeus", "game": "zeus", "workbook_ref": str(path), "model": "none",
            "work_dir": str(self.dir / "work"), "model_cache_dir": str(self.dir / "cache"), "review_store": str(self.dir / "reviews"),
        })
        return result, self.dir / "work" / "synth-zeus" / "runs" / result["run_id"]

    def test_confirmed_run_puts_the_power_column_in_the_service_plan(self):
        result, run_dir = self.run_book()
        self.assertEqual(result["status"], "confirmed", result["issue_summary"])
        self.assertEqual(result["power"], {"status": "found", "source": "rule", "tab_index": 1, "column": "C", "header_cell": "C1",
                                           "rows": 4, "values": 4, "gaps": 0})
        plan = json.loads((run_dir / "service_plan.json").read_text(encoding="utf-8"))
        self.assertEqual(plan["feature_inputs"], [{"feature": "combat_power", "kind": "column", **result["power"]}])
        self.assertIn("combat_power", result["artifacts"])

    def test_the_summary_and_plan_carry_no_names_and_no_values(self):
        result, run_dir = self.run_book(blank=("synthetic-zeus-bravo",))
        self.assertEqual((result["power"]["values"], result["power"]["gaps"]), (3, 1))
        for text in (json.dumps(result, ensure_ascii=False), (run_dir / "service_plan.json").read_text(encoding="utf-8"),
                     (run_dir / "run.json").read_text(encoding="utf-8")):
            for name, _job, score in zeus_power.MEMBERS:
                self.assertNotIn(name, text)
            self.assertNotIn("길드원", text)
            self.assertNotIn("장비 점수", text)
        rows = json.loads((run_dir / power.FILE).read_text(encoding="utf-8"))["rows"]
        bravo = next(r for r in rows if r["name"] == "synthetic-zeus-bravo")
        self.assertEqual((bravo["value"], bravo["reason"]), (None, "blank"))


if __name__ == "__main__":
    unittest.main()
