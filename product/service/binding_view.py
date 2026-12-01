"""Draw the confirmed sheet results for one guild's screens (B3, LIVE/local path).

Reads what stream A wrote for a guild, never a workbook:
- var/ax-pipeline/<guild>/packets/<guild>/CURRENT -> confirmed-<hash>.json (kind service_binding:
  items with decision keep|combine|discard, slot/feature/part, cell geometry as A1 text);
- var/ax-pipeline/<guild>/calc.sqlite (calc_results, calc_inputs, calc_formulas).

Output is one JSON object: {binding, blocks, source_only_tabs, unplaced, screens}.
Each block is one table on one screen (screen keys come from product/face/lib/binding/screen-map.json).

Rules (D81, D82, D91):
- discard and unresolved items are never drawn.
- keep items go to their slot's screen; combine items go to their feature's screen by part.
- members see only result parts and keep items; input, calc and reference parts are staff only.
- tabs whose cells are not all in match/spill_of/display_only are source-only: no table, listed by name.
- personal bank rows reach a member only when a cell equals the member's character name exactly.
- nothing is matched by similar names; unplaced slots and features are counted, not drawn.
Standard library only. Synthetic data in tests; real data stays under var/.
"""

from __future__ import annotations

import argparse
import glob
import json
import re
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PIPELINE_DIR = ROOT / "var" / "ax-pipeline"
SCREEN_MAP = ROOT / "product" / "face" / "lib" / "binding" / "screen-map.json"
DISPLAY_STATUSES = frozenset({"match", "spill_of", "display_only"})
MAX_ROWS = 60
MAX_COLS = 16
A1_RE = re.compile(r"^\$?([A-Z]{1,3})\$?(\d+)(?::\$?([A-Z]{1,3})\$?(\d+))?$")
ROLES = ("member", "operator", "approver")


def col_index(letters: str) -> int:
    value = 0
    for ch in letters:
        value = value * 26 + (ord(ch) - 64)
    return value


def parse_range(text: str) -> tuple[int, int, int, int] | None:
    """A1 text to (r1, c1, r2, c2), 1-based. '*' and whole-column refs return None."""
    match = A1_RE.match(str(text or "").strip())
    if not match:
        return None
    c1, r1 = col_index(match.group(1)), int(match.group(2))
    if match.group(3):
        c2, r2 = col_index(match.group(3)), int(match.group(4))
    else:
        c2, r2 = c1, r1
    return min(r1, r2), min(c1, c2), max(r1, r2), max(c1, c2)


def load_screen_map(path: Path = SCREEN_MAP) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


HASH_RE = re.compile(r"^[0-9a-f]{64}$")


def current_confirmed_hash(packet_dir: Path) -> str:
    """The confirmed binding that came from the packet CURRENT names ('' when there is none).

    CURRENT names the proposal packet. When the review changed nothing, the confirmed binding has the same hash
    (`confirmed-<CURRENT>.json`). When it changed something, the confirmed packet has a new hash and its review log
    (`review-<confirmed>.json`) says `source_packet_hash: <CURRENT>` (product/service/packet.py cmd_apply_review); the
    newest such log wins. Before 2026-12-01 a miss fell back to the alphabetically last confirmed file, which could be
    an older binding."""
    current = packet_dir / "CURRENT"
    digest = current.read_text(encoding="utf-8").strip() if current.exists() else ""
    if not HASH_RE.match(digest):
        return ""
    if (packet_dir / f"confirmed-{digest}.json").is_file():
        return digest
    best = ("", "")
    for path in glob.glob(str(packet_dir / "review-*.json")):
        try:
            log = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        confirmed = str(log.get("packet_hash") or "")
        if log.get("source_packet_hash") != digest or not HASH_RE.match(confirmed):
            continue
        if not (packet_dir / f"confirmed-{confirmed}.json").is_file():
            continue
        stamp = str(log.get("confirmed_at") or "")
        if stamp >= best[0]:
            best = (stamp, confirmed)
    return best[1]


def _current_confirmed(packet_dir: Path) -> dict | None:
    digest = current_confirmed_hash(packet_dir)
    if not digest:
        return None
    return json.loads((packet_dir / f"confirmed-{digest}.json").read_text(encoding="utf-8"))


def _value(row: sqlite3.Row | tuple) -> str | float | int:
    kind, num, txt = row[0], row[1], row[2]
    if kind == "number" and num is not None:
        return int(num) if float(num).is_integer() else round(float(num), 4)
    if kind == "text":
        return txt or ""
    if kind == "bool":
        return "TRUE" if num else "FALSE"
    if kind == "error":
        return "오류"
    return ""


def _cells_by_tab(calc: sqlite3.Connection) -> tuple[dict, dict, set]:
    """tab -> {(row, col): (kind, num, txt)} from results, then inputs; tab -> status set; and the
    (tab, col) pairs that hold checkboxes. A7's store drops FALSE checkbox cells, so a missing cell in
    a checkbox column reads as FALSE, not as blank."""
    values: dict[str, dict] = {}
    statuses: dict[str, set] = {}
    checkbox_cols: set = set()
    for source in ("calc_inputs", "calc_results"):
        for tab, row, col, kind, num, txt, *rest in calc.execute(
            f"select tab, row, col, kind, num, txt, {'status' if source == 'calc_results' else 'null'} from {source}"
        ):
            values.setdefault(tab, {})[(row, col)] = (kind, num, txt)
            if kind == "bool":
                checkbox_cols.add((tab, col))
            if rest and rest[0]:
                statuses.setdefault(tab, set()).add(rest[0])
    return values, statuses, checkbox_cols


def _grid(tab: str, tab_values: dict, checkbox_cols: set, r1: int, c1: int, r2: int, c2: int) -> tuple[list[list], bool]:
    rows: list[list] = []
    truncated = (r2 - r1 + 1) > MAX_ROWS or (c2 - c1 + 1) > MAX_COLS
    for r in range(r1, min(r2, r1 + MAX_ROWS - 1) + 1):
        line = []
        for c in range(c1, min(c2, c1 + MAX_COLS - 1) + 1):
            cell = tab_values.get((r, c))
            if cell:
                line.append(_value(cell))
            else:
                line.append("FALSE" if (tab, c) in checkbox_cols else "")
        if any(x != "" for x in line):
            rows.append(line)
    return rows, truncated


def _member_row_filter(rows: list[list], name: str) -> list[list]:
    if not name:
        return []
    return [row for row in rows if any(isinstance(cell, str) and cell == name for cell in row)]


def build(
    guild: str,
    role: str = "member",
    character_name: str = "",
    pipeline_dir: Path = PIPELINE_DIR,
    screen_map: dict | None = None,
) -> dict:
    if role not in ROLES:
        raise ValueError("bad_role")
    smap = screen_map or load_screen_map()
    guild_dir = pipeline_dir / guild
    confirmed = _current_confirmed(guild_dir / "packets" / guild)
    calc_path = guild_dir / "calc.sqlite"
    if confirmed is None or not calc_path.exists():
        return {"binding": None, "blocks": [], "source_only_tabs": [], "unplaced": 0, "screens": []}
    calc = sqlite3.connect(f"file:{calc_path}?mode=ro", uri=True)
    try:
        values, statuses, checkbox_cols = _cells_by_tab(calc)
    finally:
        calc.close()
    staff = role in ("operator", "approver")
    source_only = sorted(tab for tab, codes in statuses.items() if not codes <= DISPLAY_STATUSES)
    source_set = set(source_only)
    slot_screen, feature_screen = smap["slots"], smap["features"]
    staff_slots = set(smap.get("staff_only_slots", []))
    blocks: list[dict] = []
    unplaced = 0
    for item in confirmed.get("items", []):
        decision = item.get("decision")
        if decision not in ("keep", "combine"):
            continue
        if decision == "keep":
            screen = slot_screen.get(item.get("slot") or "")
            if not screen:
                unplaced += 1
                continue
            if item.get("slot") in staff_slots and not staff:
                continue
        else:
            screen = feature_screen.get(item.get("feature") or "")
            if not screen:
                unplaced += 1
                continue
            part = item.get("part")
            if part in smap.get("reference_parts", []):
                continue
            if not staff and part not in smap.get("member_parts", []):
                continue
        tab = item.get("tab") or ""
        if tab in source_set:
            continue
        rng = parse_range(item.get("cells")) if item.get("type") != "tab" else (1, 1, 10**6, 10**6)
        if rng is None:
            continue
        rows, truncated = _grid(tab, values.get(tab, {}), checkbox_cols, *rng)
        if item.get("feature") == "personal_bank" or item.get("slot") == "bank.personal":
            if not staff:
                rows = _member_row_filter(rows, character_name)
        if not rows:
            continue
        # The first row is a header only when it is all text and at least one row follows it.
        is_header = len(rows) > 1 and all(
            isinstance(cell, str) and cell not in ("TRUE", "FALSE") for cell in rows[0] if cell != ""
        )
        header, body = (rows[0], rows[1:]) if is_header else ([], rows)
        blocks.append(
            {
                "id": item.get("id"),
                "screen": screen,
                "decision": decision,
                "slot": item.get("slot"),
                "feature": item.get("feature"),
                "part": item.get("part"),
                "tab": tab,
                "cells": item.get("cells"),
                "header": header,
                "rows": body,
                "truncated": truncated,
            }
        )
    screens = sorted({block["screen"] for block in blocks})
    return {
        "binding": {"hash": confirmed.get("definition_hash"), "items": len(confirmed.get("items", []))},
        "blocks": blocks,
        "source_only_tabs": source_only,
        "unplaced": unplaced,
        "screens": screens,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--guild", required=True)
    parser.add_argument("--role", default="member", choices=ROLES)
    parser.add_argument("--character-name", default="")
    args = parser.parse_args(argv)
    if not re.fullmatch(r"g-[a-z0-9-]{1,40}", args.guild):
        print(json.dumps({"error": "bad_guild"}))
        return 2
    print(json.dumps(build(args.guild, args.role, args.character_name), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
