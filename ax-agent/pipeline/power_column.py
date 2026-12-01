"""The members' combat power column of a confirmed sheet (H1, 2026-11-30; D94, 2026-12-01; work unit `power_column`, node structure since D94).

Any in-game strength measure is 전투력 (D94, min 2026-12-01): 장비점수, 스펙, 아이템 레벨, 템렙, 투력, CP, gear score ...
A guild sheet always has one. This finds the column and reads it, so the service gets the power from the sheet (a
screenshot stays a second way in).

How the column is decided, game-free, first route that gives one column wins:
1. Formula: a distribution formula weights a per-member term by an input cell whose label says 전투력 (e.g.
   `G = $E$4*J/SUM(J) + $H$4*C/SUM(C)` with E4 labelled `전투력 비중`). The term's per-row reference is followed back
   through derived columns (`J = 2^((B-100000)/$K$4)`) to the column people type in (B). That table's rows are the
   members and its text column with distinct values is the name column. `source: formula`.
2. Rules (`ax-agent/power_column_rules.json`): a header row (first rows of a tab) with a power header and a name column
   (a name header, else the text column with distinct values below). Ranking and summary headers (TOP, 순위, 현황, 미확인,
   비중, 클래스별 ...) are not a power. A table whose names repeat (a ranking of a few guild names) is not a member table.
   The same power header repeated in one header row, each with its own name column before it (four parties side by
   side, `닉네임 | 스펙(공명방)` x 4), is one member table: the groups' rows together (2026-12-01, Hit2). A column with
   no number never competes with one that has numbers. A column the sheet itself computes loses to one people type in.
   When one column is left, or one on a roster tab, it is the column. `source: rule`.
3. Otherwise, with a model on, the model gets only tab names, the header row of each tab that has a name column, and
   per header its header cells and how many named rows hold a number there (D86: no cell value, no data row) and may
   point at one header. Code checks the pointer (a header it was given, in a column that has numbers for the named
   rows); a pointer that fails is dropped and counted by reason (`model_rejected`, code `power_column:<reason>`).
   `source: model`.
4. Otherwise nothing is stored. The status says why: `empty` when the sheet has the power column but its named rows
   hold (almost) no numbers (fewer than `empty_below_share`; the operator item names the header and its cells and points
   to 사진으로 넣기 or 직접 적기), `ambiguous` when several columns with numbers are left, `none` when no tab has one.

`python3 -m pipeline.power_column --explain BOOK.xlsx` (or `product/bin/ax-power-explain`) prints the structure behind
the decision for a supervisor: tab index, header cells and text, name columns, row, number and distinct-name counts,
and the decision. Never a cell value or a name.

Values are read by this code from the cells, never by a model. A blank, 0, text, negative or fractional cell is kept
as a row with a reason, never turned into 0. The rows (names, values) go only to the local run folder
(`combat_power.json`) and, after the job is confirmed, to the guild's DB through `ingest_job_store_power` (SQL 046).
The run summary and the service plan carry counts and positions only.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

from product.service.formula.parser import BinOp, Call, Ref, UnaryOp, collect_refs
from product.service.formula.values import a1

ROOT = Path(__file__).resolve().parents[2]
RULES_PATH = ROOT / "ax-agent" / "power_column_rules.json"
SCHEMA_PATH = ROOT / "ax-agent" / "model-output" / "power_column.schema.json"
NODE = "structure"  # D94: the first analysis answers it
APPLICATION = "guildops-service"
WORK_UNIT = "power_column"
KIND = "combat_power_input"
VERSION = "1"
FILE = "combat_power.json"
FEATURE = "combat_power"
MAX_ATTEMPTS = 3  # D88
MAX_HEADERS = 12
MAX_TABS = 20
NUMERIC_TEXT = re.compile(r"^[\s\d,.+\-]+$")
CELL_REASONS = ("blank", "zero", "not_number", "not_whole", "negative")


def load_rules(path: Path = RULES_PATH) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def schema() -> dict:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def norm(text) -> str:
    return re.sub(r"\s+", "", str(text or "")).lower()


def _tokens(text) -> list[str]:
    return [t for t in re.split(r"[^0-9a-z가-힣]+", str(text or "").lower()) if t]


def is_name_label(text, rules: dict) -> bool:
    value = norm(text)
    labels = [norm(x) for x in rules["name_labels"]]
    return bool(value) and (value in labels or any(value.startswith(x) for x in labels if len(x) >= 2))


def has_power_word(text, rules: dict) -> bool:
    """The text names an in-game strength measure (D94), whatever else it says (`전투력 비중` has one)."""
    value = norm(text)
    if not value:
        return False
    if any(norm(x) in value for x in rules["power_labels"]):
        return True
    return any(token in rules["power_tokens"] for token in _tokens(text))


def is_power_label(text, rules: dict) -> bool:
    """A header of one member's power: a power word and no ranking, summary or weight word."""
    value = norm(text)
    if not value or any(norm(x) in value for x in rules["power_excludes"]):
        return False
    return has_power_word(text, rules)


def is_weight_label(text, rules: dict) -> bool:
    """The label of a distribution weight input that weights by power (`전투력 비중`, `전투력 가중치`)."""
    value = norm(text)
    return has_power_word(text, rules) and any(norm(x) in value for x in rules["weight_labels"])


def _label(cell) -> str | None:
    """A header label: text typed into the cell (not a formula, not a number written as text)."""
    if not cell or cell.get("has_formula"):
        return None
    value = cell.get("cache")
    if not isinstance(value, str):
        return None
    text = " ".join(value.split())
    if not text or text == "BLANK" or NUMERIC_TEXT.match(text):
        return None
    return text[:60]


def _cell(tab: dict, col: int, row: int) -> dict | None:
    return tab["cells"].get(a1(col, row))


def header_row(tab: dict, rules: dict) -> tuple[int, int, dict[int, str]] | None:
    """(row, name column, {col: label}) of the first row in the top rows that has a name header."""
    for row in range(1, int(rules["header_rows"]) + 1):
        labels = {}
        for col in range(1, int(tab.get("max_col") or 0) + 1):
            text = _label(_cell(tab, col, row))
            if text:
                labels[col] = text
        names = sorted(col for col, text in labels.items() if is_name_label(text, rules))
        if names:
            return row, names[0], labels
    return None


def _name_rows(tab: dict, row: int, name_col: int, rules: dict) -> list[tuple[int, str]]:
    out, blank = [], 0
    stops = {norm(x) for x in rules["stop_names"]}
    for r in range(row + 1, int(tab.get("max_row") or row) + 1):
        if len(out) >= int(rules["max_rows"]):
            break
        cell = _cell(tab, name_col, r)
        value = cell.get("cache") if cell else None
        name = " ".join(value.split()) if isinstance(value, str) else ""
        if not name or name == "BLANK":
            blank += 1
            if blank >= int(rules["stop_after_blank_rows"]):
                break
            continue
        blank = 0
        if norm(name) in stops:
            break
        out.append((r, name))
    return out


def _number(cell) -> tuple[int | None, str | None]:
    """(value, reason). Exactly one is set."""
    if not cell or not cell.get("has_cache", True):
        return None, "blank"
    value = cell.get("cache")
    if value is None or value == "" or value == "BLANK":
        return None, "blank"
    if isinstance(value, bool):
        return None, "not_number"
    if isinstance(value, str):
        text = value.strip().replace(",", "")
        if not text:
            return None, "blank"
        try:
            value = float(text)
        except ValueError:
            return None, "not_number"
    if not isinstance(value, (int, float)):
        return None, "not_number"
    if value != value or value in (float("inf"), float("-inf")):
        return None, "not_number"
    if value < 0:
        return None, "negative"
    if float(value) != int(value):
        return None, "not_whole"
    if int(value) == 0:
        return None, "zero"
    return int(value), None


def _text(cell) -> str:
    """A name-like text in a cell (typed or computed): a string that is not a number."""
    value = (cell or {}).get("cache")
    if not isinstance(value, str):
        return ""
    text = " ".join(value.split())
    if not text or text == "BLANK" or NUMERIC_TEXT.match(text):
        return ""
    return text


def infer_name_col(tab: dict, rows: list[int], skip: set[int], rules: dict, header: int | None = None) -> int | None:
    """The name column of a table whose name header is not a known label: the column with text (not numbers) in most
    of the given rows and the most distinct values; a known name header wins a tie, then the nearer column."""
    best, best_key = None, None
    for col in range(1, int(tab.get("max_col") or 0) + 1):
        if col in skip:
            continue
        texts = [t for r in rows if (t := _text(_cell(tab, col, r)))]
        if not texts or len(texts) * 2 < len(rows):
            continue
        distinct = len(set(texts)) / len(texts)
        if distinct < float(rules["min_distinct_ratio"]):
            continue
        labelled = bool(header) and is_name_label(_label(_cell(tab, col, header)), rules)
        key = (labelled, round(distinct, 3), len(texts), -col)
        if best_key is None or key > best_key:
            best, best_key = col, key
    return best


def repeats_names(rows: list[tuple[int, str]], rules: dict) -> bool:
    """A table whose 'names' repeat (a ranking of a few guild names, a per-boss log) is not one row per member."""
    if len(rows) < int(rules["distinct_check_rows"]):
        return False
    return len({norm(n) for _r, n in rows}) < float(rules["min_distinct_ratio"]) * len(rows)


def _below(tab: dict, row: int, rules: dict) -> list[int]:
    return list(range(row + 1, min(int(tab.get("max_row") or row), row + int(rules["max_rows"])) + 1))


def _occupied(tab: dict, cols: list[int], rows: list[int]) -> list[int]:
    """The rows where any of the given columns has something (a table's own rows, not the blank rest of the tab)."""
    return [r for r in rows if any(_number(_cell(tab, col, r))[1] != "blank" for col in cols)]


def groups_of(tab: dict, row: int, labels: dict[int, str], powers: set[int], rules: dict) -> list[tuple[int, int]] | None:
    """Side-by-side groups (2026-12-01, Hit2 `공명방`): the same power header repeated in one header row, each copy with
    its own name column in the stretch of the row before it (a name header there, else the text column with distinct
    values below it). -> [(name column, power column)] left to right, or None when the row is not that shape."""
    cols = sorted(powers)
    if len(cols) < 2 or len({norm(labels[col]) for col in cols}) != 1:
        return None
    max_col = int(tab.get("max_col") or 0)
    below = _below(tab, row, rules)
    out, start = [], 0
    for col in cols:
        stretch = list(range(start + 1, col))
        named = [c for c in stretch if c in labels and is_name_label(labels[c], rules)]
        if named:
            name_col = named[-1]
        else:
            rows = _occupied(tab, [*stretch, col], below)
            skip = set(range(1, max_col + 1)) - set(stretch)
            name_col = infer_name_col(tab, rows, skip, rules, header=row) if rows else None
        if name_col is None:
            return None
        out.append((name_col, col))
        start = col
    return out


def _power_header(tab: dict, rules: dict) -> tuple[int, int, dict[int, str], list[tuple[int, int]] | None] | None:
    """(row, name column, {col: label}, side-by-side groups or None) of the first top row with a power header and a
    name column (a name header in the row, else the text column with distinct values below it)."""
    for row in range(1, int(rules["header_rows"]) + 1):
        labels = {}
        for col in range(1, int(tab.get("max_col") or 0) + 1):
            text = _label(_cell(tab, col, row))
            if text:
                labels[col] = text
        powers = {col for col, text in labels.items() if is_power_label(text, rules)}
        if not powers:
            continue
        names = sorted(col for col, text in labels.items() if is_name_label(text, rules) and col not in powers)
        # a row of labels: no typed number (so not a data row whose name happens to hold a power word)
        typed_row = any(isinstance(value, (int, float)) and not isinstance(value, bool) for (_c, r), value in tab["inputs"].items() if r == row)
        groups = groups_of(tab, row, labels, powers, rules) if (names or not typed_row) else None
        if groups:
            # the repeated header with a name column before each copy is a table even while its cells are empty
            return row, groups[0][0], labels, groups
        name_col = names[0] if names else None
        if name_col is None:
            # No name header: only a row of labels over a power column that has numbers, with a distinct text column
            # beside it.
            if typed_row:
                continue
            below = _below(tab, row, rules)
            if not any((share := _numeric_share(tab, col, below))[0] and share[0] * 2 >= share[1] for col in powers):
                continue
            name_col = infer_name_col(tab, below, powers, rules, header=row)
        if name_col is not None:
            return row, name_col, labels, None
    return None


def named_rows(tab: dict, row: int, pairs: list[tuple[int, int]], rules: dict) -> list[tuple[int, str, int, int]]:
    """(row, name, name column, power column) of every named row under the header, group by group, left to right."""
    out = []
    for name_col, col in pairs:
        out += [(r, name, name_col, col) for r, name in _name_rows(tab, row, name_col, rules)]
    return out


def column_counts(tab: dict, rows: list[tuple[int, str, int, int]]) -> dict:
    """Counts over the named rows: typed numbers (`literal`), formula cells (`computed`), readable numbers (`values`,
    typed or computed), named rows (`named`) and distinct names. Counts only; no value, no name leaves this."""
    literal = computed = values = 0
    for r, _name, _name_col, col in rows:
        cell = _cell(tab, col, r)
        number = _number(cell)[0] is not None
        values += number
        if cell and cell.get("has_formula"):
            computed += 1
        elif number:
            literal += 1
    return {"literal": literal, "computed": computed, "values": values, "named": len(rows),
            "distinct": len({norm(name) for _r, name, _nc, _c in rows})}


def candidates(prepared: list[dict], rules: dict, rejected: dict | None = None) -> list[dict]:
    """Rule candidates: one per power column of a tab's header row, or one for a row of side-by-side groups (all its
    groups' rows together). Each carries counts over its named rows (`column_counts`)."""
    out = []
    for index, tab in enumerate(prepared, start=1):
        found = _power_header(tab, rules)
        if not found:
            continue
        row, name_col, labels, groups = found
        tables = [groups] if groups else [[(name_col, col)] for col, text in sorted(labels.items())
                                          if col != name_col and is_power_label(text, rules)]
        for pairs in tables:
            rows = named_rows(tab, row, pairs, rules)
            if not rows:
                break  # the same name column for every power column of the row: no names, no table
            if repeats_names([(r, n) for r, n, _nc, _c in rows], rules):
                if rejected is not None:
                    rejected["repeated_names"] = rejected.get("repeated_names", 0) + 1
                break
            cand = {"tab_index": index, "header_row": row, "name_col": pairs[0][0], "col": pairs[0][1], **column_counts(tab, rows)}
            if groups:
                cand["groups"] = [list(pair) for pair in pairs]
            out.append(cand)
    return out


def is_empty(cand: dict, rules: dict) -> bool:
    """A power column whose named rows hold (almost) no numbers: the sheet has the column, the members have not filled
    it. Never read as a power (D94: an operator item, not a quiet gap per row)."""
    return cand.get("values", 0) < float(rules["empty_below_share"]) * max(int(cand.get("named") or 0), 1) or not cand.get("values")


# Route 1: the distribution formula (D94). Positions only; the per-row reference is followed by code.


def _single(ref) -> bool:
    return isinstance(ref, Ref) and ref.c1 == ref.c2 and ref.r1 == ref.r2 and not ref.whole_col and not ref.whole_row


def _terms(node) -> list:
    """The top-level added (or subtracted) parts of a formula; a wrapper call (ROUNDDOWN, IFERROR ...) is opened."""
    if isinstance(node, BinOp) and node.op in ("+", "-"):
        return _terms(node.left) + _terms(node.right)
    if isinstance(node, UnaryOp):
        return _terms(node.expr)
    if isinstance(node, Call) and node.name.upper() in ("ROUNDDOWN", "ROUND", "ROUNDUP", "TRUNC", "INT", "IFERROR") and node.args:
        return _terms(node.args[0])
    return [node]


def _row_refs(node, sheet: str, row: int) -> list[tuple[str, int, int]]:
    """Single-cell references that move with the row (not `$`-fixed rows): the formula's per-member inputs."""
    out = []
    for ref in collect_refs(node):
        if _single(ref) and not ref.abs_r1:
            out.append((ref.sheet or sheet, ref.c1, ref.r1 - row))
    return sorted(set(out))


def _fixed_refs(node, sheet: str, row: int) -> list[tuple[str, int, int]]:
    """Single-cell references that stay put when the formula is filled down: settings such as a weight."""
    out = []
    for ref in collect_refs(node):
        if _single(ref) and (ref.abs_r1 or ref.r1 != row):
            out.append((ref.sheet or sheet, ref.c1, ref.r1))
    return sorted(set(out))


def _numeric_share(tab: dict, col: int, rows: list[int]) -> tuple[int, int]:
    """(numbers, filled) over the given rows of one column."""
    numbers = filled = 0
    for r in rows:
        value, reason = _number(_cell(tab, col, r))
        if reason == "blank":
            continue
        filled += 1
        numbers += value is not None or reason in ("zero", "negative", "not_whole")
    return numbers, filled


def _trace(by_name: dict, sheet: str, col: int, drow: int, rows: list[int], depth: int) -> tuple[str, int, int] | None:
    """Follow a per-row column back to the column people type in: through a derived column whose formula reads exactly
    one other per-row numeric column. A column whose per-row inputs are not numbers (a lookup by name) is the end."""
    tab = by_name.get(sheet)
    if tab is None:
        return None
    at = [r + drow for r in rows]
    numbers, filled = _numeric_share(tab, col, at)
    if filled and numbers * 2 < filled:
        return None  # a text column, not a measure
    anchor = next((tab["work"].get(a1(col, r)) for r in at if a1(col, r) in tab["work"]), None)
    if anchor is None or anchor.get("ast") is None or depth <= 0:
        return sheet, col, drow
    base = anchor["item"]["row"]
    nexts = []
    for ref_sheet, ref_col, ref_drow in _row_refs(anchor["ast"], sheet, base):
        if (ref_sheet, ref_col) == (sheet, col):
            continue
        ref_tab = by_name.get(ref_sheet)
        if ref_tab is None:
            continue
        n, f = _numeric_share(ref_tab, ref_col, [r + drow + ref_drow for r in rows])
        if n and n * 2 >= f:
            nexts.append((ref_sheet, ref_col, drow + ref_drow))
    if len(nexts) != 1:
        return sheet, col, drow
    return _trace(by_name, *nexts[0], rows, depth - 1) or (sheet, col, drow)


def _is_number_cell(tab: dict, col: int, row: int) -> bool:
    """A setting cell holding a number, typed (0.6) or computed (`=1-H4`)."""
    value = (_cell(tab, col, row) or {}).get("cache")
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def formula_candidates(prepared: list[dict], rules: dict) -> list[dict]:
    """Per distribution column: the weight input labelled 전투력, the per-row term it weights, and the typed column
    that term comes from. -> [{tab_index, col, rows, formula_cell, weight_cell, support}] (support = the other
    weighted per-row columns, e.g. participation)."""
    from pipeline.policy import _label_map, label_near

    by_name = {tab["name"]: tab for tab in prepared}
    positions = {tab["name"]: index for index, tab in enumerate(prepared, start=1)}
    label_maps: dict[str, dict] = {}

    def label_of(sheet: str, col: int, row: int) -> str:
        if sheet not in label_maps:
            label_maps[sheet] = _label_map(by_name[sheet])
        return label_near(label_maps[sheet], col, row)

    groups: dict[tuple, dict] = {}
    for tab in prepared:
        sheet = tab["name"]
        for _addr, info in tab["work"].items():
            ast = info.get("ast")
            if ast is None:
                continue
            item = info["item"]
            row = item["row"]
            for term in _terms(ast):
                weights = [w for w in _fixed_refs(term, sheet, row) if w[0] in by_name and _is_number_cell(by_name[w[0]], w[1], w[2])]
                per_row = _row_refs(term, sheet, row)
                if not weights or not per_row:
                    continue
                power_weights = [w for w in weights if is_weight_label(label_of(*w), rules)]
                key = (sheet, item["col"], power_weights[0] if power_weights else None)
                group = groups.setdefault(key, {"rows": set(), "power_terms": {}, "other_terms": set(), "anchor": None})
                group["rows"].add(row)
                if group["anchor"] is None or row < group["anchor"][1]:
                    group["anchor"] = (item["col"], row)
                if power_weights:
                    for ref in per_row:
                        group["power_terms"].setdefault(ref, set()).add(row)
                else:
                    group["other_terms"].update(per_row)
    # Join the power part and the other parts of the same distribution column (each part saw its own weight).
    by_column: dict[tuple, dict] = {}
    for (sheet, col, weight), group in groups.items():
        slot = by_column.setdefault((sheet, col), {"rows": set(), "power_terms": {}, "other_terms": set(), "weight": None, "anchor": None})
        slot["rows"] |= group["rows"]
        slot["other_terms"] |= group["other_terms"]
        if slot["anchor"] is None or group["anchor"][1] < slot["anchor"][1]:
            slot["anchor"] = group["anchor"]
        if weight is not None:
            slot["weight"] = slot["weight"] or weight
            for ref, rows in group["power_terms"].items():
                slot["power_terms"].setdefault(ref, set()).update(rows)
    out = []
    depth = int(rules["formula_max_depth"])
    for (sheet, col), slot in sorted(by_column.items(), key=lambda kv: (positions[kv[0][0]], kv[0][1])):
        if slot["weight"] is None or not slot["power_terms"]:
            continue
        rows = sorted(slot["rows"])
        raws = set()
        for ref_sheet, ref_col, ref_drow in slot["power_terms"]:
            found = _trace(by_name, ref_sheet, ref_col, ref_drow, rows, depth)
            if found:
                raws.add(found)
        if len(raws) != 1:
            continue  # nothing typed behind the power term, or two different columns: not decided here
        raw_sheet, raw_col, raw_drow = raws.pop()
        support = set()
        for ref_sheet, ref_col, ref_drow in slot["other_terms"] - set(slot["power_terms"]):
            if ref_sheet == raw_sheet and ref_drow == raw_drow and ref_col != raw_col:
                found = _trace(by_name, ref_sheet, ref_col, ref_drow, rows, depth)
                if found and found[0] == raw_sheet and found[2] == raw_drow:
                    support.add(found[1])
        out.append({
            "tab_index": positions[raw_sheet],
            "col": raw_col,
            "rows": [r + raw_drow for r in rows],
            "formula_tab_index": positions[sheet],
            "formula_cell": a1(*slot["anchor"]),
            "weight_tab_index": positions[slot["weight"][0]],
            "weight_cell": a1(slot["weight"][1], slot["weight"][2]),
            "support": sorted(support - {raw_col}),
        })
    return out


def _formula_pick(prepared: list[dict], cand: dict, rules: dict) -> dict | None:
    """The table behind a formula candidate: its header row (the label above the first row) and its name column."""
    tab = prepared[cand["tab_index"] - 1]
    first = cand["rows"][0]
    header = None
    for r in range(first - 1, max(0, first - 4), -1):
        if _label(_cell(tab, cand["col"], r)):
            header = r
            break
    skip = {cand["col"], *cand["support"]}
    wanted = set(cand["rows"])
    computed = {info["item"]["col"] for info in tab["work"].values() if info["item"]["row"] in wanted}
    skip |= {col for col in computed if _numeric_share(tab, col, cand["rows"])[0]}  # computed numbers are never names
    name_col = infer_name_col(tab, cand["rows"], skip, rules, header=header)
    if name_col is None:
        return None
    stops = {norm(x) for x in rules["stop_names"]}
    rows = [r for r in cand["rows"] if (t := _text(_cell(tab, name_col, r))) and norm(t) not in stops]
    if not rows:
        return None
    return {
        "tab_index": cand["tab_index"],
        "header_row": header or first - 1,
        "name_col": name_col,
        "col": cand["col"],
        "rows": rows,
        "support": cand["support"],
        "formula": {k: cand[k] for k in ("formula_tab_index", "formula_cell", "weight_tab_index", "weight_cell")},
    }


def choose_by_formula(prepared: list[dict], rules: dict) -> tuple[dict | None, int]:
    """-> (pick or None, how many distribution tables point at a power column). With several (one tab per week), the
    one with the most typed power values; a tie goes to the first in workbook order."""
    picks, seen = [], set()
    for cand in formula_candidates(prepared, rules):
        pick = _formula_pick(prepared, cand, rules)
        if pick and (pick["tab_index"], pick["col"]) not in seen:  # two weighted formulas over one column are one table
            seen.add((pick["tab_index"], pick["col"]))
            picks.append(pick)
    if not picks:
        return None, 0

    def values(pick: dict) -> int:
        tab = prepared[pick["tab_index"] - 1]
        return sum(1 for r in pick["rows"] if _number(_cell(tab, pick["col"], r))[0] is not None)

    best = max(picks, key=lambda p: (values(p), len(p["rows"]), -p["tab_index"]))
    return (best if values(best) else None), len(picks)


def roster_tabs(binding: dict, prepared: list[dict], rules: dict) -> set[int]:
    """Tabs the confirmed binding (or the tab name) places with the roster."""
    positions = {tab["name"]: index for index, tab in enumerate(prepared, start=1)}
    out = set()
    for item in binding.get("items") or []:
        if item.get("slot") == "guild.roster" or item.get("feature") in {"combat_power", "roster"}:
            if item.get("tab") in positions:
                out.add(positions[item["tab"]])
    needles = [norm(x) for x in rules["roster_tab_needles"]]
    for name, index in positions.items():
        if any(n in norm(name) for n in needles):
            out.add(index)
    return out


def choose_by_rules(found: list[dict], roster: set[int], rules: dict | None = None) -> tuple[dict | None, str]:
    """-> (pick or None, how): rule | ambiguous | empty | none. A column with no number never competes with one that
    has numbers; when every candidate is (almost) empty the sheet has the column but not the values: `empty`."""
    if not found:
        return None, "none"
    rules = rules or load_rules()
    numbered = [c for c in found if not is_empty(c, rules)]
    if not numbered:
        return None, "empty"
    typed = [c for c in numbered if c["literal"] > 0 and c["literal"] >= c["computed"]]
    pool = typed or numbered
    if len(pool) == 1:
        return pool[0], "rule"
    on_roster = [c for c in pool if c["tab_index"] in roster]
    if len(on_roster) == 1:
        return on_roster[0], "rule"
    return None, "ambiguous"


def _model_table(tab: dict, rules: dict) -> tuple[int, int, dict[int, str]] | None:
    """The header row the model sees for a tab: the first row with a name header, else a power header row whose name
    column is inferred (a row of side-by-side groups whose name headers are not known labels)."""
    found = header_row(tab, rules)
    if found:
        return found
    power = _power_header(tab, rules)
    return power[:3] if power else None


def _header_pairs(tab: dict, row: int, name_col: int, labels: dict[int, str], text: str, rules: dict) -> tuple[list[tuple[int, int]] | None, str]:
    """The (name column, column) pairs a header text stands for in a header row: its one column with the row's name
    column, or, when it repeats, the side-by-side groups. -> (pairs, '') or (None, reason)."""
    cols = sorted(col for col, label in labels.items() if label == text and col != name_col)
    if not cols:
        return None, "unknown_header"
    if len(cols) == 1:
        return [(name_col, cols[0])], ""
    groups = groups_of(tab, row, labels, set(cols), rules)
    return (groups, "") if groups else (None, "repeated_header")


def model_payload(prepared: list[dict], rules: dict, only: set[int] | None = None) -> tuple[list[dict], dict]:
    """Items for the model: tab name and the header row of each tab with a name column (D86), and per header its
    header cells and how many named rows hold a number there, so an empty column is not picked. No cell value, no data
    row, no name. -> (items, id -> (tab_index, header_row, name_col, {col: label}))."""
    items, ids = [], {}
    for index, tab in enumerate(prepared, start=1):
        if only is not None and index not in only:
            continue
        if len(items) >= MAX_TABS:
            break
        found = _model_table(tab, rules)
        if not found:
            continue
        row, name_col, labels = found
        name_text = norm(labels.get(name_col))
        heads = []
        for _col, text in sorted(labels.items()):
            if text not in heads and norm(text) != name_text and not is_name_label(text, rules):
                heads.append(text)
        heads = heads[:MAX_HEADERS]
        if not heads:
            continue
        columns, named = [], set()
        for text in heads:
            pairs, _why = _header_pairs(tab, row, name_col, labels, text, rules)
            pairs = pairs or [(name_col, col) for col, label in sorted(labels.items()) if label == text][:1]
            rows = named_rows(tab, row, pairs, rules)
            named |= {(r, nc) for r, _n, nc, _c in rows}
            columns.append({"header": text, "header_cells": [a1(col, row) for _nc, col in pairs],
                            "numbers": column_counts(tab, rows)["values"], "name_rows": len(rows)})
        item_id = f"t{index:03d}"
        items.append({"id": item_id, "tab_ref": f"T{index}", "tab": tab["name"], "header": labels[name_col], "headers": heads,
                      "columns": columns})
        ids[item_id] = (index, row, name_col, labels)
    return items, ids


def prompt_for(items: list[dict]) -> tuple[str, str]:
    """(prompt, cache key) for the model step: the unit's context header and the items as JSON."""
    from product.service.triage_model import PROMPT_SEPARATOR, _context_mod

    text, digest = _context_mod().render_context(NODE, APPLICATION, WORK_UNIT)
    body = json.dumps(items, ensure_ascii=False, indent=2, sort_keys=True)
    key = hashlib.sha256((digest + json.dumps(items, ensure_ascii=False, sort_keys=True)).encode("utf-8")).hexdigest()
    return f"{text.rstrip()}\n{PROMPT_SEPARATOR}\n{body}\n", key


def check_pointer(prepared: list[dict], ids: dict, row: dict, rules: dict) -> tuple[dict | None, str]:
    """A model pointer -> (pick, '') or (None, reason). Reasons: unknown_id, unknown_header, repeated_header (a repeated
    header that is not side-by-side groups), no_rows, few_numbers (fewer than half the named rows hold a number)."""
    if row.get("id") not in ids:
        return None, "unknown_id"
    index, header, name_col, labels = ids[row["id"]]
    tab = prepared[index - 1]
    pairs, why = _header_pairs(tab, header, name_col, labels, row.get("column_header"), rules)
    if not pairs:
        return None, why
    rows = named_rows(tab, header, pairs, rules)
    if not rows:
        return None, "no_rows"
    if column_counts(tab, rows)["values"] * 2 < len(rows):
        return None, "few_numbers"
    pick = {"tab_index": index, "header_row": header, "name_col": pairs[0][0], "col": pairs[0][1]}
    if len(pairs) > 1:
        pick["groups"] = [list(pair) for pair in pairs]
    return pick, ""


def ask_model(state, prepared: list[dict], rules: dict, only: set[int] | None, cost: dict) -> tuple[dict | None, dict, list[tuple[str, str, int]], dict]:
    """-> (candidate or None, cost, issue codes, what happened: {asked, answered, rejected: {reason: n}, failed}).
    Only headers and counts go out; the pointer is checked against the cells, and each rejected pointer is counted by
    its reason (issue `model_rejected`, code `power_column:<reason>`)."""
    from pipeline.models import CLIENT_OVERRIDE, UsageMeter, build_runner, jsonl_sink

    from product.service.triage_model import ModelTriageError, parse_model_stdout

    mode = state.get("model") or "none"
    items, ids = model_payload(prepared, rules, only)
    if mode == "none" or not items:
        return None, cost, [], {}
    prompt, key = prompt_for(items)
    cache_path = Path(state["model_cache_dir"]) / "power-column" / f"{key}.json"
    meter = UsageMeter()
    codes: list[tuple[str, str, int]] = []
    info: dict = {"asked": len(items)}
    answer = None
    if cache_path.is_file():
        answer = json.loads(cache_path.read_text(encoding="utf-8")).get("items") or []
    elif mode != "cache":
        sink = jsonl_sink(Path(state["work_dir"]) / state["guild"] / "model_usage.jsonl")
        runner = build_runner(mode, schema(), meter=meter, sink=sink, client=CLIENT_OVERRIDE["client"], profile_name=state.get("model_profile"))
        errors = []
        for _attempt in range(MAX_ATTEMPTS):
            try:
                answer, _meta = parse_model_stdout(runner(prompt))
                break
            except ModelTriageError as exc:
                errors.append(exc.code)
                if exc.code == "prompt_guard":
                    break
        if answer is None:
            failed = errors[-1] if errors else "runner"
            codes.append(("model_failed", f"power_column:{failed}", 1))
            info["failed"] = failed
        else:
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            cache_path.write_text(json.dumps({"hash": key, "items": answer}, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    else:
        info["failed"] = "cache_miss"
    picks, rejected = [], {}
    for row in answer or []:
        if not isinstance(row, dict) or row.get("column_header") is None:
            continue
        pick, why = check_pointer(prepared, ids, row, rules)
        if pick is None:
            rejected[why] = rejected.get(why, 0) + 1
        else:
            picks.append(pick)
    if answer is not None:
        info["answered"] = len(picks) + sum(rejected.values())
    if len(picks) > 1:
        rejected["several_picks"] = len(picks)
    for why, count in sorted(rejected.items()):
        codes.append(("model_rejected", f"power_column:{why}", count))
    if rejected:
        info["rejected"] = dict(sorted(rejected.items()))
    return (picks[0] if len(picks) == 1 else None), meter.merge_into(cost), codes, info


def _letters(col: int) -> str:
    return "".join(ch for ch in a1(col, 1) if ch.isalpha())


def _pairs(pick: dict) -> list[tuple[int, int]]:
    return [tuple(pair) for pair in pick.get("groups") or [(pick["name_col"], pick["col"])]]


def read_column(prepared: list[dict], pick: dict, rules: dict) -> dict:
    tab = prepared[pick["tab_index"] - 1]
    pairs = _pairs(pick)
    rows = []
    if pick.get("rows"):
        named = [(r, _text(_cell(tab, pick["name_col"], r)), pick["name_col"], pick["col"]) for r in pick["rows"]]
    else:
        named = named_rows(tab, pick["header_row"], pairs, rules)
    for r, name, name_col, col in named:
        value, reason = _number(_cell(tab, col, r))
        row = {"name": name, "cell": a1(col, r), "value": value, "reason": reason}
        if len(pairs) > 1:
            row["name_cell"] = a1(name_col, r)
        if pick.get("support"):
            # the other weighted per-row inputs of the same table (participation): whether the row takes part at all
            row["support"] = any(_number(_cell(tab, c, r))[1] in (None, "zero") for c in pick["support"])
        rows.append(row)
    header = _label(_cell(tab, pick["col"], pick["header_row"])) or ""
    doc = {
        "tab_index": pick["tab_index"],
        "tab": tab["name"],
        "header": header,
        "header_cell": a1(pick["col"], pick["header_row"]),
        "column": _letters(pick["col"]),
        "name_column": _letters(pick["name_col"]),
        "rows": rows,
    }
    if len(pairs) > 1:
        doc["groups"] = [{"column": _letters(col), "name_column": _letters(nc), "header_cell": a1(col, pick["header_row"])} for nc, col in pairs]
    if pick.get("support"):
        doc["support_columns"] = [_letters(col) for col in pick["support"]]
    if pick.get("formula"):
        doc["formula"] = dict(pick["formula"])
    return doc


def empty_place(prepared: list[dict], cand: dict) -> dict:
    """Where the empty power column is: the header text and cells, for the operator item (no value, no name)."""
    tab = prepared[cand["tab_index"] - 1]
    pairs = _pairs(cand)
    return {
        "tab_index": cand["tab_index"],
        "tab": tab["name"],
        "header": _label(_cell(tab, cand["col"], cand["header_row"])) or "",
        "header_cells": [a1(col, cand["header_row"]) for _nc, col in pairs],
        "columns": [_letters(col) for _nc, col in pairs],
        "name_columns": [_letters(nc) for nc, _col in pairs],
        "rows": int(cand.get("named") or 0),
        "values": int(cand.get("values") or 0),
    }


def decide(state, binding: dict, prepared: list[dict], cost: dict, rules: dict) -> dict:
    """Every route in order -> {pick, how, found, tables, rejected, empties, codes, cost, model}. `propose` and
    `explain` both read this, so the supervisor's printout is the decision the run makes."""
    codes: list[tuple[str, str, int]] = []
    rejected: dict[str, int] = {}
    model: dict = {}
    pick, tables = choose_by_formula(prepared, rules)
    how = "formula" if pick else "none"
    found: list[dict] = []
    empties: list[dict] = []
    if pick is None:
        found = candidates(prepared, rules, rejected)
        roster = roster_tabs(binding, prepared, rules)
        pick, how = choose_by_rules(found, roster, rules)
        if how == "empty":
            # the column is there and empty; roster tabs first, then workbook order
            empties = sorted(found, key=lambda c: (c["tab_index"] not in roster, c["tab_index"], c["col"]))
    if pick is None:
        # The model sees tabs where a person would look: the rule candidates' tabs, else roster tabs, else every tab
        # with a name header (a guild sheet always has a power column, D94). An empty column does not stop it: a
        # header no rule knows may hold the numbers.
        only = ({c["tab_index"] for c in found} if found else roster) or None
        model_pick, cost, codes, model = ask_model(state, prepared, rules, only, cost)
        if model_pick:
            pick, how, empties = model_pick, "model", []
    return {"pick": pick, "how": how, "found": found, "tables": tables, "rejected": rejected, "empties": empties,
            "codes": codes, "cost": cost, "model": model}


def propose(state, binding: dict, prepared: list[dict], cost: dict, rules: dict | None = None) -> tuple[dict, dict, list[tuple[str, str, int]]]:
    """-> (document with rows, cost, issue codes). The document's `status` is found | empty | ambiguous | none."""
    rules = rules or load_rules()
    got = decide(state, binding, prepared, cost, rules)
    pick, how = got["pick"], got["how"]
    doc = {"kind": KIND, "schema_version": VERSION, "feature": FEATURE, "status": "found" if pick else how, "source": how if pick else ""}
    if got["tables"] > 1:
        doc["formula_tables"] = got["tables"]
    if got["rejected"]:
        doc["rejected"] = got["rejected"]
    if got["model"]:
        doc["model"] = got["model"]
    if pick:
        doc.update(read_column(prepared, pick, rules))
    elif got["empties"]:
        doc["empty"] = [empty_place(prepared, cand) for cand in got["empties"]]
    return doc, got["cost"], got["codes"]


def summary(doc: dict) -> dict:
    """Counts and positions only (no tab name, no header text, no names, no values): for run.json and the job row."""
    rows = doc.get("rows") or []
    out = {"status": doc["status"], "source": doc.get("source") or ""}
    if doc["status"] == "found":
        out.update({
            "tab_index": doc["tab_index"],
            "column": doc["column"],
            "header_cell": doc["header_cell"],
            "rows": len(rows),
            "values": sum(1 for r in rows if r["value"] is not None),
            "gaps": sum(1 for r in rows if r["value"] is None),
        })
        if doc.get("groups"):
            out["columns"] = [g["column"] for g in doc["groups"]]
        if doc.get("formula"):
            out["formula_cell"] = doc["formula"]["formula_cell"]
            out["weight_cell"] = doc["formula"]["weight_cell"]
        if doc.get("formula_tables"):
            out["formula_tables"] = doc["formula_tables"]
    if doc.get("empty"):
        out["empty"] = [{k: place[k] for k in ("tab_index", "header_cells", "rows", "values")} for place in doc["empty"]]
    if doc.get("rejected"):
        out["rejected"] = dict(doc["rejected"])
    if doc.get("model"):
        out["model"] = json.loads(json.dumps(doc["model"]))
    return out


def plan_entry(doc: dict) -> dict:
    """The service plan's feature input line: combat power comes from this column (D91: the confirmed feature)."""
    return {"feature": FEATURE, "kind": "column", **summary(doc)}


def issue_place(doc: dict) -> tuple[int | None, list[str], dict]:
    """(tab index, header cells, guide words) of an empty power column for the `power_unresolved` row (code `empty`)
    and its operator prompt. The header text and tab name go only to the operator guide, never to the issue row."""
    places = doc.get("empty") or []
    if not places:
        return None, [], {}
    first = places[0]
    same = [p for p in places if p["tab_index"] == first["tab_index"]]
    cells = [cell for p in same for cell in p["header_cells"]]
    words = {"header": first["header"], "rows": sum(p["rows"] for p in same), "values": sum(p["values"] for p in same)}
    return first["tab_index"], cells, words


def store_payload(doc: dict) -> dict | None:
    """What `ingest_job_store_power` (046; 054 for side-by-side groups: `columns`) takes. None when no column was
    found."""
    if doc.get("status") != "found":
        return None
    out = {
        "tab": doc["tab"],
        "column": doc["column"],
        "header": doc["header"],
        "rows": [{"name": r["name"], "cell": r["cell"], "value": r["value"], "reason": r["reason"]} for r in doc["rows"]],
    }
    if doc.get("groups"):
        out["columns"] = [g["column"] for g in doc["groups"]]
    return out


# ---------------------------------------------------------------- explain (structure only, for a supervisor)


def explain(prepared: list[dict], rules: dict | None = None, binding: dict | None = None) -> dict:
    """The structure behind the decision, positions and counts only (plus header text, D86): per tab with a power
    header its header cells, header text, name columns, side-by-side groups, named rows, numbers and distinct names;
    the formula route's table count; and the decision (model none). Never a cell value, never a name."""
    rules = rules or load_rules()
    tabs = []
    for index, tab in enumerate(prepared, start=1):
        entry = {"tab_index": index, "size": [int(tab.get("max_row") or 0), int(tab.get("max_col") or 0)]}
        found = _power_header(tab, rules)
        if found:
            row, name_col, labels, groups = found
            pairs_list = [groups] if groups else [[(name_col, col)] for col, text in sorted(labels.items())
                                                  if col != name_col and is_power_label(text, rules)]
            entry["header_row"] = row
            entry["tables"] = []
            for pairs in pairs_list:
                rows = named_rows(tab, row, pairs, rules)
                counts = column_counts(tab, rows)
                entry["tables"].append({
                    "header": labels.get(pairs[0][1], ""),
                    "header_cells": [a1(col, row) for _nc, col in pairs],
                    "name_columns": [_letters(nc) for nc, _c in pairs],
                    "groups": len(pairs),
                    **counts,
                    "repeated_names": repeats_names([(r, n) for r, n, _nc, _c in rows], rules),
                    "empty": is_empty(counts, rules),
                })
        else:
            other = header_row(tab, rules)
            if other:
                entry["name_header_row"] = other[0]
                entry["power_headers"] = 0
        if len(entry) > 2:
            tabs.append(entry)
    got = decide({"model": "none"}, binding or {}, prepared, {}, rules)
    pick = got["pick"]
    decision = {"status": "found" if pick else got["how"], "source": got["how"] if pick else "", "formula_tables": got["tables"]}
    if pick:
        decision.update({"tab_index": pick["tab_index"], "header_cells": [a1(col, pick["header_row"]) for _nc, col in _pairs(pick)],
                         "name_columns": [_letters(nc) for nc, _c in _pairs(pick)]})
    if got["empties"]:
        decision["empty"] = [{"tab_index": c["tab_index"], "header_cells": [a1(col, c["header_row"]) for _nc, col in _pairs(c)]} for c in got["empties"]]
    if got["rejected"]:
        decision["rejected"] = got["rejected"]
    return {"tabs": len(prepared), "power_tabs": tabs, "decision": decision}


def render_explain(doc: dict) -> str:
    lines = [f"tabs {doc['tabs']}"]
    for tab in doc["power_tabs"]:
        size = "x".join(str(n) for n in tab["size"])
        if "tables" not in tab:
            lines.append(f"T{tab['tab_index']} ({size}) name header row {tab['name_header_row']}, no power header")
            continue
        lines.append(f"T{tab['tab_index']} ({size}) header row {tab['header_row']}")
        for t in tab["tables"]:
            flags = [w for w, on in (("groups", t["groups"] > 1), ("EMPTY", t["empty"]), ("REPEATED-NAMES", t["repeated_names"])) if on]
            lines.append(
                f"  {','.join(t['header_cells'])} '{t['header']}' names {','.join(t['name_columns'])}: rows {t['named']}"
                f" numbers {t['values']} (typed {t['literal']}, formula {t['computed']}) distinct names {t['distinct']}"
                + (f" [{' '.join(flags)}]" if flags else ""))
    d = doc["decision"]
    tail = f"decision {d['status']}" + (f" via {d['source']}" if d.get("source") else "")
    if d.get("tab_index"):
        tail += f" T{d['tab_index']} {','.join(d['header_cells'])} names {','.join(d['name_columns'])}"
    for place in d.get("empty") or []:
        tail += f" | empty at T{place['tab_index']} {','.join(place['header_cells'])}"
    tail += f" | formula tables {d['formula_tables']}"
    if d.get("rejected"):
        tail += f" | rejected {d['rejected']}"
    lines.append(tail)
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Structure-only explanation of the power column decision (no values, no names).")
    parser.add_argument("--explain", required=True, metavar="XLSX", help="workbook to explain")
    parser.add_argument("--json", action="store_true", help="print JSON instead of lines")
    args = parser.parse_args(argv)
    from product.service.formula.workbook import load_prepared

    doc = explain(load_prepared(Path(args.explain))[1])
    print(json.dumps(doc, ensure_ascii=False, indent=2) if args.json else render_explain(doc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
