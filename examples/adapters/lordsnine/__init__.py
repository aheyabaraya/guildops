"""Lordsnine adapters. FALSE stays unmarked. Stated totals are not overwritten."""

from __future__ import annotations

from examples.adapters.common import (
    BANK_SHEETS,
    POWER_SHEETS,
    add_merge,
    cell,
    empty_payload,
    mapping,
    name_value_rows,
    proposal_shell,
)

POINT_SHEETS = frozenset({
    "point_rows",
    "synthetic-point-rows",
    "synthetic-point-week",
    "보탐 포인트",
})


def extract(contract: dict, sheet: str, cells: dict, file_hash: str) -> dict:
    if sheet in {"participation_matrix", "synthetic-participation-matrix"}:
        return _matrix(contract, sheet, cells, file_hash)
    if sheet in POINT_SHEETS or sheet.startswith("보탐 포인트"):
        return _points(contract, sheet, cells, file_hash)
    if sheet in POWER_SHEETS["lordsnine"]:
        return _combat(contract, sheet, cells, file_hash)
    if sheet in BANK_SHEETS["lordsnine"]:
        return _bank(contract, sheet, cells, file_hash)
    return {
        "proposal": proposal_shell(contract, "lordsnine", file_hash, sheet, [], [f"sheet {sheet} is not recognized"]),
        "issues": [{"code": "sheet_not_recognized", "detail": sheet}],
        "payload": empty_payload(),
    }


def _matrix(contract, sheet, cells, file_hash):
    payload = empty_payload()
    bosses = []
    for column in ("B", "C", "D"):
        boss = cell(cells, f"{column}3")
        if boss:
            bosses.append((column, boss))
    occurred = cell(cells, "B1")
    for column, boss in bosses:
        payload["events"].append({
            "event_key": f"boss:{boss}",
            "name": boss,
            "occurred_on": occurred,
            "boss_name": boss,
        })
    evidence = ["B1", "B3"]
    for row in range(6, 21):
        name = cell(cells, f"A{row}")
        if not name:
            continue
        for column, boss in bosses:
            mark = cell(cells, f"{column}{row}").upper()
            if mark not in {"TRUE", "FALSE"}:
                continue
            item = {
                "event_key": f"boss:{boss}",
                "display_name": name,
                "status": "present" if mark == "TRUE" else "unmarked",
                "cell": f"{column}{row}",
            }
            payload["participations"].append(item)
            add_merge(payload, "week", item)
            evidence.append(f"{column}{row}")
    proposal = proposal_shell(
        contract,
        "lordsnine",
        file_hash,
        sheet,
        [mapping("A6:D20", "participations", ["event_id", "character_id", "status"], "wide_to_long", evidence[:4] or ["B1"])],
        [],
    )
    return {"proposal": proposal, "issues": [], "payload": payload}


def _points(contract, sheet, cells, file_hash):
    payload = empty_payload()
    issues = []
    total = 0
    evidence = []
    for row in range(2, 21):
        label = cell(cells, f"A{row}")
        raw = cell(cells, f"B{row}")
        if not label and not raw:
            continue
        if not raw.isdigit():
            issues.append({"code": "amount_not_integer_text", "detail": f"B{row}"})
            continue
        total += int(raw)
        evidence.append(f"B{row}")
        item = {
            "kind": "points",
            "display_name": label,
            "written_value": raw,
            "cell": f"B{row}",
            "status": "recorded",
        }
        payload["points"].append(item)
        add_merge(payload, "contribution", item)
    stated_raw = cell(cells, "C2")
    unresolved = []
    if stated_raw.isdigit():
        stated = int(stated_raw)
        evidence.append("C2")
        if stated != total:
            unresolved.append("stated total differs from summed lines")
            issues.append({
                "code": "source_total_mismatch",
                "detail": f"C2 states {stated}. Sum of integer line cells is {total}. Both values stay unchanged.",
            })
            add_merge(payload, "review", {"code": "source_total_mismatch", "cell": "C2"})
    else:
        unresolved.append("stated total is missing")
        issues.append({"code": "source_total_mismatch", "detail": "C2 has no integer stated total"})
        add_merge(payload, "review", {"code": "source_total_mismatch", "cell": "C2"})
    if not evidence:
        evidence = ["C2"]
    proposal = proposal_shell(
        contract,
        "lordsnine",
        file_hash,
        sheet,
        [mapping("A2:C20", "evidence", ["source_ref"], "observe_only", evidence)],
        unresolved,
    )
    return {"proposal": proposal, "issues": issues, "payload": payload}


def _combat_rows(cells: dict):
    power_col = ""
    header_row = 0
    for ref, raw in cells.items():
        if str(raw).strip() != "이주 전투력":
            continue
        power_col = "".join(ch for ch in ref if ch.isalpha())
        header_row = int("".join(ch for ch in ref if ch.isdigit()) or "0")
        break
    if power_col and header_row:
        return name_value_rows(cells, start=header_row + 1, name_col="B", value_col=power_col)
    return name_value_rows(cells)


def _combat(contract, sheet, cells, file_hash):
    payload = empty_payload()
    evidence = []
    for name_cell, name, value_cell, value in _combat_rows(cells):
        if not name:
            continue
        item = {
            "kind": "combat_power",
            "display_name": name,
            "written_value": value,
            "cell": value_cell,
            "status": "recorded" if value else "unconnected",
        }
        payload["specs"].append(item)
        add_merge(payload, "roster", item)
        evidence.append(name_cell)
        evidence.append(value_cell)
    if not evidence:
        evidence = ["A2"]
    proposal = proposal_shell(
        contract,
        "lordsnine",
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
        "lordsnine",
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
