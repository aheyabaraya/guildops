"""Header lines for triage model input. Data cells never leave this module unredacted."""

from __future__ import annotations

from service.formula.values import a1, parse_a1
from service.sheet_fidelity import expand_ref

REDACT = "[가림]"
MAX_HEADER_LEN = 20


def _cell_text(item: dict) -> str | None:
    if item.get("has_formula"):
        return None
    if item.get("cache_kind") != "string":
        return None
    cache = item.get("cache")
    if not isinstance(cache, str):
        return None
    text = cache.strip()
    return text or None


def _needs_redact(text: str, banned: set[str]) -> bool:
    if text in banned:
        return True
    if any(ch.isdigit() for ch in text):
        return True
    if len(text) > MAX_HEADER_LEN:
        return True
    return False


def _redact(text: str, banned: set[str]) -> str:
    return REDACT if _needs_redact(text, banned) else text


def _header_rows_for_tab(tab: dict, merges: list[str]) -> set[int]:
    from service.triage import input_blocks_for_tab

    rows: set[int] = set()
    blocks, collapsed = input_blocks_for_tab(tab, merges)
    if collapsed:
        return rows
    for cells in blocks:
        coords = expand_ref(cells) if cells != "*" else []
        if coords:
            rows.add(min(row for _col, row in coords))
    return rows


def _banned_names(prepared_by_name: dict, tabs: list[dict], merges_by_tab: dict) -> set[str]:
    from service.triage import ROSTER_SLOTS, slot_for_tab

    banned: set[str] = set()
    for tab in tabs:
        if slot_for_tab(tab) not in ROSTER_SLOTS:
            continue
        name = tab.get("name") or ""
        prepared = prepared_by_name.get(name) or {}
        header_rows = _header_rows_for_tab(tab, merges_by_tab.get(name) or [])
        for item in (prepared.get("cells") or {}).values():
            if item.get("row") in header_rows:
                continue
            text = _cell_text(item)
            if text:
                banned.add(text)
    return banned


def _nearest_text_above(cells: dict, col: int, row: int) -> str | None:
    best = None
    best_row = -1
    for item in cells.values():
        if item.get("col") != col:
            continue
        if int(item.get("row") or 0) >= row:
            continue
        text = _cell_text(item)
        if not text:
            continue
        item_row = int(item["row"])
        if item_row > best_row:
            best_row = item_row
            best = text
    return best


def _block_header_texts(prepared: dict, cells_spec: str) -> list[str]:
    if not cells_spec or cells_spec == "*":
        return []
    coords = expand_ref(cells_spec)
    if not coords:
        return []
    min_row = min(row for _col, row in coords)
    cols = sorted({col for col, row in coords if row == min_row})
    sheet_cells = prepared.get("cells") or {}
    found = []
    seen = set()
    for col in cols:
        item = sheet_cells.get(a1(col, min_row))
        if not item:
            continue
        text = _cell_text(item)
        if text and text not in seen:
            seen.add(text)
            found.append(text)
    return found


def _family_header_texts(prepared: dict, family: dict) -> list[str]:
    loc = parse_a1(family.get("anchor") or "")
    if loc is None:
        return []
    col, row = loc
    text = _nearest_text_above(prepared.get("cells") or {}, col, row)
    return [text] if text else []


def headers_for_binding(
    prepared: list[dict],
    definition: dict,
    items: list[dict],
    merges_by_tab: dict[str, list[str]] | None = None,
) -> dict[str, list[str]]:
    merges_by_tab = merges_by_tab or {}
    prepared_by_name = {tab["name"]: tab for tab in prepared}
    tabs = list(definition.get("tabs") or [])
    tabs_by_name = {tab["name"]: tab for tab in tabs}
    families_by_id = {family.get("id"): family for family in definition.get("families") or []}
    banned = _banned_names(prepared_by_name, tabs, merges_by_tab)
    out: dict[str, list[str]] = {}
    for item in items:
        tab_name = item.get("tab") or ""
        prepared_tab = prepared_by_name.get(tab_name) or {}
        kind = item.get("type")
        raw: list[str] = []
        if kind == "input_range":
            raw = _block_header_texts(prepared_tab, item.get("cells") or "")
        elif kind == "family":
            fam_id = (item.get("id") or "").split(":", 1)[-1]
            family = families_by_id.get(fam_id) or {}
            raw = _family_header_texts(prepared_tab, family)
        elif kind == "reference_table":
            raw = _block_header_texts(prepared_tab, item.get("cells") or "")
        elif kind == "tab":
            from service.triage import input_blocks_for_tab

            tab = tabs_by_name.get(tab_name) or {}
            blocks, collapsed = input_blocks_for_tab(tab, merges_by_tab.get(tab_name) or [])
            if not collapsed:
                seen = set()
                for cells in blocks:
                    for text in _block_header_texts(prepared_tab, cells):
                        if text not in seen:
                            seen.add(text)
                            raw.append(text)
        redacted = [_redact(text, banned) for text in raw]
        out[item["id"]] = redacted
    return out
