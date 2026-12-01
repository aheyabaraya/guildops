"""H1: the members' combat power column comes from the sheet (pipeline/power_column.py, work unit power_column).

Bad cases that must fail: an equipment-score column that is not mapped, a blank (or 0, or text) cell read as 0, a
lookup copy chosen over the column people type in, a ratio column taken as the power, two equal candidates decided
without anyone, a model pointer to a header it was not given or to a column without numbers, and a model input that
carries a number from the column. Synthetic workbooks only (examples/ax-agent/workbooks/zeus_power.py).
"""

from __future__ import annotations

import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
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
import power_shapes  # noqa: E402
import zeus_power  # noqa: E402
from pipeline import roster_names  # noqa: E402
from pipeline.review import store_review  # noqa: E402

SCORES = [str(score) for _name, _job, score in zeus_power.MEMBERS]
UNKNOWN = "합성 지표"  # a header no rule knows: only the model step can point at it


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
        for header in ("장비 점수", "장비점수", "전투력", "CP", "총 전투력", "Combat Power", "스펙", "스펙(공명방)", "아이템 레벨", "템렙", "템점",
                       "GS", "Item Level"):
            doc, _codes = self.propose([roster_tab("합성명단", header, [100, 200])])
            self.assertEqual((doc["status"], doc["source"], doc["column"], doc["header_cell"]), ("found", "rule", "B", "B1"), header)
            self.assertEqual([r["value"] for r in doc["rows"]], [100, 200])

    def test_the_generator_book_maps_its_equipment_score_column(self):
        path = zeus_power.write(self.dir / "zeus.xlsx")
        doc, _cost, _codes = power.propose(self.state(), {}, load_prepared(path)[1], {}, self.rules)
        self.assertEqual((doc["status"], doc["tab"], doc["column"], doc["header"]), ("found", "길드원", "C", "장비 점수"))
        self.assertEqual({r["name"]: r["value"] for r in doc["rows"]}, {n: s for n, _j, s in zeus_power.MEMBERS})

    def test_headers_that_are_not_a_power_are_not_mapped(self):
        for header in ("전투력 비율", "전투력 순위", "전투력 합계", "참여", "직업", "포인트", "전투력 TOP 5", "참여점수 TOP",
                       "클래스별 전투력 현황", "전투력 미확인", "전투력 비중", "전투력 랭킹"):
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
        sheet = roster_tab("길드원", UNKNOWN, [4100, 5200, 6300], extra={"C1": "직업"})
        client = self.model_client(lambda it: UNKNOWN if it["tab"] == "길드원" else None)
        models.CLIENT_OVERRIDE["client"] = client
        doc, codes = self.propose([sheet], mode="api")
        self.assertEqual((doc["status"], doc["source"], doc["column"]), ("found", "model", "B"))
        self.assertEqual([r["value"] for r in doc["rows"]], [4100, 5200, 6300])
        self.assertEqual(codes, [])
        self.assertEqual(len(client.seen), 1)
        body = client.seen[0].partition(PROMPT_SEPARATOR)[2]
        self.assertIn(UNKNOWN, body)
        for value in ("4100", "5200", "6300", "synthetic-power-1"):
            self.assertNotIn(value, body)  # headers only: no number from the column, no data row

    def test_a_pointer_to_an_unknown_header_or_a_column_without_numbers_is_dropped(self):
        sheet = roster_tab("길드원", UNKNOWN, [4100, 5200], extra={"C1": "직업"})
        sheet["cells"] += [{"r": "C2", "t": "str", "v": "합성직업"}, {"r": "C3", "t": "str", "v": "합성직업"}]
        for pick, why in (("지어낸 머리글", "unknown_header"), ("직업", "few_numbers")):
            shutil.rmtree(self.dir / "cache", ignore_errors=True)  # the same headers: a cached answer would come back
            models.CLIENT_OVERRIDE["client"] = self.model_client(lambda it, p=pick: p)
            doc, codes = self.propose([sheet], mode="api")
            self.assertEqual(doc["status"], "none", pick)
            self.assertIn(("model_rejected", f"power_column:{why}", 1), codes)  # the validator's reason, not a bare count
            self.assertEqual(power.summary(doc)["model"], {"asked": 1, "answered": 1, "rejected": {why: 1}})

    def test_the_model_input_never_carries_a_number_from_the_column(self):
        path = zeus_power.write(self.dir / "zeus.xlsx", header=UNKNOWN)  # no rule header: the model would be asked
        prepared = load_prepared(path)[1]
        items, _ids = power.model_payload(prepared, self.rules)
        prompt, _key = power.prompt_for(items)
        body = prompt.partition(PROMPT_SEPARATOR)[2]
        self.assertIn(UNKNOWN, body)
        for value in SCORES:
            self.assertNotIn(value, body)
        for name, _job, _score in zeus_power.MEMBERS:
            self.assertNotIn(name, body)
        # The check bites: a payload that leaks a data row is caught by the same assertion.
        leaked = json.dumps(items + [{"id": "x", "headers": [SCORES[0]]}], ensure_ascii=False)
        self.assertIn(SCORES[0], leaked)

    def test_a_cache_miss_or_no_model_asks_nobody(self):
        sheet = roster_tab("길드원", UNKNOWN, [4100, 5200])
        client = self.model_client(lambda it: UNKNOWN)
        models.CLIENT_OVERRIDE["client"] = client
        for mode in ("none", "cache"):
            doc, codes = self.propose([sheet], mode=mode)
            self.assertEqual((doc["status"], codes), ("none", []), mode)
        self.assertEqual(client.seen, [])


ZEUS_NAMES = [name for name, _power, _part in power_shapes.ZEUS_MEMBERS]
DECOY_LABELS = set(power_shapes.DECOY_GUILDS) | {power_shapes.DECOY_ITEM, power_shapes.DECOY_STORE}


class RealShapeTest(unittest.TestCase):
    """D94 (2026-12-01): the two real sheets where the column was chosen wrong, as synthetic shapes
    (examples/ax-agent/workbooks/power_shapes.py). Each test fails on the H1 rules (header words only)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.rules = power.load_rules()

    def tearDown(self):
        self.tmp.cleanup()

    def prepared(self, sheets: list[dict]) -> list[dict]:
        path = self.dir / "book.xlsx"
        write_xlsx(path, sheets)
        return load_prepared(path)[1]

    def propose(self, sheets, binding=None):
        prepared = self.prepared(sheets)
        doc, _cost, codes = power.propose({"model": "none"}, binding or {}, prepared, {}, self.rules)
        return doc, prepared

    def test_zeus_shape_takes_the_raw_column_behind_the_power_weight(self):
        doc, _prepared = self.propose(power_shapes.zeus_weekly())
        self.assertEqual((doc["status"], doc["source"], doc["tab"], doc["column"], doc["header_cell"], doc["name_column"]),
                         ("found", "formula", power_shapes.WEEKLY_TAB, "B", "B10", "A"))
        # G is the weighted distribution, E4 its 전투력 비중; J (derived from B) is never the column
        self.assertEqual(doc["formula"], {"formula_tab_index": 4, "formula_cell": "G11", "weight_tab_index": 4, "weight_cell": "E4"})
        self.assertEqual(doc["support_columns"], ["C"])
        self.assertEqual([r["name"] for r in doc["rows"]], ZEUS_NAMES)  # members only: no blank slot below them
        self.assertEqual({r["name"]: r["value"] for r in doc["rows"]}, {n: p for n, p, _c in power_shapes.ZEUS_MEMBERS})
        summary = power.summary(doc)
        self.assertEqual((summary["source"], summary["column"], summary["formula_cell"], summary["weight_cell"]), ("formula", "B", "G11", "E4"))
        self.assertNotIn(power_shapes.WEEKLY_TAB, json.dumps(summary, ensure_ascii=False))

    def test_zeus_shape_roster_candidates_are_the_members_only(self):
        doc, prepared = self.propose(power_shapes.zeus_weekly())
        names = roster_names.propose({"items": [{"tab": power_shapes.DECOY_TAB, "decision": "keep", "slot": "guild.roster"}]}, prepared, doc)
        self.assertEqual(names["source"], "power_column")
        self.assertEqual([n["name"] for n in names["names"]], ZEUS_NAMES)  # echo has no power but took part: a member
        self.assertFalse(DECOY_LABELS & {n["name"] for n in names["names"]})
        self.assertEqual({n["cell"] for n in names["names"]}, {f"A{r}" for r in range(11, 11 + len(ZEUS_NAMES))})

    def test_a_computed_power_weight_still_opens_the_formula_route(self):
        sheets = power_shapes.zeus_weekly()
        weekly = next(s for s in sheets if s["name"] == power_shapes.WEEKLY_TAB)
        for cell in weekly["cells"]:
            if cell["r"] == "E4":
                cell.update({"f": "1-$H$4", "v": repr(power_shapes.ZEUS_W_POWER)})
        doc, _prepared = self.propose(sheets)
        self.assertEqual((doc["source"], doc["column"], doc["formula"]["weight_cell"]), ("formula", "B", "E4"))

    def test_a_weight_that_is_not_power_does_not_open_the_formula_route(self):
        sheets = power_shapes.zeus_weekly()
        weekly = next(s for s in sheets if s["name"] == power_shapes.WEEKLY_TAB)
        for cell in weekly["cells"]:
            if cell["r"] == "D4":
                cell["v"] = "보스 비중"
        doc, _prepared = self.propose(sheets)
        self.assertEqual((doc["status"], doc["source"], doc["tab"], doc["column"]), ("found", "rule", power_shapes.WEEKLY_TAB, "B"))

    def test_a_ranking_of_repeated_guild_names_is_not_a_member_table(self):
        decoy = power_shapes.zeus_weekly()[0]
        for cell in decoy["cells"]:
            if cell["r"] == "B1":
                cell["v"] = "전투력"  # even with a plain power header
        doc, _prepared = self.propose([decoy])
        self.assertEqual(doc["status"], "none")
        self.assertEqual(doc["rejected"], {"repeated_names": 1})
        self.assertEqual(power.summary(doc)["rejected"], {"repeated_names": 1})

    def test_hit2_shape_takes_the_spec_column(self):
        doc, _prepared = self.propose(power_shapes.hit2_spec())
        self.assertEqual((doc["status"], doc["source"], doc["tab"], doc["column"], doc["header"], doc["name_column"]),
                         ("found", "rule", power_shapes.HIT2_TAB, "D", power_shapes.HIT2_HEADER, "B"))
        self.assertEqual({r["name"]: r["value"] for r in doc["rows"]}, dict(power_shapes.HIT2_MEMBERS))

    def test_an_unknown_name_header_is_found_from_the_distinct_text_column(self):
        sheets = power_shapes.hit2_spec()
        for cell in sheets[1]["cells"]:
            if cell["r"] == "B2":
                cell["v"] = "합성 식별"
        doc, _prepared = self.propose(sheets)
        self.assertEqual((doc["status"], doc["column"], doc["name_column"]), ("found", "D", "B"))  # not 번호, not 직업 (repeats)


PARTY_NAMES = [name for members in power_shapes.party_members() for name, _spec in members]
PARTY_SPECS = {name: spec for members in power_shapes.party_members() for name, spec in members}
PARTY_CELLS = ["D5", "G5", "K5", "N5"]


class SideBySideGroupsTest(unittest.TestCase):
    """2026-12-01, the real Hit2 sheet as a synthetic shape (power_shapes.hit2_parties): four parties side by side in one
    header row, each `name | 스펙(공명방)`, the 스펙 cells empty, plus a decoy boss log. The H1/#80 code read the four 스펙
    columns as four competing candidates under the first party's names and said `ambiguous`."""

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

    def propose(self, sheets, mode="none"):
        state = {"model": mode, "work_dir": str(self.dir / "work"), "guild": "synth-guild", "model_cache_dir": str(self.dir / "cache")}
        doc, _cost, codes = power.propose(state, {}, self.prepared(sheets), {}, self.rules)
        return doc, codes

    def test_empty_parties_are_one_empty_power_column_not_ambiguous(self):
        doc, codes = self.propose(power_shapes.hit2_parties())
        self.assertEqual((doc["status"], doc["source"]), ("empty", ""))
        self.assertEqual(doc["empty"], [{
            "tab_index": 3, "tab": power_shapes.PARTY_TAB, "header": power_shapes.HIT2_HEADER, "header_cells": PARTY_CELLS,
            "columns": ["D", "G", "K", "N"], "name_columns": ["C", "F", "J", "M"], "rows": len(PARTY_NAMES), "values": 0,
        }])
        self.assertNotIn("rows", doc)
        self.assertEqual(codes, [])
        self.assertIsNone(power.store_payload(doc))  # nothing is stored as a power
        summary = power.summary(doc)
        self.assertEqual(summary, {"status": "empty", "source": "",
                                   "empty": [{"tab_index": 3, "header_cells": PARTY_CELLS, "rows": len(PARTY_NAMES), "values": 0}]})
        text = json.dumps(summary, ensure_ascii=False)
        for word in (power_shapes.HIT2_HEADER, power_shapes.PARTY_TAB, *PARTY_NAMES):
            self.assertNotIn(word, text)
        self.assertEqual(power.issue_place(doc), (3, PARTY_CELLS, {"header": power_shapes.HIT2_HEADER, "rows": len(PARTY_NAMES), "values": 0}))

    def test_a_few_numbers_in_one_party_are_still_an_empty_column(self):
        sheets = power_shapes.hit2_parties()
        sheets[2]["cells"] += [{"r": f"D{r}", "v": str(400 + r)} for r in range(6, 10)]  # 4 of 29 named rows: the real D
        doc, _codes = self.propose(sheets)
        self.assertEqual(doc["status"], "empty")
        self.assertEqual((doc["empty"][0]["rows"], doc["empty"][0]["values"]), (len(PARTY_NAMES), 4))

    def test_party_name_headers_no_rule_knows_are_inferred_per_party(self):
        doc, _codes = self.propose(power_shapes.hit2_parties(name_header="합성 식별"))
        self.assertEqual((doc["status"], doc["empty"][0]["name_columns"], doc["empty"][0]["rows"]), ("empty", ["C", "F", "J", "M"], len(PARTY_NAMES)))

    def test_filled_parties_are_one_member_table_with_every_partys_rows(self):
        doc, codes = self.propose(power_shapes.hit2_parties(filled=True))
        self.assertEqual((doc["status"], doc["source"], doc["tab"], doc["header"], doc["header_cell"]),
                         ("found", "rule", power_shapes.PARTY_TAB, power_shapes.HIT2_HEADER, "D5"))
        self.assertEqual(doc["groups"], [{"column": c, "name_column": n, "header_cell": f"{c}5"} for n, c in power_shapes.PARTY_COLUMNS])
        self.assertEqual([r["name"] for r in doc["rows"]], PARTY_NAMES)  # party 1, then 2, 3, 4
        self.assertEqual({r["name"]: r["value"] for r in doc["rows"]}, PARTY_SPECS)
        self.assertEqual(codes, [])
        # each row's value cell sits in its party's 스펙 column and its name cell in that party's name column
        for row in doc["rows"]:
            party = int(row["name"].split("party")[1].split("-")[0])
            name_col, spec_col = power_shapes.PARTY_COLUMNS[party - 1]
            self.assertEqual((row["cell"][0], row["name_cell"][0]), (spec_col, name_col))
        sent = power.store_payload(doc)
        self.assertEqual(sent["columns"], ["D", "G", "K", "N"])
        self.assertEqual(len(sent["rows"]), len(PARTY_NAMES))
        summary = power.summary(doc)
        self.assertEqual((summary["rows"], summary["values"], summary["gaps"], summary["columns"]), (len(PARTY_NAMES), len(PARTY_NAMES), 0, ["D", "G", "K", "N"]))

    def test_roster_candidates_take_each_partys_own_name_cell(self):
        sheets = power_shapes.hit2_parties(filled=True)
        prepared = self.prepared(sheets)
        doc, _cost, _codes = power.propose({"model": "none"}, {}, prepared, {}, self.rules)
        names = roster_names.propose({}, prepared, doc)
        self.assertEqual([n["name"] for n in names["names"]], PARTY_NAMES)
        self.assertIn("F6", {n["cell"] for n in names["names"]})  # party 2's first member, not C6 (party 1's)

    def test_a_column_without_numbers_never_competes_with_one_that_has_numbers(self):
        empty = roster_tab("합성명단", "전투력", [None, None, None])
        copy = {"name": "합성분배", "cells": [
            {"r": "A1", "t": "str", "v": "닉네임"}, {"r": "B1", "t": "str", "v": "장비 점수"},
            {"r": "A2", "t": "str", "v": "synthetic-power-1"}, {"r": "B2", "f": "1+1", "v": "2"},
            {"r": "A3", "t": "str", "v": "synthetic-power-2"}, {"r": "B3", "f": "1+2", "v": "3"},
        ]}
        doc, _codes = self.propose([empty, copy])
        self.assertEqual((doc["status"], doc["tab"], doc["column"]), ("found", "합성분배", "B"))  # was `ambiguous`

    def model_client(self, pick, seen):
        def responder(prompt, _kind):
            seen.append(prompt)
            items = json.loads(prompt.partition(PROMPT_SEPARATOR)[2])
            return {"items": [{"id": it["id"], "column_header": pick(it), "reason": "spec_on_party_tab"} for it in items]}

        return FakeClient(responder=responder)

    def test_the_model_sees_each_header_with_its_cells_and_number_count_and_an_empty_pick_is_rejected_by_reason(self):
        seen: list[str] = []
        models.CLIENT_OVERRIDE["client"] = self.model_client(lambda it: power_shapes.HIT2_HEADER, seen)
        doc, codes = self.propose(power_shapes.hit2_parties(), mode="api")
        self.assertEqual(doc["status"], "empty")  # the model's pointer at the empty column does not make it a power
        self.assertEqual(codes, [("model_rejected", "power_column:few_numbers", 1)])
        self.assertEqual(power.summary(doc)["model"], {"asked": 1, "answered": 1, "rejected": {"few_numbers": 1}})
        items = json.loads(seen[0].partition(PROMPT_SEPARATOR)[2])
        self.assertEqual([it["tab_ref"] for it in items], ["T3"])  # the candidate's tab only, not the boss log
        spec = next(c for c in items[0]["columns"] if c["header"] == power_shapes.HIT2_HEADER)
        self.assertEqual(spec, {"header": power_shapes.HIT2_HEADER, "header_cells": PARTY_CELLS, "numbers": 0, "name_rows": len(PARTY_NAMES)})
        self.assertEqual(items[0]["headers"].count(power_shapes.HIT2_HEADER), 1)
        body = seen[0].partition(PROMPT_SEPARATOR)[2]
        for name in PARTY_NAMES:
            self.assertNotIn(name, body)  # D86: headers and counts, never a data row

    def test_the_model_pointer_at_filled_parties_is_the_grouped_table(self):
        sheets = power_shapes.hit2_parties(filled=True, header="합성 지표")  # no rule header: only the model can point
        seen: list[str] = []
        models.CLIENT_OVERRIDE["client"] = self.model_client(lambda it: "합성 지표" if it["tab_ref"] == "T3" else None, seen)
        doc, codes = self.propose(sheets, mode="api")
        self.assertEqual((doc["status"], doc["source"], [g["column"] for g in doc["groups"]]), ("found", "model", ["D", "G", "K", "N"]))
        self.assertEqual({r["name"]: r["value"] for r in doc["rows"]}, PARTY_SPECS)
        self.assertEqual(codes, [])
        for spec in PARTY_SPECS.values():
            self.assertNotIn(f": {spec}", seen[0].partition(PROMPT_SEPARATOR)[2])

    def test_explain_prints_structure_and_decision_never_values_or_names(self):
        for filled, decision in ((False, "decision empty | empty at T3 D5,G5,K5,N5"), (True, "decision found via rule T3 D5,G5,K5,N5 names C,F,J,M")):
            path = self.dir / f"parties-{filled}.xlsx"
            write_xlsx(path, power_shapes.hit2_parties(filled=filled))
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(power.main(["--explain", str(path)]), 0)
            text = out.getvalue()
            self.assertIn(f"D5,G5,K5,N5 '{power_shapes.HIT2_HEADER}' names C,F,J,M: rows {len(PARTY_NAMES)}", text)
            self.assertIn(decision, text)
            self.assertNotIn(power_shapes.PARTY_TAB, text)
            for name, spec in PARTY_SPECS.items():
                self.assertNotIn(name, text)
                self.assertNotIn(str(spec), text)
        script = ROOT / "product" / "bin" / "ax-power-explain"
        result = subprocess.run([str(script), str(path)], capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("decision found via rule", result.stdout)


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

    def request(self, path: Path, guild: str, game: str) -> dict:
        return {"guild": guild, "game": game, "workbook_ref": str(path), "model": "none",
                "work_dir": str(self.dir / "work"), "model_cache_dir": str(self.dir / "cache"), "review_store": str(self.dir / "reviews")}

    def confirm(self, request: dict) -> dict:
        """Run, and when model none leaves items open, a synthetic reviewer keeps them and the run goes again."""
        result = run_pipeline(request)
        if result["status"] == "needs_review":
            guild = request["guild"]
            packet_path = self.dir / "work" / guild / "packets" / guild / f"{result['packet_hash']}.json"
            packet = json.loads(packet_path.read_text(encoding="utf-8"))
            changes = [{"id": it["id"], "decision": "keep", "slot": "guild.source", "feature": None, "part": None, "reason": "synthetic_review",
                        "evidence": "synthetic"} for it in packet["items"] if it["decision"] == "unresolved"]
            store_review(self.dir / "reviews", {"packet_hash": result["packet_hash"], "reviewer": "agent-review", "changes": changes})
            result = run_pipeline(request)
        return result

    def test_the_first_analysis_answers_the_power_column_before_any_review(self):
        path = power_shapes.write(self.dir / "spec.xlsx", "hit2")
        result = run_pipeline(self.request(path, "synth-spec", "hit2"))
        self.assertEqual(result["status"], "needs_review")  # not confirmed yet: the answer comes from the structure node
        self.assertEqual({k: result["power"][k] for k in ("status", "source", "column", "header_cell")},
                         {"status": "found", "source": "rule", "column": "D", "header_cell": "D2"})
        self.assertIn("combat_power", result["artifacts"])
        self.assertNotIn("power_unresolved", result["issue_summary"]["by_kind"])

    def test_a_sheet_without_a_power_column_is_an_operator_item_not_a_quiet_none(self):
        sheets = power_shapes.hit2_spec(header=UNKNOWN)
        path = self.dir / "nopower.xlsx"
        write_xlsx(path, sheets)
        result = self.confirm(self.request(path, "synth-nopower", "hit2"))
        self.assertEqual(result["status"], "confirmed", result["issue_summary"])  # the rest of the sheet still applies
        self.assertEqual(result["power"]["status"], "none")
        rows = [r for r in result["issues"] if r["kind"] == "power_unresolved"]
        self.assertEqual([(r["node"], r["severity"], r["guild_apply"], r["code"]) for r in rows], [("structure", "warn", "blocked", "none")])
        run_dir = self.dir / "work" / "synth-nopower" / "runs" / result["run_id"]
        guide = json.loads((run_dir / "operator_guide.json").read_text(encoding="utf-8"))
        prompts = [row.get("fix_prompt") or "" for row in guide.get("issues") or [] if row.get("kind") == "power_unresolved"]
        self.assertEqual(len(prompts), 1)
        self.assertIn("전투력", prompts[0])
        self.assertFalse((run_dir / power.FILE).exists())  # nothing is stored as a power

    def test_hit2_parties_run_to_an_empty_power_item_with_the_header_place(self):
        path = power_shapes.write(self.dir / "parties.xlsx", "hit2-parties")
        result = self.confirm(self.request(path, "synth-parties", "hit2"))
        self.assertEqual(result["status"], "confirmed", result["issue_summary"])  # the rest of the sheet still applies
        self.assertEqual(result["power"]["status"], "empty")
        rows = [r for r in result["issues"] if r["kind"] == "power_unresolved"]
        self.assertEqual([(r["code"], r["tab_index"], r["cells"]) for r in rows], [("empty", 3, PARTY_CELLS)])
        run_dir = self.dir / "work" / "synth-parties" / "runs" / result["run_id"]
        guide = json.loads((run_dir / "operator_guide.json").read_text(encoding="utf-8"))
        prompt = next(row["fix_prompt"] for row in guide["issues"] if row["kind"] == "power_unresolved")
        for words in (power_shapes.PARTY_TAB, power_shapes.HIT2_HEADER, "D5, G5, K5, N5", "비어 있어요", "사진", "직접 적어"):
            self.assertIn(words, prompt)
        self.assertFalse((run_dir / power.FILE).exists())
        for text in (json.dumps(result["power"], ensure_ascii=False), (run_dir / "service_plan.json").read_text(encoding="utf-8")):
            for word in (power_shapes.HIT2_HEADER, power_shapes.PARTY_TAB, *PARTY_NAMES):
                self.assertNotIn(word, text)

    def test_filled_hit2_parties_run_to_one_power_column_with_all_parties(self):
        path = power_shapes.write(self.dir / "parties-filled.xlsx", "hit2-parties-filled")
        result = run_pipeline(self.request(path, "synth-parties-filled", "hit2"))
        self.assertEqual({k: result["power"][k] for k in ("status", "source", "tab_index", "columns", "rows", "values")},
                         {"status": "found", "source": "rule", "tab_index": 3, "columns": ["D", "G", "K", "N"],
                          "rows": len(PARTY_NAMES), "values": len(PARTY_NAMES)})
        self.assertNotIn("power_unresolved", result["issue_summary"]["by_kind"])

    def test_the_zeus_shaped_book_runs_to_the_formula_column_and_member_names(self):
        path = power_shapes.write(self.dir / "weekly.xlsx", "zeus")
        result = self.confirm(self.request(path, "synth-weekly", "zeus"))
        self.assertEqual(result["status"], "confirmed", result["issue_summary"])
        self.assertNotIn("power_unresolved", result["issue_summary"]["by_kind"])
        self.assertEqual({k: result["power"][k] for k in ("status", "source", "tab_index", "column", "formula_cell", "weight_cell")},
                         {"status": "found", "source": "formula", "tab_index": 4, "column": "B", "formula_cell": "G11", "weight_cell": "E4"})
        self.assertEqual((result["roster"]["source"], result["roster"]["names"]), ("power_column", len(ZEUS_NAMES)))
        run_dir = self.dir / "work" / "synth-weekly" / "runs" / result["run_id"]
        stored = json.loads((run_dir / roster_names.FILE).read_text(encoding="utf-8"))
        self.assertEqual([n["name"] for n in stored["names"]], ZEUS_NAMES)
        for text in (json.dumps(result, ensure_ascii=False), (run_dir / "run.json").read_text(encoding="utf-8")):
            for label in [*ZEUS_NAMES, *DECOY_LABELS]:
                self.assertNotIn(label, text)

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
