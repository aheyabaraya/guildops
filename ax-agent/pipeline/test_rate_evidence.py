"""Rate evidence: where a sheet's formula number came from, proven again and again, never guessed.

Synthetic guild (ratio_cases score tabs). The patterns are data (`rate-evidence.v1.unapproved.json`); the proof is the
same for every pattern. These tests call the shipped entry points: the pipeline run (`ratio_cases._build` = the graph
with a fixed synthetic review), `nodes._explain_rates` (the implement step with a model), and the work server's
`POST /rates/evidence`.

Bad cases that must fail: a match with a cut this guild never proved (no cut proven at all, or another cut), two totals
that both fit (ambiguous), a relation that broke on a re-upload (drift, never replaced quietly), a pointer from the model
that the proof does not support (dropped, counted), a pointer to a tab that was never offered, a model that sees any
number, a nomination by the same person twice, a nomination on the wrong cells, a nomination on another workbook, and a
nominated group that is not proved again. Expected answers are hand numbers (800 / 45, 800 / 26 ...), never computed by
the code under test.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for extra in (str(ROOT), str(HERE.parent)):
    if extra not in sys.path:
        sys.path.insert(0, extra)

try:
    import langgraph  # noqa: F401
    from fastapi.testclient import TestClient
except ModuleNotFoundError:
    raise unittest.SkipTest("needs .venv with requirements-agent.txt; run product/bin/ax-pipeline test")

from jobserver.app import create_app  # noqa: E402
from jobserver.store import SqliteJobStore  # noqa: E402
from jobserver.worker import Settings  # noqa: E402
from pipeline import models, nodes, policy as policy_mod, rate_evidence, ratio_cases  # noqa: E402
from pipeline import record_layout as layout_mod  # noqa: E402
from pipeline.prompt_guard import payload_violations  # noqa: E402
from pipeline.test_models import FakeClient, kind_of, proposals_for  # noqa: E402
from product.service.triage_model import PROMPT_SEPARATOR  # noqa: E402

NAMES = ratio_cases.NAMES
TOKEN = "t"
LEDGER = "합성거래"


def week(n: int, scores, number: str, typed=None) -> dict:
    return ratio_cases._score_tab(f"합성분배 {n}주", scores, number, typed)


def record_tab(n: int, total: int, dist: int, words=("판매 합계", "분배금")) -> dict:
    return {"name": f"합성기록 {n}주", "cells": [
        {"r": "E2", "t": "str", "v": words[0]}, {"r": "F2", "v": str(total)},
        {"r": "E3", "t": "str", "v": words[1]}, {"r": "F3", "v": str(dist)},
    ]}


def ledger_tab(rows, amount_header="금액") -> dict:
    cells = [{"r": "A1", "t": "str", "v": "주차"}, {"r": "B1", "t": "str", "v": amount_header}]
    for index, (key, amount) in enumerate(rows, start=2):
        cells += [{"r": f"A{index}", "t": "str", "v": key}, {"r": f"B{index}", "v": str(amount)}]
    return {"name": LEDGER, "cells": cells}


def roster() -> dict:
    return {"name": "합성명단", "cells": [{"r": "A1", "t": "str", "v": "닉네임"}] + [{"r": f"A{r}", "t": "str", "v": n} for r, n in enumerate(NAMES, start=2)]}


# 1000 x 0.8 / 45 = 17.77.. ; 500 x 0.8 / 26 = 15.38.. ; 1250 x 0.8 / 37 = 27.02.. (two decimals: one unit is under 0.5% of the number)
WEEK1 = lambda: week(1, [7, 11, 13, 5, 9], "17.77", (1000, 800))  # noqa: E731
WEEK2 = lambda: week(2, [4, 6, 3, 8, 5], "15.38")  # noqa: E731
WEEK3 = lambda: week(3, [2, 3, 4, 5, 6], "9.5")  # noqa: E731
WEEK4 = lambda: week(4, [9, 8, 7, 7, 6], "27.02")  # noqa: E731
SALES = [("4주", 700), ("4주", 300), ("4주", 250), ("5주", 70), ("5주", 30)]


def book_a() -> list[dict]:
    return [WEEK1(), record_tab(2, 500, 400), WEEK2(), WEEK3(), WEEK4(), ledger_tab(SALES), roster()]


class RateEvidenceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="ax-rate-evidence-"))
        cls.counter = 0

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)
        models.CLIENT_OVERRIDE["client"] = None

    def build(self, sheets, out: Path | None = None, name: str = "rate_evidence"):
        type(self).counter += 1
        out = out or self.tmp / f"run{self.counter}"
        work, guild, xlsx = ratio_cases._build(name, sheets, out)
        return out, work, guild, xlsx

    def layout(self, work: Path, guild: str) -> dict:
        return json.loads((work / guild / layout_mod.LAYOUT_FILE).read_text(encoding="utf-8"))

    def groups(self, work, guild) -> dict:
        return {g["tab"]: g for g in self.layout(work, guild)["groups"]}

    def policy(self, work, guild) -> dict:
        return json.loads(policy_mod.current_path(work, guild).read_text(encoding="utf-8"))

    # ---- the patterns are data, and they work on a first run
    def test_the_patterns_file_is_valid_and_lists_its_patterns_in_order(self):
        doc = rate_evidence.load_patterns()
        self.assertEqual(rate_evidence.pattern_problems(doc), [])
        self.assertEqual([p["id"] for p in doc["patterns"]], ["same_tab_total_distribution", "sibling_tab_total_distribution", "ledger_key_sum"])
        broken = json.loads(json.dumps(doc))
        broken["patterns"][0]["verifier"] = "guess"
        self.assertIn("verifier:same_tab_total_distribution", rate_evidence.pattern_problems(broken))

    def test_a_first_run_explains_what_the_sheet_shows_and_leaves_the_rest_fixed(self):
        _out, work, guild, _xlsx = self.build(book_a())
        g = self.groups(work, guild)
        pattern = lambda tab: (g[tab]["derived"] or {}).get("evidence", {}).get("pattern")  # noqa: E731
        self.assertEqual(pattern("합성분배 1주"), "same_tab_total_distribution")
        self.assertEqual(pattern("합성분배 2주"), "sibling_tab_total_distribution")
        self.assertEqual(g["합성분배 2주"]["derived"]["source_tab"], "합성기록 2주")
        self.assertEqual(pattern("합성분배 4주"), "ledger_key_sum")
        self.assertEqual((g["합성분배 3주"]["derived"], g["합성분배 3주"]["rate"]), (None, {"mode": "fixed", "reason": "rate_no_evidence"}))
        self.assertEqual([g[f"합성분배 {n}주"]["derived"]["cut"] for n in (1, 2, 4)], [0.2, 0.2, 0.2])
        self.assertTrue(all(g[f"합성분배 {n}주"]["derived"]["source"] == "pattern" and not g[f"합성분배 {n}주"]["derived"]["carried"] for n in (1, 2, 4)))
        ratios = {r["key"]: r for r in self.policy(work, guild)["ratios"]}
        self.assertEqual((ratios["r1"]["group"], ratios["r1"]["pct"], ratios["r1"]["readers"]), ("cut", 20.0, 3))
        self.assertEqual(sorted(k for k, r in ratios.items() if r.get("derived_by") == "r1"), ["c1", "c2", "c4"])
        self.assertEqual(policy_mod.policy_reasons(self.policy(work, guild)), [])

    def test_the_operator_hears_about_what_nothing_explains(self):
        _out, work, guild, _xlsx = self.build(book_a())
        run = sorted((work / guild / "runs").iterdir(), key=lambda p: p.stat().st_mtime)[-1]
        rows = json.loads((run / "ingest_issues.json").read_text(encoding="utf-8"))
        rows = rows.get("issues", rows) if isinstance(rows, dict) else rows
        found = [r for r in rows if r["kind"] == "policy_unresolved" and r["code"] == "rate_unexplained"]
        self.assertEqual([r["count"] for r in found], [1])  # week 3 only

    # ---- guards against a lucky match
    def test_a_ledger_sum_is_not_taken_when_no_cut_was_ever_proven(self):
        _out, work, guild, _xlsx = self.build([WEEK4(), ledger_tab(SALES), roster()])
        group = self.groups(work, guild)["합성분배 4주"]
        self.assertEqual((group["derived"], group["rate"]["reason"]), (None, "rate_no_evidence"))

    def test_a_ledger_sum_that_fits_only_another_cut_is_not_taken(self):
        sales = [("4주", 700), ("4주", 476.5), ("5주", 90)]  # 1176.5 x 0.85 = 1000.02 fits the number at a 15% cut, which this guild never proved
        _out, work, guild, _xlsx = self.build([WEEK1(), WEEK4(), ledger_tab(sales), roster()])
        group = self.groups(work, guild)["합성분배 4주"]
        self.assertIsNone(group["derived"])

    def test_two_totals_that_both_fit_are_ambiguous_and_nothing_is_picked(self):
        # 1250 and 1250.1 both give a distribution that cuts to 27.02: two totals fit, so none is picked
        _out, work, guild, _xlsx = self.build([WEEK1(), WEEK4(), ledger_tab([("4주", 1250), ("5주", 1250.1), ("6주", 90)]), roster()])
        group = self.groups(work, guild)["합성분배 4주"]
        self.assertEqual((group["derived"], group["rate"]["reason"]), (None, "rate_ambiguous"))

    def test_a_number_too_coarse_to_tell_tabs_apart_is_not_matched_to_another_tab(self):
        coarse = week(4, [6, 6, 6, 6, 6], "27")  # 800 / 30 rounds to 27: week 1's pair "fits" by chance, one unit is 3.7% of 27
        _out, work, guild, _xlsx = self.build([WEEK1(), coarse, roster()])
        group = self.groups(work, guild)["합성분배 4주"]
        self.assertEqual((group["derived"], group["rate"]["reason"]), (None, "rate_no_evidence"))

    def test_a_sibling_pair_with_a_cut_nobody_proved_is_not_taken(self):
        _out, work, guild, _xlsx = self.build([WEEK2(), record_tab(2, 500, 400), roster()])  # no other group proves a cut
        group = self.groups(work, guild)["합성분배 2주"]
        self.assertEqual((group["derived"], group["rate"]["reason"]), (None, "rate_no_evidence"))

    def test_a_sibling_pair_with_another_cut_than_the_one_this_guild_proved_is_not_taken(self):
        week2 = week(2, [4, 6, 3, 8, 6], "16.66")  # 450 / 27 = 16.66..: a pair with a 10% cut, while the proven cut is 20%
        _out, work, guild, _xlsx = self.build([WEEK1(), record_tab(2, 500, 450), week2, roster()])
        group = self.groups(work, guild)["합성분배 2주"]
        self.assertEqual((group["derived"], group["rate"]["reason"]), (None, "rate_no_evidence"))

    # ---- it keeps working: the same step on every upload
    def test_a_new_week_is_explained_on_the_next_upload_and_the_old_proofs_are_proved_again(self):
        out, work, guild, _xlsx = self.build(book_a())
        sheets = book_a() + [week(5, [3, 4, 5, 6, 15], "16.96"), record_tab(5, 700, 560)]  # 560 / 33 = 16.96..
        self.build(sheets, out)  # same folder, same guild: a re-upload with a new week
        g = self.groups(work, guild)
        self.assertEqual((g["합성분배 5주"]["derived"]["evidence"]["pattern"], g["합성분배 5주"]["derived"]["carried"]), ("sibling_tab_total_distribution", False))
        self.assertTrue(all(g[f"합성분배 {n}주"]["derived"]["carried"] for n in (1, 2, 4)))
        self.assertEqual({g[f"합성분배 {n}주"]["derived"]["cut_key"] for n in (1, 2, 4, 5)}, {"r1"})

    def test_a_relation_that_broke_on_upload_is_a_drift_and_is_not_replaced(self):
        out, work, guild, _xlsx = self.build(book_a())
        changed = book_a()
        changed[0] = week(1, [7, 11, 13, 5, 9], "17.77", (1100, 800))  # the typed total no longer gives a clean cut
        self.build(changed, out)
        g = self.groups(work, guild)
        self.assertEqual((g["합성분배 1주"]["derived"], g["합성분배 1주"]["rate"]["reason"]), (None, "rate_drift"))
        self.assertIsNotNone(g["합성분배 2주"]["derived"])  # the other weeks keep their proof
        run = sorted((work / guild / "runs").iterdir(), key=lambda p: p.stat().st_mtime)[-1]
        rows = json.loads((run / "ingest_issues.json").read_text(encoding="utf-8"))
        rows = rows.get("issues", rows) if isinstance(rows, dict) else rows
        self.assertIn(("policy_unresolved", "rate_drift"), {(r["kind"], r["code"]) for r in rows})

    def test_a_cut_a_person_changed_stays_when_the_sheet_is_uploaded_again(self):
        out, work, guild, _xlsx = self.build(book_a())
        policy_mod.apply_adjustment(work, guild, {"r1": 25.0}, "operator-1")
        self.build(book_a() + [{"name": "합성메모", "cells": [{"r": "A1", "t": "str", "v": "메모"}]}], out)
        ratio = next(r for r in self.policy(work, guild)["ratios"] if r["key"] == "r1")
        self.assertEqual((ratio["pct"], ratio["sheet_value"]), (25.0, 0.2))

    # ---- the model only points; the proof decides
    def state(self, work, guild, xlsx, mode="api") -> dict:
        type(self).counter += 1
        return {"run_id": f"rate-evidence-{self.counter}", "workbook_path": str(xlsx), "work_dir": str(work), "guild": guild, "game": "zeus",
                "model": mode, "model_cache_dir": str(self.tmp / f"cache{self.counter}"), "model_profile": None, "cost": {}}

    def hypothesis_client(self, pointers: dict | None):
        seen = []

        def responder(prompt: str, kind: str):
            if "work_units/rate_hypothesis.md" in prompt.partition(PROMPT_SEPARATOR)[0]:
                seen.append(prompt)
                items = json.loads(prompt.partition(PROMPT_SEPARATOR)[2])
                answer = []
                for item in items:
                    if item["kind"] == "group":
                        ref, header = (pointers or {}).get(item["tab"], (None, None))
                        answer.append({"id": item["id"], "source_tab_ref": ref, "column_header": header, "reason": "sales_ledger_same_week" if ref else "no_match"})
                return {"items": answer}
            return proposals_for(prompt) if kind == "triage" else {"items": []}

        client = FakeClient(responder=responder)
        client.hypothesis_prompts = seen
        return client

    def explain(self, work, guild, xlsx, client, patterns=None, mode="api"):
        from product.service.formula.workbook import load_prepared  # noqa: F401

        out, work_, guild_, xlsx_ = None, work, guild, xlsx
        (work_ / guild_ / layout_mod.LAYOUT_FILE).unlink(missing_ok=True)  # nothing carried: the pointer step is what is tested
        definition = json.loads(sorted((work_ / guild_ / "runs").iterdir(), key=lambda p: p.stat().st_mtime)[-1].joinpath("calc_definition.json").read_text(encoding="utf-8"))
        conf = json.loads((work_ / guild_ / "confirmed.json").read_text(encoding="utf-8"))
        binding_path = Path(conf["confirmed_binding"])
        binding = json.loads((binding_path if binding_path.is_absolute() else ROOT / binding_path).read_text(encoding="utf-8"))
        state = self.state(work_, guild_, xlsx_, mode=mode)
        models.CLIENT_OVERRIDE["client"] = client
        issues: list = []
        if patterns is not None:
            with mock.patch.object(rate_evidence, "load_patterns", return_value=patterns):
                result = nodes._explain_rates(state, definition, binding, issues)
        else:
            result = nodes._explain_rates(state, definition, binding, issues)
        nodes.release_memo(state["run_id"])
        return result

    def small_cap(self):
        doc = rate_evidence.load_patterns()
        for p in doc["patterns"]:
            if p["verifier"] == "ledger_sum":
                p["max_numeric_cells_per_tab"] = 3  # a ledger too big for the plain search: only a pointer reads it
        return doc

    def pointer_book(self):
        return [WEEK1(), WEEK4(), ledger_tab(SALES), roster()]

    def test_a_pointer_the_proof_supports_is_taken_and_stays_for_the_next_run(self):
        out, work, guild, xlsx = self.build(self.pointer_book())
        g = self.groups(work, guild)["합성분배 4주"]
        self.assertIsNotNone(g["derived"])  # the plain search reads this small ledger: make it too big for it
        client = self.hypothesis_client({"합성분배 4주": ("T3", "금액")})
        proposal, issues, _cost = self.explain(work, guild, xlsx, client, patterns=self.small_cap())
        group = next(x for x in proposal["layout"]["groups"] if x["tab"] == "합성분배 4주")
        self.assertEqual((group["derived"]["source"], group["derived"]["evidence"]["verifier"]), ("model_hypothesis", "ledger_sum"))
        self.assertEqual(proposal["rate_hypothesis"], {"pointers": 1, "adopted": 1, "dropped": 0})
        self.assertNotIn("rate_hypothesis", {i["code"] for i in issues})

    def test_a_pointer_the_proof_does_not_support_is_dropped_and_counted(self):
        out, work, guild, xlsx = self.build(self.pointer_book())
        for pointers in ({"합성분배 4주": ("T1", None)}, {"합성분배 4주": ("T3", "주차")}):  # another week's tab; the key column, not the amounts
            client = self.hypothesis_client(pointers)
            proposal, issues, _cost = self.explain(work, guild, xlsx, client, patterns=self.small_cap())
            group = next(x for x in proposal["layout"]["groups"] if x["tab"] == "합성분배 4주")
            self.assertIsNone(group["derived"])
            self.assertEqual(proposal["rate_hypothesis"], {"pointers": 1, "adopted": 0, "dropped": 1})
            self.assertIn(("model_rejected", "rate_hypothesis"), {(i["kind"], i["code"]) for i in issues})

    def test_a_pointer_to_a_tab_that_was_never_offered_or_no_pointer_changes_nothing(self):
        out, work, guild, xlsx = self.build(self.pointer_book())
        for pointers in ({"합성분배 4주": ("T99", "금액")}, {}):
            proposal, _issues, _cost = self.explain(work, guild, xlsx, self.hypothesis_client(pointers), patterns=self.small_cap())
            group = next(x for x in proposal["layout"]["groups"] if x["tab"] == "합성분배 4주")
            self.assertIsNone(group["derived"])
            self.assertNotIn("rate_hypothesis", proposal)

    def test_the_model_sees_tab_names_and_headers_and_no_number_and_none_without_a_model(self):
        out, work, guild, xlsx = self.build(self.pointer_book())
        client = self.hypothesis_client({})
        self.explain(work, guild, xlsx, client, patterns=self.small_cap())
        self.assertEqual(len(client.hypothesis_prompts), 1)
        body = client.hypothesis_prompts[0].partition(PROMPT_SEPARATOR)[2]
        items = json.loads(body)
        self.assertEqual(payload_violations(items), [])
        for secret in ("1000", "800", "17.77", "26.66", "300", "500", *NAMES):
            self.assertNotIn(secret, body)
        self.assertEqual({i["kind"] for i in items}, {"group", "tab"})
        silent = self.hypothesis_client({"합성분배 4주": ("T3", "금액")})
        self.explain(work, guild, xlsx, silent, patterns=self.small_cap(), mode="none")
        self.assertEqual(silent.hypothesis_prompts, [])

    # ---- a person's nomination
    def client_for(self, work, guild, root):
        settings = Settings(token=TOKEN, upload_roots=[root], work_dir=work, model_cache_dir=root / "c", review_store=root / "r", model="none")
        return TestClient(create_app(settings, SqliteJobStore(root / "jobs.sqlite")))

    def odd_book(self):
        # week 3's own total and distribution carry no words the patterns know: only a person can name them
        return [WEEK1(), week(3, [2, 3, 4, 5, 7], "9.5", None), {"name": "합성기록 3주", "cells": [
            {"r": "E2", "t": "str", "v": "ㅂ"}, {"r": "F2", "v": "250"}, {"r": "E3", "t": "str", "v": "ㄴ"}, {"r": "F3", "v": "200"}]}, roster()]

    def test_a_person_names_the_cells_a_second_person_approves_and_later_runs_prove_it_again(self):
        out, work, guild, xlsx = self.build(self.odd_book())
        group = self.groups(work, guild)["합성분배 3주"]
        self.assertIsNone(group["derived"])
        client = self.client_for(work, guild, out)
        body = {"guild": guild, "group": group["id"], "workbook_ref": str(xlsx), "tab_index": 3, "total_cell": "F2", "distribute_cell": "F3", "actor": "operator-1", "approved_by": "approver-1"}
        headers = {"x-job-token": TOKEN}
        before = (work / guild / layout_mod.LAYOUT_FILE).read_bytes(), policy_mod.current_path(work, guild).read_bytes()
        self.assertEqual(client.post("/rates/evidence", json=body).status_code, 401)
        same = client.post("/rates/evidence", headers=headers, json=dict(body, approved_by="operator-1"))
        self.assertEqual((same.status_code, same.json()["detail"]), (400, "approver_must_differ"))
        wrong = client.post("/rates/evidence", headers=headers, json=dict(body, total_cell="F3", distribute_cell="F2"))
        self.assertEqual((wrong.status_code, wrong.json()["detail"]), (409, "rate_named_proof_diff"))
        off = client.post("/rates/evidence", headers=headers, json=dict(body, total_cell="E2"))
        self.assertEqual((off.status_code, off.json()["detail"]), (409, "rate_named_no_evidence"))
        self.assertEqual(client.post("/rates/evidence", headers=headers, json=dict(body, group="g9")).json()["detail"], "no_group")
        self.assertEqual(client.post("/rates/evidence", headers=headers, json=dict(body, workbook_ref="/etc/passwd")).json()["detail"], "bad_workbook")
        self.assertEqual((work / guild / layout_mod.LAYOUT_FILE).read_bytes(), before[0])  # refusals wrote nothing
        self.assertEqual(policy_mod.current_path(work, guild).read_bytes(), before[1])
        dry = client.post("/rates/evidence", headers=headers, json=dict(body, dry_run=True))
        self.assertEqual(dry.status_code, 200, dry.text)
        self.assertEqual((dry.status_code, dry.json()["dry_run"], dry.json()["cut"], dry.json()["cut_key"]), (200, True, 0.2, "r1"))
        self.assertEqual((work / guild / layout_mod.LAYOUT_FILE).read_bytes(), before[0])
        done = client.post("/rates/evidence", headers=headers, json=body)
        self.assertEqual((done.status_code, done.json()["pattern"]), (200, "named_cells"))
        adopted = self.groups(work, guild)["합성분배 3주"]["derived"]
        self.assertEqual((adopted["source"], adopted["adopted_by"], adopted["cut_key"]), ("nominated", {"actor": "operator-1", "approved_by": "approver-1"}, "r1"))
        ratios = {r["key"]: r for r in self.policy(work, guild)["ratios"]}
        self.assertEqual(ratios["r1"]["readers"], 2)
        self.assertEqual(ratios["c2"]["derived_by"], "r1")
        self.assertEqual(client.post("/rates/evidence", headers=headers, json=body).json()["detail"], "already_derived")
        self.build(self.odd_book() + [{"name": "합성메모", "cells": [{"r": "A1", "t": "str", "v": "메모"}]}], out)  # a later upload proves it again and keeps who adopted it
        again = self.groups(work, guild)["합성분배 3주"]["derived"]
        self.assertEqual((again["carried"], again["adopted_by"]["approved_by"]), (True, "approver-1"))

    def test_a_nomination_on_another_workbook_is_refused(self):
        out, work, guild, xlsx = self.build(self.odd_book())
        group = self.groups(work, guild)["합성분배 3주"]
        other = out / "other.xlsx"
        shutil.copy(xlsx, other)
        other.write_bytes(other.read_bytes() + b"\0")
        client = self.client_for(work, guild, out)
        body = {"guild": guild, "group": group["id"], "workbook_ref": str(other), "tab_index": 3, "total_cell": "F2", "distribute_cell": "F3", "actor": "operator-1", "approved_by": "approver-1"}
        got = client.post("/rates/evidence", headers={"x-job-token": TOKEN}, json=body)
        self.assertEqual((got.status_code, got.json()["detail"]), (409, "workbook_changed"))


if __name__ == "__main__":
    unittest.main()
