"""Deterministic keep/combine/discard proposals from a calc definition."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from product.service.calc_definition import CalcDefinitionError, _roles_and_placement
from product.service.formula.workbook import build_calc_definition, compact_coords, load_prepared
from product.service.sheet_fidelity import FidelityError, compute_workbook, ref_bounds
from product.service.sheet_inventory import GAMES

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT = ROOT / "var" / "triage.json"
MAX_TABLE_BLOCKS = 50
ROSTER_SLOTS = frozenset({"guild.roster", "guild.participation"})

SLOTS = (
    "home",
    "guild.roster",
    "guild.participation",
    "guild.contribution",
    "guild.source",
    "bank.settlements",
    "bank.guild_balance",
    "bank.personal",
    "bank.withdrawals",
    "bank.check",
    "bank.storage",
    "memo",
    "staff.raid",
    "staff.bids",
    "staff.tasks",
)
FEATURES = (
    "distribution",
    "siege_distribution",
    "points",
    "tax",
    "grade_table",
    "bank_ledger",
    "personal_bank",
    "attendance",
    "combat_power",
    "roster",
    "item_price",
    "auction",
)
DECISIONS = (
    "keep",
    "combine",
    "discard",
    "unresolved",
)
FEATURE_PARTS = ("input", "reference", "calc", "result")
PART_TO_BUCKET = {
    "input": "inputs",
    "reference": "reference",
    "calc": "calc",
    "result": "result",
}
DISCARD_REASON_VALUES = (
    "display_only",
    "no_consumer",
    "stale_period",
    "scratch",
    "human_decision",
)
DISCARD_REASONS = frozenset(DISCARD_REASON_VALUES)
HUMAN_DISCARD_REASONS = ("stale_period", "scratch", "human_decision")
SHEET_NATIVE_FEATURES = ("siege_distribution", "tax", "points")
DISPLAY_FUNS = frozenset({"SPARKLINE"})
MONEY_FUNS = frozenset({"TRUNC", "ROUNDDOWN", "SUM", "SUMIF", "SUMIFS"})
RATIO_RE = re.compile(r"(?:[* /]\s*-?\d|\d(?:\.\d+)?\s*[* /])")
RESULT_ROLES = frozenset({"result", "ledger"})
INPUT_CLUSTERS = frozenset({"self_status", "combat_power", "roster_auxiliary"})
INPUT_DESTINATIONS = frozenset({"week", "roster", "contribution"})
SLOT_BY_CLUSTER = {
    "self_status": "guild.participation",
    "combat_power": "guild.roster",
    "roster_auxiliary": "guild.roster",
    "central": "bank.settlements",
    "memo": "memo",
}
SLOT_BY_DESTINATION = {
    "week": "guild.participation",
    "roster": "guild.roster",
    "contribution": "guild.contribution",
    "bank": "bank.settlements",
    "review": "memo",
}
FEATURE_BY_CLUSTER = {
    "central": "bank_ledger",
    "self_status": "distribution",
    "combat_power": "combat_power",
    "roster_auxiliary": "roster",
}
FEATURE_BY_DESTINATION = {
    "bank": "bank_ledger",
    "week": "distribution",
    "contribution": "points",
}
FEATURE_NEEDLES = (
    (("공성", "siege"), "siege_distribution"),
    (("분배", "distribution"), "distribution"),
    (("전리품", "loot"), "distribution"),
    (("포인트", "point"), "points"),
    (("세금", "세율", "tax"), "tax"),
    (("등급", "grade"), "grade_table"),
    (("시세", "내판", "price"), "item_price"),
    (("출석", "참여"), "attendance"),
    (("전투력",), "combat_power"),
    (("명단", "길드원", "roster"), "roster"),
    (("입찰", "경매", "auction"), "auction"),
)
TABLE_NEEDLES = (
    (("등급", "grade", "계급"), "grade_table"),
    (("세율", "세금", "tax"), "tax"),
    (("시세", "내판", "가격", "price"), "item_price"),
    (("포인트", "point"), "points"),
)
LOOKUP_FUNS = frozenset({"VLOOKUP", "HLOOKUP", "XLOOKUP", "LOOKUP"})
DEFAULT_SLOT = "guild.source"


class TriageError(Exception):
    """Sized or format failure for one workbook."""


def tab_item_id(name: str) -> str:
    return f"tab:{name}"


def family_item_id(family_id: str) -> str:
    return f"fam:{family_id}"


def ref_item_id(tab: str, range_: str, role: str) -> str:
    return f"ref:{tab}!{range_}#{role}"


def input_item_id(tab: str, cells: str) -> str:
    return f"in:{tab}!{cells}"


def discard_reason_ok(reason: str | None) -> bool:
    if not isinstance(reason, str) or not reason:
        return False
    primary = reason.split(";", 1)[0]
    if primary in DISCARD_REASONS:
        return True
    return primary.startswith("duplicate_of:") and len(primary) > len("duplicate_of:")


def _blank_field(value):
    if value is None or value == "":
        return None
    return value


def money_locked(item: dict) -> bool:
    return bool(item.get("money_chain") or item.get("money_candidate"))


def validate_item_decision(item: dict, patch: dict, *, proposed_by: str = "human") -> str | None:
    """Return a reason code if the patch violates allowed values or null rules."""
    if not isinstance(patch, dict):
        return "decision_not_allowed"
    decision = patch.get("decision")
    if decision not in DECISIONS:
        return "decision_not_allowed"
    slot = _blank_field(patch.get("slot"))
    feature = _blank_field(patch.get("feature"))
    part = _blank_field(patch.get("part"))
    reason = _blank_field(patch.get("reason"))
    if decision == "discard" and money_locked(item):
        return "discard_money"
    if decision == "keep":
        if slot not in SLOTS:
            return "slot_not_allowed"
        if feature is not None or part is not None:
            return "null_rule"
        return None
    if decision == "combine":
        if feature not in FEATURES:
            return "feature_not_allowed"
        if slot is not None:
            return "null_rule"
        if part not in FEATURE_PARTS:
            return "part_bad"
        return None
    if decision == "discard":
        if slot is not None or feature is not None or part is not None:
            return "null_rule"
        if proposed_by == "human":
            if reason not in HUMAN_DISCARD_REASONS:
                return "discard_reason"
        elif not discard_reason_ok(reason):
            return "discard_reason"
        return None
    if slot is not None or feature is not None or part is not None:
        return "null_rule"
    return None


def apply_item_decision(item: dict, patch: dict, *, proposed_by: str = "human") -> str | None:
    code = validate_item_decision(item, patch, proposed_by=proposed_by)
    if code:
        return code
    decision = patch["decision"]
    reason = _blank_field(patch.get("reason"))
    item["decision"] = decision
    item["proposed_by"] = proposed_by
    if decision == "keep":
        item["slot"] = patch.get("slot")
        item["feature"] = None
        item["part"] = None
        item["reason"] = "human_decision" if proposed_by == "human" else (reason or item.get("reason") or "keep")
    elif decision == "combine":
        item["slot"] = None
        item["feature"] = patch.get("feature")
        item["part"] = patch.get("part")
        item["reason"] = "human_decision" if proposed_by == "human" else (reason or item.get("reason") or "combine")
    elif decision == "discard":
        item["slot"] = None
        item["feature"] = None
        item["part"] = None
        item["reason"] = reason
    else:
        item["slot"] = None
        item["feature"] = None
        item["part"] = None
        item["reason"] = "human_decision" if proposed_by == "human" else (reason or "no_rule")
    return None


def dumps_binding(doc: dict) -> str:
    return json.dumps(doc, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def _needle(hay: str, needles: tuple[str, ...]) -> bool:
    text = hay or ""
    lowered = text.lower()
    for token in needles:
        if token.lower() in lowered:
            return True
    return False


def _placement(tab: dict) -> dict:
    found = tab.get("placement")
    return found if isinstance(found, dict) else {}


def slot_for_tab(tab: dict) -> str:
    placement = _placement(tab)
    cluster = placement.get("cluster") or ""
    dest = placement.get("destination") or ""
    if cluster in SLOT_BY_CLUSTER:
        return SLOT_BY_CLUSTER[cluster]
    if dest in SLOT_BY_DESTINATION:
        return SLOT_BY_DESTINATION[dest]
    return DEFAULT_SLOT


def is_input_placement(tab: dict) -> bool:
    placement = _placement(tab)
    cluster = placement.get("cluster") or ""
    dest = placement.get("destination") or ""
    return cluster in INPUT_CLUSTERS or dest in INPUT_DESTINATIONS


def is_input_tab(tab: dict) -> bool:
    return (tab.get("calc_role") or "") == "input" and is_input_placement(tab)


def is_memo_or_none(tab: dict) -> bool:
    placement = tab.get("placement")
    role = tab.get("calc_role") or "none"
    if placement is None:
        return True
    info = _placement(tab)
    cluster = info.get("cluster") or ""
    dest = info.get("destination") or ""
    if cluster == "memo" or dest == "review":
        return True
    return role == "none"


def is_display_only(family: dict) -> bool:
    names = {str(name).upper() for name in (family.get("functions") or [])}
    if names & DISPLAY_FUNS:
        return True
    blob = " ".join(
        [
            str(family.get("r1c1") or ""),
            str(family.get("kind") or ""),
            " ".join(str(name) for name in (family.get("functions") or [])),
        ]
    ).upper()
    return "SPARKLINE" in blob


def is_money_candidate(family: dict) -> bool:
    if is_display_only(family):
        return False
    names = {str(name).upper() for name in (family.get("functions") or [])}
    if names & MONEY_FUNS:
        return True
    r1c1 = str(family.get("r1c1") or "")
    return bool(RATIO_RE.search(r1c1))


def feature_from_needles(hay: str, table: tuple) -> str | None:
    for needles, feature in table:
        if _needle(hay, needles):
            return feature
    return None


def feature_for_family(family: dict, tab: dict) -> str | None:
    hay = f"{tab.get('name') or ''} {family.get('tab') or ''}"
    if _needle(hay, ("공성", "siege")):
        return "siege_distribution"
    placement = _placement(tab)
    dest = placement.get("destination") or ""
    cluster = placement.get("cluster") or ""
    if dest == "bank" or cluster == "central":
        return "bank_ledger"
    if cluster == "self_status" or dest == "week":
        return "distribution"
    if dest == "contribution":
        return "points"
    if cluster in FEATURE_BY_CLUSTER:
        return FEATURE_BY_CLUSTER[cluster]
    if dest in FEATURE_BY_DESTINATION:
        return FEATURE_BY_DESTINATION[dest]
    return feature_from_needles(hay, FEATURE_NEEDLES)


def feature_for_table(table: dict, families_by_id: dict, family_features: dict) -> str | None:
    hay = table.get("tab") or ""
    found = feature_from_needles(hay, TABLE_NEEDLES)
    if found:
        return found
    consumer_features = []
    consumer_funs: set[str] = set()
    for fam_id in table.get("used_by") or []:
        feature = family_features.get(fam_id)
        if feature:
            consumer_features.append(feature)
        family = families_by_id.get(fam_id) or {}
        consumer_funs.update(str(name).upper() for name in (family.get("functions") or []))
    if table.get("role") != "lookup" or not (consumer_funs & LOOKUP_FUNS):
        return None
    unique = list(dict.fromkeys(consumer_features))
    if "tax" in unique:
        return "tax"
    if "item_price" in unique:
        return "item_price"
    if "points" in unique:
        return "points"
    if unique:
        return "grade_table"
    return "grade_table"


def _family_consumed(family: dict, families: list[dict]) -> bool:
    fam_id = family.get("id")
    tab = family.get("tab")
    same_tab = 0
    for other in families:
        if other.get("id") == fam_id:
            continue
        if tab in (other.get("depends_on_tabs") or []):
            return True
        if other.get("tab") == tab:
            same_tab += 1
    return same_tab > 0


def input_blocks_for_tab(tab: dict, merges: list[str] | None = None) -> tuple[list[str], bool]:
    """The input ranges, widened by merged ranges that touch them, as compact blocks. Worked on row spans, not
    cells (a formatted blank range is millions of cells, speed 2026-12-01); compact_coords depends only on the set."""
    runs: dict[int, list[tuple[int, int]]] = {}

    def add(bounds) -> None:
        c1, r1, c2, r2 = bounds
        for row in range(r1, r2 + 1):
            runs.setdefault(row, []).append((c1, c2))

    def touches(bounds) -> bool:
        c1, r1, c2, r2 = bounds
        return any(a <= c2 and c1 <= b for row in range(r1, r2 + 1) for a, b in runs.get(row) or ())

    for rng in tab.get("input_ranges") or []:
        bounds = ref_bounds(rng)
        if bounds:
            add(bounds)
    for merge in merges or []:
        bounds = ref_bounds(merge)
        if bounds and touches(bounds):
            add(bounds)
    if not runs:
        return [], False
    blocks = compact_coords([], runs)
    if len(blocks) > MAX_TABLE_BLOCKS:
        return ["*"], True
    return blocks, False


def expected_item_ids(definition: dict, merges_by_tab: dict[str, list[str]] | None = None) -> list[str]:
    merges_by_tab = merges_by_tab or {}
    ids = []
    for tab in definition.get("tabs") or []:
        name = tab.get("name") or ""
        ids.append(tab_item_id(name))
        blocks, _collapsed = input_blocks_for_tab(tab, merges_by_tab.get(name) or [])
        for cells in blocks:
            ids.append(input_item_id(name, cells))
    for family in definition.get("families") or []:
        ids.append(family_item_id(family.get("id") or ""))
    for table in definition.get("reference_tables") or []:
        ids.append(ref_item_id(table.get("tab") or "", table.get("range") or "", table.get("role") or ""))
    return ids


def _money_chain_ids(definition: dict, blocks_by_tab: dict[str, list[str]]) -> set[str]:
    tabs = {tab["name"]: tab for tab in definition.get("tabs") or []}
    families = list(definition.get("families") or [])
    money_families: set[str] = set()
    for family in families:
        tab = tabs.get(family.get("tab") or "") or {}
        if tab.get("calc_role") in RESULT_ROLES and not is_display_only(family):
            money_families.add(family.get("id") or "")
    changed = True
    while changed:
        changed = False
        seed_tabs = set()
        for family in families:
            if family.get("id") in money_families:
                seed_tabs.add(family.get("tab"))
                seed_tabs.update(family.get("depends_on_tabs") or [])
        for family in families:
            fam_id = family.get("id") or ""
            if fam_id in money_families or is_display_only(family):
                continue
            if family.get("tab") in seed_tabs:
                money_families.add(fam_id)
                changed = True
    marked: set[str] = set()
    for fam_id in money_families:
        if fam_id:
            marked.add(family_item_id(fam_id))
    money_tabs = set()
    for family in families:
        if family.get("id") in money_families:
            money_tabs.add(family.get("tab"))
            money_tabs.update(name for name in (family.get("depends_on_tabs") or []) if name in tabs)
    for table in definition.get("reference_tables") or []:
        used = set(table.get("used_by") or [])
        if used & money_families:
            marked.add(ref_item_id(table.get("tab") or "", table.get("range") or "", table.get("role") or ""))
            money_tabs.add(table.get("tab"))
    for tab in definition.get("tabs") or []:
        name = tab.get("name") or ""
        if name in money_tabs:
            marked.add(tab_item_id(name))
            for cells in blocks_by_tab.get(name) or []:
                marked.add(input_item_id(name, cells))
    return marked


def _duplicate_map(definition: dict) -> dict[str, str]:
    tabs = {tab["name"]: tab for tab in definition.get("tabs") or []}
    families = list(definition.get("families") or [])
    groups: dict[tuple, list[str]] = {}
    for family in families:
        tab = tabs.get(family.get("tab") or "") or {}
        key = (
            family.get("r1c1") or "",
            tuple(tab.get("input_ranges") or []),
        )
        groups.setdefault(key, []).append(family.get("id") or "")
    later: dict[str, str] = {}
    for ids in groups.values():
        if len(ids) < 2:
            continue
        first = ids[0]
        for fam_id in ids[1:]:
            later[fam_id] = first
    return later


def _blank_item(
    *,
    item_id: str,
    typ: str,
    tab: str,
    cells: str,
    money_chain: bool,
    money_candidate: bool = False,
) -> dict:
    return {
        "id": item_id,
        "type": typ,
        "tab": tab,
        "cells": cells or "*",
        "decision": "unresolved",
        "slot": None,
        "feature": None,
        "part": None,
        "reason": "no_rule",
        "money_chain": bool(money_chain),
        "money_candidate": bool(money_candidate),
        "proposed_by": "rule:8",
    }


def _set_keep(item: dict, slot: str, part: str | None, rule: str, reason: str) -> None:
    item["decision"] = "keep"
    item["slot"] = slot
    item["feature"] = None
    item["part"] = part
    item["reason"] = reason
    item["proposed_by"] = rule


def _set_combine(item: dict, feature: str, part: str | None, rule: str, reason: str) -> None:
    item["decision"] = "combine"
    item["slot"] = None
    item["feature"] = feature
    item["part"] = part
    item["reason"] = reason
    item["proposed_by"] = rule


def _set_discard(item: dict, reason: str, rule: str) -> None:
    item["decision"] = "discard"
    item["slot"] = None
    item["feature"] = None
    item["part"] = None
    item["reason"] = reason
    item["proposed_by"] = rule


def _set_unresolved(item: dict, rule: str, reason: str = "no_rule") -> None:
    item["decision"] = "unresolved"
    item["slot"] = None
    item["feature"] = None
    item["part"] = None
    item["reason"] = reason
    item["proposed_by"] = rule


def _consumer_feature(tab_name: str, families: list[dict], family_features: dict) -> str | None:
    found = []
    for family in families:
        feat = family_features.get(family.get("id") or "")
        if not feat:
            continue
        if family.get("tab") == tab_name or tab_name in (family.get("depends_on_tabs") or []):
            found.append(feat)
    unique = list(dict.fromkeys(found))
    if len(unique) == 1:
        return unique[0]
    return None


def _money_locked(item: dict) -> bool:
    return money_locked(item)


def finalize_binding(items: list[dict], definition_hash: str) -> dict:
    coverage = {
        "total": len(items),
        "keep": 0,
        "combine": 0,
        "discard": 0,
        "unresolved": 0,
    }
    for item in items:
        key = item["decision"]
        if key in coverage:
            coverage[key] += 1
    features: dict[str, dict[str, list[str]]] = {}
    for item in items:
        if item["decision"] != "combine":
            continue
        feature = item.get("feature")
        if feature not in FEATURES:
            continue
        bucket = features.setdefault(
            feature, {"inputs": [], "reference": [], "calc": [], "result": []}
        )
        part = item.get("part") if item.get("part") in FEATURE_PARTS else "calc"
        bucket[PART_TO_BUCKET[part]].append(item["id"])
    return {
        "kind": "service_binding",
        "schema_version": "1",
        "definition_hash": definition_hash or "",
        "items": items,
        "coverage": coverage,
        "features": features,
    }


def bind_definition(definition: dict, merges_by_tab: dict[str, list[str]] | None = None) -> dict:
    merges_by_tab = merges_by_tab or {}
    tabs = list(definition.get("tabs") or [])
    families = list(definition.get("families") or [])
    tables = list(definition.get("reference_tables") or [])
    tabs_by_name = {tab["name"]: tab for tab in tabs}
    families_by_id = {family.get("id"): family for family in families}
    family_features = {
        family.get("id"): feature_for_family(family, tabs_by_name.get(family.get("tab") or "") or {})
        for family in families
    }
    blocks_by_tab: dict[str, list[str]] = {}
    collapsed_tabs: set[str] = set()
    for tab in tabs:
        name = tab.get("name") or ""
        blocks, collapsed = input_blocks_for_tab(tab, merges_by_tab.get(name) or [])
        blocks_by_tab[name] = blocks
        if collapsed:
            collapsed_tabs.add(name)
    money_ids = _money_chain_ids(definition, blocks_by_tab)
    duplicates = _duplicate_map(definition)
    items = []
    by_id = {}

    def add(item: dict) -> None:
        items.append(item)
        by_id[item["id"]] = item

    for tab in tabs:
        name = tab.get("name") or ""
        item_id = tab_item_id(name)
        add(
            _blank_item(
                item_id=item_id,
                typ="tab",
                tab=name,
                cells="*",
                money_chain=item_id in money_ids,
            )
        )
    for family in families:
        fam_id = family.get("id") or ""
        item_id = family_item_id(fam_id)
        add(
            _blank_item(
                item_id=item_id,
                typ="family",
                tab=family.get("tab") or "",
                cells=family.get("cells") or "*",
                money_chain=item_id in money_ids,
                money_candidate=is_money_candidate(family),
            )
        )
    for table in tables:
        item_id = ref_item_id(table.get("tab") or "", table.get("range") or "", table.get("role") or "")
        add(
            _blank_item(
                item_id=item_id,
                typ="reference_table",
                tab=table.get("tab") or "",
                cells=table.get("range") or "*",
                money_chain=item_id in money_ids,
            )
        )
    for tab in tabs:
        name = tab.get("name") or ""
        for cells in blocks_by_tab.get(name) or []:
            item_id = input_item_id(name, cells)
            add(
                _blank_item(
                    item_id=item_id,
                    typ="input_range",
                    tab=name,
                    cells=cells,
                    money_chain=item_id in money_ids,
                )
            )

    for table in tables:
        item = by_id[ref_item_id(table.get("tab") or "", table.get("range") or "", table.get("role") or "")]
        feature = feature_for_table(table, families_by_id, family_features)
        if feature:
            _set_combine(item, feature, "reference", "rule:2", "reference_table")
        else:
            _set_unresolved(item, "rule:2")

    for family in families:
        item = by_id[family_item_id(family.get("id") or "")]
        tab = tabs_by_name.get(family.get("tab") or "") or {}
        display = is_display_only(family)
        locked = _money_locked(item)
        if tab.get("calc_role") in RESULT_ROLES and not display:
            feature = family_features.get(family.get("id") or "")
            if feature:
                part = "result" if tab.get("calc_role") in RESULT_ROLES else "calc"
                _set_combine(item, feature, part, "rule:3", "result_family")
            else:
                _set_unresolved(item, "rule:3")
            continue
        if display and not locked:
            _set_discard(item, "display_only", "rule:5")
            continue
        if is_input_tab(tab):
            _set_keep(item, slot_for_tab(tab), "input", "rule:4", "input_tab")
            continue
        if not _family_consumed(family, families) and not locked and is_memo_or_none(tab):
            _set_discard(item, "no_consumer", "rule:6")
            continue
        first = duplicates.get(family.get("id") or "")
        if first and not locked:
            _set_discard(item, f"duplicate_of:{family_item_id(first)}", "rule:7")
            continue
        _set_unresolved(item, "rule:8")

    for tab in tabs:
        item = by_id[tab_item_id(tab.get("name") or "")]
        slot = slot_for_tab(tab)
        if is_input_tab(tab):
            _set_keep(item, slot, "input", "rule:4", "input_tab")
        else:
            _set_keep(item, slot, None, "rule:4", "slot_map")

    for tab in tabs:
        name = tab.get("name") or ""
        slot = slot_for_tab(tab)
        consumer = _consumer_feature(name, families, family_features)
        collapsed = name in collapsed_tabs
        for cells in blocks_by_tab.get(name) or []:
            item = by_id[input_item_id(name, cells)]
            if collapsed:
                if is_input_tab(tab):
                    _set_keep(item, slot, "input", "rule:4", "too_many_blocks")
                elif item["money_chain"] and consumer:
                    _set_combine(item, consumer, "input", "rule:3", "too_many_blocks")
                else:
                    _set_keep(item, slot, "input", "rule:4", "too_many_blocks")
                continue
            if is_input_tab(tab):
                _set_keep(item, slot, "input", "rule:4", "input_tab")
                continue
            if item["money_chain"] and consumer:
                _set_combine(item, consumer, "input", "rule:3", "result_family")
                continue
            _set_keep(item, slot, "input", "rule:4", "slot_map")

    for item in items:
        if item["decision"] == "discard" and _money_locked(item):
            _set_unresolved(item, item.get("proposed_by") or "rule:8")

    return finalize_binding(items, definition.get("definition_hash") or "")


def has_unresolved(binding: dict) -> bool:
    return any(item.get("decision") == "unresolved" for item in binding.get("items") or [])


def _merges_from_prepared(prepared: list[dict]) -> dict[str, list[str]]:
    return {tab["name"]: list(tab.get("merges") or []) for tab in prepared}


def definition_and_prepared(path: Path, game: str) -> tuple[dict, list[dict]]:
    if not path.is_file():
        raise TriageError("missing workbook: 1")
    try:
        raw, prepared = load_prepared(path)
    except FidelityError as exc:
        raise TriageError(str(exc)) from exc
    dialect = raw.get("dialect") or "excel"
    computed = compute_workbook(prepared, dialect)
    try:
        roles, placements = _roles_and_placement(prepared, game)
    except CalcDefinitionError as exc:
        raise TriageError(str(exc)) from exc
    return build_calc_definition(raw, prepared, computed, game, roles, placements), prepared


def triage_for(
    path: Path,
    game: str,
    *,
    model: str = "none",
    model_optional: bool = False,
    runner=None,
    cache_dir: Path | None = None,
) -> dict:
    definition, prepared = definition_and_prepared(path, game)
    merges_by_tab = _merges_from_prepared(prepared)
    binding = bind_definition(definition, merges_by_tab)
    if model == "local":
        from product.service.triage_model import ModelTriageError, apply_model_proposals, mark_model_failed

        try:
            binding = apply_model_proposals(
                binding,
                definition,
                prepared,
                runner=runner,
                cache_dir=cache_dir,
                merges_by_tab=merges_by_tab,
            )
        except ModelTriageError as exc:
            if not model_optional:
                raise
            binding = mark_model_failed(binding, exc.code)
    return binding


def _model_failed_code(doc: dict) -> str | None:
    prefix = "rule(model_failed:"
    for item in doc.get("items") or []:
        proposed = str(item.get("proposed_by") or "")
        if proposed.startswith(prefix) and proposed.endswith(")"):
            return proposed[len(prefix) : -1]
    return None


def model_overlay_counts(doc: dict) -> tuple[int, int, int]:
    applied = 0
    rejected = 0
    missing = 0
    for item in doc.get("items") or []:
        proposed = str(item.get("proposed_by") or "")
        reason = str(item.get("reason") or "")
        if proposed == "model":
            applied += 1
        elif proposed == "model_rejected" or proposed.startswith("model_rejected:"):
            rejected += 1
        if "model_missing" in reason.split(";"):
            missing += 1
    return applied, rejected, missing


def model_rejection_reason_counts(doc: dict) -> dict[str, int]:
    from product.service.triage_model import apply_model_proposals

    prefix = "model_rejected:"
    counts: dict[str, int] = {}
    for item in doc.get("items") or []:
        proposed = str(item.get("proposed_by") or "")
        if proposed.startswith(prefix):
            code = proposed[len(prefix) :]
            if code:
                counts[code] = counts.get(code, 0) + 1
    extra = getattr(apply_model_proposals, "extra_rejects", {}) or {}
    for code, count in extra.items():
        if count:
            counts[code] = counts.get(code, 0) + int(count)
    return counts


def render_summary(doc: dict, out: Path, *, model: str = "none") -> str:
    coverage = doc.get("coverage") or {}
    items = doc.get("items") or []
    money = sum(1 for item in items if item.get("money_chain"))
    try:
        display = str(out.resolve().relative_to(ROOT))
    except ValueError:
        display = str(out)
    lines = [
        (
            f"items {coverage.get('total', 0)}, keep {coverage.get('keep', 0)}, "
            f"combine {coverage.get('combine', 0)}, discard {coverage.get('discard', 0)}, "
            f"unresolved {coverage.get('unresolved', 0)}, money_chain {money}"
        )
    ]
    fail = _model_failed_code(doc)
    if fail:
        lines.append(f"model: failed {fail} (rule fallback)")
    elif model == "local":
        from product.service.triage_model import apply_model_proposals

        applied, rejected, missing = model_overlay_counts(doc)
        extra = getattr(apply_model_proposals, "extra_rejects", {}) or {}
        rejected += int(extra.get("unknown_id") or 0)
        lines.append(
            f"model_applied {applied}, model_rejected {rejected}, model_missing {missing}"
        )
        reasons = model_rejection_reason_counts(doc)
        if reasons:
            parts = [f"{code} {reasons[code]}" for code in sorted(reasons)]
            lines.append("model_rejected_reasons " + ", ".join(parts))
    lines.append(f"output: {display}")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="product.service.triage")
    parser.add_argument("--game", required=True, choices=list(GAMES))
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    parser.add_argument("--model", choices=("none", "local"), default="none")
    parser.add_argument("--model-optional", action="store_true")
    parser.add_argument("xlsx")
    args = parser.parse_args(argv)
    path = Path(args.xlsx)
    from product.service.triage_model import ModelTriageError

    try:
        doc = triage_for(
            path,
            args.game,
            model=args.model,
            model_optional=args.model_optional,
        )
    except ModelTriageError as exc:
        sys.stderr.write(f"model: failed {exc.code}\n")
        return 1
    except TriageError as exc:
        sys.stderr.write(str(exc) + "\n")
        return 1
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(dumps_binding(doc), encoding="utf-8")
    sys.stdout.write(render_summary(doc, out, model=args.model))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
