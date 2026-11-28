"""Common management bundles (D87): 길드원·참여 기록 / 은행 / 기타 = the platform's 길드관리 / 은행관리 / 기타메모.

First pass right after the inventory (before any model): every tab gets a bundle from the game
adapter's placement, else from words in its name and top rows, else `other` marked as a guess.
Classification then runs per bundle in parallel. After classification the final bundle of a tab
follows the features and slots its items were given; a change from the first pass is recorded.
"""

from __future__ import annotations

BUNDLES = {
    "members": "길드원·참여 기록",
    "bank": "은행",
    "other": "기타",
}
AREAS = {"members": "길드관리", "bank": "은행관리", "other": "기타메모"}
SLOT_BUNDLE = {
    "home": "members",
    "guild.roster": "members",
    "guild.participation": "members",
    "guild.contribution": "members",
    "staff.raid": "members",
    "staff.bids": "bank",
    "bank.settlements": "bank",
    "bank.guild_balance": "bank",
    "bank.personal": "bank",
    "bank.withdrawals": "bank",
    "bank.check": "bank",
    "bank.storage": "bank",
    "memo": "other",
    "staff.tasks": "other",
}
FEATURE_BUNDLE = {
    "roster": "members",
    "attendance": "members",
    "combat_power": "members",
    "points": "members",
    "distribution": "bank",
    "siege_distribution": "bank",
    "auction": "bank",
    "item_price": "bank",
    "grade_table": "bank",
    "tax": "bank",
    "bank_ledger": "bank",
    "personal_bank": "bank",
}
DESTINATION_BUNDLE = {"roster": "members", "week": "members", "bank": "bank", "review": "other"}
NEEDLES = (
    ("other", ("메모", "규칙", "공지", "사본", "작업", "컬렉", "탈것", "어빌")),
    ("bank", ("은행", "입출금", "입금", "출금", "거래", "잔액", "정산", "보유", "창고", "세금", "지급",
              "분배", "입찰", "낙찰", "경매", "판매", "내판", "시세", "등급", "드랍", "루팅")),
    ("members", ("명단", "길드원", "연합원", "캐릭", "클래스", "참여", "출석", "출첵", "보스", "보탐",
                 "공성", "쟁", "전투력", "투력", "포인트", "기여")),
)


def _top_texts(prepared_tab: dict, rows: int = 3) -> list[str]:
    texts = []
    for item in (prepared_tab.get("cells") or {}).values():
        if int(item.get("row") or 0) > rows or item.get("has_formula"):
            continue
        cache = item.get("cache")
        if item.get("cache_kind") == "string" and isinstance(cache, str) and cache.strip():
            texts.append(cache.strip())
    return texts


def first_pass(definition: dict, prepared: list[dict]) -> dict[str, dict]:
    """tab name -> {bundle, source}. source: placement | name | header | guess."""
    prepared_by_name = {tab["name"]: tab for tab in prepared}
    out: dict[str, dict] = {}
    for tab in definition.get("tabs") or []:
        name = tab["name"]
        destination = (tab.get("placement") or {}).get("destination")
        if destination in DESTINATION_BUNDLE:
            out[name] = {"bundle": DESTINATION_BUNDLE[destination], "source": "placement"}
            continue
        found = _needle(name)
        if found:
            out[name] = {"bundle": found, "source": "name"}
            continue
        found = _needle(" ".join(_top_texts(prepared_by_name.get(name) or {})))
        if found:
            out[name] = {"bundle": found, "source": "header"}
            continue
        out[name] = {"bundle": "other", "source": "guess"}
    return out


def _needle(text: str) -> str | None:
    for bundle, words in NEEDLES:
        if any(word in (text or "") for word in words):
            return bundle
    return None


# Inputs of a distribution are participation records (who attended); the calculation is bank work.
PARTICIPATION_INPUT_FEATURES = frozenset({"distribution", "siege_distribution"})


def item_bundle(item: dict) -> str | None:
    """Bundle an item votes for. `guild.source` (원본 보기) is open to every tab and does not vote."""
    if item.get("decision") in {"discard", "unresolved"}:
        return None
    if item.get("feature") in PARTICIPATION_INPUT_FEATURES and item.get("part") == "input":
        return "members"
    if item.get("feature") in FEATURE_BUNDLE:
        return FEATURE_BUNDLE[item["feature"]]
    if item.get("slot") in SLOT_BUNDLE:
        return SLOT_BUNDLE[item["slot"]]
    return None


def final_bundles(first: dict[str, dict], items: list[dict]) -> dict[str, dict]:
    """After classification: majority bundle of a tab's kept/combined items (money items count double)."""
    votes: dict[str, dict[str, int]] = {}
    features: dict[str, set] = {}
    source_only = {item.get("tab") or "" for item in items if item.get("decision") == "keep" and item.get("slot") == "guild.source"}
    for item in items:
        bundle = item_bundle(item)
        tab = item.get("tab") or ""
        if item.get("feature"):
            features.setdefault(tab, set()).add(item["feature"])
        if bundle is None:
            continue
        weight = 2 if (item.get("money_chain") or item.get("money_candidate")) else 1
        votes.setdefault(tab, {}).setdefault(bundle, 0)
        votes[tab][bundle] += weight
    out = {}
    for tab, info in first.items():
        tally = votes.get(tab) or {}
        final = max(sorted(tally), key=lambda key: tally[key]) if tally else info["bundle"]
        if not tally and tab in source_only:
            final = "members"  # the 원본 보기 screen lives under 길드관리; a name-based first guess must not park it elsewhere
        out[tab] = {
            "first": info["bundle"],
            "source": info["source"],
            "final": final,
            "changed": final != info["bundle"],
            "features": sorted(features.get(tab) or []),
        }
    return out


def bundle_reasons(doc: dict, tab_names: list[str]) -> list[str]:
    """Artifact check: every tab exactly once, bundles from the fixed list."""
    reasons = []
    rows = doc.get("tabs") if isinstance(doc, dict) else None
    if not isinstance(rows, list):
        return ["type:tabs"]
    seen = [row.get("tab_index") for row in rows]
    if sorted(seen) != list(range(1, len(tab_names) + 1)):
        reasons.append("tab_coverage")
    for row in rows:
        if row.get("first") not in BUNDLES or row.get("final") not in BUNDLES:
            reasons.append("bundle_not_allowed")
            break
    return reasons


def _header_signature(tab: dict) -> tuple:
    """Top-row labels and width: tabs made from one template (a tab per date) share it. Empty = no usable headers."""
    rows: dict[int, list[tuple[int, str]]] = {}
    for cell in tab["cells"].values():
        text = cell.get("cache")
        if cell["row"] <= 5 and not cell.get("has_formula") and isinstance(text, str) and text.strip():
            rows.setdefault(cell["row"], []).append((cell["col"], " ".join(text.split())))
    for row in sorted(rows):
        if len(rows[row]) >= 2:
            return (int(tab["max_col"]), tuple(text for _col, text in sorted(rows[row])))
    return ()


def sibling_mismatches(items: list[dict], prepared: list[dict]) -> list[dict]:
    """Tabs of the same shape that ended up in different places (slot or feature) need a person.

    Returns [{"tabs": [tab index...], "places": n}] per group. A tab made from the same template as another
    one is the same kind of record; the model flipping one of them (hit2: a sibling in participation, the rest in
    original view) is not a judgment, it is noise.
    """
    place: dict[str, tuple] = {}
    for item in items:
        if item.get("type") == "tab" or str(item.get("id") or "").startswith("tab:"):
            place[item.get("tab") or ""] = (item.get("decision"), item.get("slot"), item.get("feature"), item.get("part"))
    groups: dict[tuple, list[tuple[int, str]]] = {}
    for index, tab in enumerate(prepared, start=1):
        signature = _header_signature(tab)
        if signature and tab["name"] in place:
            groups.setdefault(signature, []).append((index, tab["name"]))
    out = []
    for members in groups.values():
        if len(members) >= 2 and len({place[name] for _i, name in members}) > 1:
            out.append({"tabs": [i for i, _n in members], "places": len({place[name] for _i, name in members})})
    return out
