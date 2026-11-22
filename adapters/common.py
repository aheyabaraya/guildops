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


# Header text that counts as a review cell. A longer ledger sentence is not a coordinate.
REVIEW_LABELS = {
    "grade": frozenset({"등급"}),
    "tax_rate": frozenset({"세율"}),
    "formula": frozenset({"수식"}),
    "opening_balance": frozenset({"기초잔액", "기초 잔액"}),
}
_SS_NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
_REL_NS = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"


def locate_labeled_cells(path: Path) -> dict:
    """Return the sheet and cell of an exact header label. Never return the cell's value."""
    found = {key: "unresolved" for key in REVIEW_LABELS}
    if not path.is_file():
        return found
    import zipfile
    from xml.etree import ElementTree

    try:
        book = zipfile.ZipFile(path)
    except zipfile.BadZipFile:
        return found
    with book:
        names = set(book.namelist())
        if "xl/sharedStrings.xml" not in names or "xl/workbook.xml" not in names:
            return found
        shared_root = ElementTree.fromstring(book.read("xl/sharedStrings.xml"))
        shared = [
            "".join(node.text or "" for node in item.findall(".//m:t", _SS_NS)).strip()
            for item in shared_root.findall("m:si", _SS_NS)
        ]
        workbook = ElementTree.fromstring(book.read("xl/workbook.xml"))
        rels = ElementTree.fromstring(book.read("xl/_rels/workbook.xml.rels"))
        targets = {rel.attrib.get("Id", ""): rel.attrib.get("Target", "") for rel in rels}
        pending = set(REVIEW_LABELS)
        for sheet in workbook.findall("m:sheets/m:sheet", _SS_NS):
            if not pending:
                break
            target = targets.get(sheet.attrib.get(_REL_NS, ""), "")
            if target.startswith("/"):
                target = target[1:]
            elif target and not target.startswith("xl/"):
                target = "xl/" + target
            if target not in names:
                continue
            sheet_name = sheet.attrib.get("name", "")
            root = ElementTree.fromstring(book.read(target))
            for node in root.findall(".//m:c", _SS_NS):
                if not pending:
                    break
                text = _cell_text(node, shared)
                if not text:
                    continue
                for key in list(pending):
                    if text in REVIEW_LABELS[key]:
                        found[key] = {"sheet": sheet_name, "cell": node.attrib.get("r", "")}
                        pending.remove(key)
                        break
    return found


def _cell_text(node, shared: list[str]) -> str:
    kind = node.attrib.get("t")
    if kind == "s":
        value = node.find("m:v", _SS_NS)
        if value is None or not value.text or not value.text.isdigit():
            return ""
        index = int(value.text)
        if index >= len(shared):
            return ""
        return shared[index]
    if kind == "inlineStr":
        inline = node.find("m:is", _SS_NS)
        if inline is None:
            return ""
        return "".join(item.text or "" for item in inline.findall(".//m:t", _SS_NS)).strip()
    return ""
