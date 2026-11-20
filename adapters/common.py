"""Shared mapping-proposal shape. Versions come from the unapproved contract."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONTRACT_PATH = ROOT / "contracts" / "mapping-proposal.v0.1.unapproved.json"


def load_contract() -> dict:
    return json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))


def proposal_shell(contract: dict, game_key: str, file_hash: str, sheet: str, mappings: list, unresolved: list) -> dict:
    return {
        "contract_version": contract["contract_version"],
        "context_bundle_version": contract["context_bundle_version"],
        "skill_version": contract["skill_version"],
        "game_key": game_key,
        "source": {"file_hash": file_hash, "sheet": sheet},
        "mapping_status": "review_required",
        "mappings": mappings,
        "unresolved": unresolved,
        "requires_human_review": True,
        "amount_effect": "none",
        "identity_effect": "propose_only",
        "permission_effect": "none",
        "spreadsheet_text_role": "data",
    }


def mapping(source_range: str, target_entity: str, target_fields: list[str], transform: str, evidence: list[str]) -> dict:
    return {
        "source_range": source_range,
        "target_entity": target_entity,
        "target_fields": target_fields,
        "transform": transform,
        "evidence": evidence,
    }


def empty_payload() -> dict:
    return {"events": [], "participations": [], "policy": None, "trades": []}


def cell(cells: dict, ref: str) -> str:
    value = cells.get(ref, "")
    if value is None:
        return ""
    return str(value).strip()
