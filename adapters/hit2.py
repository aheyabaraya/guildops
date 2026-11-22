"""Hit2 trade blocks. Formula text is stored and is not evaluated."""

from __future__ import annotations

from adapters.common import cell, empty_payload, mapping, proposal_shell


def extract(contract: dict, sheet: str, cells: dict, file_hash: str) -> dict:
    payload = empty_payload()
    if sheet not in {"trade_rows", "synthetic-trade-rows"}:
        return {
            "proposal": proposal_shell(contract, "hit2", file_hash, sheet, [], [f"sheet {sheet} is not recognized"]),
            "issues": [{"code": "sheet_not_recognized", "detail": sheet}],
            "payload": payload,
        }
    issues = []
    evidence = []
    unresolved = []
    for row in range(2, 21):
        item = cell(cells, f"B{row}")
        written = cell(cells, f"F{row}")
        formula = cell(cells, f"G{row}")
        if not item and not written and not formula:
            continue
        payload["trades"].append({
            "item_label": item,
            "written_amount_text": written,
            "formula_text": formula,
            "status": "unresolved",
            "cell": f"F{row}",
        })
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


def locate_review_cells(path):
    """Sheet name and cell for grade, tax rate, formula, and opening balance. No values."""
    from pathlib import Path

    from adapters.common import locate_labeled_cells

    return locate_labeled_cells(Path(path))
