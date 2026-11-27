"""The shipped node checker accepts evidence-linked outputs and rejects shallow ones."""

from __future__ import annotations

import copy
import importlib.util
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHECKER = Path(__file__).resolve().parent / "check_node_output.py"
FIXTURES = ROOT / "examples" / "ax-agent" / "fixtures"
NODES = Path(__file__).resolve().parent / "model-context" / "nodes"
HEADINGS = [
    "## 이 노드의 목적",
    "## 읽을 것",
    "## 읽지 말 것",
    "## 조사해서 답할 질문",
    "## 출력 칸에 넣는 내용",
    "## 충분한 출력",
    "## 부족한 출력",
    "## 쓰지 않는 것",
    "## 다음 노드가 믿어도 되는 것",
]
READ_PATHS = [
    "AGENTS.md",
    "ax-agent/AGENTS.md",
    "ax-agent/model-context/SHARED.md",
    "ax-agent/model-context/applications/guildops-service.md",
    "ax-agent/model-context/nodes/frame.md",
    "ax-agent/harness/nodes/frame.schema.json",
]


def load_checker():
    spec = importlib.util.spec_from_file_location("ax_agent_check_node_output", CHECKER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_fixture(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def sufficient_payload(node_id):
    text = (NODES / f"{node_id}.md").read_text(encoding="utf-8")
    block = text.split("## 충분한 출력", 1)[1].split("## 부족한 출력", 1)[0]
    raw = block.split("```json", 1)[1].split("```", 1)[0]
    return json.loads(raw)


class NodeOutputTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.check = load_checker()

    def test_graph_keeps_human_packet_before_implement(self):
        reasons = self.check.check_graph()
        self.assertEqual(reasons, [])
        graph = self.check.load_graph()
        self.assertEqual(graph["applications"], ["guildops-service"])
        self.assertEqual(graph["order"], list(self.check.ORDER))
        self.assertEqual(len(graph["order"]), 9)
        self.assertLess(
            graph["order"].index("human_packet"),
            graph["order"].index("implement"),
        )
        self.assertIn("sheet_merge", graph["work_units"])
        self.assertIn("game_essentials", graph["work_units"])
        self.assertIn("remainder_clusters", graph["work_units"])
        self.assertTrue(set(graph["work_units"]).isdisjoint(graph["order"]))

    def test_remainder_clusters_stay_inside_five_destinations(self):
        pack = json.loads(
            (ROOT / "ax-agent/model-context/applications/guildops-service.json").read_text(encoding="utf-8")
        )
        allowed = set(pack["dashboard_views"])
        clusters = pack["remainder_clusters"]
        by_id = {item["id"]: item for item in clusters}
        self.assertEqual(
            set(by_id),
            {
                "self_status",
                "central",
                "combat_power",
                "roster_auxiliary",
                "memo",
            },
        )
        self.assertEqual(by_id["self_status"]["destination"], "week")
        self.assertEqual(by_id["central"]["destination"], "bank")
        self.assertEqual(by_id["combat_power"]["role"], "already")
        self.assertEqual(by_id["memo"]["role"], "other")
        central_names = {sheet["name"] for sheet in by_id["central"]["sheets"]}
        self.assertIn("길드창고", central_names)
        self.assertIn("메인캐릭터 사냥템 지원 현황", central_names)
        self.assertIn("정산내역", central_names)
        memo_names = {sheet["name"] for sheet in by_id["memo"]["sheets"]}
        self.assertIn("보스탈것 현황", memo_names)
        self.assertEqual(pack["sheet_reader"], "secondary")
        self.assertEqual(pack["first_screen"], ["week", "bank"])
        self.assertTrue(pack["empty_frame_without_sheet"])
        for cluster in clusters:
            for sheet in cluster["sheets"]:
                self.assertIn(sheet["destination"], allowed)
                self.assertNotIn("table", sheet)

    def test_cli_accepts_one_good_output(self):
        result = subprocess.run(
            [sys.executable, "ax-agent/check_node_output.py", "examples/ax-agent/fixtures/good-frame.json"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("ACCEPT", result.stdout)

    def test_good_frame_has_no_reject_reasons(self):
        self.assertEqual(self.check.evaluate(load_fixture("good-frame.json")), [])

    def test_shallow_output_is_rejected(self):
        reasons = self.check.evaluate(load_fixture("bad-shallow.json"))
        self.assertTrue(set(reasons) & {"shallow_evidence", "purpose_unlinked", "evidence_ref"})

    def test_missing_judgment_is_rejected(self):
        self.assertIn("missing_judgment", self.check.evaluate(load_fixture("bad-missing-judgment.json")))

    def test_missing_evidence_is_rejected(self):
        self.assertIn("missing_evidence", self.check.evaluate(load_fixture("bad-missing-evidence.json")))

    def test_approved_amount_status_is_rejected(self):
        self.assertIn("approved_amount", self.check.evaluate(load_fixture("bad-approved-amount.json")))

    def test_failed_test_marked_met_is_rejected(self):
        self.assertIn("test_result_mismatch", self.check.evaluate(load_fixture("bad-test-result.json")))

    def test_two_options_pass_and_one_option_is_rejected(self):
        self.assertEqual(self.check.evaluate(load_fixture("good-options.json")), [])
        reasons = self.check.evaluate(load_fixture("bad-one-option.json"))
        self.assertTrue(reasons)
        self.assertIn("option_choice", reasons)

    def test_missing_heading_is_context_heading(self):
        text = (NODES / "frame.md").read_text(encoding="utf-8")
        broken = text.replace("## 읽지 말 것\n", "", 1)
        self.assertIn("context_heading", self.check.check_prose_headings(broken))

    def test_nine_node_files_have_headings_in_order(self):
        depth = self.check.load_depth()
        self.assertEqual(depth["headings"], HEADINGS)
        self.assertEqual(depth["evidence_minimum"]["frame"], 1)
        self.assertEqual(depth["evidence_minimum"]["evidence"], 2)
        for node_id in self.check.ORDER:
            if node_id not in {"frame", "evidence"}:
                self.assertEqual(depth["evidence_minimum"][node_id], 1)
            text = (NODES / f"{node_id}.md").read_text(encoding="utf-8")
            self.assertEqual(self.check.check_prose_headings(text, depth["headings"]), [])
            positions = [text.splitlines().index(heading) for heading in HEADINGS]
            self.assertEqual(positions, sorted(positions))

    def test_second_application_is_accepted_only_on_a_passed_graph(self):
        payload = load_fixture("good-frame.json")
        payload["application"] = "synthetic-other"
        payload["evidence"] = [
            {
                "id": "e1",
                "source": "command:python3 ax-agent/test_check_node_output.py",
                "checked": "suite entry",
                "observation": "The command is the node suite for synthetic-other.",
                "limit": "The checker does not re-run the command.",
            }
        ]
        payload["purpose_link"]["evidence_ids"] = ["e1"]
        for field in payload["ai_judgment"].values():
            field["evidence_ids"] = ["e1"]
        self.assertIn("application_unknown", self.check.evaluate(payload))
        graph = self.check.load_graph()
        graph["applications"] = ["guildops-service", "synthetic-other"]
        self.assertEqual(self.check.check_graph(graph), [])
        self.assertEqual(self.check.evaluate(payload, graph=graph), [])
        self.assertEqual(self.check.load_graph()["applications"], ["guildops-service"])

    def test_duplicate_judgment_texts_are_rejected(self):
        payload = load_fixture("good-frame.json")
        for field in payload["ai_judgment"].values():
            field["text"] = "The same sentence in every judgment field."
        self.assertIn("duplicate_judgment", self.check.evaluate(payload))

    def test_repo_sources_outside_the_allowlist_are_missing(self):
        base = load_fixture("good-frame.json")
        for source in (
            "repo:ax-agent/no-such-file.md",
            "repo:ax-agent/../AGENTS.md",
            "repo:/etc/passwd",
            "repo:~/secret",
            "repo:wiki/decisions.md",
        ):
            payload = copy.deepcopy(base)
            payload["evidence"][0]["source"] = source
            self.assertIn("source_missing", self.check.evaluate(payload), source)

    def test_prior_node_must_be_earlier(self):
        payload = load_fixture("good-frame.json")
        payload["evidence"][0]["source"] = "prior-node:handoff"
        self.assertIn("prior_node", self.check.evaluate(payload))

    def test_purpose_and_dangling_evidence_ids(self):
        payload = load_fixture("good-frame.json")
        del payload["purpose_link"]["harm"]
        self.assertIn("purpose_unlinked", self.check.evaluate(payload))
        payload = load_fixture("good-frame.json")
        payload["purpose_link"]["evidence_ids"] = ["missing-id"]
        self.assertIn("evidence_ref", self.check.evaluate(payload))

    def test_amount_effect_lock_and_findings_keys(self):
        structure = sufficient_payload("structure")
        structure["amount_effect"] = "ledger"
        self.assertIn("amount_effect", self.check.evaluate(structure))
        packet = sufficient_payload("human_packet")
        packet["status"] = "proposed"
        self.assertIn("lock_needs_human", self.check.evaluate(packet))
        for key in ("adopted", "decision", "locked_policy"):
            findings = sufficient_payload("findings")
            findings[key] = "synthetic-policy"
            reasons = self.check.evaluate(findings)
            self.assertTrue(any(reason == f"additional:{key}" for reason in reasons), key)

    def test_handoff_requires_one_direction(self):
        payload = sufficient_payload("handoff")
        self.assertEqual(self.check.evaluate(payload), [])
        payload["one_direction"] = False
        reasons = self.check.evaluate(payload)
        self.assertTrue(reasons)
        self.assertTrue(any(reason.startswith("const:one_direction") for reason in reasons))

    def test_implement_paths_stay_under_prefixes(self):
        payload = sufficient_payload("implement")
        self.assertEqual(self.check.evaluate(payload), [])
        payload["files_touched"] = ["wiki/decisions.md"]
        self.assertIn("source_missing", self.check.evaluate(payload))

    def test_schema_ref_is_unresolved_and_types_cover_boolean_and_integer(self):
        reasons = []
        self.check._validate(
            {"a": 1},
            {"type": "object", "properties": {"a": {"$ref": "#/nowhere"}}, "additionalProperties": False},
            "",
            reasons,
        )
        self.assertEqual(reasons, [])
        self.assertTrue(self.check._type_ok(True, {"type": "boolean"}))
        self.assertFalse(self.check._type_ok(1, {"type": "boolean"}))
        self.assertTrue(self.check._type_ok(0, {"type": "integer"}))
        self.assertFalse(self.check._type_ok(True, {"type": "integer"}))
        self.assertFalse(self.check._type_ok(1.5, {"type": "integer"}))

    def test_min_length_is_not_raised_to_fake_depth(self):
        for path in (ROOT / "ax-agent" / "harness" / "nodes").glob("*.schema.json"):
            schema = json.loads(path.read_text(encoding="utf-8"))

            def walk(node):
                if isinstance(node, dict):
                    if "minLength" in node:
                        self.assertEqual(node["minLength"], 1)
                    for value in node.values():
                        walk(value)
                elif isinstance(node, list):
                    for value in node:
                        walk(value)

            walk(schema)

    def test_context_for_node_prints_only_the_read_paths(self):
        first = subprocess.run(
            [sys.executable, "ax-agent/context_for_node.py", "frame", "guildops-service"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        second = subprocess.run(
            [sys.executable, "ax-agent/context_for_node.py", "frame", "guildops-service"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(first.stdout, second.stdout)
        self.assertEqual(first.stdout.splitlines(), READ_PATHS)
        for token in ("MODEL_CONTEXT.md", "features/", ".env", ".xlsx"):
            self.assertNotIn(token, first.stdout)
        unknown = subprocess.run(
            [sys.executable, "ax-agent/context_for_node.py", "not-a-node", "guildops-service"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        unknown_application = subprocess.run(
            [sys.executable, "ax-agent/context_for_node.py", "frame", "not-an-application"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(unknown.returncode, 2)
        self.assertEqual(unknown_application.returncode, 2)

    def test_sufficient_examples_pass_the_shipped_checker(self):
        for node_id in self.check.ORDER:
            reasons = self.check.evaluate(sufficient_payload(node_id))
            self.assertEqual(reasons, [], node_id)

    def _minimal_inventory(self):
        tab = {
            "array_formula_cells": 0,
            "calc_role": "none",
            "conditional_formats": 0,
            "cross_sheet_ref_cells": 0,
            "data_table_cells": 0,
            "data_validations": 0,
            "error_cells": {},
            "external_ref_cells": 0,
            "formula_cells": 0,
            "formula_without_cache": 0,
            "functions": {},
            "merged_ranges": 0,
            "name": "SynthTab",
            "nonempty_cells": 0,
            "placement": None,
            "position": 1,
            "shared_formula_cells": 0,
            "sheets_only_function_cells": 0,
            "state": "visible",
            "unread": False,
        }
        totals = {
            "array_formula_cells": 0,
            "charts": 0,
            "conditional_formats": 0,
            "cross_sheet_ref_cells": 0,
            "data_table_cells": 0,
            "data_validations": 0,
            "defined_names": 0,
            "error_cells": 0,
            "external_links": 0,
            "external_ref_cells": 0,
            "formula_cells": 0,
            "formula_without_cache": 0,
            "future_function_cells": 0,
            "hidden_tabs": 0,
            "merged_ranges": 0,
            "nonempty_cells": 0,
            "pivot_tables": 0,
            "shared_formula_cells": 0,
            "sheets_only_function_cells": 0,
            "tabs": 1,
            "very_hidden_tabs": 0,
        }
        return {
            "inventory_hash": "a",
            "kind": "sheet_inventory",
            "schema_version": "1",
            "workbooks": [
                {
                    "functions": {},
                    "game": "zeus",
                    "index": 1,
                    "macro_present": False,
                    "sha256": "b",
                    "tabs": [tab],
                    "totals": totals,
                    "unread_tabs": 0,
                }
            ],
        }

    def test_artifact_check_rejects_value_keys(self):
        doc = self._minimal_inventory()
        self.assertEqual(self.check.check_artifact("sheet_inventory", doc), [])
        doc["workbooks"][0]["tabs"][0]["values"] = {"A1": "x"}
        reasons = self.check.check_artifact("sheet_inventory", doc)
        self.assertTrue(reasons)
        self.assertTrue(
            any(reason in {"forbidden_key:values", "additional:values"} for reason in reasons),
            reasons,
        )

    def test_artifact_check_rejects_negative_counts(self):
        doc = self._minimal_inventory()
        doc["workbooks"][0]["functions"]["SUM"] = -1
        reasons = self.check.check_artifact("sheet_inventory", doc)
        self.assertTrue(any(reason.startswith("count:") for reason in reasons), reasons)

    def _minimal_fidelity(self):
        totals = {
            "display_only": 0,
            "formula_cells": 1,
            "match": 1,
            "mismatch": 0,
            "spill_of": 0,
            "uncomparable": 0,
            "unsupported": 0,
        }
        coverage = {
            "blocked": 0,
            "display_only": 0,
            "formula_cells": 1,
            "verified": 1,
        }
        return {
            "engine_functions": ["SUM"],
            "kind": "fidelity_report",
            "report_hash": "a",
            "schema_version": "1",
            "workbooks": [
                {
                    "by_function": {"SUM": {"match": 1}},
                    "complete": True,
                    "coverage": dict(coverage),
                    "dialect": "excel",
                    "game": "zeus",
                    "index": 1,
                    "sha256": "b",
                    "tabs": [
                        {
                            "complete": True,
                            "coverage": dict(coverage),
                            "fully_matched": True,
                            "mismatch_by_function": {},
                            "mismatch_cells": [],
                            "mismatch_cells_truncated": False,
                            "name": "SynthTab",
                            "totals": dict(totals),
                        }
                    ],
                    "totals": dict(totals),
                    "unsupported_reasons": {},
                }
            ],
        }

    def test_fidelity_artifact_rejects_value_keys(self):
        doc = self._minimal_fidelity()
        self.assertEqual(self.check.check_artifact("fidelity_report", doc), [])
        doc["workbooks"][0]["tabs"][0]["value"] = 1
        reasons = self.check.check_artifact("fidelity_report", doc)
        self.assertTrue(reasons)
        self.assertTrue(
            any(reason in {"forbidden_key:value", "additional:value"} for reason in reasons),
            reasons,
        )

    def test_fidelity_artifact_rejects_bad_cell_address(self):
        doc = self._minimal_fidelity()
        doc["workbooks"][0]["tabs"][0]["mismatch_cells"] = ["1A"]
        doc["workbooks"][0]["tabs"][0]["fully_matched"] = False
        reasons = self.check.check_artifact("fidelity_report", doc)
        self.assertTrue(any(reason == "mismatch_cells" for reason in reasons), reasons)

    def _minimal_calc_definition(self):
        return {
            "kind": "calc_definition",
            "schema_version": "1",
            "definition_hash": "a",
            "engine_version": "1",
            "workbook": {"sha256": "b", "dialect": "excel", "game": "zeus"},
            "tabs": [
                {
                    "name": "SynthTab",
                    "calc_role": "none",
                    "placement": None,
                    "adoptable": True,
                    "blocked_reasons": {},
                    "input_ranges": ["A1"],
                    "families": ["f1"],
                }
            ],
            "families": [
                {
                    "id": "f1",
                    "tab": "SynthTab",
                    "anchor": "B1",
                    "cells": "B1",
                    "cell_count": 1,
                    "r1c1": '=COUNTIF(C,"…")',
                    "functions": ["COUNTIF"],
                    "kind": "normal",
                    "depends_on_tabs": [],
                }
            ],
            "reference_tables": [
                {
                    "tab": "SynthTab",
                    "range": "$C:$C",
                    "used_by": ["f1"],
                    "role": "criteria",
                }
            ],
            "results": [{"tab": "SynthTab", "cells": "B1", "family": "f1"}],
            "graph": {"edges": 0, "order_hash": "c"},
        }

    def test_calc_definition_artifact_rejects_literal(self):
        doc = self._minimal_calc_definition()
        self.assertEqual(self.check.check_artifact("calc_definition", doc), [])
        doc["families"][0]["r1c1"] = '=COUNTIF(C,"hello")'
        reasons = self.check.check_artifact("calc_definition", doc)
        self.assertTrue(reasons)
        self.assertIn("unmasked_literal", reasons)

    def _minimal_service_binding(self):
        return {
            "kind": "service_binding",
            "schema_version": "1",
            "definition_hash": "a",
            "items": [
                {
                    "cells": "*",
                    "decision": "keep",
                    "feature": None,
                    "id": "tab:SynthTab",
                    "money_chain": False,
                    "money_candidate": False,
                    "proposed_by": "rule:4",
                    "reason": "slot_map",
                    "part": None,
                    "slot": "guild.source",
                    "tab": "SynthTab",
                    "type": "tab",
                }
            ],
            "coverage": {
                "combine": 0,
                "discard": 0,
                "keep": 1,
                "total": 1,
                "unresolved": 0,
            },
            "features": {},
        }

    def test_service_binding_artifact_rejects_money_chain_discard(self):
        doc = self._minimal_service_binding()
        self.assertEqual(self.check.check_artifact("service_binding", doc), [])
        doc["items"][0]["decision"] = "discard"
        doc["items"][0]["money_chain"] = True
        doc["items"][0]["slot"] = None
        doc["items"][0]["reason"] = "display_only"
        doc["coverage"] = {
            "combine": 0,
            "discard": 1,
            "keep": 0,
            "total": 1,
            "unresolved": 0,
        }
        reasons = self.check.check_artifact("service_binding", doc)
        self.assertTrue(reasons)
        self.assertIn("money_chain_discard", reasons)

    def test_service_binding_artifact_rejects_forbidden_key(self):
        doc = self._minimal_service_binding()
        doc["items"][0]["value"] = 1
        reasons = self.check.check_artifact("service_binding", doc)
        self.assertTrue(reasons)
        self.assertTrue(
            any(reason in {"forbidden_key:value", "additional:value"} for reason in reasons),
            reasons,
        )

    def test_service_binding_artifact_rejects_keep_without_slot(self):
        doc = self._minimal_service_binding()
        doc["items"][0]["slot"] = None
        reasons = self.check.check_artifact("service_binding", doc)
        self.assertTrue(reasons)
        self.assertIn("keep_slot", reasons)

    def test_service_binding_artifact_rejects_money_candidate_discard(self):
        doc = self._minimal_service_binding()
        doc["items"][0]["decision"] = "discard"
        doc["items"][0]["money_candidate"] = True
        doc["items"][0]["slot"] = None
        doc["items"][0]["reason"] = "no_consumer"
        doc["coverage"] = {
            "combine": 0,
            "discard": 1,
            "keep": 0,
            "total": 1,
            "unresolved": 0,
        }
        reasons = self.check.check_artifact("service_binding", doc)
        self.assertTrue(reasons)
        self.assertIn("money_chain_discard", reasons)


if __name__ == "__main__":
    unittest.main()

