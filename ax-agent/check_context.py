"""Check work-unit model packs against output schema and triage constants."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
GUILD = ROOT.parent
if str(GUILD) not in sys.path:
    sys.path.insert(0, str(GUILD))

from product.service.triage import (  # noqa: E402
    DECISIONS,
    DISCARD_REASON_VALUES,
    FEATURE_PARTS,
    FEATURES,
    SLOTS,
)

WORK_UNIT_HEADINGS = [
    "## 이 일의 목적",
    "## 받는 입력",
    "## 판단 순서",
    "## 답하는 칸",
    "## 허용 값",
    "## 하지 않는 것",
    "## 예시",
]
PACK_KEY = {
    "자리": "slots",
    "기능": "features",
    "부분": "parts",
    "버림 이유": "discard_reasons",
}


def _checker():
    spec = importlib.util.spec_from_file_location(
        "ax_agent_check_node_output",
        ROOT / "check_node_output.py",
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def pack_path(work_unit: str) -> Path:
    return ROOT / "model-context" / "work_units" / f"{work_unit}.md"


def schema_path(work_unit: str) -> Path:
    return ROOT / "model-output" / f"{work_unit}.schema.json"


def check_headings(text: str) -> list[str]:
    positions = []
    lines = text.splitlines()
    for heading in WORK_UNIT_HEADINGS:
        found = None
        for index, line in enumerate(lines):
            if line.strip() == heading:
                found = index
                break
        if found is None:
            return ["missing_heading"]
        positions.append(found)
    for index in range(len(positions) - 1):
        if positions[index] >= positions[index + 1]:
            return ["heading_order"]
    return []


def parse_allowed_lists(text: str) -> dict[str, list[str]]:
    empty = {key: [] for key in PACK_KEY.values()}
    if "## 허용 값" not in text:
        return empty
    section = text.split("## 허용 값", 1)[1]
    if "\n## " in section:
        section = section.split("\n## ", 1)[0]
    result = {key: [] for key in PACK_KEY.values()}
    current = None
    for line in section.splitlines():
        stripped = line.strip()
        label = stripped[:-1].strip() if stripped.endswith(":") else ""
        if label in PACK_KEY:
            current = PACK_KEY[label]
            continue
        if current and stripped.startswith("- "):
            result[current].append(stripped[2:].strip())
    return result


def parse_example_payloads(text: str) -> list:
    if "## 예시" not in text:
        return []
    section = text.split("## 예시", 1)[1]
    payloads = []
    parts = section.split("```json")
    for block in parts[1:]:
        raw = block.split("```", 1)[0]
        payloads.append(json.loads(raw))
    return payloads


def parse_examples(text: str) -> list:
    examples = []
    for data in parse_example_payloads(text):
        if isinstance(data, dict) and isinstance(data.get("items"), list):
            examples.extend(item for item in data["items"] if isinstance(item, dict))
        elif isinstance(data, dict):
            examples.append(data)
        elif isinstance(data, list):
            examples.extend(item for item in data if isinstance(item, dict))
    return examples


def item_schema(schema: dict) -> dict:
    props = schema.get("properties") if isinstance(schema.get("properties"), dict) else {}
    items_field = props.get("items") if isinstance(props.get("items"), dict) else {}
    inner = items_field.get("items")
    if isinstance(inner, dict):
        return inner
    fallback = schema.get("items")
    return fallback if isinstance(fallback, dict) else {}


def schema_enums(schema: dict) -> dict[str, list]:
    props = item_schema(schema).get("properties") or {}

    def clean(enum):
        if not isinstance(enum, list):
            return []
        return [item for item in enum if item is not None]

    defs = schema.get("$defs") or {}
    discard = defs.get("discard_reason") or {}
    return {
        "slots": clean((props.get("slot") or {}).get("enum")),
        "features": clean((props.get("feature") or {}).get("enum")),
        "parts": clean((props.get("part") or {}).get("enum")),
        "decisions": list((props.get("decision") or {}).get("enum") or []),
        "discard_reasons": list(discard.get("enum") or []),
    }


def check_allowed_lists(work_unit: str) -> list[str]:
    path = pack_path(work_unit)
    schema_file = schema_path(work_unit)
    if not path.is_file():
        return ["missing_pack"]
    if not schema_file.is_file():
        return ["missing_schema"]
    text = path.read_text(encoding="utf-8")
    schema = json.loads(schema_file.read_text(encoding="utf-8"))
    pack_lists = parse_allowed_lists(text)
    enums = schema_enums(schema)
    expected = {
        "slots": list(SLOTS),
        "features": list(FEATURES),
        "parts": list(FEATURE_PARTS),
        "discard_reasons": list(DISCARD_REASON_VALUES),
    }
    reasons = []
    for key, values in expected.items():
        if pack_lists.get(key) != values:
            reasons.append(f"pack_mismatch:{key}")
        if enums.get(key) != values:
            reasons.append(f"schema_mismatch:{key}")
    if enums.get("decisions") != list(DECISIONS):
        reasons.append("schema_mismatch:decisions")
    return list(dict.fromkeys(reasons))


def check_examples(work_unit: str) -> list[str]:
    path = pack_path(work_unit)
    schema_file = schema_path(work_unit)
    if not path.is_file():
        return ["missing_pack"]
    if not schema_file.is_file():
        return ["missing_schema"]
    text = path.read_text(encoding="utf-8")
    schema = json.loads(schema_file.read_text(encoding="utf-8"))
    payloads = parse_example_payloads(text)
    examples = parse_examples(text)
    if len(examples) < 4:
        return ["missing_examples"]
    seen = {item.get("decision") for item in examples}
    reasons = []
    if seen != {"keep", "combine", "discard", "unresolved"}:
        reasons.append("example_decisions")
    checker = _checker()
    for index, payload in enumerate(payloads):
        local: list[str] = []
        checker._validate(payload, schema, f"example[{index}]", local)
        reasons.extend(local)
    return list(dict.fromkeys(reasons))


def check_work_unit(work_unit: str) -> list[str]:
    path = pack_path(work_unit)
    if not path.is_file():
        return ["missing_pack"]
    text = path.read_text(encoding="utf-8")
    reasons = []
    reasons.extend(check_headings(text))
    reasons.extend(check_allowed_lists(work_unit))
    reasons.extend(check_examples(work_unit))
    return list(dict.fromkeys(reasons))


def main(argv: list[str]) -> int:
    work_unit = argv[1] if len(argv) > 1 else "feature_split"
    reasons = check_work_unit(work_unit)
    if reasons:
        sys.stdout.write("REJECT " + " ".join(reasons) + "\n")
        return 1
    sys.stdout.write("ACCEPT\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
