"""Draw the confirmed sheet results for one guild's screens (B3, LIVE/local path).

Reads what stream A wrote for a guild, never a workbook:
- var/ax-pipeline/<guild>/packets/<guild>/CURRENT -> confirmed-<hash>.json (kind service_binding:
  items with decision keep|combine|discard, slot/feature/part, cell geometry as A1 text);
- var/ax-pipeline/<guild>/calc.sqlite (calc_results, calc_inputs, calc_formulas);
- var/ax-pipeline/<guild>/sheet_labels.json (056: the text of the rows the binding shows, names and labels; a stored
  result or input wins over it, as in SQL binding_cell_value).

Output is one JSON object: {binding, blocks, source_only_tabs, unplaced, screens}.
Each block is one table on one screen (screen keys come from product/face/lib/binding/screen-map.json).

Rules (D81, D82, D91):
- discard and unresolved items are never drawn.
- keep items go to their slot's screen; combine items go to their feature's screen by part.
- members see only result parts and keep items; input, calc and reference parts are staff only.
- tabs whose cells are not all in match/spill_of/display_only are source-only: no table, listed by name.
- a member gets only their own rows (D96, SQL 051, the same rules as binding_screen_read): provisional tables
  (잠정, 가계산, 임시 계산 in the tab name, the table or the three rows above it) and tables with no name column are
  kept from them; the name column is the column with the most rows equal to a known name of the guild, among the
  table's own columns first and else (056) among the other columns of the same rows of the tab; the member gets the
  header, the rows whose name column equals their character's name, and the guild-total rows. A member with no
  character gets no table. Kept tables are counted by screen in member_scope.hidden_screens.
- names compare exactly after trimming (056); nothing is matched by similar names; unplaced slots and features are
  counted, not drawn.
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


def load_labels(guild_dir: Path, definition_hash: str = "") -> dict | None:
    """The newest confirmed run's sheet_labels.json in a guild folder (ax-agent/pipeline/sheet_labels.py); None when
    there is none or it belongs to another definition."""
    path = Path(guild_dir) / "sheet_labels.json"
    if not path.is_file():
        return None
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if definition_hash and str(doc.get("definition_hash") or "") != definition_hash:
        return None
    return doc


def _cells_by_tab(calc: sqlite3.Connection, labels: list | None = None) -> tuple[dict, dict, set]:
    """tab -> {(row, col): (kind, num, txt)} from inputs, then results over them, then (056) the labels where neither
    has the cell; tab -> status set; and the (tab, col) pairs that hold checkboxes. A7's store drops FALSE checkbox
    cells, so a missing cell in a checkbox column reads as FALSE, not as blank."""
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
    for row in labels or []:
        if isinstance(row, list) and len(row) == 4 and isinstance(row[3], str) and row[3].strip():
            values.setdefault(str(row[0]), {}).setdefault((int(row[1]), int(row[2])), ("text", None, row[3][:200]))
    return values, statuses, checkbox_cols


def _line(tab: str, tab_values: dict, checkbox_cols: set, r: int, c1: int, c2: int) -> list:
    line = []
    for c in range(c1, c2 + 1):
        cell = tab_values.get((r, c))
        if cell:
            line.append(_value(cell))
        else:
            line.append("FALSE" if (tab, c) in checkbox_cols else "")
    return line


def _grid(tab: str, tab_values: dict, checkbox_cols: set, r1: int, c1: int, r2: int, c2: int) -> tuple[list[list], list[int], bool]:
    rows: list[list] = []
    numbers: list[int] = []
    truncated = (r2 - r1 + 1) > MAX_ROWS or (c2 - c1 + 1) > MAX_COLS
    for r in range(r1, min(r2, r1 + MAX_ROWS - 1) + 1):
        line = _line(tab, tab_values, checkbox_cols, r, c1, min(c2, c1 + MAX_COLS - 1))
        if any(x != "" for x in line):
            rows.append(line)
            numbers.append(r)
    return rows, numbers, truncated


PROVISIONAL_RE = re.compile(r"(잠정|가계산|임시 ?계산)")
TOTAL_RE = re.compile(r"^(합계|총합|총계|총액|합|계|total|sum)$", re.IGNORECASE)


def _texts(tab_values: dict, r1: int, c1: int, r2: int, c2: int) -> list[tuple[int, int, str]]:
    """Text cells of one rectangle (a result's text wins over an input's, as in SQL binding_text_cells)."""
    out = []
    for (r, c), (kind, _num, txt) in tab_values.items():
        if kind == "text" and r1 <= r <= r2 and c1 <= c <= c2:
            out.append((r, c, txt or ""))
    return out


def _member_rows(
    tab: str, tab_values: dict, checkbox_cols: set, rng: tuple[int, int, int, int],
    header: list, header_row: int | None, name: str, known: set,
) -> tuple[list, list[list], bool] | None:
    """A member's view of one table (D96). None when the table is kept from them."""
    r1, c1, r2, c2 = rng
    last_c = min(c2, c1 + MAX_COLS - 1)
    if not name or PROVISIONAL_RE.search(tab):
        return None
    if any(PROVISIONAL_RE.search(txt) for _r, _c, txt in _texts(tab_values, max(1, r1 - 3), c1, r2, c2)):
        return None
    if header_row is not None and any(isinstance(cell, str) and cell.strip() in known for cell in header):
        header, header_row = [], None

    def name_column(cells: list[tuple[int, int, str]]) -> int | None:
        counts: dict[int, set] = {}
        for r, c, txt in cells:
            if txt.strip() in known:
                counts.setdefault(c, set()).add(r)
        return sorted(counts, key=lambda col: (-len(counts[col]), col))[0] if counts else None

    name_col = name_column([(r, c, t) for r, c, t in _texts(tab_values, r1, c1, r2, last_c) if r != header_row])
    if name_col is None:  # 056: a result column's names sit beside it, in the same rows of the tab
        name_col = name_column([(r, c, t) for r, c, t in _texts(tab_values, r1, 1, r2, 16384) if r != header_row])
    if name_col is None:
        return None
    cells = [
        (r, c, txt) for r, c, txt in _texts(tab_values, r1, min(c1, name_col), r2, max(last_c, name_col))
        if r != header_row and (c1 <= c <= last_c or c == name_col)
    ]
    own = {r for r, c, txt in cells if c == name_col and txt.strip() == name}
    if not own:
        return None
    named_rows = {r for r, _c, txt in cells if txt.strip() in known}
    totals = {r for r, _c, txt in cells if TOTAL_RE.match(txt.strip(" ")) and r not in named_rows}
    picked = sorted(own | totals)
    rows = [_line(tab, tab_values, checkbox_cols, r, c1, last_c) for r in picked[:MAX_ROWS]]
    return header, rows, (c2 - c1 + 1) > MAX_COLS or len(picked) > MAX_ROWS


def build(
    guild: str,
    role: str = "member",
    character_name: str = "",
    pipeline_dir: Path = PIPELINE_DIR,
    screen_map: dict | None = None,
    known_names: list[str] | None = None,
) -> dict:
    """known_names: the guild's character names and pending sheet candidates (SQL reads them from the database).
    Without it only the member's own name is known."""
    if role not in ROLES:
        raise ValueError("bad_role")
    smap = screen_map or load_screen_map()
    staff = role in ("operator", "approver")
    name = str(character_name or "").strip()
    known = {str(n).strip() for n in (known_names or [])} | ({name} if name else set())
    known.discard("")
    hidden: list[str] = []
    scope = None if staff else {"character": bool(name), "hidden_screens": hidden}
    guild_dir = pipeline_dir / guild
    confirmed = _current_confirmed(guild_dir / "packets" / guild)
    calc_path = guild_dir / "calc.sqlite"
    if confirmed is None or not calc_path.exists():
        return {"binding": None, "blocks": [], "source_only_tabs": [], "unplaced": 0, "screens": [], "member_scope": scope}
    labels = load_labels(guild_dir, str(confirmed.get("definition_hash") or ""))
    calc = sqlite3.connect(f"file:{calc_path}?mode=ro", uri=True)
    try:
        values, statuses, checkbox_cols = _cells_by_tab(calc, (labels or {}).get("cells"))
    finally:
        calc.close()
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
        tab_values = values.get(tab, {})
        if item.get("type") == "tab":
            used = list(tab_values)
            rng = (1, 1, max((r for r, _c in used), default=0), max((c for _r, c in used), default=0))
        rows, numbers, truncated = _grid(tab, tab_values, checkbox_cols, *rng)
        if not rows:
            continue
        # The first row is a header only when it is all text and at least one row follows it.
        is_header = len(rows) > 1 and all(
            isinstance(cell, str) and cell not in ("TRUE", "FALSE") for cell in rows[0] if cell != ""
        )
        header, body = (rows[0], rows[1:]) if is_header else ([], rows)
        if not staff:
            mine = _member_rows(
                tab, tab_values, checkbox_cols, rng, header, numbers[0] if is_header else None, name, known
            )
            if mine is None:
                if screen not in hidden:
                    hidden.append(screen)
                continue
            header, body, truncated = mine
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
        "member_scope": scope,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--guild", required=True)
    parser.add_argument("--role", default="member", choices=ROLES)
    parser.add_argument("--character-name", default="")
    parser.add_argument("--known-name", action="append", default=[], help="a known name of the guild (repeatable)")
    args = parser.parse_args(argv)
    if not re.fullmatch(r"g-[a-z0-9-]{1,40}", args.guild):
        print(json.dumps({"error": "bad_guild"}))
        return 2
    print(json.dumps(build(args.guild, args.role, args.character_name, known_names=args.known_name), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
