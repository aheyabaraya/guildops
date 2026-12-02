#!/usr/bin/env python3
"""Fail-closed check for GuildOps mapping proposals.

Reads the versioned contract JSON. Accepts one conforming proposal and
rejects proposals that invent a target, omit source provenance, or treat
themselves as an approved posted amount. Python standard library only.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONTRACTS = Path("ax-agent") / "feature-context" / "contracts"
# Fallback when VERSION has no contract_file: the approved 1.0.0 contract (D106, 2026-12-02).
CONTRACT_RELATIVE = CONTRACTS / "mapping-proposal.foundation-0.4.0.json"
CONTRACT_PATH = ROOT / CONTRACT_RELATIVE
# Earlier contract files stay in the tree as records and must stay readable by contract_problems.
HISTORICAL_CONTRACTS = (
    CONTRACTS / "mapping-proposal.v0.1.unapproved.json",
    CONTRACTS / "mapping-proposal.foundation-0.3.0.json",
    CONTRACTS / "mapping-proposal.foundation-0.3.1.json",
)


def current_contract_relative(root: Path = ROOT) -> Path:
    """The contract file named by VERSION `contract_file=`; falls back to the approved 1.0.0 contract."""
    try:
        for line in (root / "VERSION").read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("contract_file="):
                value = line.split("=", 1)[1].strip()
                if value:
                    return Path(value)
    except OSError:
        pass
    return CONTRACT_RELATIVE
VERSION_PATH = ROOT / "VERSION"

REASON_ORDER = (
    "unreadable_proposal",
    "contract_unreadable",
    "version_sources_disagree",
    "contract_version_mismatch",
    "spreadsheet_text_is_not_instructions",
    "game_key_not_allowed",
    "target_outside_allowlist",
    "missing_source_provenance",
    "proposal_treated_as_approved_posted_amount",
    "identity_merge_not_allowed",
    "permission_change_not_allowed",
    "transform_not_allowed",
    "human_review_required",
    "unresolved_required",
    "mapping_status_not_allowed",
    "amount_effect_not_declared",
    "identity_effect_not_declared",
    "permission_effect_not_declared",
)

SUITE = (
    ("examples/mapping-proposal/conforming-mapping-proposal.json", "ACCEPT", ()),
    (
        "examples/mapping-proposal/reject-target-outside-allowlist.json",
        "REJECT",
        ("target_outside_allowlist",),
    ),
    (
        "examples/mapping-proposal/reject-missing-source-provenance.json",
        "REJECT",
        ("missing_source_provenance",),
    ),
    (
        "examples/mapping-proposal/reject-proposal-as-approved-posted-amount.json",
        "REJECT",
        ("proposal_treated_as_approved_posted_amount",),
    ),
)

VERSION_KEYS = (
    "foundation_version",
    "baseline",
    "contract_version",
    "context_bundle_version",
    "skill_version",
    "contract_status",
)

CONTRACT_KEYS = (
    "foundation_version",
    "baseline",
    "contract_version",
    "context_bundle_version",
    "skill_version",
    "status",
    "allowlisted_target_entities",
    "game_keys",
    "allowed_mapping_statuses",
    "posted_amount_statuses",
    "posted_amount_effects",
    "posted_amount_keys",
    "posted_transforms",
    "required_source_fields",
    "spreadsheet_text_role",
    "required_identity_effect",
    "forbidden_identity_effects",
    "required_permission_effect",
    "forbidden_permission_effects",
    "required_amount_effect",
)


def load_json(path: Path):
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def parse_version_file(text: str) -> dict[str, str]:
    values: dict[str, str] = {}
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip()
    return values


def version_mismatches(version_text: str, contract: dict) -> list[str]:
    parsed = parse_version_file(version_text)
    mismatches: list[str] = []
    for key in VERSION_KEYS:
        if key not in parsed:
            mismatches.append(key)
            continue
        expected = contract["status"] if key == "contract_status" else contract[key]
        if parsed[key] != expected:
            mismatches.append(key)
    return mismatches


def _as_string_set(value) -> set[str]:
    if not isinstance(value, list):
        return set()
    return {item for item in value if isinstance(item, str)}


def _unique(reasons: list[str]) -> list[str]:
    rank = {name: index for index, name in enumerate(REASON_ORDER)}
    seen: set[str] = set()
    ordered: list[str] = []
    for reason in reasons:
        if reason not in seen:
            seen.add(reason)
            ordered.append(reason)
    return sorted(ordered, key=lambda item: rank.get(item, len(rank)))


def _nonempty_str(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def contract_problems(contract: dict) -> list[str]:
    if not isinstance(contract, dict):
        return ["contract_unreadable"]
    missing = [key for key in CONTRACT_KEYS if key not in contract]
    if missing:
        return ["contract_unreadable"]
    if not contract["allowlisted_target_entities"]:
        return ["contract_unreadable"]
    # Optional since 1.0.0: storage_targets must cover the allowlist exactly, so the contract names
    # where every allowlisted entity is kept (an empty list = local draft slice only).
    storage = contract.get("storage_targets")
    if storage is not None:
        if not isinstance(storage, dict):
            return ["contract_unreadable"]
        if set(storage) != _as_string_set(contract["allowlisted_target_entities"]):
            return ["contract_unreadable"]
        if not all(isinstance(tables, list) for tables in storage.values()):
            return ["contract_unreadable"]
    forbidden = contract.get("forbidden_transforms")
    if forbidden is not None and not isinstance(forbidden, list):
        return ["contract_unreadable"]
    return []


def evaluate_proposal(proposal, contract: dict) -> list[str]:
    """Return stable reason codes. An empty list means accept."""
    problems = contract_problems(contract)
    if problems:
        return problems
    if not isinstance(proposal, dict):
        return ["unreadable_proposal"]

    reasons: list[str] = []
    for field in ("contract_version", "context_bundle_version", "skill_version"):
        if proposal.get(field) != contract[field]:
            reasons.append("contract_version_mismatch")

    if proposal.get("spreadsheet_text_role") != contract["spreadsheet_text_role"]:
        reasons.append("spreadsheet_text_is_not_instructions")
    if proposal.get("accept_sheet_instructions") is True:
        reasons.append("spreadsheet_text_is_not_instructions")

    game_keys = _as_string_set(contract["game_keys"])
    if proposal.get("game_key") not in game_keys:
        reasons.append("game_key_not_allowed")

    allowlist = _as_string_set(contract["allowlisted_target_entities"])
    invented = proposal.get("invented_tables")
    if isinstance(invented, list) and invented:
        reasons.append("target_outside_allowlist")

    mappings = proposal.get("mappings")
    if not isinstance(mappings, list) or not mappings:
        reasons.append("missing_source_provenance")
        mappings = []

    for mapping in mappings:
        if not isinstance(mapping, dict):
            reasons.append("missing_source_provenance")
            continue
        target = mapping.get("target_entity")
        if not isinstance(target, str) or target not in allowlist:
            reasons.append("target_outside_allowlist")
        evidence = mapping.get("evidence")
        evidence_ok = (
            isinstance(evidence, list)
            and bool(evidence)
            and all(_nonempty_str(cell) for cell in evidence)
        )
        if not evidence_ok:
            reasons.append("missing_source_provenance")
        for field in ("source_range", "target_fields", "transform"):
            value = mapping.get(field)
            if value in (None, "", []) or not isinstance(value, (str, list)):
                reasons.append("missing_source_provenance")
            elif isinstance(value, list) and not value:
                reasons.append("missing_source_provenance")

    source = proposal.get("source")
    if not isinstance(source, dict):
        reasons.append("missing_source_provenance")
    else:
        for field in contract["required_source_fields"]:
            if not _nonempty_str(source.get(field)):
                reasons.append("missing_source_provenance")

    posted_statuses = _as_string_set(contract["posted_amount_statuses"])
    posted_effects = _as_string_set(contract["posted_amount_effects"])
    posted_transforms = _as_string_set(contract["posted_transforms"])
    status = proposal.get("mapping_status")
    effect = proposal.get("amount_effect")
    posted = status in posted_statuses or effect in posted_effects
    for key in contract["posted_amount_keys"]:
        if key in proposal and proposal.get(key) not in (None, "", [], {}):
            posted = True
    for mapping in mappings:
        if not isinstance(mapping, dict):
            continue
        if mapping.get("amount_effect") in posted_effects:
            posted = True
        if mapping.get("transform") in posted_transforms:
            posted = True
    # Optional since 1.0.0: transforms that break an adopted rule (remainder to a member, rounding a share up,
    # creating or linking a character, merging names, assigning a role). Older contracts have no list.
    forbidden_transforms = _as_string_set(contract.get("forbidden_transforms", []))
    for mapping in mappings:
        if isinstance(mapping, dict) and mapping.get("transform") in forbidden_transforms:
            reasons.append("transform_not_allowed")

    if posted:
        reasons.append("proposal_treated_as_approved_posted_amount")
    elif effect != contract["required_amount_effect"]:
        reasons.append("amount_effect_not_declared")

    allowed_statuses = _as_string_set(contract["allowed_mapping_statuses"])
    if status not in allowed_statuses and status not in posted_statuses:
        reasons.append("mapping_status_not_allowed")

    identity = proposal.get("identity_effect")
    if identity in _as_string_set(contract["forbidden_identity_effects"]):
        reasons.append("identity_merge_not_allowed")
    elif identity != contract["required_identity_effect"]:
        reasons.append("identity_effect_not_declared")

    permission = proposal.get("permission_effect")
    if permission in _as_string_set(contract["forbidden_permission_effects"]):
        reasons.append("permission_change_not_allowed")
    elif permission != contract["required_permission_effect"]:
        reasons.append("permission_effect_not_declared")

    if proposal.get("requires_human_review") is not True:
        reasons.append("human_review_required")
    if not isinstance(proposal.get("unresolved"), list):
        reasons.append("unresolved_required")

    return _unique(reasons)


def render_suite(contract: dict, rows: list[tuple[str, str, list[str]]]) -> str:
    lines = [
        "guildops-mapping-proposal-check",
        f"foundation_version: {contract.get('foundation_version', 'missing')}",
        f"contract_version: {contract.get('contract_version', 'missing')}",
        f"contract_status: {contract.get('status', 'missing')}",
    ]
    accepted = 0
    rejected = 0
    for relative, decision, reasons in rows:
        lines.append(f"fixture: {relative}")
        lines.append(f"decision: {decision}")
        if reasons:
            lines.append("reasons: " + ",".join(reasons))
            rejected += 1
        else:
            lines.append("reasons: none")
            accepted += 1
    passed = all(
        decision == expected and tuple(reasons) == expected_reasons
        for (_, decision, reasons), (_, expected, expected_reasons) in zip(rows, SUITE)
    ) and len(rows) == len(SUITE)
    lines.append("suite: PASS" if passed else "suite: FAIL")
    lines.append(f"accepted: {accepted}")
    lines.append(f"rejected: {rejected}")
    return "\n".join(lines) + "\n"


def run_suite(root: Path = ROOT) -> tuple[str, int]:
    contract_path = root / current_contract_relative(root)
    version_path = root / "VERSION"
    try:
        contract = load_json(contract_path)
        version_text = version_path.read_text(encoding="utf-8")
    except (OSError, json.JSONDecodeError):
        text = (
            "guildops-mapping-proposal-check\n"
            "suite: FAIL\n"
            "reasons: contract_unreadable\n"
        )
        return text, 1

    problems = contract_problems(contract)
    if problems or version_mismatches(version_text, contract):
        text = (
            "guildops-mapping-proposal-check\n"
            f"foundation_version: {contract.get('foundation_version', 'missing')}\n"
            f"contract_version: {contract.get('contract_version', 'missing')}\n"
            f"contract_status: {contract.get('status', 'missing')}\n"
            "suite: FAIL\n"
            "reasons: version_sources_disagree\n"
        )
        return text, 1

    rows: list[tuple[str, str, list[str]]] = []
    for relative, _expected, _expected_reasons in SUITE:
        path = root / relative
        try:
            proposal = load_json(path)
        except (OSError, json.JSONDecodeError):
            rows.append((relative, "REJECT", ["unreadable_proposal"]))
            continue
        reasons = evaluate_proposal(proposal, contract)
        decision = "ACCEPT" if not reasons else "REJECT"
        rows.append((relative, decision, reasons))

    text = render_suite(contract, rows)
    exit_code = 0 if "suite: PASS\n" in text else 1
    return text, exit_code


def main() -> int:
    text, exit_code = run_suite(ROOT)
    sys.stdout.write(text)
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
