"""Classify sheet names into the first-screen frame.

The shipped entry is `python3 ax-agent/classify_frame.py`.
Output status stays proposed. Amount effect stays none.
No new tables, no identity merge, no posted amounts.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / "ax-agent" / "model-context" / "applications" / "guildops-service.json"

GAMES = ("zeus", "lordsnine", "hit2")


def load_pack(path: Path | None = None) -> dict:
    return json.loads((path or PACK).read_text(encoding="utf-8"))


def _match(sheet: dict, name: str) -> int:
    target = str(sheet.get("name") or "").strip()
    if not target:
        return 0
    if sheet.get("match") == "name_contains":
        return len(target) if target in name else 0
    return len(target) if name.strip() == target else 0


def placement(game: str, name: str, pack: dict | None = None) -> dict | None:
    data = pack or load_pack()
    best = None
    best_len = 0
    for cluster in data.get("remainder_clusters") or []:
        for sheet in cluster.get("sheets") or []:
            if sheet.get("game") != game:
                continue
            score = _match(sheet, name)
            if score > best_len:
                best_len = score
                best = {
                    "cluster": cluster["id"],
                    "destination": sheet["destination"],
                    "surface": cluster.get("surface") or "",
                    "role": sheet.get("role") or cluster.get("role") or "",
                    "sheet": name,
                }
    return best


def _slots() -> dict:
    return {
        "self_status": [],
        "central": [],
        "combat_power": [],
        "roster_auxiliary": [],
        "memo": [],
    }


def classify_names(game: str, names: list[str] | None, pack: dict | None = None) -> dict:
    data = pack or load_pack()
    slots = _slots()
    unplaced = []
    for raw in names or []:
        name = str(raw or "").strip()
        if not name:
            continue
        found = placement(game, name, data)
        if found is None:
            unplaced.append(name)
            continue
        slots[found["cluster"]].append(found)
    empty = not any(slots.values()) and not unplaced
    return {
        "status": "proposed",
        "amount_effect": "none",
        "empty_frame": empty,
        "first_screen": list(data.get("first_screen") or ["week", "bank"]),
        "sheet_reader": data.get("sheet_reader") or "secondary",
        "game": game if game in GAMES else "",
        "slots": slots,
        "unplaced": unplaced,
    }


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    game = ""
    names: list[str] = []
    index = 0
    while index < len(args):
        item = args[index]
        if item == "--game" and index + 1 < len(args):
            game = args[index + 1]
            index += 2
            continue
        if item == "--sheets" and index + 1 < len(args):
            names = [part.strip() for part in args[index + 1].split(",") if part.strip()]
            index += 2
            continue
        if item == "--empty":
            names = []
            index += 1
            continue
        index += 1
    if game not in GAMES:
        game = ""
        names = []
    try:
        payload = classify_names(game, names)
    except Exception:
        payload = {
            "status": "proposed",
            "amount_effect": "none",
            "empty_frame": True,
            "first_screen": ["week", "bank"],
            "sheet_reader": "secondary",
            "game": "",
            "slots": _slots(),
            "unplaced": [],
            "reason": "failed",
        }
    sys.stdout.write(json.dumps(payload, ensure_ascii=False, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
