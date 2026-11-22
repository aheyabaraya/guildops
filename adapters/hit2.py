"""Hit2 trade blocks. Formula text is stored and is not evaluated."""

from __future__ import annotations

from adapters.common import (
    BANK_SHEETS,
    POWER_SHEETS,
    add_merge,
    cell,
    empty_payload,
    mapping,
    name_value_rows,
    proposal_shell,
)


def extract(contract: dict, sheet: str, cells: dict, file_hash: str) -> dict:
    payload = empty_payload()
    if sheet in {"trade_rows", "synthetic-trade-rows"}:
        return _trades(contract, sheet, cells, file_hash, payload)
    if sheet in POWER_SHEETS["hit2"]:
        return _roster(contract, sheet, cells, file_hash)
    if sheet in BANK_SHEETS["hit2"]:
        return _bank(contract, sheet, cells, file_hash)
    return {
        "proposal": proposal_shell(contract, "hit2", file_hash, sheet, [], [f"sheet {sheet} is not recognized"]),
        "issues": [{"code": "sheet_not_recognized", "detail": sheet}],
        "payload": payload,
    }


def _trades(contract, sheet, cells, file_hash, payload):
    issues = []
    evidence = []
    unresolved = []
    for row in range(2, 21):
        item = cell(cells, f"B{row}")
        written = cell(cells, f"F{row}")
        formula = cell(cells, f"G{row}")
        if not item and not written and not formula:
            continue
        trade = {
            "item_label": item,
            "written_amount_text": written,
            "formula_text": formula,
            "status": "unresolved",
            "cell": f"F{row}",
        }
        payload["trades"].append(trade)
        add_merge(payload, "review", {"kind": "trade", "cell": f"G{row}" if formula else f"F{row}"})
        evidence.append(f"B{row}")
        if formula:
            unresolved.append(f"formula text on G{row} is not evaluated")
            issues.append({
                "code": "formula_not_applied",
                "detail": f"G{row} is stored as text. F{row} stays {written or 'empty'}. No product is calculated.",
            })
    if not evidence:
        evidence = ["B2"]
    proposal = proposal_shell(
        contract,
        "hit2",
        file_hash,
        sheet,
        [mapping("B2:G20", "trades", ["item_label", "written_amount_text"], "observe_only", evidence[:3])],
        unresolved,
    )
    return {"proposal": proposal, "issues": issues, "payload": payload}


def _roster(contract, sheet, cells, file_hash):
    payload = empty_payload()
    evidence = []
    forced_unconnected = sheet == "synthetic-roster-unconnected"
    for row in range(2, 21):
        name = cell(cells, f"A{row}")
        if not name:
            continue
        power = "" if forced_unconnected else cell(cells, f"C{row}")
        status = "recorded" if power else "unconnected"
        item = {
            "kind": "combat_power",
            "display_name": name,
            "written_value": power,
            "cell": f"C{row}",
            "status": status,
        }
        payload["specs"].append(item)
        add_merge(payload, "roster", item)
        evidence.append(f"A{row}")
        if power:
            evidence.append(f"C{row}")
    if not evidence:
        evidence = ["A2"]
    proposal = proposal_shell(
        contract,
        "hit2",
        file_hash,
        sheet,
        [mapping("A2:C20", "characters", ["display_name", "combat_power"], "observe_only", evidence[:4])],
        [],
    )
    return {"proposal": proposal, "issues": [], "payload": payload}


def _bank(contract, sheet, cells, file_hash):
    payload = empty_payload()
    evidence = []
    for name_cell, name, value_cell, value in name_value_rows(cells):
        if not name:
            continue
        item = {
            "kind": "bank",
            "display_name": name,
            "written_value": value,
            "cell": value_cell,
            "status": "recorded" if value else "unconnected",
        }
        payload["bank_candidates"].append(item)
        add_merge(payload, "bank", item)
        evidence.append(name_cell)
        evidence.append(value_cell)
    if not evidence:
        evidence = ["A2"]
    proposal = proposal_shell(
        contract,
        "hit2",
        file_hash,
        sheet,
        [mapping("A2:B20", "evidence", ["source_ref"], "observe_only", evidence[:4])],
        [],
    )
    return {"proposal": proposal, "issues": [], "payload": payload}


def locate_review_cells(path):
    """Sheet name and cell for grade, tax rate, formula, and opening balance. No values."""
    from pathlib import Path

    from adapters.common import locate_labeled_cells

    return locate_labeled_cells(Path(path))
