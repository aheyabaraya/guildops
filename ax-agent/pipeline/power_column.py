"""The members' combat power column of a confirmed sheet (H1, 2026-11-30; work unit `power_column`, node implement).

A guild workbook keeps each member's equipment score (장비 점수, 장비점수, 전투력, CP ...) on the member tab, and that
number is the member's combat power. This finds the column and reads it, so the service gets the power from the sheet
(a screenshot stays a second way in).

How the column is decided, game-free:
1. Rules (`ax-agent/power_column_rules.json`): a header row (first rows of a tab) with a name header (닉네임, 캐릭터 ...)
   and a power header in the same row. A column the sheet itself computes (mostly formula cells, e.g. a lookup that
   copies the roster) loses to one people type in. When one column is left, or one on a roster tab, it is the column.
2. Otherwise, with a model on, the model gets only tab names and the header row of each tab that has a name column
   (D86: no cell value, no data row) and may point at one header. Code checks the pointer (a header it was given, in a
   column that has numbers for the named rows); a pointer that fails is dropped and counted.
3. Otherwise nothing is stored and the summary says `ambiguous` (or `none` when no tab has such a column).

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

from product.service.formula.values import a1

ROOT = Path(__file__).resolve().parents[2]
RULES_PATH = ROOT / "ax-agent" / "power_column_rules.json"
SCHEMA_PATH = ROOT / "ax-agent" / "model-output" / "power_column.schema.json"
NODE = "implement"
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


def is_power_label(text, rules: dict) -> bool:
    value = norm(text)
    if not value or any(norm(x) in value for x in rules["power_excludes"]):
        return False
    if any(norm(x) in value for x in rules["power_labels"]):
        return True
    return any(token in rules["power_tokens"] for token in _tokens(text))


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


def candidates(prepared: list[dict], rules: dict) -> list[dict]:
    out = []
    for index, tab in enumerate(prepared, start=1):
        found = header_row(tab, rules)
        if not found:
            continue
        row, name_col, labels = found
        rows = _name_rows(tab, row, name_col, rules)
        if not rows:
            continue
        for col, text in sorted(labels.items()):
            if col == name_col or not is_power_label(text, rules):
                continue
            literal = sum(1 for r, _n in rows if (c := _cell(tab, col, r)) and not c.get("has_formula") and _number(c)[0] is not None)
            formula = sum(1 for r, _n in rows if (c := _cell(tab, col, r)) and c.get("has_formula"))
            out.append({"tab_index": index, "header_row": row, "name_col": name_col, "col": col, "literal": literal, "formula": formula})
    return out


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


def read_column(prepared: list[dict], pick: dict, rules: dict) -> dict:
    tab = prepared[pick["tab_index"] - 1]
    rows = []
    for r, name in _name_rows(tab, pick["header_row"], pick["name_col"], rules):
        value, reason = _number(_cell(tab, pick["col"], r))
        rows.append({"name": name, "cell": a1(pick["col"], r), "value": value, "reason": reason})
    header = _label(_cell(tab, pick["col"], pick["header_row"])) or ""
    column = "".join(ch for ch in a1(pick["col"], 1) if ch.isalpha())
    return {
        "tab_index": pick["tab_index"],
        "tab": tab["name"],
        "header": header,
        "header_cell": a1(pick["col"], pick["header_row"]),
        "column": column,
        "name_column": "".join(ch for ch in a1(pick["name_col"], 1) if ch.isalpha()),
        "rows": rows,
    }


def propose(state, binding: dict, prepared: list[dict], cost: dict, rules: dict | None = None) -> tuple[dict, dict, list[tuple[str, str, int]]]:
    """-> (document with rows, cost, issue codes). The document's `status` is found | none | ambiguous."""
    rules = rules or load_rules()
    found = candidates(prepared, rules)
    roster = roster_tabs(binding, prepared, rules)
    pick, how = choose_by_rules(found, roster)
    codes: list[tuple[str, str, int]] = []
    if pick is None:
        # The model only sees tabs where a person would look: the rule candidates' tabs, else roster tabs.
        only = {c["tab_index"] for c in found} if found else roster
        if only:
            pick, cost, codes = ask_model(state, prepared, rules, only, cost)
            how = "model" if pick else how
    doc = {"kind": KIND, "schema_version": VERSION, "feature": FEATURE, "status": "found" if pick else how, "source": how if pick else ""}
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
