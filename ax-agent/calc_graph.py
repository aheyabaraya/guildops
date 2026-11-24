"""Classify workbook tabs by calculation role.

The shipped entry is `python3 ax-agent/calc_graph.py` with JSON tabs on stdin.
Reads ax-agent/intake_rules.json. Output status stays proposed. Amount effect stays none.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

RULES_PATH = Path(__file__).resolve().with_name("intake_rules.json")

RESULT_RATIO = 0.2
FLAG_ORDER = ["external_ref", "indirect", "name_conflict"]
NUMERIC_RE = re.compile(r"^-?\d+(\.\d+)?$")
INDIRECT_RE = re.compile(r"\bINDIRECT\s*\(", re.IGNORECASE)
EXTERNAL_RE = re.compile(r"\[[^\]]+\]")
QUOTED_REF_RE = re.compile(r"'((?:[^']|'')+)'!")
UNQUOTED_REF_RE = re.compile(r"(?:^|[^A-Za-z0-9_가-힣])([A-Za-z0-9_가-힣]+)!")


def load_rules(path: Path | None = None) -> dict:
    return json.loads((path or RULES_PATH).read_text(encoding="utf-8"))


def _cell_of(raw) -> dict:
    if raw is None or not isinstance(raw, dict):
        return {"v": None if raw is None or raw == "" else raw, "f": None}
    formula = raw.get("f")
    f = None if formula is None or formula == "" else str(formula)
    value = raw.get("v", None)
    return {"v": value, "f": f}


def _is_numeric(value) -> bool:
    if value is None or value == "":
        return False
    if isinstance(value, bool):
        return False
    if isinstance(value, (int, float)):
        return value == value  # not NaN
    text = str(value).replace(",", "").strip()
    if not text:
        return False
    return bool(NUMERIC_RE.match(text))


def _match_needles(name: str, needles) -> str | None:
    hay = (name or "").strip().lower()
    for needle in needles or []:
        token = str(needle)
        if token and token.lower() in hay:
            return token
    return None


def _match_calc_group(name: str, rules: dict) -> dict:
    for group in rules.get("calc_groups") or []:
        needle = _match_needles(name, group.get("any"))
        if needle:
            return {"group": group, "needle": needle}
    return {"group": None, "needle": None}


def _formula_text(raw) -> str:
    if raw is None or raw == "":
        return ""
    text = str(raw)
    if text.startswith("="):
        text = text[1:]
    return text


def _strip_indirect_calls(text: str) -> str:
    out = text
    while True:
        match = INDIRECT_RE.search(out)
        if not match:
            break
        start = match.start()
        open_at = match.end() - 1
        depth = 1
        i = open_at + 1
        while i < len(out) and depth > 0:
            ch = out[i]
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
            i += 1
        out = f"{out[:start]} {out[i:]}"
    return out


def extract_formula_refs(formula, tab_names, self_name: str = "") -> dict:
    existing = set(tab_names or [])
    flags: list[str] = []
    refs: list[str] = []
    text = _formula_text(formula)
    if not text:
        return {"refs": refs, "flags": flags}
    if INDIRECT_RE.search(text):
        flags.append("indirect")
    if EXTERNAL_RE.search(text):
        flags.append("external_ref")
    rest = _strip_indirect_calls(text)
    rest = re.sub(r"'(?:\[[^\]]+\][^']*)'", " ", rest)
    rest = re.sub(r"\[[^\]]+\][A-Za-z0-9_가-힣]*", " ", rest)
    quoted: list[str] = []

    def _quoted(match: re.Match) -> str:
        quoted.append(match.group(1).replace("''", "'"))
        return " "

    rest = QUOTED_REF_RE.sub(_quoted, rest)
    unquoted = [match.group(1) for match in UNQUOTED_REF_RE.finditer(rest)]
    for name in [*quoted, *unquoted]:
        if not name or name == self_name:
            continue
        if name in existing and name not in refs:
            refs.append(name)
    return {"refs": refs, "flags": flags}


def _count_cells(rows) -> dict:
    formula_cells = 0
    literal_cells = 0
    numeric_cells = 0
    for row in rows or []:
        for raw in row or []:
            cell = _cell_of(raw)
            has_formula = bool(cell["f"])
            has_value = cell["v"] is not None and str(cell["v"]) != ""
            if has_formula:
                formula_cells += 1
            elif has_value:
                literal_cells += 1
            if has_value and _is_numeric(cell["v"]):
                numeric_cells += 1
    return {
        "formula_cells": formula_cells,
        "literal_cells": literal_cells,
        "numeric_cells": numeric_cells,
    }


def _merge_flags(items) -> list[str]:
    seen = set(items or [])
    return [name for name in FLAG_ORDER if name in seen]


def _in_workbook_order(names, order) -> list[str]:
    wanted = set(names or [])
    return [name for name in order if name in wanted]


def _formula_ratio(formula_cells: int, nonempty: int) -> str:
    if not nonempty:
        return "0.00"
    return f"{formula_cells / nonempty:.2f}"


def _structure_stats(tab: dict | None) -> dict:
    row = tab or {}
    try:
        formula_cells = int(row.get("formula_cells") or 0)
    except (TypeError, ValueError):
        formula_cells = 0
    try:
        literal_cells = int(row.get("literal_cells") or 0)
    except (TypeError, ValueError):
        literal_cells = 0
    try:
        numeric_cells = int(row.get("numeric_cells") or 0)
    except (TypeError, ValueError):
        numeric_cells = 0
    return {
        "formula_cells": formula_cells,
        "literal_cells": literal_cells,
        "numeric_cells": numeric_cells,
        "flags": list(row.get("flags") or []),
    }


def _decide_role(name, stats, feeds, fed_by, rules, workbook_has_formulas) -> dict:
    matched = _match_calc_group(name, rules)
    group = matched["group"]
    keyword = matched["needle"]
    flags = list(stats.get("flags") or [])

    if group:
        calc_role = group.get("role")
        area = group.get("area")
        bank_tab = group.get("bank_tab")
        if group.get("area") == "memo" and feeds:
            calc_role = "input"
            flags.append("name_conflict")
    elif feeds:
        calc_role = "input"
        area = "guild"
        bank_tab = None
    elif (
        stats["numeric_cells"] > 0 and stats["formula_cells"] / stats["numeric_cells"] >= RESULT_RATIO
    ) or fed_by:
        calc_role = "result"
        area = "bank"
        bank_tab = "checks"
    elif not workbook_has_formulas:
        calc_role = "none"
        area = "unplaced"
        bank_tab = None
    else:
        calc_role = "none"
        area = "source"
        bank_tab = None

    nonempty = stats["formula_cells"] + stats["literal_cells"]
    evidence: list[str] = []
    for feeder in feeds:
        evidence.append(f"referenced_by:{feeder}")
    evidence.append(f"formula_ratio:{_formula_ratio(stats['formula_cells'], nonempty)}")
    if keyword:
        evidence.append(f"name:{keyword}")
    return {
        "tab": name,
        "calc_role": calc_role,
        "area": area,
        "bank_tab": bank_tab,
        "feeds": feeds,
        "fed_by": fed_by,
        "formula_cells": stats["formula_cells"],
        "literal_cells": stats["literal_cells"],
        "evidence": evidence,
        "flags": _merge_flags(flags),
        "status": "proposed",
        "amount_effect": "none",
    }


def build_calc_graph(tabs: list | None) -> dict:
    listing = list(tabs or [])
    names = [(tab or {}).get("name") or "" for tab in listing]
    per_tab: dict = {}
    edges: list[dict] = []
    seen_edge: set[str] = set()
    for tab in listing:
        name = (tab or {}).get("name") or ""
        counts = _count_cells((tab or {}).get("rows") or [])
        refs: list[str] = []
        flags: list[str] = []
        for row in (tab or {}).get("rows") or []:
            for raw in row or []:
                cell = _cell_of(raw)
                if not cell["f"]:
                    continue
                found = extract_formula_refs(cell["f"], names, name)
                for flag in found["flags"]:
                    if flag not in flags:
                        flags.append(flag)
                for ref in found["refs"]:
                    if ref not in refs:
                        refs.append(ref)
        per_tab[name] = {
            "formula_cells": counts["formula_cells"],
            "literal_cells": counts["literal_cells"],
            "numeric_cells": counts["numeric_cells"],
            "refs": refs,
            "flags": _merge_flags(flags),
        }
        for to in _in_workbook_order(refs, names):
            key = f"{name}\0{to}"
            if key in seen_edge:
                continue
            seen_edge.add(key)
            edges.append({"from": name, "to": to})
    return {"edges": edges, "perTab": per_tab}


def classify_from_structure(structure: dict | None, rules: dict | None = None) -> list[dict]:
    payload = structure or {}
    table = rules or load_rules()
    listing = list(payload.get("tabs") or [])
    names = [(tab or {}).get("name") or "" for tab in listing]
    feeds_of = {name: [] for name in names}
    fed_by_of = {name: [] for name in names}
    for edge in payload.get("edges") or []:
        target = edge.get("to")
        source = edge.get("from")
        feeds_of.setdefault(target, [])
        fed_by_of.setdefault(source, [])
        if source not in feeds_of[target]:
            feeds_of[target].append(source)
        if target not in fed_by_of[source]:
            fed_by_of[source].append(target)
    workbook_has_formulas = any(_structure_stats(tab)["formula_cells"] > 0 for tab in listing)
    out: list[dict] = []
    for tab in listing:
        name = (tab or {}).get("name") or ""
        stats = _structure_stats(tab)
        feeds = _in_workbook_order(feeds_of.get(name) or [], names)
        fed_by = _in_workbook_order(fed_by_of.get(name) or [], names)
        out.append(_decide_role(name, stats, feeds, fed_by, table, workbook_has_formulas))
    return out


def classify_calc_roles(tabs: list | None, rules: dict | None = None) -> list[dict]:
    listing = list(tabs or [])
    table = rules or load_rules()
    graph = build_calc_graph(listing)
    structure_tabs = []
    for tab in listing:
        name = (tab or {}).get("name") or ""
        stats = graph["perTab"].get(name) or {
            "formula_cells": 0,
            "literal_cells": 0,
            "numeric_cells": 0,
            "flags": [],
        }
        structure_tabs.append(
            {
                "name": name,
                "formula_cells": stats["formula_cells"],
                "literal_cells": stats["literal_cells"],
                "numeric_cells": stats["numeric_cells"],
                "flags": stats["flags"],
            }
        )
    return classify_from_structure({"tabs": structure_tabs, "edges": graph["edges"]}, table)


def main(argv: list[str] | None = None) -> int:
    del argv
    raw = sys.stdin.read()
    payload = json.loads(raw) if raw.strip() else []
    if isinstance(payload, dict):
        rules = payload.get("rules")
        if "edges" in payload:
            result = classify_from_structure(payload, rules)
        else:
            result = classify_calc_roles(payload.get("tabs") or [], rules)
    else:
        result = classify_calc_roles(payload)
    sys.stdout.write(json.dumps(result, ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
