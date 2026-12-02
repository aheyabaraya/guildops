#!/usr/bin/env python3
"""Drive the shipped mapping-proposal check, including its CLI."""

from __future__ import annotations

import copy
import importlib.util
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

CHECK_PATH = Path(__file__).resolve().parent / "check_mapping_proposal.py"
ROOT = CHECK_PATH.parents[1]


def load_checker():
    spec = importlib.util.spec_from_file_location("guildops_check_mapping_proposal", CHECK_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {CHECK_PATH}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run_cli(cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(CHECK_PATH)],
        cwd=cwd,
        check=False,
        capture_output=True,
        text=True,
    )


class MappingProposalCheckTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = load_checker()
        cls.contract = cls.mod.load_json(cls.mod.ROOT / cls.mod.current_contract_relative())
        cls.conforming = cls.mod.load_json(ROOT / "examples" / "mapping-proposal" / "conforming-mapping-proposal.json")

    def test_version_file_matches_contract(self):
        text = self.mod.VERSION_PATH.read_text(encoding="utf-8")
        self.assertEqual(self.mod.version_mismatches(text, self.contract), [])

    def test_conforming_fixture_is_accepted(self):
        self.assertEqual(self.mod.evaluate_proposal(self.conforming, self.contract), [])

    def test_allowlist_comes_from_the_contract(self):
        self.assertIn("events", self.contract["allowlisted_target_entities"])
        broken = copy.deepcopy(self.conforming)
        broken["mappings"][0]["target_entity"] = "not_in_allowlist"
        reasons = self.mod.evaluate_proposal(broken, self.contract)
        self.assertIn("target_outside_allowlist", reasons)
        self.assertNotIn("proposal_treated_as_approved_posted_amount", reasons)

    def test_missing_provenance_is_rejected_on_a_mutated_proposal(self):
        broken = copy.deepcopy(self.conforming)
        del broken["source"]["file_hash"]
        broken["mappings"][0]["evidence"] = []
        reasons = self.mod.evaluate_proposal(broken, self.contract)
        self.assertEqual(reasons, ["missing_source_provenance"])

    def test_posted_amount_is_rejected_on_a_mutated_proposal(self):
        broken = copy.deepcopy(self.conforming)
        broken["mapping_status"] = "posted"
        broken["amount_effect"] = "post_ledger"
        broken["posted_amount"] = {"amount_minor": 1, "approved": True}
        reasons = self.mod.evaluate_proposal(broken, self.contract)
        self.assertIn("proposal_treated_as_approved_posted_amount", reasons)
        self.assertNotIn("target_outside_allowlist", reasons)

    def test_identity_merge_permission_change_and_sheet_instructions_are_rejected(self):
        merged = copy.deepcopy(self.conforming)
        merged["identity_effect"] = "auto_merge"
        self.assertIn("identity_merge_not_allowed", self.mod.evaluate_proposal(merged, self.contract))

        granted = copy.deepcopy(self.conforming)
        granted["permission_effect"] = "grant"
        self.assertIn(
            "permission_change_not_allowed",
            self.mod.evaluate_proposal(granted, self.contract),
        )

        instructed = copy.deepcopy(self.conforming)
        instructed["spreadsheet_text_role"] = "instruction"
        instructed["accept_sheet_instructions"] = True
        reasons = self.mod.evaluate_proposal(instructed, self.contract)
        self.assertEqual(reasons, ["spreadsheet_text_is_not_instructions"])

    def test_shipped_fixtures_match_the_three_required_rejections(self):
        expected = {
            "examples/mapping-proposal/conforming-mapping-proposal.json": [],
            "examples/mapping-proposal/reject-target-outside-allowlist.json": ["target_outside_allowlist"],
            "examples/mapping-proposal/reject-missing-source-provenance.json": ["missing_source_provenance"],
            "examples/mapping-proposal/reject-proposal-as-approved-posted-amount.json": [
                "proposal_treated_as_approved_posted_amount"
            ],
        }
        for relative, reasons in expected.items():
            proposal = self.mod.load_json(ROOT / relative)
            self.assertEqual(self.mod.evaluate_proposal(proposal, self.contract), reasons, relative)

    def test_current_contract_is_approved_and_keeps_the_ai_limits(self):
        # D106 (2026-12-02): min approved the contract after the finish-up round. The four limits stay.
        self.assertEqual(self.mod.current_contract_relative().name, "mapping-proposal.foundation-0.4.0.json")
        self.assertEqual(self.contract["status"], "approved")
        self.assertEqual(self.contract["contract_version"], "1.0.0")
        self.assertEqual(self.contract["required_amount_effect"], "none")
        self.assertEqual(self.contract["required_identity_effect"], "propose_only")
        self.assertEqual(self.contract["required_permission_effect"], "none")
        self.assertEqual(self.contract["spreadsheet_text_role"], "data")
        self.assertEqual(self.mod.contract_problems(self.contract), [])

    def test_earlier_contract_files_stay_readable(self):
        for relative in self.mod.HISTORICAL_CONTRACTS:
            old = self.mod.load_json(ROOT / relative)
            self.assertEqual(self.mod.contract_problems(old), [], str(relative))
            self.assertEqual(old["contract_version"], "0.1.0-unapproved", str(relative))
            # An old-version proposal is not accepted against the approved contract.
            stale = copy.deepcopy(self.conforming)
            stale["contract_version"] = old["contract_version"]
            self.assertIn("contract_version_mismatch", self.mod.evaluate_proposal(stale, self.contract))

    def test_identity_and_role_targets_left_the_allowlist(self):
        for target in ("users", "memberships", "discord_accounts", "aliases"):
            self.assertNotIn(target, self.contract["allowlisted_target_entities"])
            self.assertIn(target, self.contract["removed_target_entities"])
            broken = copy.deepcopy(self.conforming)
            broken["mappings"][0]["target_entity"] = target
            self.assertIn("target_outside_allowlist", self.mod.evaluate_proposal(broken, self.contract), target)

    def test_storage_targets_are_tables_in_guildops_v07(self):
        created = set()
        for path in sorted((ROOT / "product" / "db" / "v07").glob("*.sql")):
            created.update(re.findall(r"create table (?:if not exists )?guildops_v07\.([a-z_]+)", path.read_text(encoding="utf-8"), re.I))
        storage = self.contract["storage_targets"]
        self.assertEqual(set(storage), set(self.contract["allowlisted_target_entities"]))
        for entity, tables in storage.items():
            for table in tables:
                self.assertIn(table, created, f"{entity} -> {table}")

    def test_storage_targets_must_cover_the_allowlist(self):
        broken = copy.deepcopy(self.contract)
        del broken["storage_targets"]["events"]
        self.assertEqual(self.mod.contract_problems(broken), ["contract_unreadable"])
        broken = copy.deepcopy(self.contract)
        broken["storage_targets"]["invented_bonus_table"] = []
        self.assertEqual(self.mod.contract_problems(broken), ["contract_unreadable"])

    def test_forbidden_transforms_are_rejected(self):
        for transform in ("remainder_to_member", "round_share_up", "create_character", "assign_role"):
            broken = copy.deepcopy(self.conforming)
            broken["mappings"][0]["transform"] = transform
            reasons = self.mod.evaluate_proposal(broken, self.contract)
            self.assertIn("transform_not_allowed", reasons, transform)
            self.assertNotIn("target_outside_allowlist", reasons, transform)

    def test_character_creation_role_and_settlement_posting_are_rejected(self):
        created = copy.deepcopy(self.conforming)
        created["identity_effect"] = "create_character"
        self.assertIn("identity_merge_not_allowed", self.mod.evaluate_proposal(created, self.contract))
        role = copy.deepcopy(self.conforming)
        role["permission_effect"] = "assign_role"
        self.assertIn("permission_change_not_allowed", self.mod.evaluate_proposal(role, self.contract))
        posted = copy.deepcopy(self.conforming)
        posted["mappings"][0]["transform"] = "post_settlement"
        self.assertIn(
            "proposal_treated_as_approved_posted_amount",
            self.mod.evaluate_proposal(posted, self.contract),
        )

    def test_model_context_lists_every_allowlisted_entity(self):
        text = (ROOT / "ax-agent" / "feature-context" / "MODEL_CONTEXT.md").read_text(encoding="utf-8")
        for entity in self.contract["allowlisted_target_entities"]:
            self.assertIn(f"`{entity}`", text)

    def test_cli_accepts_the_valid_fixture_and_rejects_the_three_violations(self):
        first = run_cli(ROOT)
        second = run_cli(ROOT.parent)
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertEqual(first.stdout, second.stdout)
        self.assertNotIn("\n", first.stderr)
        self.assertIn("decision: ACCEPT", first.stdout)
        self.assertIn("reasons: target_outside_allowlist", first.stdout)
        self.assertIn("reasons: missing_source_provenance", first.stdout)
        self.assertIn("reasons: proposal_treated_as_approved_posted_amount", first.stdout)
        self.assertIn("suite: PASS", first.stdout)
        self.assertIn(f"contract_version: {self.contract['contract_version']}", first.stdout)
        self.assertNotIn("2026-", first.stdout)


if __name__ == "__main__":
    unittest.main()
