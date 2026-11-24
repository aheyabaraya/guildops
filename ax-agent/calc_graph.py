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
BANK_INPUT_ANY = ["내판", "가중", "비율", "가격"]
SOURCE_ANY = ["작업시트"]
FLAG_ORDER = ["external_ref", "indirect", "name_conflict"]
NUMERIC_RE = re.compile(r"^-?\d+(\.\d+)?$")
INDIRECT_RE = re.compile(r"\bINDIRECT\s*\(", re.IGNORECASE)
EXTERNAL_RE = re.compile(r"\[[^\]]+\]")
QUOTED_REF_RE = re.compile(r"'((?:[^']|'')+)'!")
UNQUOTED_REF_RE = re.compile(r"(?:^|[^A-Za-z0-9_가-힣])([A-Za-z0-9_가-힣]+)!")
AMOUNT_HEADER_RE = re.compile(r"금액|액|원|amount|price|가격", re.IGNORECASE)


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


def _numeric_abs(value) -> float:
    return abs(float(str(value).replace(",", "").strip()))


def _match_needles(name: str, needles) -> str | None:
    hay = (name or "").strip().lower()
    for needle in needles or []:
        token = str(needle)
        if token and token.lower() in hay:
            return token
    return None


def _match_old(name: str, rules: dict) -> dict:
    hay = (name or "").strip().lower()
    for rule in rules.get("rules") or []:
        for needle in rule.get("any") or []:
            token = str(needle)
            if token and token.lower() in hay:
                return {"area": rule.get("area") or None, "needle": token}
    return {"area": None, "needle": None}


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


def _has_amount_like_column(rows) -> bool:
    listing = list(rows or [])
    if not listing:
        return False
    width = max((len(row or []) for row in listing), default=0)
    header = listing[0] or []
    for col in range(width):
        title = str(_cell_of(header[col] if col < len(header) else None)["v"] or "")
        if AMOUNT_HEADER_RE.search(title):
            return True
    for col in range(width):
        nums = 0
        large = 0
        for row in listing:
            cell = _cell_of((row or [None] * (col + 1))[col] if col < len(row or []) else None)
            if cell["f"] or not _is_numeric(cell["v"]):
                continue
            nums += 1
            if _numeric_abs(cell["v"]) >= 100:
                large += 1
        if nums >= 2 and large >= 1:
            return True
    return False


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


def _bank_tab_for(role: str, name: str):
    if role == "result":
        return "checks"
    if role == "ledger":
        hay = (name or "").lower()
        if "창고" in hay:
            return "warehouse"
        if "지원" in hay or "지급" in hay:
            return "support"
        return "ledger"
    if role == "input" and _match_needles(name, BANK_INPUT_ANY):
        return "split"
    return None


def _area_for(role: str, name: str, rules: dict, workbook_has_formulas: bool) -> str:
    if role in {"result", "ledger"}:
        return "bank"
    if role == "input":
        return "bank" if _match_needles(name, BANK_INPUT_ANY) else "guild"
    named = (
        _match_needles(name, rules.get("ledger_any"))
        or _match_needles(name, rules.get("input_any"))
        or _match_needles(name, rules.get("result_any"))
        or _match_needles(name, rules.get("memo_any"))
        or _match_old(name, rules)["area"]
    )
    if not workbook_has_formulas and not named:
        return "unplaced"
    if _match_needles(name, SOURCE_ANY):
        return "source"
    if _match_needles(name, rules.get("memo_any")) or _match_old(name, rules)["area"] == "memo":
        return "memo"
    return "source"


def _name_keyword(role: str, name: str, rules: dict, old: dict):
    if role == "ledger":
        return _match_needles(name, rules.get("ledger_any"))
    if role == "result":
        return _match_needles(name, rules.get("result_any"))
    if role == "input":
        return (
            _match_needles(name, rules.get("input_any"))
            or _match_needles(name, rules.get("memo_any"))
            or old.get("needle")
        )
    return (
        _match_needles(name, rules.get("memo_any"))
        or _match_needles(name, SOURCE_ANY)
        or old.get("needle")
    )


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


def classify_calc_roles(tabs: list | None, rules: dict | None = None) -> list[dict]:
    listing = list(tabs or [])
    table = rules or load_rules()
    names = [(tab or {}).get("name") or "" for tab in listing]
    graph = build_calc_graph(listing)
    feeds_of = {name: [] for name in names}
    for edge in graph["edges"]:
        feeds_of.setdefault(edge["to"], [])
        if edge["from"] not in feeds_of[edge["to"]]:
            feeds_of[edge["to"]].append(edge["from"])
    workbook_has_formulas = any(
        (graph["perTab"].get(name) or {}).get("formula_cells", 0) > 0 for name in names
    )
    out: list[dict] = []
    for tab in listing:
        name = (tab or {}).get("name") or ""
        stats = graph["perTab"].get(name) or {
            "formula_cells": 0,
            "literal_cells": 0,
            "numeric_cells": 0,
            "refs": [],
            "flags": [],
        }
        nonempty = stats["formula_cells"] + stats["literal_cells"]
        mostly_literal = nonempty == 0 or stats["formula_cells"] / nonempty < RESULT_RATIO
        high_formula = (
            stats["numeric_cells"] > 0
            and stats["formula_cells"] / stats["numeric_cells"] >= RESULT_RATIO
        )
        feeds = _in_workbook_order(feeds_of.get(name) or [], names)
        fed_by = _in_workbook_order(stats.get("refs") or [], names)
        referenced = len(feeds) > 0
        reads_others = len(fed_by) > 0
        ledger_kw = _match_needles(name, table.get("ledger_any"))
        input_kw = _match_needles(name, table.get("input_any"))
        result_kw = _match_needles(name, table.get("result_any"))
        memo_kw = _match_needles(name, table.get("memo_any"))
        old = _match_old(name, table)
        amount_col = _has_amount_like_column((tab or {}).get("rows") or [])

        if reads_others or high_formula:
            guild_like = bool(input_kw or old["area"] == "guild")
            demote_to_input = (not reads_others) and (not result_kw) and guild_like
            calc_role = "input" if demote_to_input else "result"
        elif ledger_kw and mostly_literal and amount_col:
            calc_role = "ledger"
        elif result_kw:
            calc_role = "result"
        elif referenced and mostly_literal:
            calc_role = "input"
        elif mostly_literal and (input_kw or old["area"] == "guild"):
            calc_role = "input"
        else:
            calc_role = "none"

        flags = list(stats.get("flags") or [])
        if memo_kw and calc_role in {"input", "result", "ledger"}:
            flags.append("name_conflict")

        area = _area_for(calc_role, name, table, workbook_has_formulas)
        bank_tab = _bank_tab_for(calc_role, name)
        keyword = _name_keyword(calc_role, name, table, old)
        evidence: list[str] = []
        for feeder in feeds:
            evidence.append(f"referenced_by:{feeder}")
        evidence.append(f"formula_ratio:{_formula_ratio(stats['formula_cells'], nonempty)}")
        if keyword:
            evidence.append(f"name:{keyword}")
        out.append(
            {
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
        )
    return out


def main(argv: list[str] | None = None) -> int:
    del argv
    raw = sys.stdin.read()
    payload = json.loads(raw) if raw.strip() else []
    if isinstance(payload, dict):
        tabs = payload.get("tabs") or []
        rules = payload.get("rules")
        result = classify_calc_roles(tabs, rules)
    else:
        result = classify_calc_roles(payload)
    sys.stdout.write(json.dumps(result, ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
