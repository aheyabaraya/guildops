"""Zeus sheet adapter. Historical weight text is kept as a review issue."""

from __future__ import annotations

from examples.adapters.common import (
    BANK_SHEETS,
    POWER_SHEETS,
    add_merge,
    cell,
    digit_text,
    empty_payload,
    last_row,
    mapping,
    name_value_rows,
    proposal_shell,
)


def extract(contract: dict, sheet: str, cells: dict, file_hash: str) -> dict:
    issues: list[dict] = []
    if sheet in {"distribution_rows", "synthetic-weight-policy"}:
        return _policy(contract, sheet, cells, file_hash, issues)
    if sheet in POWER_SHEETS["zeus"]:
        return _combat(contract, sheet, cells, file_hash)
    if sheet in BANK_SHEETS["zeus"]:
        return _bank(contract, sheet, cells, file_hash)
    return _unknown(contract, "zeus", sheet, file_hash, issues)


def _policy(contract, sheet, cells, file_hash, issues):
    payload = empty_payload()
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
        add_merge(payload, "review", {"code": "policy_parameter_mismatch", "cell": "A7"})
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
        item = {
            "event_key": event_key,
            "display_name": name,
            "status": status,
            "cell": f"A{row}",
        }
        payload["participations"].append(item)
        add_merge(payload, "week", item)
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


def _combat_pairs(cells: dict):
    rows = list(name_value_rows(cells))
    if any(name for _, name, _, value in rows if name and value):
        return rows
    found = []
    skip = {"클래스별 전투력 현황", "이름", "전투력", "클래스"}
    last = last_row(cells)
    columns = []
    for ref in cells:
        letters = "".join(ch for ch in ref if ch.isalpha())
        if letters and letters not in columns:
            columns.append(letters)
    columns.sort(key=lambda col: (len(col), col))
    for row in range(1, last + 1):
        for index, name_col in enumerate(columns[:-1]):
            value_col = columns[index + 1]
            name = cell(cells, f"{name_col}{row}")
            value = cell(cells, f"{value_col}{row}")
            if not name or name in skip or not digit_text(value):
                continue
            found.append((f"{name_col}{row}", name, f"{value_col}{row}", value))
    return found


def _combat(contract, sheet, cells, file_hash):
    payload = empty_payload()
    evidence = []
    for name_cell, name, value_cell, value in _combat_pairs(cells):
        if not name:
            continue
        status = "recorded" if value else "unconnected"
        item = {
            "kind": "combat_power",
            "display_name": name,
            "written_value": value,
            "cell": value_cell,
            "status": status,
        }
        payload["specs"].append(item)
        add_merge(payload, "roster", item)
        evidence.append(name_cell)
        evidence.append(value_cell)
    if not evidence:
        evidence = ["A2"]
    proposal = proposal_shell(
        contract,
        "zeus",
        file_hash,
        sheet,
        [mapping("A2:B20", "characters", ["display_name", "combat_power"], "observe_only", evidence[:4])],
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
        "zeus",
        file_hash,
        sheet,
        [mapping("A2:B20", "evidence", ["source_ref"], "observe_only", evidence[:4])],
        [],
    )
    return {"proposal": proposal, "issues": [], "payload": payload}


def locate_review_cells(path):
    """Sheet name and cell for grade, tax rate, formula, and opening balance. No values."""
    from pathlib import Path

    from examples.adapters.common import locate_labeled_cells

    return locate_labeled_cells(Path(path))


def _unknown(contract, game_key, sheet, file_hash, issues):
    issues.append({"code": "sheet_not_recognized", "detail": sheet})
    proposal = proposal_shell(contract, game_key, file_hash, sheet, [], [f"sheet {sheet} is not recognized"])
    return {"proposal": proposal, "issues": issues, "payload": empty_payload()}
