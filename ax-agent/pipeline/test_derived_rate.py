"""Derived rate: the number a sheet writes inside its formula is worked out from the sale total, where the sheet proves how.

Synthetic guild (ratio_cases.lordsnine_total_like): three weekly tabs of "score x a number written inside the formula".
Two tabs also hold a typed sale total and a typed distribution, which explain the number (`D = T x (1 - cut)`,
`number = trunc(D / sum of the scores)`, cut to that tab's own decimals); the third has no such cells.

Bad cases that must fail: a rate guessed for a tab the sheet does not explain, a total for a group that has no rate, a
record before the person-approved lift made the number an input cell, a total or score that is zero, negative, text or
not a finite number, a cut that is out of range or missing, a name that is not on the roster, a cut of another guild,
a derived number changed by hand, two records at once mixing, and a refused record leaving any cell changed. Expected
shares are hand numbers (800 / 8, 800 / 12 cut to the tab's decimals) and an independent recompute of the original
workbook with the scores typed in and the number set by hand; never a formula written here.
"""

from __future__ import annotations

import json
import math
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

from pipeline import policy as policy_mod  # noqa: E402
from pipeline import ratio_cases  # noqa: E402
from pipeline import record_layout as layout_mod  # noqa: E402
from product.service import record_layout as service  # noqa: E402
from product.service.calc_runtime import cmd_verify  # noqa: E402
from product.service.calc_store import connect, current_definition, list_inputs  # noqa: E402
from product.service.formula.values import parse_a1  # noqa: E402

N1, N2, N3 = ratio_cases.NAMES[:3]
ROSTER = list(ratio_cases.NAMES)


class DerivedRateTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="ax-derived-"))
        cls.case = ratio_cases._Case("lordsnine_total_like", cls.tmp / "total")
        cls.hit2 = ratio_cases._Case("hit2_like", cls.tmp / "hit2")
        cls.zeus = ratio_cases._Case("zeus_like", cls.tmp / "zeus")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def copy(self, case=None, lift: bool = True) -> tuple[ratio_cases._Case, Path, Path]:
        """A scratch copy of one guild's pipeline folder (the shared synthetic run is never changed). `lift`: a person
        approved lifting the formula numbers into input cells, as the platform does through /policy/lift."""
        case = case or self.case
        root = Path(tempfile.mkdtemp(prefix="ax-derived-copy-", dir=self.tmp))
        shutil.copytree(case.work / case.guild, root / case.guild)
        if lift:
            keys = [r["key"] for r in json.loads(policy_mod.current_path(root, case.guild).read_text(encoding="utf-8"))["ratios"] if r["group"] == "factors"]
            policy_mod.apply_lift(root, case.guild, keys, "operator-1", "approver-1")
        return case, root, root / case.guild / "calc.sqlite"

    def layout(self, root: Path, guild: str) -> dict:
        return json.loads((root / guild / layout_mod.LAYOUT_FILE).read_text(encoding="utf-8"))

    def policy(self, root: Path, guild: str) -> dict:
        return json.loads(policy_mod.current_path(root, guild).read_text(encoding="utf-8"))

    def snapshot(self, db: Path, guild: str) -> list:
        conn = connect(db)
        try:
            return sorted((i["tab"], i["row"], i["col"], i["kind"], i["num"], i["txt"]) for i in list_inputs(conn, int(current_definition(conn, guild)["id"])))
        finally:
            conn.close()

    def record(self, group: str, total, scores: dict) -> dict:
        return {"group": group, "total": total, **{f"value:{name}": value for name, value in scores.items()}}

    def independent(self, case, layout: dict, group_id: str, scores: dict, number: float) -> dict:
        """The original workbook with the scores typed in, the other rows 0 and the formula number set by hand."""
        group = next(g for g in layout["groups"] if g["id"] == group_id)
        edits = {}
        for write in group["writes"]:
            col, row = parse_a1(write["cell"])
            edits[(group["tab"], col, row)] = scores.get(write["field"][len("value:"):], 0)
        computed = case.independent(edits=edits, literals=[(group["derived"]["family"], group["derived"]["position"], number)])
        out = {}
        for item in group["amounts"]:
            if item["name"] in scores:
                col, row = parse_a1(item["amount_cell"])
                out[item["name"]] = round(float(computed[(group["tab"], col, row)]), 4)
        return out

    def lines(self, result: dict) -> dict:
        self.assertTrue(result["ok"], result)
        return {line["name"]: float(line["amount"]) for line in result["lines"]}

    # ---- what ax-agent proposes
    def test_two_tabs_are_explained_and_the_third_stays_a_fixed_number(self):
        groups = {g["id"]: g for g in self.layout(self.case.work, self.case.guild)["groups"]}
        self.assertEqual({k: g["shape"] for k, g in groups.items()}, {"g1": "rate_rows", "g2": "rate_rows", "g3": "rate_rows"})
        one, two = groups["g1"]["derived"], groups["g2"]["derived"]
        self.assertEqual((one["status"], one["digits"], one["rounding"], one["cut"], one["cut_key"]), ("proven", 2, "trunc", 0.2, "r1"))
        self.assertEqual((two["status"], two["digits"], two["rounding"], two["cut"], two["cut_key"]), ("proven", 1, "trunc", 0.2, "r1"))
        self.assertIsNone(groups["g3"]["derived"])
        self.assertEqual(groups["g3"]["rate"], {"mode": "fixed", "reason": "rate_no_evidence"})
        self.assertTrue(all(g["people_rows"] for g in groups.values()))

    def test_the_cut_is_one_ratio_of_the_existing_policy_and_the_derived_number_is_marked(self):
        ratios = {r["key"]: r for r in self.policy(self.case.work, self.case.guild)["ratios"]}
        self.assertEqual((ratios["r1"]["group"], ratios["r1"]["pct"], ratios["r1"]["adjustable"], ratios["r1"]["source"]["kind"]), ("cut", 20.0, True, "derived"))
        self.assertEqual(ratios["r1"]["readers"], 2)
        self.assertEqual((ratios["c1"].get("derived_by"), ratios["c2"].get("derived_by"), ratios["c3"].get("derived_by")), ("r1", "r1", None))
        self.assertEqual(policy_mod.policy_reasons(self.policy(self.case.work, self.case.guild)), [])

    def test_a_goods_log_is_not_taken_for_people_and_gets_no_rate(self):
        groups = self.layout(self.hit2.work, self.hit2.guild)["groups"]
        self.assertTrue(all(not g["people_rows"] for g in groups))
        self.assertTrue(all(g["derived"] is None for g in groups))
        self.assertEqual(sorted(g["rate"]["reason"] for g in groups), ["rate_literals", "rate_no_evidence"])  # two numbers in one formula / nothing typed beside it

    def test_the_public_proposal_holds_no_names(self):
        case = self.case
        run = sorted((case.work / case.guild / "runs").iterdir(), key=lambda p: p.stat().st_mtime)[-1]
        proposal = layout_mod._public(layout_mod.propose_layout(case.definition, case.binding, case.prepared, guild=case.guild, game="zeus"))
        text = json.dumps(proposal, ensure_ascii=False)
        for word in (*ratio_cases.NAMES, "합성분배"):
            self.assertNotIn(word, text)
        self.assertEqual([g["derived"]["cut_key"] for g in proposal["groups"] if g["derived"]], [None, None])  # the key is given by the policy step
        self.assertTrue(run.is_dir())

    # ---- a record with a total
    def test_a_total_gives_the_sheets_shares_and_a_remainder_to_the_guild(self):
        case, root, db = self.copy()
        layout = self.layout(root, case.guild)
        before = self.snapshot(db, case.guild)
        for group_id, scores, number, want in (
            ("g1", {N1: 3, N2: 5}, 100.0, {N1: 300.0, N2: 500.0}),
            ("g1", {N1: 3, N2: 4, N3: 5}, 66.66, {N1: 199.98, N2: 266.64, N3: 333.3}),
            ("g2", {N1: 3, N2: 4, N3: 5}, 66.6, {N1: 199.8, N2: 266.4, N3: 333.0}),
        ):
            result = service.apply(root, case.guild, "operator-1", self.record(group_id, 1000, scores), ROSTER)
            got = self.lines(result)
            for name, amount in want.items():
                self.assertAlmostEqual(got[name], amount, places=3, msg=f"{group_id} {number}")
            self.assertEqual(got, self.independent(case, layout, group_id, scores, number))
            self.assertEqual(result["derived"]["rate"], number)
            self.assertAlmostEqual(result["remainder"], 800 - sum(want.values()), places=3)  # what truncation leaves: the guild's
            self.assertGreaterEqual(result["remainder"], 0)
            self.assertEqual(cmd_verify(case.guild, db)[0], 0)
            service.restore(root, case.guild, "operator-1", result["restore"])
            self.assertEqual(self.snapshot(db, case.guild), before)
        self.assertEqual(cmd_verify(case.guild, db)[0], 0)

    def test_rows_the_record_does_not_name_are_not_left_with_an_older_event(self):
        case, root, db = self.copy()
        result = service.apply(root, case.guild, "operator-1", self.record("g1", 1000, {N1: 3, N2: 5}), ROSTER)
        self.assertTrue(result["ok"], result)
        layout = self.layout(root, case.guild)
        group = next(g for g in layout["groups"] if g["id"] == "g1")
        conn = connect(db)
        try:
            inputs = {(i["row"], i["col"]): i["num"] for i in list_inputs(conn, int(current_definition(conn, case.guild)["id"])) if i["tab"] == group["tab"]}
        finally:
            conn.close()
        named = {f"value:{N1}", f"value:{N2}"}
        other = [parse_a1(w["cell"]) for w in group["writes"] if w["field"] not in named]
        self.assertTrue(other)
        self.assertTrue(all(not inputs.get((row, col)) for col, row in other))

    def test_a_cut_the_guild_approved_reaches_the_next_record_and_a_refused_change_does_not(self):
        case, root, db = self.copy()
        layout = self.layout(root, case.guild)
        record = self.record("g1", 1000, {N1: 3, N2: 5})
        first = self.lines(service.apply(root, case.guild, "operator-1", record, ROSTER))
        self.assertEqual(first, {N1: 300.0, N2: 500.0})
        for bad in (100.0, -1.0, 150.0):
            with self.assertRaises(policy_mod.PolicyError):
                policy_mod.apply_adjustment(root, case.guild, {"r1": bad}, "operator-1")
        self.assertEqual(self.policy(root, case.guild)["ratios"][-1]["pct"], 20.0)
        self.assertEqual(self.lines(service.apply(root, case.guild, "operator-1", record, ROSTER)), first)  # a refused change never reached it
        policy_mod.apply_adjustment(root, case.guild, {"r1": 30.0}, "operator-1")  # approved by the platform, then applied
        second = service.apply(root, case.guild, "operator-1", record, ROSTER)
        self.assertEqual(self.lines(second), {N1: 262.5, N2: 437.5})
        self.assertEqual(self.lines(second), self.independent(case, layout, "g1", {N1: 3, N2: 5}, 87.5))
        self.assertEqual(second["derived"]["rate"], 87.5)
        self.assertEqual(cmd_verify(case.guild, db)[0], 0)

    def test_one_cut_for_every_explained_tab(self):
        case, root, db = self.copy()
        policy_mod.apply_adjustment(root, case.guild, {"r1": 50.0}, "operator-1")
        for group_id, number in (("g1", 62.5), ("g2", 62.5)):
            got = self.lines(service.apply(root, case.guild, "operator-1", self.record(group_id, 1000, {N1: 3, N2: 5}), ROSTER))
            self.assertEqual(got, {N1: 187.5, N2: 312.5}, group_id)

    def test_a_cut_changed_by_a_person_stays_when_the_sheet_is_uploaded_again(self):
        case, root, _db = self.copy()
        policy_mod.apply_adjustment(root, case.guild, {"r1": 30.0}, "operator-1")
        prior = self.policy(root, case.guild)
        fresh = json.loads((case.work / case.guild / "distribution_policy.json").read_text(encoding="utf-8"))
        self.assertEqual(policy_mod.carry_cuts(fresh, prior), ["r1"])
        r1 = next(r for r in fresh["ratios"] if r["key"] == "r1")
        self.assertEqual((r1["pct"], r1["sheet_value"]), (30.0, 0.2))
        other = json.loads((case.work / case.guild / "distribution_policy.json").read_text(encoding="utf-8"))
        next(r for r in other["ratios"] if r["key"] == "r1")["value"] = 0.25  # the sheet now shows another cut: the old change does not apply
        self.assertEqual(policy_mod.carry_cuts(other, prior), [])

    # ---- bad cases: nothing is written, nothing is split equally
    def refuse(self, root: Path, case, db: Path, record: dict, reason: str, roster=None):
        before = self.snapshot(db, case.guild)
        result = service.apply(root, case.guild, "operator-1", record, ROSTER if roster is None else roster)
        self.assertEqual((result["ok"], result["unresolved"], result["lines"]), (False, [reason], []), result)
        self.assertEqual(self.snapshot(db, case.guild), before, f"{reason} wrote a cell")
        return result

    def test_a_tab_the_sheet_does_not_explain_refuses_a_total(self):
        case, root, db = self.copy()
        self.refuse(root, case, db, self.record("g3", 1000, {N1: 3, N2: 5}), "rate_unexplained")

    def test_a_total_before_the_person_approved_lift_is_refused(self):
        case, root, db = self.copy(lift=False)
        self.refuse(root, case, db, self.record("g1", 1000, {N1: 3, N2: 5}), "rate_not_lifted")

    def test_a_total_for_a_goods_log_or_a_split_table_is_refused(self):
        case, root, db = self.copy(self.hit2)
        self.refuse(root, case, db, self.record("g1", 1000, {ratio_cases.ITEMS[0]: 3}), "rate_unexplained", roster=list(ratio_cases.ITEMS))
        case, root, db = self.copy(self.zeus, lift=False)
        self.refuse(root, case, db, {"total": 1000, "mark:合成": 1}, "total_not_accepted")

    def test_bad_totals_and_scores_are_refused(self):
        case, root, db = self.copy()
        for total in (0, -5, "1000", True, None, math.nan, math.inf):
            self.refuse(root, case, db, self.record("g1", total, {N1: 3, N2: 5}), "bad_total")
        for score in (-1, "3", True, math.nan):
            self.refuse(root, case, db, self.record("g1", 1000, {N1: score, N2: 5}), "bad_value")
        self.refuse(root, case, db, self.record("g1", 1000, {N1: 0, N2: 0}), "value_sum_zero")
        self.refuse(root, case, db, {"group": "g1", "total": 1000}, "value_sum_zero")

    def test_an_unknown_field_group_or_name_is_refused(self):
        case, root, db = self.copy()
        self.refuse(root, case, db, {**self.record("g1", 1000, {N1: 3}), "budget": 5}, "layout_field")
        self.refuse(root, case, db, {**self.record("g1", 1000, {N1: 3}), "value:nobody": 1}, "layout_field")
        self.refuse(root, case, db, self.record("g9", 1000, {N1: 3}), "group_unknown")
        self.refuse(root, case, db, self.record("g1", 1000, {N1: 3, N2: 5}), "name_not_on_roster", roster=[N1])
        self.refuse(root, case, db, {"total": 1000, f"value:{N1}": 3}, "group_ambiguous")  # three tabs, none named

    def test_a_cut_out_of_range_or_missing_is_refused(self):
        case, root, db = self.copy()
        path = policy_mod.current_path(root, case.guild)
        original = path.read_text(encoding="utf-8")
        try:
            for value, reason in ((1.0, "bad_cut"), (-0.1, "bad_cut"), ("x", "bad_cut")):
                body = json.loads(original)
                next(r for r in body["ratios"] if r["key"] == "r1")["value"] = value
                path.write_text(json.dumps(body), encoding="utf-8")
                self.refuse(root, case, db, self.record("g1", 1000, {N1: 3, N2: 5}), reason)
            body = json.loads(original)
            body["ratios"] = [r for r in body["ratios"] if r["key"] != "r1"]
            path.write_text(json.dumps(body), encoding="utf-8")
            self.refuse(root, case, db, self.record("g1", 1000, {N1: 3, N2: 5}), "no_cut")
            path.unlink()
            self.refuse(root, case, db, self.record("g1", 1000, {N1: 3, N2: 5}), "no_policy")
        finally:
            path.write_text(original, encoding="utf-8")

    def test_a_total_so_small_that_the_rate_is_zero_is_refused(self):
        case, root, db = self.copy()
        self.refuse(root, case, db, self.record("g1", 0.5, {N1: 300, N2: 500}), "rate_zero")

    def test_a_derived_number_is_not_changed_by_hand_and_another_guilds_key_does_not_reach_here(self):
        case, root, db = self.copy()
        with self.assertRaises(policy_mod.PolicyError) as hand:
            policy_mod.apply_adjustment(root, case.guild, {"c1": 150.0}, "operator-1")
        self.assertEqual(str(hand.exception), "derived_rate")
        other, other_root, _ = self.copy(self.hit2, lift=False)
        with self.assertRaises(policy_mod.PolicyError) as foreign:
            policy_mod.apply_adjustment(other_root, other.guild, {"r1": 30.0}, "operator-1")
        self.assertEqual(str(foreign.exception), "not_adjustable")
        before = policy_mod.current_path(root, case.guild).read_bytes()
        with self.assertRaises(policy_mod.PolicyError):
            policy_mod.apply_adjustment(root, case.guild, {"w1": 70.0, "w2": 30.0}, "operator-1")  # a key of the Zeus-like guild
        self.assertEqual(policy_mod.current_path(root, case.guild).read_bytes(), before)

    def test_a_total_for_a_guild_without_a_store_or_layout_is_refused(self):
        _case, root, _db = self.copy()
        self.assertEqual(service.apply(root, "nobody", "a", self.record("g1", 1000, {N1: 3}), ROSTER)["unresolved"], ["no_calc_store"])
        (root / self.case.guild / service.LAYOUT_FILE).unlink()
        self.assertEqual(service.apply(root, self.case.guild, "a", self.record("g1", 1000, {N1: 3}), ROSTER)["unresolved"], ["no_layout"])

    def test_a_record_without_a_total_keeps_the_number_the_sheet_holds(self):
        case, root, db = self.copy()
        layout = self.layout(root, case.guild)
        group = next(g for g in layout["groups"] if g["id"] == "g1")
        result = service.apply(root, case.guild, "operator-1", {"group": "g1", f"value:{N1}": 10}, ROSTER)
        self.assertTrue(result["ok"], result)
        self.assertNotIn("derived", result)
        self.assertEqual(self.lines(result), {N1: 177.7})  # 10 x the sheet's own number
        service.restore(root, case.guild, "operator-1", result["restore"])
        self.assertTrue(group)

    def test_two_totals_at_once_do_not_mix(self):
        case, root, db = self.copy()
        layout = self.layout(root, case.guild)
        wanted = {
            "g1": self.independent(case, layout, "g1", {N1: 3, N2: 4, N3: 5}, 66.66),
            "g2": self.independent(case, layout, "g2", {N1: 3, N2: 4, N3: 5}, 66.6),
        }
        problems: list[str] = []

        def worker(group_id: str):
            for _ in range(8):
                result = service.apply(root, case.guild, group_id, self.record(group_id, 1000, {N1: 3, N2: 4, N3: 5}), ROSTER)
                if not result["ok"]:
                    problems.append(f"{group_id}: {result['unresolved']}")
                    return
                if self.lines(result) != wanted[group_id]:
                    problems.append(f"{group_id}: mixed")
                    return
                service.restore(root, case.guild, group_id, result["restore"])

        threads = [threading.Thread(target=worker, args=(g,)) for g in ("g1", "g2")]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(problems, [])
        self.assertEqual(cmd_verify(case.guild, db)[0], 0)


if __name__ == "__main__":
    unittest.main()
