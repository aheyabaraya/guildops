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
- side-by-side groups (058, D96): when a row above the first named row repeats a label across the tab (a party table:
  `캐릭터명 | 스펙` four times in one header row), the groups are the columns under the name column's label, each with
  the value columns whose label repeats at the same offset in every group. A member gets one row per place their
  name sits in a group, with that group's cells only, under the group's labels; no total rows. A repeated label row
  whose name label is not repeated, or a name label that is itself a known name, keeps the table from them. Without
  a repeated label row, a table whose other shown columns hold a known name is kept from them too.
- a member's block says `own: true`, and its `cells` (the 근거) are the cells it shows, written from the geometry
  (never the stored text), so the 근거 holds no other member's name or value.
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


def definition_cells(calc: sqlite3.Connection, definition_hash: str) -> tuple[list[tuple], list[tuple]]:
    """(results [tab, row, col, kind, num, txt, status], inputs [tab, row, col, kind, num, txt]) of ONE definition of a
    guild folder's calc.sqlite. 2026-12-02 (SQL 060): the folder keeps every definition it ran; reading the whole table
    mixed an earlier upload's cells into a later one (the third upload's store broke calc_results' key). Raises
    ValueError("definition_missing") when the folder never ran that definition: never another definition's rows."""
    found = calc.execute("select id from calc_definitions where definition_hash = ?", (definition_hash,)).fetchone()
    if found is None:
        raise ValueError("definition_missing")
    results = calc.execute(
        "select tab, row, col, kind, num, txt, status from calc_results where definition_id = ? order by tab, row, col", (found[0],)
    ).fetchall()
    inputs = calc.execute(
        "select tab, row, col, kind, num, txt from calc_inputs where definition_id = ? order by tab, row, col", (found[0],)
    ).fetchall()
    return results, inputs


def _cells_by_tab(calc: sqlite3.Connection, labels: list | None = None, definition_hash: str = "") -> tuple[dict, dict, set]:
    """tab -> {(row, col): (kind, num, txt)} from inputs, then results over them, then (056) the labels where neither
    has the cell; tab -> status set; and the (tab, col) pairs that hold checkboxes. A7's store drops FALSE checkbox
    cells, so a missing cell in a checkbox column reads as FALSE, not as blank. Only `definition_hash`'s rows (060)."""
    values: dict[str, dict] = {}
    statuses: dict[str, set] = {}
    checkbox_cols: set = set()
    results, inputs = definition_cells(calc, definition_hash)
    for rows in ([(*row, None) for row in inputs], results):
        for tab, row, col, kind, num, txt, *rest in rows:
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


def col_letters(col: int) -> str:
    out = ""
    while col > 0:
        col, rest = divmod(col - 1, 26)
        out = chr(65 + rest) + out
    return out


MAX_REFS = 10


def own_refs(places: list[tuple[int, list[int]]]) -> str:
    """058: the 근거 of a member's block, from geometry only: 'C11:D11, A14:J14' (row, shown columns), at most ten."""
    refs = []
    for r, cols in places:
        if not cols:
            continue
        lo, hi = min(cols), max(cols)
        refs.append(f"{col_letters(lo)}{r}" if lo == hi else f"{col_letters(lo)}{r}:{col_letters(hi)}{r}")
    text = ", ".join(refs[:MAX_REFS])
    return text + (f" 외 {len(refs) - MAX_REFS}곳" if len(refs) > MAX_REFS else "")


def _label_row(tab_values: dict, top: int, bottom: int, known: set) -> int | None:
    """058: the lowest row in [top, bottom] where one label (not a known name) sits in two or more columns of the tab."""
    for h in range(bottom, top - 1, -1):
        seen: dict[str, set] = {}
        for _r, c, txt in _texts(tab_values, h, 1, h, 10**6):
            text = txt.strip()
            if text and text not in known:
                seen.setdefault(text, set()).add(c)
        if any(len(cols) > 1 for cols in seen.values()):
            return h
    return None


def _side_by_side(
    tab: str, tab_values: dict, checkbox_cols: set, rng: tuple[int, int, int, int], last_c: int,
    label_row: int, header_row: int | None, name_col: int, name: str, known: set,
) -> tuple[list, list[list], bool, str] | None:
    """058: a member's own group cells of a side-by-side table. None when the groups cannot be told apart."""
    r1, c1, r2, _c2 = rng
    labels = {c: txt.strip() for _r, c, txt in _texts(tab_values, label_row, 1, label_row, 10**6) if txt.strip()}
    name_label = labels.get(name_col, "")
    if not name_label or name_label in known:
        return None
    starts = sorted(c for c, text in labels.items() if text == name_label)
    if len(starts) < 2:
        return None
    gap = min(b - a for a, b in zip(starts, starts[1:]))
    offsets = [0] + [
        j for j in range(1, gap)
        if labels.get(starts[0] + j) and all(labels.get(s + j) == labels.get(starts[0] + j) for s in starts)
    ]
    places: list[tuple[int, int, list[int]]] = []
    for r in range(r1, r2 + 1):
        if r in (label_row, header_row):
            continue
        for s in starts:
            cell = tab_values.get((r, s))
            if not cell or cell[0] != "text" or (cell[2] or "").strip() != name:
                continue
            shown = [j for j in offsets if c1 <= s + j <= last_c]
            if shown:
                places.append((r, s, shown))
    if not places:
        return None
    first = places[0][2]
    places = [p for p in places if p[2] == first]
    header = [labels[starts[0] + j] for j in first]
    rows = [[_line(tab, tab_values, checkbox_cols, r, s + j, s + j)[0] for j in first] for r, s, _shown in places[:MAX_ROWS]]
    refs = own_refs([(r, [s + j for j in first]) for r, s, _shown in places[:MAX_ROWS]])
    return header, rows, len(places) > MAX_ROWS, refs


def _member_rows(
    tab: str, tab_values: dict, checkbox_cols: set, rng: tuple[int, int, int, int],
    header: list, header_row: int | None, name: str, known: set,
) -> tuple[list, list[list], bool, str] | None:
    """A member's view of one table (D96): (header, rows, truncated, 근거 cells). None when the table is kept from them."""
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
    # 058: side-by-side groups, told apart by a label row above the first named row of the name column.
    first = min(r for r, c, txt in _texts(tab_values, r1, name_col, r2, name_col) if txt.strip() in known and r != header_row)
    label_row = _label_row(tab_values, max(1, r1 - 3), first - 1, known)
    if label_row is not None:
        return _side_by_side(tab, tab_values, checkbox_cols, rng, last_c, label_row, header_row, name_col, name, known)
    cells = [
        (r, c, txt) for r, c, txt in _texts(tab_values, r1, min(c1, name_col), r2, max(last_c, name_col))
        if r != header_row and (c1 <= c <= last_c or c == name_col)
    ]
    # 058: another shown column with a known name (a seller and a buyer, groups with no label row): kept from them.
    if any(c != name_col and txt.strip() in known for _r, c, txt in cells):
        return None
    own = {r for r, c, txt in cells if c == name_col and txt.strip() == name}
    if not own:
        return None
    named_rows = {r for r, _c, txt in cells if txt.strip() in known}
    totals = {r for r, _c, txt in cells if TOTAL_RE.match(txt.strip(" ")) and r not in named_rows}
    picked = sorted(own | totals)
    rows = [_line(tab, tab_values, checkbox_cols, r, c1, last_c) for r in picked[:MAX_ROWS]]
    refs = own_refs([(r, list(range(c1, last_c + 1))) for r in picked[:MAX_ROWS]])
    return header, rows, (c2 - c1 + 1) > MAX_COLS or len(picked) > MAX_ROWS, refs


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
        values, statuses, checkbox_cols = _cells_by_tab(calc, (labels or {}).get("cells"), str(confirmed.get("definition_hash") or ""))
    except ValueError:  # the folder never ran the confirmed definition: no table rather than another upload's cells
        return {"binding": None, "blocks": [], "source_only_tabs": [], "unplaced": 0, "screens": [], "member_scope": scope}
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
            header, body, truncated, own_cells = mine
        block = {
            "id": item.get("id"),
            "screen": screen,
            "decision": decision,
            "slot": item.get("slot"),
            "feature": item.get("feature"),
            "part": item.get("part"),
            "tab": tab,
            "cells": item.get("cells") if staff else own_cells,
            "header": header,
            "rows": body,
            "truncated": truncated,
        }
        if not staff:
            block["own"] = True
        blocks.append(block)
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
