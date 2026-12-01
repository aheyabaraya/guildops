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
   A column the sheet itself computes loses to one people type in. When one column is left, or one on a roster tab, it
   is the column. `source: rule`.
3. Otherwise, with a model on, the model gets only tab names and the header row of each tab that has a name column
   (D86: no cell value, no data row) and may point at one header. Code checks the pointer (a header it was given, in a
   column that has numbers for the named rows); a pointer that fails is dropped and counted. `source: model`.
4. Otherwise nothing is stored and the summary says `ambiguous` (or `none` when no tab has such a column).

Values are read by this code from the cells, never by a model. A blank, 0, text, negative or fractional cell is kept
as a row with a reason, never turned into 0. The rows (names, values) go only to the local run folder
(`combat_power.json`) and, after the job is confirmed, to the guild's DB through `ingest_job_store_power` (SQL 046).
The run summary and the service plan carry counts and positions only.
"""

from __future__ import annotations

import hashlib
import json
import re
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


def _power_header(tab: dict, rules: dict) -> tuple[int, int, dict[int, str]] | None:
    """(row, name column, {col: label}) of the first top row with a power header and a name column (a name header in
    the row, else the text column with distinct values below it)."""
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
        name_col = names[0] if names else None
        if name_col is None:
            # No name header: only a row of labels (no typed number, so not a data row whose name happens to hold a
            # power word) over a power column that has numbers, with a distinct text column beside it.
            if any(isinstance(value, (int, float)) and not isinstance(value, bool) for (_c, r), value in tab["inputs"].items() if r == row):
                continue
            below = list(range(row + 1, min(int(tab.get("max_row") or row), row + int(rules["max_rows"])) + 1))
            if not any((share := _numeric_share(tab, col, below))[0] and share[0] * 2 >= share[1] for col in powers):
                continue
            name_col = infer_name_col(tab, below, powers, rules, header=row)
        if name_col is not None:
            return row, name_col, labels
    return None


def candidates(prepared: list[dict], rules: dict, rejected: dict | None = None) -> list[dict]:
    out = []
    for index, tab in enumerate(prepared, start=1):
        found = _power_header(tab, rules)
        if not found:
            continue
        row, name_col, labels = found
        rows = _name_rows(tab, row, name_col, rules)
        if not rows:
            continue
        if repeats_names(rows, rules):
            if rejected is not None:
                rejected["repeated_names"] = rejected.get("repeated_names", 0) + 1
            continue
        for col, text in sorted(labels.items()):
            if col == name_col or not is_power_label(text, rules):
                continue
            literal = sum(1 for r, _n in rows if (c := _cell(tab, col, r)) and not c.get("has_formula") and _number(c)[0] is not None)
            formula = sum(1 for r, _n in rows if (c := _cell(tab, col, r)) and c.get("has_formula"))
            out.append({"tab_index": index, "header_row": row, "name_col": name_col, "col": col, "literal": literal, "formula": formula})
    return out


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


def choose_by_rules(found: list[dict], roster: set[int]) -> tuple[dict | None, str]:
    if not found:
        return None, "none"
    typed = [c for c in found if c["literal"] > 0 and c["literal"] >= c["formula"]]
    pool = typed or found
    if len(pool) == 1:
        return pool[0], "rule"
    on_roster = [c for c in pool if c["tab_index"] in roster]
    if len(on_roster) == 1:
        return on_roster[0], "rule"
    return None, "ambiguous"


def model_payload(prepared: list[dict], rules: dict, only: set[int] | None = None) -> tuple[list[dict], dict]:
    """Items for the model: tab name and the header row of each tab with a name column (D86). No cell value, no data
    row, no number from any column. -> (items, id -> (tab_index, header_row, name_col, {label: col}))."""
    items, ids = [], {}
    for index, tab in enumerate(prepared, start=1):
        if only is not None and index not in only:
            continue
        if len(items) >= MAX_TABS:
            break
        found = header_row(tab, rules)
        if not found:
            continue
        row, name_col, labels = found
        heads = [text for col, text in sorted(labels.items()) if col != name_col][:MAX_HEADERS]
        if not heads:
            continue
        item_id = f"t{index:03d}"
        items.append({"id": item_id, "tab_ref": f"T{index}", "tab": tab["name"], "header": labels[name_col], "headers": heads})
        ids[item_id] = (index, row, name_col, {text: col for col, text in labels.items() if col != name_col})
    return items, ids


def prompt_for(items: list[dict]) -> tuple[str, str]:
    """(prompt, cache key) for the model step: the unit's context header and the items as JSON."""
    from product.service.triage_model import PROMPT_SEPARATOR, _context_mod

    text, digest = _context_mod().render_context(NODE, APPLICATION, WORK_UNIT)
    body = json.dumps(items, ensure_ascii=False, indent=2, sort_keys=True)
    key = hashlib.sha256((digest + json.dumps(items, ensure_ascii=False, sort_keys=True)).encode("utf-8")).hexdigest()
    return f"{text.rstrip()}\n{PROMPT_SEPARATOR}\n{body}\n", key


def ask_model(state, prepared: list[dict], rules: dict, only: set[int] | None, cost: dict) -> tuple[dict | None, dict, list[tuple[str, str, int]]]:
    """-> (candidate or None, cost, issue codes). Only headers go out; the pointer is checked against the cells."""
    from pipeline.models import CLIENT_OVERRIDE, UsageMeter, build_runner, jsonl_sink

    from product.service.triage_model import ModelTriageError, parse_model_stdout

    mode = state.get("model") or "none"
    items, ids = model_payload(prepared, rules, only)
    if mode == "none" or not items:
        return None, cost, []
    prompt, key = prompt_for(items)
    cache_path = Path(state["model_cache_dir"]) / "power-column" / f"{key}.json"
    meter = UsageMeter()
    codes: list[tuple[str, str, int]] = []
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
            codes.append(("model_failed", f"power_column:{errors[-1] if errors else 'runner'}", 1))
        else:
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            cache_path.write_text(json.dumps({"hash": key, "items": answer}, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    picks, dropped = [], 0
    for row in answer or []:
        if not isinstance(row, dict) or row.get("column_header") is None:
            continue
        if row.get("id") not in ids:
            dropped += 1
            continue
        index, header, name_col, by_label = ids[row["id"]]
        col = by_label.get(row.get("column_header"))
        tab = prepared[index - 1]
        rows = _name_rows(tab, header, name_col, rules)
        numbers = sum(1 for r, _n in rows if _number(_cell(tab, col, r))[0] is not None) if col else 0
        if not col or not rows or numbers * 2 < len(rows):
            dropped += 1  # not a header it was given, or a column without numbers for the named rows
            continue
        picks.append({"tab_index": index, "header_row": header, "name_col": name_col, "col": col})
    if dropped:
        codes.append(("model_rejected", "power_column", dropped))
    if len(picks) == 1:
        return picks[0], meter.merge_into(cost), codes
    return None, meter.merge_into(cost), codes


def _letters(col: int) -> str:
    return "".join(ch for ch in a1(col, 1) if ch.isalpha())


def read_column(prepared: list[dict], pick: dict, rules: dict) -> dict:
    tab = prepared[pick["tab_index"] - 1]
    rows = []
    if pick.get("rows"):
        named = [(r, _text(_cell(tab, pick["name_col"], r))) for r in pick["rows"]]
    else:
        named = _name_rows(tab, pick["header_row"], pick["name_col"], rules)
    for r, name in named:
        value, reason = _number(_cell(tab, pick["col"], r))
        row = {"name": name, "cell": a1(pick["col"], r), "value": value, "reason": reason}
        if pick.get("support"):
            # the other weighted per-row inputs of the same table (participation): whether the row takes part at all
            row["support"] = any(_number(_cell(tab, col, r))[1] in (None, "zero") for col in pick["support"])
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
    if pick.get("support"):
        doc["support_columns"] = [_letters(col) for col in pick["support"]]
    if pick.get("formula"):
        doc["formula"] = dict(pick["formula"])
    return doc


def propose(state, binding: dict, prepared: list[dict], cost: dict, rules: dict | None = None) -> tuple[dict, dict, list[tuple[str, str, int]]]:
    """-> (document with rows, cost, issue codes). The document's `status` is found | none | ambiguous."""
    rules = rules or load_rules()
    codes: list[tuple[str, str, int]] = []
    rejected: dict[str, int] = {}
    pick, tables = choose_by_formula(prepared, rules)
    how = "formula" if pick else "none"
    found: list[dict] = []
    if pick is None:
        found = candidates(prepared, rules, rejected)
        roster = roster_tabs(binding, prepared, rules)
        pick, how = choose_by_rules(found, roster)
    if pick is None:
        # The model sees tabs where a person would look: the rule candidates' tabs, else roster tabs, else every tab
        # with a name header (a guild sheet always has a power column, D94).
        only = ({c["tab_index"] for c in found} if found else roster) or None
        pick, cost, codes = ask_model(state, prepared, rules, only, cost)
        how = "model" if pick else how
    doc = {"kind": KIND, "schema_version": VERSION, "feature": FEATURE, "status": "found" if pick else how, "source": how if pick else ""}
    if tables > 1:
        doc["formula_tables"] = tables
    if rejected:
        doc["rejected"] = rejected
    if pick:
        doc.update(read_column(prepared, pick, rules))
    return doc, cost, codes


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
        if doc.get("formula"):
            out["formula_cell"] = doc["formula"]["formula_cell"]
            out["weight_cell"] = doc["formula"]["weight_cell"]
        if doc.get("formula_tables"):
            out["formula_tables"] = doc["formula_tables"]
    if doc.get("rejected"):
        out["rejected"] = dict(doc["rejected"])
    return out


def plan_entry(doc: dict) -> dict:
    """The service plan's feature input line: combat power comes from this column (D91: the confirmed feature)."""
    return {"feature": FEATURE, "kind": "column", **summary(doc)}


def store_payload(doc: dict) -> dict | None:
    """What `ingest_job_store_power` (046) takes. None when no column was found."""
    if doc.get("status") != "found":
        return None
    return {
        "tab": doc["tab"],
        "column": doc["column"],
        "header": doc["header"],
        "rows": [{"name": r["name"], "cell": r["cell"], "value": r["value"], "reason": r["reason"]} for r in doc["rows"]],
    }
