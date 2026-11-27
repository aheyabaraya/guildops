"""Compare a run's classification with a reference confirmed binding (D89 measurement). Counts only."""

from __future__ import annotations

import copy
import json
from pathlib import Path

from product.service.triage import apply_item_decision

FIELDS = ("decision", "slot", "feature", "part")


def effective_items(run_dir: Path, packets_dir: Path, guild: str, packet_hash: str) -> list[dict]:
    """The packet after the run's review, applied in memory (also when the run was not confirmed)."""
    packet = json.loads((packets_dir / guild / f"{packet_hash}.json").read_text(encoding="utf-8"))
    items = copy.deepcopy(packet.get("items") or [])
    review_path = run_dir / "review.json"
    if review_path.is_file():
        by_id = {item["id"]: item for item in items}
        for change in json.loads(review_path.read_text(encoding="utf-8")).get("changes") or []:
            item = by_id.get(change.get("id"))
            if item is not None:
                apply_item_decision(item, {key: change.get(key) for key in (*FIELDS, "reason")}, proposed_by="human")
    return items


def compare(items: list[dict], reference: list[dict]) -> dict:
    ref = {item["id"]: tuple(item.get(key) for key in FIELDS) for item in reference}
    got = {item["id"]: tuple(item.get(key) for key in FIELDS) for item in items}
    common = sorted(set(ref) & set(got))
    same = sum(1 for key in common if ref[key] == got[key])
    same_decision = sum(1 for key in common if ref[key][0] == got[key][0])
    money_ids = {item["id"] for item in reference if item.get("money_chain") or item.get("money_candidate")}
    money_common = [key for key in common if key in money_ids]
    return {
        "items": len(common),
        "same": same,
        "same_rate": round(same / len(common), 4) if common else None,
        "same_decision": same_decision,
        "money_items": len(money_common),
        "money_same": sum(1 for key in money_common if ref[key] == got[key]),
        "unresolved_left": sum(1 for value in got.values() if value[0] == "unresolved"),
        "missing_ids": len(set(ref) - set(got)),
        "extra_ids": len(set(got) - set(ref)),
    }
