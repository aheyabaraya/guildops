"""Classify workbook tab names into guild / bank / memo / unplaced.

The shipped entry is `python3 ax-agent/classify_any.py name1 name2 …`.
Reads ax-agent/intake_rules.json. First matching rule wins.
Output status stays proposed. Amount effect stays none.
Unplaced is never turned into source.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

RULES_PATH = Path(__file__).resolve().with_name("intake_rules.json")


def load_rules(path: Path | None = None) -> dict:
    return json.loads((path or RULES_PATH).read_text(encoding="utf-8"))


def classify_one(name: str, rules: dict | None = None) -> dict:
    data = rules or load_rules()
    tab = "" if name is None else str(name)
    hay = tab.strip().lower()
    area = "unplaced"
    rule_index = None
    for index, rule in enumerate(data.get("rules") or []):
        needles = rule.get("any") or []
        if any(str(needle).lower() in hay for needle in needles):
            area = rule.get("area") or "unplaced"
            rule_index = index
            break
    return {
        "tab": tab,
        "area": area,
        "rule_index": rule_index,
        "status": "proposed",
        "amount_effect": "none",
    }


def classify_workbook(tab_names: list[str], rules: dict | None = None) -> list[dict]:
    data = rules or load_rules()
    return [classify_one(name, data) for name in list(tab_names or [])]


def main(argv: list[str] | None = None) -> int:
    names = list(sys.argv[1:] if argv is None else argv)
    payload = classify_workbook(names)
    sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
