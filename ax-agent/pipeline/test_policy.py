"""Distribution policy: read from the sheet's input cells, input cell beats text, only weights are adjustable,
siege/points/tax are out of scope, and the default equals the sheet.

Bad cases that must fail: a ratio taken from the sheet's text instead of its input cell, an adjustment that does
not add up to 100 or touches a number written inside a formula, a policy that claims an amount or drops the guild
remainder or lets siege be adjusted, a sheet with no ratio that stays silent.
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

try:
    import langgraph  # noqa: F401
except ModuleNotFoundError:
    raise unittest.SkipTest("needs .venv with requirements-agent.txt; run product/bin/ax-pipeline test")

from pipeline import policy as policy_mod  # noqa: E402
from pipeline import run_pipeline  # noqa: E402
from product.service.calc_runtime import cmd_verify  # noqa: E402
from product.service.calc_store import connect, current_definition, list_results  # noqa: E402
from product.service.formula.values import a1  # noqa: E402
from product.service.test_sheet_inventory import write_xlsx  # noqa: E402

GUILD = "synth-policy"


def rate_book(path: Path) -> Path:
    """No weight cells: the ratios are numbers inside a filled-down formula (x1.6 x0.7) and one more family (x0.5)."""
    cells = [{"r": "A1", "t": "str", "v": "합성 분배표"}, {"r": "F6", "t": "str", "v": "단가"}, {"r": "G6", "t": "str", "v": "몫"}, {"r": "H6", "t": "str", "v": "보너스"}]
    for i, price in enumerate([10, 20, 30]):
        row = 7 + i
        cells += [{"r": f"F{row}", "v": str(price)}, {"r": f"G{row}", "f": f"F{row}*1.6*0.7", "v": repr(price * 1.6 * 0.7)}, {"r": f"H{row}", "f": f"F{row}*0.5", "v": repr(price * 0.5)}]
    write_xlsx(path, [{"name": "Synth분배", "cells": cells}])
    return path


def split_book(path: Path, *, power_label: str = "전투력 비율", part_label: str = "참여 비율", note: str = "안내: 전투력 60 / 참여 40") -> Path:
    cells = [{"r": "A1", "t": "str", "v": "합성 분배표"}]
    cells += [{"r": "A2", "t": "str", "v": power_label}, {"r": "B2", "v": "0.5"}]
    cells += [{"r": "A3", "t": "str", "v": part_label}, {"r": "B3", "v": "0.5"}]
    cells += [{"r": "A4", "t": "str", "v": note}]
    cells += [{"r": "A6", "t": "str", "v": "이름"}, {"r": "B6", "t": "str", "v": "전투력"}, {"r": "C6", "t": "str", "v": "참여"}, {"r": "D6", "t": "str", "v": "몫"}]
    power, part = [100, 200, 300], [1, 2, 1]
    for i in range(3):
        row = 7 + i
        cells += [{"r": f"A{row}", "t": "str", "v": f"멤버{i}"}, {"r": f"B{row}", "v": str(power[i])}, {"r": f"C{row}", "v": str(part[i])}]
    for i in range(3):
        row = 7 + i
        share = 0.5 * power[i] / sum(power) + 0.5 * part[i] / sum(part)
        cells.append({"r": f"D{row}", "f": f"$B$2*B{row}/SUM($B$7:$B$9)+$B$3*C{row}/SUM($C$7:$C$9)", "v": repr(share)})
    cells += [{"r": "F6", "t": "str", "v": "단가"}, {"r": "F7", "v": "10"}, {"r": "G7", "f": "F7*6.3", "v": "63"}]
    write_xlsx(path, [{"name": "Synth분배", "cells": cells}])
    return path


class PolicyTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def run_book(self, xlsx: Path, guild: str = GUILD) -> dict:
        return run_pipeline(
            {
                "guild": guild, "game": "zeus", "workbook_ref": str(xlsx), "model": "none",
                "work_dir": str(self.dir / "work"), "model_cache_dir": str(self.dir / "cache"), "review_store": str(self.dir / "reviews"),
            }
        )

    def policy(self, guild: str = GUILD) -> dict:
        return json.loads(policy_mod.current_path(self.dir / "work", guild).read_text(encoding="utf-8"))

    def results(self, guild: str = GUILD) -> dict:
        conn = connect(self.dir / "work" / guild / "calc.sqlite")
        try:
            return {(r["tab"], r["row"], r["col"]): r["num"] for r in list_results(conn, int(current_definition(conn, guild)["id"]))}
        finally:
            conn.close()

    def test_weights_come_from_the_input_cells_and_the_text_loses(self):
        result = self.run_book(split_book(self.dir / "b.xlsx"))
        self.assertEqual(result["status"], "confirmed", result["issue_summary"])
        pol = self.policy()
        self.assertEqual(policy_mod.policy_reasons(pol), [])
        self.assertEqual((pol["method"], pol["origin"], pol["remainder"]), ("sheet_formula", "sheet", {"to": "guild"}))
        weights = [r for r in pol["ratios"] if r["adjustable"]]
        self.assertEqual([(w["source"]["cell"], w["role"], w["pct"]) for w in weights], [("B2", "power", 50.0), ("B3", "participation", 50.0)])
        self.assertEqual(pol["params"], {"w_power": 0.5, "w_participation": 0.5})  # not the 60/40 in the sheet's words
        self.assertEqual([(c["text_cell"]["cell"], c["text_pct"], c["adopted"]) for c in pol["text_conflicts"]], [("A4", [60, 40], "input_cell")])
        self.assertIn("policy_text_conflict", result["issue_summary"]["by_kind"])
        self.assertEqual(pol["proof"], {"diff": 0, "equal_to_stored_input": 2, "pass": True, "ratios_checked": 2})
        self.assertEqual(result["policy"]["adjustable"], 2)

    def test_percentages_in_one_text_cell_are_one_statement(self):
        result = self.run_book(split_book(self.dir / "b.xlsx", note="전투력 60% / 참여 40%"))
        pol = self.policy()
        self.assertEqual([(c["text_cell"]["cell"], c["text_pct"]) for c in pol["text_conflicts"]], [("A4", [60, 40])])
        self.assertEqual(result["issue_summary"]["by_kind"].get("policy_text_conflict"), 1)
        agree = split_book(self.dir / "c.xlsx", note="전투력 50% / 참여 50%")
        self.run_book(agree, guild="synth-agree")
        self.assertEqual(self.policy("synth-agree")["text_conflicts"], [])  # the text matches the cells: nothing to say

    def test_a_number_written_inside_a_formula_is_listed_but_not_adjustable(self):
        self.run_book(split_book(self.dir / "b.xlsx"))
        literals = [r for r in self.policy()["ratios"] if not r["adjustable"]]
        self.assertEqual([(r["source"]["kind"], r["value"], r["reason"]) for r in literals], [("formula_literal", 6.3, "needs_lift")])
        with self.assertRaises(policy_mod.PolicyError) as caught:
            policy_mod.apply_adjustment(self.dir / "work", GUILD, {literals[0]["key"]: 50.0}, "operator-1")
        self.assertEqual(str(caught.exception), "not_adjustable")

    def test_adjusting_changes_the_cells_recomputes_and_returning_restores_the_sheet(self):
        self.run_book(split_book(self.dir / "b.xlsx"))
        before = self.results()
        out = policy_mod.apply_adjustment(self.dir / "work", GUILD, {"w1": 70.0, "w2": 30.0}, "operator-1")
        self.assertEqual((out["changed"], out["verify_pass"]), (["w1", "w2"], True))
        self.assertGreater(out["recomputed"], 0)
        after = self.results()
        self.assertNotEqual(before, after)
        self.assertEqual(self.policy()["params"], {"w_power": 0.7, "w_participation": 0.3})
        self.assertEqual(cmd_verify(GUILD, self.dir / "work" / GUILD / "calc.sqlite")[0], 0)
        policy_mod.apply_adjustment(self.dir / "work", GUILD, {"w1": 50.0, "w2": 50.0}, "operator-1")
        self.assertEqual(self.results(), before)  # the default is the sheet

    def test_bad_adjustments_are_refused_and_change_nothing(self):
        self.run_book(split_book(self.dir / "b.xlsx"))
        before = self.results()
        for changes, code in (
            ({"w1": 70.0}, "pct_not_100"),
            ({"w1": 70.0, "w2": 40.0}, "pct_not_100"),
            ({"w1": 120.0, "w2": -20.0}, "bad_percent"),
            ({"w9": 50.0}, "not_adjustable"),
            ({}, "no_change"),
        ):
            with self.assertRaises(policy_mod.PolicyError, msg=str(changes)) as caught:
                policy_mod.apply_adjustment(self.dir / "work", GUILD, changes, "operator-1")
            self.assertEqual(str(caught.exception), code)
        self.assertEqual(self.results(), before)
        self.assertEqual(self.policy()["params"], {"w_power": 0.5, "w_participation": 0.5})

    def test_unnamed_weights_stay_unresolved_and_set_no_parameters(self):
        result = self.run_book(split_book(self.dir / "b.xlsx", power_label="", part_label=""))
        pol = self.policy()
        self.assertEqual(pol["params"], {})
        self.assertEqual([u["reason"] for u in pol["unresolved"]], ["weight_roles"])
        self.assertIn("policy_unresolved", result["issue_summary"]["by_kind"])
        self.assertEqual(policy_mod.policy_reasons(pol), [])  # unresolved is a visible state, not an error

    def test_a_policy_cannot_claim_an_amount_drop_the_remainder_or_unlock_siege(self):
        self.run_book(split_book(self.dir / "b.xlsx"))
        good = self.policy()
        for mutate, reason in (
            (lambda p: p.update(amount_effect="posted"), "amount_effect"),
            (lambda p: p.update(requires_human_review=False), "review"),
            (lambda p: p.update(remainder={"to": "member"}), "remainder"),
            (lambda p: p["scope"].update(excluded=["tax"]), "scope"),
            (lambda p: p.update(method="auto"), "method"),
            (lambda p: p["ratios"][0].update(value=0.9), "weights_sum"),
            (lambda p: p["ratios"][0]["source"].update(kind="sheet_text"), "source"),
        ):
            bad = json.loads(json.dumps(good))
            mutate(bad)
            self.assertIn(reason, policy_mod.policy_reasons(bad), reason)

    def test_template_for_a_guild_without_a_sheet(self):
        cases = (
            ({}, "equal_split", {}),
            ({"participation_events": 4, "members": 10, "members_with_power": 2}, "sheet_formula", {"w_participation": 1.0, "w_power": 0.0}),
            ({"participation_events": 4, "members": 10, "members_with_power": 9}, "sheet_formula", {"w_participation": 0.5, "w_power": 0.5}),
        )
        for basis, method, params in cases:
            pol = policy_mod.template_policy(basis, guild="g-new", game="zeus")
            self.assertEqual((pol["method"], pol["params"], pol["origin"]), (method, params, "template"), basis)
            self.assertEqual(policy_mod.policy_reasons(pol), [], basis)
            self.assertEqual(pol["remainder"], {"to": "guild"})
        # a template's ratios are adjustable without any sheet cell behind them
        pol = policy_mod.template_policy(cases[2][0])
        changes = policy_mod.validate_adjustment(pol, {"w1": 60.0, "w2": 40.0})
        self.assertEqual(changes, {"w1": 0.6, "w2": 0.4})

    def test_the_contract_example_passes_its_own_checker(self):
        contract = json.loads((ROOT / "ax-agent" / "feature-context" / "contracts" / "distribution-policy.v0.1.unapproved.json").read_text(encoding="utf-8"))
        self.assertEqual(policy_mod.policy_reasons(contract["example_synthetic"]), [])
        broken = json.loads(json.dumps(contract["example_synthetic"]))
        broken["amount_effect"] = "posted"
        self.assertIn("amount_effect", policy_mod.policy_reasons(broken))

    def test_the_same_formulas_labelled_item_price_give_the_same_policy(self):
        from pipeline.policy import extract_policy
        from product.service.formula.workbook import load_prepared

        result = self.run_book(split_book(self.dir / "b.xlsx"))
        run = self.dir / "work" / GUILD / "runs" / result["run_id"]
        binding = json.loads((run / "service_binding.json").read_text(encoding="utf-8"))
        definition = json.loads((run / "calc_definition.json").read_text(encoding="utf-8"))
        _raw, prepared = load_prepared(self.dir / "b.xlsx")
        base = extract_policy(definition, binding, prepared, guild=GUILD)
        relabelled = json.loads(json.dumps(binding))
        relabelled["features"]["item_price"] = relabelled["features"].pop("distribution")
        again = extract_policy(definition, relabelled, prepared, guild=GUILD)
        self.assertEqual([(r["key"], r["source"], r["value"]) for r in again["ratios"]], [(r["key"], r["source"], r["value"]) for r in base["ratios"]])
        # money formulas exist but none is recognised as the split: unresolved, never a silent equal split
        lost = json.loads(json.dumps(binding))
        lost["features"] = {"bank_ledger": lost["features"].pop("distribution")}
        gone = extract_policy(definition, lost, prepared, guild=GUILD)
        self.assertEqual(([u["reason"] for u in gone["unresolved"]], gone["origin"], gone["ratios"]), (["no_distribution_found"], "sheet", []))

    def test_lifting_numbers_out_of_formulas_needs_a_different_approver_and_keeps_the_proof(self):
        self.run_book(rate_book(self.dir / "r.xlsx"), guild="synth-rate")
        before = self.results("synth-rate")
        pol = self.policy("synth-rate")
        literals = [r for r in pol["ratios"] if not r["adjustable"]]
        self.assertEqual([r["value"] for r in literals], [1.6, 0.7, 0.5])
        keys = [r["key"] for r in literals]
        work = self.dir / "work"
        with self.assertRaises(policy_mod.PolicyError) as same:
            policy_mod.apply_lift(work, "synth-rate", keys, "operator-1", "operator-1")
        self.assertEqual(str(same.exception), "approver_must_differ")
        dry = policy_mod.apply_lift(work, "synth-rate", keys, "operator-1", "approver-1", dry_run=True)
        self.assertEqual((dry["dry_run"], dry["proof"]["pass"]), (True, True))
        self.assertTrue(all(not r["adjustable"] for r in self.policy("synth-rate")["ratios"]))  # a dry run changes nothing
        done = policy_mod.apply_lift(work, "synth-rate", keys, "operator-1", "approver-1")
        self.assertEqual(sorted(d["family"] + str(d["position"]) for d in done["lifted"]), ["f11", "f12", "f21"])
        self.assertEqual(self.results("synth-rate"), before)  # same numbers, now read from input cells
        after = self.policy("synth-rate")
        self.assertEqual(policy_mod.policy_reasons(after), [])
        lifted = [r for r in after["ratios"] if r.get("lifted")]
        self.assertTrue(all(r["adjustable"] and r["source"]["kind"] == "input_cell" and r["lifted_by"]["approved_by"] == "approver-1" for r in lifted))
        self.assertEqual(cmd_verify("synth-rate", work / "synth-rate" / "calc.sqlite")[0], 0)
        # now adjustable like any ratio: x1.6 -> 200%
        out = policy_mod.apply_adjustment(work, "synth-rate", {lifted[0]["key"]: 200.0}, "operator-1")
        self.assertEqual((out["verify_pass"], out["recomputed"] > 0), (True, True))
        self.assertNotEqual(self.results("synth-rate"), before)
        policy_mod.apply_adjustment(work, "synth-rate", {lifted[0]["key"]: 160.0}, "operator-1")
        self.assertEqual(self.results("synth-rate"), before)

    def test_a_reupload_lifts_the_same_numbers_again_and_keeps_the_service_value(self):
        work = self.dir / "work"
        self.run_book(rate_book(self.dir / "r.xlsx"), guild="synth-rate")
        keys = [r["key"] for r in self.policy("synth-rate")["ratios"] if not r["adjustable"]]
        policy_mod.apply_lift(work, "synth-rate", keys, "operator-1", "approver-1")
        policy_mod.apply_adjustment(work, "synth-rate", {keys[0]: 200.0}, "operator-1")
        adjusted = self.results("synth-rate")
        changed = rate_book(self.dir / "r2.xlsx")
        write_xlsx(changed, [{"name": "Synth분배", "cells": [
            {"r": "A1", "t": "str", "v": "다시 올린 분배표"}, {"r": "F6", "t": "str", "v": "단가"}, {"r": "G6", "t": "str", "v": "몫"}, {"r": "H6", "t": "str", "v": "보너스"},
            *[c for i, price in enumerate([10, 20, 30]) for c in (
                {"r": f"F{7 + i}", "v": str(price)}, {"r": f"G{7 + i}", "f": f"F{7 + i}*1.6*0.7", "v": repr(price * 1.6 * 0.7)}, {"r": f"H{7 + i}", "f": f"F{7 + i}*0.5", "v": repr(price * 0.5)})]]}])
        self.run_book(changed, guild="synth-rate")
        again = self.policy("synth-rate")
        self.assertEqual(sorted(r["key"] for r in again["ratios"] if r.get("lifted")), sorted(keys))
        self.assertEqual(self.results("synth-rate"), adjusted)  # the operator's 200% survived the re-upload
        self.assertEqual(policy_mod.policy_reasons(again), [])

    def test_bad_lifts_are_refused(self):
        self.run_book(rate_book(self.dir / "r.xlsx"), guild="synth-rate")
        work = self.dir / "work"
        for keys, code in (([], "no_change"), (["w9"], "not_liftable")):
            with self.assertRaises(policy_mod.PolicyError) as caught:
                policy_mod.apply_lift(work, "synth-rate", keys, "operator-1", "approver-1")
            self.assertEqual(str(caught.exception), code)
        k = self.policy("synth-rate")["ratios"][0]["key"]
        policy_mod.apply_lift(work, "synth-rate", [k], "operator-1", "approver-1")
        with self.assertRaises(policy_mod.PolicyError) as again:
            policy_mod.apply_lift(work, "synth-rate", [k], "operator-1", "approver-1")
        self.assertEqual(str(again.exception), "not_liftable")  # already lifted

    def test_example_run_without_a_model_confirms_and_leaves_the_policy_for_the_job_server(self):
        from pipeline.example_run import GUILD as EXAMPLE_GUILD, build

        run_dir = build(self.dir / "ex", model="none")
        run = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
        self.assertEqual(run["status"], "confirmed", run["issue_summary"])
        current = self.dir / "ex" / "work" / EXAMPLE_GUILD / "distribution_policy.json"
        pol = json.loads(current.read_text(encoding="utf-8"))
        self.assertEqual((pol["method"], pol["params"]), ("sheet_formula", {"w_power": 0.5, "w_participation": 0.5}))
        # the same folder serves GET /policy and POST /policy/apply (GUILDOPS_PIPELINE_WORK_DIR = <out>/work)
        out = policy_mod.apply_adjustment(self.dir / "ex" / "work", EXAMPLE_GUILD, {"w1": 70.0, "w2": 30.0}, "operator-1")
        self.assertEqual(out["verify_pass"], True)

    def test_no_ratio_in_a_sheet_is_not_silent(self):
        write_xlsx(
            self.dir / "n.xlsx",
            [{"name": "Synth분배", "cells": [{"r": "A1", "t": "str", "v": "분배"}, {"r": "A2", "v": "5"}, {"r": "B2", "f": "A2+A2", "v": "10"}]}],
        )
        result = self.run_book(self.dir / "n.xlsx", guild="synth-none")
        self.assertEqual(result["status"], "confirmed", result["issue_summary"])
        pol = self.policy("synth-none")
        self.assertEqual(pol["ratios"], [])
        self.assertEqual([u["reason"] for u in pol["unresolved"]], ["no_ratio_found"])
        self.assertIn("policy_unresolved", result["issue_summary"]["by_kind"])

    def test_a_reupload_keeps_the_operators_ratio(self):
        self.run_book(split_book(self.dir / "b.xlsx"))
        policy_mod.apply_adjustment(self.dir / "work", GUILD, {"w1": 70.0, "w2": 30.0}, "operator-1")
        after_adjust = self.results()
        changed = split_book(self.dir / "c.xlsx", note="안내: 다시 올린 시트")
        again = self.run_book(changed)
        self.assertIn(again["status"], {"confirmed", "needs_review"})
        self.assertEqual(self.policy()["params"], {"w_power": 0.7, "w_participation": 0.3})  # input wins, the sheet is history
        self.assertEqual(self.results(), after_adjust)


if __name__ == "__main__":
    unittest.main()
