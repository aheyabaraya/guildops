"""The text cells of the rows a confirmed binding shows (2026-12-01, node implement; SQL 056).

The calc store keeps the cells the formulas need (calc_inputs, calc_results), and those are numbers: a name, a
header, a "합계" or a "잠정" label is no formula input, so it was never stored. The screens then showed tables without
their names, and the member filter (D96, SQL 051) found no name column in any table, so a member never got their own
row (hosted walkthrough 2026-12-01).

What is kept, by code and game-free: for every item the confirmed binding keeps or combines, the text cells of the
item's rows (any column of the tab, so a result column finds its row's name in the column beside it) and of the three
rows above it (the header and a provisional note, the same band SQL 051 checks). A whole-tab item keeps the text of
the whole tab. Formula text and typed text alike; a text longer than TEXT_MAX is cut.

How much (2026-12-02, NEXT 2): the old cap of 50 000 cells was hit by a real sheet, and the names of the later ranges
were dropped without a word, so those members could not find their own row in 원본 보기. Every column of a shown row can
be the name column (SQL 051 looks in the drawn columns, 056 in the whole row), so no column is safe to leave out. The
cap is now a budget far above a real guild sheet: MAX_CELLS cells and MAX_TEXT_BYTES bytes of UTF-8 text, ranges
first, whole tabs after. Anything past it is counted (`skipped.over_cap`) and the node raises the visible issue
`labels_capped` (SQL 066) for the operator; nothing is dropped silently.

The rows go only to the local run folder (`sheet_labels.json`) and the guild folder (the newest confirmed run, for the
local loader and view) and, after the job is confirmed, to the guild's DB through `ingest_job_store_binding` (SQL 056,
table binding_labels). The run summary carries counts only. No model sees them.
"""

from __future__ import annotations

from product.service.binding_view import parse_range

FILE = "sheet_labels.json"
KIND = "sheet_labels"
VERSION = "1"
ABOVE = 3  # rows above a range: its header and a provisional note (SQL 051 checks the same band)
TEXT_MAX = 200
MAX_CELLS = 400_000
MAX_TEXT_BYTES = 16_000_000  # UTF-8 bytes of the kept text


def _text(cell: dict | None) -> str:
    if not cell or not cell.get("has_cache", True):
        return ""
    value = cell.get("cache")
    if not isinstance(value, str) or cell.get("cache_kind") not in (None, "string"):
        return ""
    return value[:TEXT_MAX] if value.strip() else ""


def collect(binding: dict, prepared: list[dict], *, max_cells: int | None = None, max_bytes: int | None = None) -> dict:
    """-> {kind, schema_version, definition_hash, cells: [[tab, row, col, text]], skipped: {over_cap, no_tab}}.
    over_cap > 0 means some shown text was not kept: the caller must raise `labels_capped`."""
    max_cells = MAX_CELLS if max_cells is None else max_cells
    max_bytes = MAX_TEXT_BYTES if max_bytes is None else max_bytes
    tabs = {tab["name"]: tab for tab in prepared}
    bands: dict[str, set[int]] = {}
    whole: list[str] = []
    skipped = {"over_cap": 0, "no_tab": 0}
    for item in binding.get("items") or []:
        if item.get("decision") not in ("keep", "combine"):
            continue
        name = item.get("tab") or ""
        if name not in tabs:
            skipped["no_tab"] += 1
            continue
        if item.get("type") == "tab":
            if name not in whole:
                whole.append(name)
            continue
        geo = parse_range(item.get("cells"))
        if not geo:
            continue
        r1, _c1, r2, _c2 = geo
        bands.setdefault(name, set()).update(range(max(1, r1 - ABOVE), r2 + 1))
    cells: list[list] = []
    seen: set[tuple[str, int, int]] = set()
    used = [0]  # bytes kept

    def add(tab: dict, rows: set[int] | None) -> None:
        for cell in sorted(tab["cells"].values(), key=lambda c: (int(c["row"]), int(c["col"]))):
            row, col = int(cell["row"]), int(cell["col"])
            if rows is not None and row not in rows:
                continue
            key = (tab["name"], row, col)
            if key in seen:
                continue
            text = _text(cell)
            if not text:
                continue
            size = len(text.encode("utf-8"))
            if len(cells) >= max_cells or used[0] + size > max_bytes:
                skipped["over_cap"] += 1
                continue
            seen.add(key)
            used[0] += size
            cells.append([tab["name"], row, col, text])

    for tab in prepared:  # ranges first (the tables the screens draw), in workbook order
        if tab["name"] in bands:
            add(tab, bands[tab["name"]])
    for tab in prepared:
        if tab["name"] in whole:
            add(tab, None)
    return {
        "kind": KIND,
        "schema_version": VERSION,
        "definition_hash": str(binding.get("definition_hash") or ""),
        "cells": cells,
        "skipped": skipped,
    }


def summary(doc: dict) -> dict:
    """Counts only (no text, no tab names): for run.json."""
    return {"cells": len(doc.get("cells") or []), **(doc.get("skipped") or {})}


def capped_issue(doc: dict) -> dict | None:
    """The visible issue for text that did not fit (None when everything was kept)."""
    from pipeline import issues as issue_mod

    over = int((doc.get("skipped") or {}).get("over_cap") or 0)
    if not over:
        return None
    return issue_mod.make_issue("labels_capped", "implement", code="over_budget", count=over)
