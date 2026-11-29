"""Record layout: a new reward record goes into the guild's sheet calc and the shares follow the sheet's own formula.

Three synthetic guild shapes (ratio_cases: Zeus-like split table, Hit2-like trade log, Lordsnine-like weekly tabs).
Bad cases that must fail: a layout guessed when the graph cannot settle it, a stale layout kept after a run that could
not settle it, no layout at all, a group the record does not name when several fit, a field of another group or another
guild, a record with nobody in it (no equal split), a ratio that was proposed but never approved reaching a record, and a
share that is not what the sheet's formula gives for the same record. Expected shares come from an independent engine
recompute of the original workbook with the record's cells (and any ratio) set, never from a formula written here.
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
import threading
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for extra in (str(ROOT), str(HERE.parent)):
    if extra not in sys.path:
        sys.path.insert(0, extra)

try:
    import langgraph  # noqa: F401
except ModuleNotFoundError:
    raise unittest.SkipTest("needs .venv with requirements-agent.txt; run product/bin/ax-pipeline test")

from pipeline import example_run  # noqa: E402
from pipeline import policy as policy_mod  # noqa: E402
from pipeline import ratio_cases  # noqa: E402
from pipeline import record_layout as layout_mod  # noqa: E402
from product.service import record_layout as service  # noqa: E402
from product.service.calc_store import connect, current_definition, list_inputs  # noqa: E402
from product.service.calc_runtime import cmd_verify  # noqa: E402
from product.service.formula.values import parse_a1  # noqa: E402

MEMBERS = [f"합성캐릭터{i}" for i in range(1, 7)]


class RecordLayoutTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="ax-layout-"))
        cls.cases = {name: ratio_cases._Case(name, cls.tmp / name) for name in ratio_cases.SHAPES}

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def copy(self, name: str) -> tuple[ratio_cases._Case, Path, Path]:
        """A scratch copy of one guild's pipeline folder, so a test never changes the shared synthetic run."""
        case = self.cases[name]
        root = Path(tempfile.mkdtemp(prefix="ax-layout-copy-", dir=self.tmp))
        shutil.copytree(case.work / case.guild, root / case.guild)
        return case, root, root / case.guild / "calc.sqlite"

    def layout(self, root: Path, guild: str) -> dict:
        return json.loads((root / guild / layout_mod.LAYOUT_FILE).read_text(encoding="utf-8"))

    def expected(self, case, layout: dict, record: dict, group_id: str | None = None, ratios=None, scale=None) -> dict:
        """The shares an independent engine recompute gives for this record (only the rows the record names for rate rows)."""
        flat, clean, _meta = service.resolve(layout, {**record, **({"group": group_id} if group_id else {})})
        edits = {}
        for write in flat["writes"]:
            if write["field"] in clean:
                col, row = parse_a1(write["cell"])
                edits[(write["tab"], col, row)] = clean[write["field"]]
        edits.update(ratios or {})
        computed = case.independent(edits=edits, scale=scale)
        out = {}
        for item in flat["amounts"]:
            col, row = parse_a1(item["amount_cell"])
            out[item["name"]] = float(computed[(item["tab"], col, row)])
        return out

    def got(self, result: dict) -> dict:
        self.assertTrue(result["ok"], result)
        return {line["name"]: float(line["amount"]) for line in result["lines"]}

    def assertShares(self, got: dict, want: dict):
        self.assertEqual(set(got), set(want))
        for name in want:
            self.assertAlmostEqual(got[name], want[name], places=3, msg=name)

    # ---- the layout file the run writes
    def test_every_shape_gets_a_layout_the_server_can_read(self):
        shapes = {name: [g["shape"] for g in self.layout(c.work, c.guild)["groups"]] for name, c in self.cases.items()}
        self.assertEqual(shapes["zeus_like"], ["budget_marks"])
        self.assertEqual(shapes["hit2_like"], ["rate_rows", "rate_rows"])
        self.assertEqual(set(shapes["lordsnine_like"]), {"rate_rows"})
        self.assertEqual(len(shapes["lordsnine_like"]), 6)
        zeus = self.layout(self.cases["zeus_like"].work, self.cases["zeus_like"].guild)
        self.assertEqual(zeus["default_group"], "g1")
        self.assertEqual([w["field"] for w in zeus["writes"]], ["budget"] + [f"mark:{n}" for n in MEMBERS])
        self.assertIsNone(self.layout(self.cases["lordsnine_like"].work, "synth-lordsnine_like")["default_group"])
        for case in self.cases.values():
            self.assertFalse((case.work / case.guild / layout_mod.PROPOSAL_FILE).exists())

    def test_example_run_writes_the_layout_too(self):
        out = self.tmp / "example"
        example_run.build(out, model="none")
        layout = json.loads((out / "work" / example_run.GUILD / layout_mod.LAYOUT_FILE).read_text(encoding="utf-8"))
        self.assertEqual([g["shape"] for g in layout["groups"]], ["budget_marks"])
        self.assertEqual(layout["default_group"], "g1")

    def test_no_participation_header_is_unresolved_not_guessed(self):
        case = self.cases["zeus_like"]
        tab = next(t for t in case.prepared if t["name"] == "분배 계산")
        tab["cells"]["C1"]["cache"] = "비고"
        try:
            proposal = layout_mod.propose_layout(case.definition, case.binding, case.prepared, guild=case.guild, game="zeus")
        finally:
            tab["cells"]["C1"]["cache"] = "참여"
        self.assertEqual((proposal["status"], proposal["layout"]), ("unresolved", None))
        self.assertEqual([r["reason"] for r in proposal["unresolved"]], ["no_participation_input"])

    def test_a_result_column_that_holds_no_amounts_is_not_offered(self):
        case = self.cases["zeus_like"]
        tab = next(t for t in case.prepared if t["name"] == "분배 계산")
        saved = {a: tab["cells"][a]["cache_kind"] for a in (f"D{r}" for r in range(2, 8))}
        for address in saved:
            tab["cells"][address]["cache_kind"] = "string"
        try:
            proposal = layout_mod.propose_layout(case.definition, case.binding, case.prepared, guild=case.guild, game="zeus")
        finally:
            for address, kind in saved.items():
                tab["cells"][address]["cache_kind"] = kind
        self.assertEqual((proposal["status"], [r["reason"] for r in proposal["unresolved"]]), ("unresolved", ["amount_not_number"]))

    def test_a_run_that_settles_nothing_removes_a_stale_layout(self):
        case, root, _db = self.copy("zeus_like")
        self.assertTrue((root / case.guild / layout_mod.LAYOUT_FILE).exists())
        proposal = layout_mod._result(case.guild, "zeus", [], [{"reason": "no_row_inputs"}])
        self.assertIsNone(layout_mod.save(root, case.guild, proposal))
        self.assertFalse((root / case.guild / layout_mod.LAYOUT_FILE).exists())
        self.assertTrue((root / case.guild / layout_mod.PROPOSAL_FILE).exists())
        result = service.apply(root, case.guild, "operator-test", {"budget": 1000}, MEMBERS)
        self.assertEqual((result["ok"], result["unresolved"]), (False, ["no_layout"]))

    # ---- zeus-like: budget and marks
    def test_new_record_follows_sheet_formula(self):
        case, root, db = self.copy("zeus_like")
        layout = self.layout(root, case.guild)
        record = {"budget": 90000, **{f"mark:{n}": 1 if i < 4 else 0 for i, n in enumerate(MEMBERS)}}
        result = service.apply(root, case.guild, "operator-test", record, MEMBERS)
        shares = self.got(result)
        self.assertShares(shares, self.expected(case, layout, record))
        self.assertLessEqual(sum(shares.values()), 90000)  # the rest is the guild's remainder
        self.assertEqual(cmd_verify(case.guild, db)[0], 0)

    def test_approved_ratio_reaches_the_next_record(self):
        case, root, db = self.copy("zeus_like")
        layout = self.layout(root, case.guild)
        record = {"budget": 90000, **{f"mark:{n}": 1 if i < 4 else 0 for i, n in enumerate(MEMBERS)}}
        before = self.got(service.apply(root, case.guild, "operator-test", record, MEMBERS))
        policy = json.loads(policy_mod.current_path(root, case.guild).read_text(encoding="utf-8"))
        weights = [r for r in policy["ratios"] if r["adjustable"] and r["group"] == "weights"]
        policy_mod.apply_adjustment(root, case.guild, {"w1": 70.0, "w2": 30.0}, "approver-test")
        ratios = {}
        for ratio, value in zip(weights, (0.7, 0.3)):
            col, row = parse_a1(ratio["source"]["cell"])
            ratios[(case.tabs[ratio["source"]["tab_index"] - 1], col, row)] = value
        after = self.got(service.apply(root, case.guild, "operator-test", record, MEMBERS))
        self.assertShares(after, self.expected(case, layout, record, ratios=ratios))
        self.assertNotEqual(before, after)
        self.assertEqual(cmd_verify(case.guild, db)[0], 0)

    def test_record_with_no_participant_is_unresolved_not_an_equal_split(self):
        case, root, db = self.copy("zeus_like")
        result = service.apply(root, case.guild, "operator-test", {"budget": 90000, **{f"mark:{n}": 0 for n in MEMBERS}}, MEMBERS)
        self.assertEqual((result["ok"], result["lines"]), (False, []))
        self.assertEqual(cmd_verify(case.guild, db)[0], 0)

    def test_unknown_field_makes_no_draft_and_puts_inputs_back(self):
        case, root, db = self.copy("zeus_like")
        layout = self.layout(root, case.guild)
        bad = service.apply(root, case.guild, "operator-test", {"budget": 5000, "mark:없는이름": 1}, MEMBERS)
        self.assertEqual((bad["ok"], bad["unresolved"]), (False, ["layout_field"]))
        record = {"budget": 90000, **{f"mark:{n}": 1 if i < 3 else 0 for i, n in enumerate(MEMBERS)}}
        self.assertShares(self.got(service.apply(root, case.guild, "operator-test", record, MEMBERS)), self.expected(case, layout, record))

    def test_a_name_off_the_roster_is_unresolved_and_restored(self):
        case, root, db = self.copy("zeus_like")
        record = {"budget": 90000, **{f"mark:{n}": 1 for n in MEMBERS}}
        result = service.apply(root, case.guild, "operator-test", record, MEMBERS[:-1])
        self.assertEqual((result["ok"], result["unresolved"]), (False, ["name_not_on_roster"]))
        self.assertEqual(cmd_verify(case.guild, db)[0], 0)

    def test_a_rejected_record_can_be_put_back(self):
        case, root, db = self.copy("zeus_like")
        layout = self.layout(root, case.guild)
        record = {"budget": 90000, **{f"mark:{n}": 1 if i < 4 else 0 for i, n in enumerate(MEMBERS)}}
        first = service.apply(root, case.guild, "operator-test", record, MEMBERS)
        self.assertGreater(service.restore(root, case.guild, "operator-test", first["restore"]), 0)
        again = self.got(service.apply(root, case.guild, "operator-test", record, MEMBERS))
        self.assertShares(again, self.expected(case, layout, record))
        self.assertEqual(cmd_verify(case.guild, db)[0], 0)

    def inputs(self, case, db: Path) -> list:
        conn = connect(db)
        try:
            return sorted(tuple(sorted(dict(row).items())) for row in list_inputs(conn, int(current_definition(conn, case.guild)["id"])))
        finally:
            conn.close()

    def edit_layout(self, root: Path, guild: str, change) -> None:
        path = root / guild / layout_mod.LAYOUT_FILE
        data = json.loads(path.read_text(encoding="utf-8"))
        change(data)
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    def test_a_row_with_an_amount_and_no_name_is_refused_not_dropped(self):
        case, root, db = self.copy("zeus_like")
        before = self.inputs(case, db)

        def blank_a_name(data):
            for group in data["groups"]:
                group["amounts"][0]["name"] = ""  # and its name cell holds no text in the store

        self.edit_layout(root, case.guild, blank_a_name)
        record = {"budget": 90000, **{f"mark:{n}": 1 for n in MEMBERS}}
        result = service.apply(root, case.guild, "operator-test", record, MEMBERS)
        self.assertEqual((result["ok"], result["unresolved"], result["lines"]), (False, ["name_missing"], []))
        self.assertEqual(self.inputs(case, db), before)

    def test_a_rejected_or_refused_record_leaves_no_input_behind(self):
        case, root, db = self.copy("zeus_like")
        before = self.inputs(case, db)
        record = {"budget": 90000, **{f"mark:{n}": 1 if i < 4 else 0 for i, n in enumerate(MEMBERS)}}
        refused = service.apply(root, case.guild, "operator-test", record, MEMBERS[:-1])
        self.assertFalse(refused["ok"])
        self.assertEqual(self.inputs(case, db), before)
        done = service.apply(root, case.guild, "operator-test", record, MEMBERS)
        self.assertNotEqual(self.inputs(case, db), before)
        service.restore(root, case.guild, "operator-test", done["restore"])
        self.assertEqual(self.inputs(case, db), before)  # names were never written, so nothing of them stays either

    def test_shares_above_the_budget_are_refused_and_the_remainder_is_the_guilds(self):
        case, root, db = self.copy("zeus_like")
        record = {"budget": 90000, **{f"mark:{n}": 1 if i < 4 else 0 for i, n in enumerate(MEMBERS)}}
        ok = service.apply(root, case.guild, "operator-test", record, MEMBERS)
        self.assertTrue(ok["ok"], ok)
        self.assertEqual(sum(l["amount"] for l in ok["lines"]) + ok["remainder"], 90000)
        service.restore(root, case.guild, "operator-test", ok["restore"])
        before = self.inputs(case, db)

        def budget_to_the_wrong_cell(data):  # the record's budget no longer reaches the sheet's budget cell
            for group in data["groups"]:
                group["writes"][0]["cell"] = "B2"
            data["writes"][0]["cell"] = "B2"

        tab = next(w["tab"] for w in self.layout(root, case.guild)["groups"][0]["writes"])
        self.edit_layout(root, case.guild, budget_to_the_wrong_cell)
        small = {**record, "budget": 10}
        result = service.apply(root, case.guild, "operator-test", small, MEMBERS)
        self.assertEqual((result["ok"], result["unresolved"]), (False, ["sum_mismatch"]))
        self.assertEqual(self.inputs(case, db), before)
        self.assertTrue(tab)

    def test_two_records_at_once_do_not_mix(self):
        case, root, db = self.copy("zeus_like")
        layout = self.layout(root, case.guild)
        small = {"budget": 30000, **{f"mark:{n}": 1 if i < 2 else 0 for i, n in enumerate(MEMBERS)}}
        large = {"budget": 120000, **{f"mark:{n}": 1 for n in MEMBERS}}
        want = {"small": self.expected(case, layout, small), "large": self.expected(case, layout, large)}
        problems: list[str] = []

        def worker(label: str, record: dict):
            for _ in range(12):
                result = service.apply(root, case.guild, label, record, MEMBERS)
                if not result["ok"]:
                    problems.append(f"{label}: {result['unresolved']}")
                    return
                got = {line["name"]: float(line["amount"]) for line in result["lines"]}
                if any(abs(got[n] - want[label][n]) > 1e-3 for n in want[label]):
                    problems.append(f"{label}: mixed")
                    return
                service.restore(root, case.guild, label, result["restore"])

        threads = [threading.Thread(target=worker, args=item) for item in (("small", small), ("large", large))]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(problems, [])
        self.assertEqual(cmd_verify(case.guild, db)[0], 0)

    def test_the_proposal_file_holds_no_sheet_or_member_names(self):
        case, root, db = self.copy("zeus_like")
        layout_mod.save(root, case.guild, layout_mod._result(case.guild, "zeus", [], [{"reason": "no_row_inputs"}]))
        text = (root / case.guild / layout_mod.PROPOSAL_FILE).read_text(encoding="utf-8")
        self.assertNotIn(MEMBERS[0], text)
        run = sorted((case.work / case.guild / "runs").iterdir(), key=lambda p: p.stat().st_mtime)[-1]
        in_run = (run / layout_mod.PROPOSAL_FILE).read_text(encoding="utf-8")
        for name in MEMBERS + ["분배 계산"]:
            self.assertNotIn(name, in_run)
        self.assertIn("budget_marks", in_run)

    # ---- hit2-like: rate rows, factors only
    def test_rate_rows_return_only_the_rows_the_record_writes(self):
        case, root, db = self.copy("hit2_like")
        layout = self.layout(root, case.guild)
        record = {"group": "g1", "value:합성품목1": 40, "value:합성품목2": 5}  # two result columns = two groups
        shares = self.got(service.apply(root, case.guild, "operator-test", record, ratio_cases.ITEMS))
        self.assertShares(shares, self.expected(case, layout, record))
        self.assertEqual(set(shares), {"합성품목1", "합성품목2"})
        self.assertEqual(cmd_verify(case.guild, db)[0], 0)

    def test_an_approved_factor_reaches_the_next_record_and_a_proposed_one_does_not(self):
        case, root, db = self.copy("hit2_like")
        layout = self.layout(root, case.guild)
        record = {"group": "g1", "value:합성품목1": 40}
        base = self.got(service.apply(root, case.guild, "operator-test", record, ratio_cases.ITEMS))
        keys = [r["key"] for r in json.loads(policy_mod.current_path(root, case.guild).read_text(encoding="utf-8"))["ratios"] if r["group"] == "factors"]
        with self.assertRaises(policy_mod.PolicyError):  # the requester cannot approve their own lift
            policy_mod.apply_lift(root, case.guild, keys, "operator-test", "operator-test")
        self.assertEqual(self.got(service.apply(root, case.guild, "operator-test", record, ratio_cases.ITEMS)), base)
        policy_mod.apply_lift(root, case.guild, keys, "operator-test", "approver-test")
        lifted = policy_mod.lifted_of(json.loads(policy_mod.current_path(root, case.guild).read_text(encoding="utf-8")))
        target = lifted[0]
        policy_mod.apply_adjustment(root, case.guild, {target["key"]: round(target["pct"] * 1.5, 6)}, "approver-test")
        scale = [(target["source"]["family"], target["source"]["position"], 1.5)]
        after = self.got(service.apply(root, case.guild, "operator-test", record, ratio_cases.ITEMS))
        self.assertShares(after, self.expected(case, layout, record, scale=scale))
        self.assertNotEqual(base, after)

    # ---- lordsnine-like: several weekly tabs
    def test_several_groups_need_the_record_to_name_one(self):
        case, root, db = self.copy("lordsnine_like")
        layout = self.layout(root, case.guild)
        record = {"value:합성품목1": 40}
        none = service.apply(root, case.guild, "operator-test", record, ratio_cases.ITEMS)
        self.assertEqual((none["ok"], none["unresolved"]), (False, ["group_ambiguous"]))
        by_content = service.apply(root, case.guild, "operator-test", {**record, "content": "other"}, ratio_cases.ITEMS)
        self.assertEqual(by_content["unresolved"], ["group_ambiguous"])  # six groups share that content
        unknown = service.apply(root, case.guild, "operator-test", {**record, "group": "g99"}, ratio_cases.ITEMS)
        self.assertEqual(unknown["unresolved"], ["group_unknown"])
        for group in layout["groups"]:
            chosen = {**record, "group": group["id"]}
            shares = self.got(service.apply(root, case.guild, "operator-test", chosen, ratio_cases.ITEMS))
            self.assertShares(shares, self.expected(case, layout, record, group_id=group["id"]))
        self.assertEqual(cmd_verify(case.guild, db)[0], 0)

    def test_an_unknown_name_in_a_chosen_group_is_refused(self):
        case, root, db = self.copy("lordsnine_like")
        layout = self.layout(root, case.guild)
        first, second = layout["groups"][0], layout["groups"][-1]
        other_only = next(w["field"] for w in second["writes"] if w not in first["writes"])
        mine = first["writes"][0]["field"]
        self.assertEqual(other_only, mine)  # same names in every week tab: only the group tells them apart
        result = service.apply(root, case.guild, "operator-test", {"group": first["id"], "value:없는이름": 3}, ratio_cases.ITEMS)
        self.assertEqual((result["ok"], result["unresolved"]), (False, ["layout_field"]))

    def test_another_guild_has_no_layout_of_its_own(self):
        case, root, db = self.copy("zeus_like")
        result = service.apply(root, "synth-other-guild", "operator-test", {"budget": 1000}, MEMBERS)
        self.assertEqual((result["ok"], result["unresolved"]), (False, ["no_calc_store"]))
        (root / "synth-other-guild").mkdir()
        shutil.copy(db, root / "synth-other-guild" / "calc.sqlite")  # a store but no layout file: the zeus layout is not borrowed
        result = service.apply(root, "synth-other-guild", "operator-test", {"budget": 1000}, MEMBERS)
        self.assertEqual((result["ok"], result["unresolved"]), (False, ["no_layout"]))


if __name__ == "__main__":
    unittest.main()
