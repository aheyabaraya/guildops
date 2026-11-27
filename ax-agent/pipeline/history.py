"""Re-upload handling: what the guild confirmed last time, which tabs changed, service-input drift.

Rules (A4, proposal until adopted):
  * same workbook bytes as the last confirmed run -> `reupload_unchanged`; nothing is reloaded,
    so inputs changed in the service are never reset by the old sheet;
  * a tab whose structure signature (role, input ranges, formula shapes, item ids) is unchanged
    keeps the last confirmed decisions (carry over); only changed tabs go to review;
  * an input the service changed after confirmation wins over the new sheet value; the sheet
    value stays as history and the difference is a `service_input_drift` issue.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from product.service.triage import apply_item_decision

CARRY_INPUT_ACTOR = "service-input-carry"
CARRY_ACTOR = "carry_over"


def last_path(work_dir: str, guild: str) -> Path:
    return Path(work_dir) / guild / "confirmed.json"


def load_last(work_dir: str, guild: str) -> dict | None:
    path = last_path(work_dir, guild)
    if not path.is_file():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) and data.get("confirmed_hash") else None


def save_last(work_dir: str, guild: str, record: dict) -> None:
    path = last_path(work_dir, guild)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def tab_signatures(definition: dict, items: list[dict]) -> dict[str, str]:
    """Structure-only signature per tab. Cell values and headers' text are not part of it."""
    by_tab: dict[str, dict] = {}
    for tab in definition.get("tabs") or []:
        by_tab[tab["name"]] = {
            "calc_role": tab.get("calc_role"),
            "input_ranges": list(tab.get("input_ranges") or []),
            "families": [],
            "items": [],
        }
    for family in definition.get("families") or []:
        entry = by_tab.get(family.get("tab") or "")
        if entry is not None:
            entry["families"].append(
                [family.get("r1c1"), family.get("cells"), sorted(family.get("functions") or []), family.get("kind")]
            )
    for item in items:
        entry = by_tab.get(item.get("tab") or "")
        if entry is not None:
            entry["items"].append(item.get("id"))
    out = {}
    for name, entry in by_tab.items():
        entry["families"].sort(key=lambda row: json.dumps(row, ensure_ascii=False))
        entry["items"].sort()
        blob = json.dumps(entry, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        out[name] = hashlib.sha256(blob.encode("utf-8")).hexdigest()
    return out


def changed_tabs(previous: dict[str, str], current: dict[str, str]) -> list[str]:
    return sorted(name for name, sig in current.items() if previous.get(name) != sig)


def carry_over(packet_items: list[dict], previous_items: list[dict], unchanged: set[str]) -> int:
    """Copy the last confirmed decision onto items of unchanged tabs. Returns how many changed."""
    previous = {item.get("id"): item for item in previous_items}
    carried = 0
    for item in packet_items:
        if item.get("tab") not in unchanged:
            continue
        before = previous.get(item.get("id"))
        if before is None:
            continue
        patch = {key: before.get(key) for key in ("decision", "slot", "feature", "part", "reason")}
        current = tuple(item.get(key) for key in ("decision", "slot", "feature", "part"))
        if current == tuple(patch[key] for key in ("decision", "slot", "feature", "part")):
            continue
        if apply_item_decision(item, patch, proposed_by=CARRY_ACTOR) is None:
            carried += 1
    return carried


def service_inputs(log_rows: list[dict]) -> dict[tuple[str, int, int], tuple]:
    """Last value per cell written in the service after load. A carried value stays a service value."""
    out: dict[tuple[str, int, int], tuple] = {}
    for row in log_rows:
        out[(row["tab"], int(row["row"]), int(row["col"]))] = (row.get("new_kind"), row.get("new_num"), row.get("new_txt"))
    return out
