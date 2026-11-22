"""Zeus sheet adapter. Historical weight text is kept as a review issue."""

from __future__ import annotations

from adapters.common import cell, empty_payload, mapping, proposal_shell


def extract(contract: dict, sheet: str, cells: dict, file_hash: str) -> dict:
    payload = empty_payload()
    issues: list[dict] = []
    if sheet not in {"distribution_rows", "synthetic-weight-policy"}:
        return _unknown(contract, "zeus", sheet, file_hash, issues)
    text = cell(cells, "A7")
    weight_a = cell(cells, "E4")
    weight_b = cell(cells, "H4")
    unresolved: list[str] = []
    if "60" in text and "40" in text and weight_a == "0.5" and weight_b == "0.5":
        unresolved.append("policy text and parameter cells disagree")
        issues.append({
            "code": "policy_parameter_mismatch",
            "detail": "A7 text says 60/40. Adopted weights are input cells E4 and H4. The prose is kept visible and is not the rule.",
        })
    payload["policy"] = {
        "policy_type": "weighted_power_attendance",
        "params": {
            "text_cell": "A7",
            "text": text,
            "e4": weight_a,
            "h4": weight_b,
            "adopted_from": "input_cells" if weight_a and weight_b else "missing_input_cells",
            "adopted_power": weight_a,
            "adopted_attendance": weight_b,
        },
        "status": "review_required",
        "note": "Input cells are the adopted weights. Text mismatch stays visible. New events stay on equal_split.",
    }
    event_key = "zeus-attendance"
    payload["events"].append({
        "event_key": event_key,
        "name": "imported attendance",
        "occurred_on": cell(cells, "C1"),
        "boss_name": cell(cells, "C2"),
    })
    evidence = ["A7", "E4", "H4"]
    for row in range(10, 31):
        name = cell(cells, f"A{row}")
        mark = cell(cells, f"B{row}").lower()
        if not name:
            continue
        status = "present" if mark == "present" else "unmarked"
        payload["participations"].append({
            "event_key": event_key,
            "display_name": name,
            "status": status,
            "cell": f"A{row}",
        })
        evidence.append(f"A{row}")
    proposal = proposal_shell(
        contract,
        "zeus",
        file_hash,
        sheet,
        [
            mapping("A7:H4", "policy_versions", ["policy_type", "params"], "observe_only", ["A7", "E4", "H4"]),
            mapping("A10:B30", "participations", ["character_id", "status"], "row_status", evidence[-2:]),
        ],
        unresolved,
    )
    return {"proposal": proposal, "issues": issues, "payload": payload}


def locate_review_cells(path):
    """Sheet name and cell for grade, tax rate, formula, and opening balance. No values."""
    from pathlib import Path

    from adapters.common import locate_labeled_cells

    return locate_labeled_cells(Path(path))


def _unknown(contract, game_key, sheet, file_hash, issues):
    issues.append({"code": "sheet_not_recognized", "detail": sheet})
    proposal = proposal_shell(contract, game_key, file_hash, sheet, [], [f"sheet {sheet} is not recognized"])
    return {"proposal": proposal, "issues": issues, "payload": empty_payload()}
