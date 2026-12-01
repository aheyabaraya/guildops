"""The member names of a confirmed sheet, for roster candidates (2026-12-01, node implement).

A fresh guild has no characters. The confirmed sheet names its members, but the AI never creates a character (D##
in wiki/decisions.md, min 2026-12-01): each name only becomes a roster candidate (`roster_candidates`, source
'sheet') and the operator's approval creates the character (`decide_roster_candidate`).

Which names, game-free and by code (no model):
1. The confirmed binding's roster: items kept or combined with slot `guild.roster` or feature `roster`. On each such
   tab, the header row with a name label (the same rules as the power column, `power_column_rules.json`) and the
   names below it.
2. Only when there is no roster slot, or it gave no names: the names of the power column's rows (power_column.py).
3. Otherwise none.

A name longer than 40 characters (the roster's limit) or a second copy of a name is not proposed and is counted.
The rows (names, tab, cell) go only to the local run folder (`roster_names.json`) and, after the job is confirmed,
to the guild's DB through `ingest_job_store_binding` (SQL 048). The run summary carries counts only.
"""

from __future__ import annotations

import re

from pipeline import power_column as power_mod
from product.service.formula.values import a1

FILE = "roster_names.json"
KIND = "roster_names"
VERSION = "1"
MAX_NAMES = 500
NAME_MAX = 40
ROSTER_SLOT = "guild.roster"
ROSTER_FEATURE = "roster"


def roster_slot_tabs(binding: dict, prepared: list[dict]) -> list[int]:
    """1-based positions of the tabs the confirmed binding places on the roster, in workbook order."""
    positions = {tab["name"]: index for index, tab in enumerate(prepared, start=1)}
    out = set()
    for item in binding.get("items") or []:
        if item.get("decision") not in ("keep", "combine"):
            continue
        if item.get("slot") == ROSTER_SLOT or item.get("feature") == ROSTER_FEATURE:
            if item.get("tab") in positions:
                out.add(positions[item["tab"]])
    return sorted(out)


def _slot_rows(prepared: list[dict], tabs: list[int], rules: dict) -> list[dict]:
    rows = []
    for index in tabs:
        tab = prepared[index - 1]
        found = power_mod.header_row(tab, rules)
        if not found:
            continue
        row, name_col, _labels = found
        for r, name in power_mod._name_rows(tab, row, name_col, rules):
            rows.append({"name": name, "tab": tab["name"], "cell": a1(name_col, r)})
    return rows


def _power_rows(power_doc: dict) -> list[dict]:
    if (power_doc or {}).get("status") != "found":
        return []
    letters = power_doc.get("name_column") or ""
    rows = []
    for row in power_doc.get("rows") or []:
        digits = re.sub(r"^[A-Z]+", "", str(row.get("cell") or ""))
        rows.append({"name": row["name"], "tab": power_doc["tab"], "cell": f"{letters}{digits}" if letters and digits else row.get("cell")})
    return rows


def propose(binding: dict, prepared: list[dict], power_doc: dict | None, rules: dict | None = None) -> dict:
    """-> {kind, schema_version, source: roster_slot | power_column | none, names: [{name, tab, cell}], skipped: {...}}."""
    rules = rules or power_mod.load_rules()
    tabs = roster_slot_tabs(binding, prepared)
    rows, source = (_slot_rows(prepared, tabs, rules), "roster_slot") if tabs else ([], "none")
    if not rows:
        rows = _power_rows(power_doc or {})
        source = "power_column" if rows else "none"
    names, seen = [], set()
    skipped = {"too_long": 0, "duplicate": 0, "over_cap": 0}
    for row in rows:
        name = " ".join(str(row["name"]).split())
        if not name:
            continue
        if len(name) > NAME_MAX:
            skipped["too_long"] += 1
            continue
        if name in seen:
            skipped["duplicate"] += 1
            continue
        if len(names) >= MAX_NAMES:
            skipped["over_cap"] += 1
            continue
        seen.add(name)
        names.append({"name": name, "tab": row["tab"], "cell": row["cell"]})
    return {"kind": KIND, "schema_version": VERSION, "source": source, "names": names, "skipped": skipped}


def summary(doc: dict) -> dict:
    """Counts only (no names, no tab names): for run.json and the job row."""
    return {"source": doc["source"], "names": len(doc.get("names") or []), **(doc.get("skipped") or {})}


def store_payload(doc: dict | None) -> dict | None:
    """The `roster` part of what `ingest_job_store_binding` (048) takes. None when there are no names."""
    if not doc or not doc.get("names"):
        return None
    return {"source": doc["source"], "names": [{"name": n["name"], "tab": n["tab"], "cell": n["cell"]} for n in doc["names"]]}
