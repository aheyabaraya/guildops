"""Missing tab references (D91): which existing tab a broken reference most likely meant.

Rules first (closest name, wide enough). With a model mode the AI picks from the remaining tabs by
name, columns and headers (D86 labels only, no cell values). The answer is only a candidate: the
plan re-points the formulas and recomputes; it applies the fix only when no needed result changes,
otherwise the guide asks a person with the measured change.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from pipeline.models import UsageMeter, build_runner, jsonl_sink
from pipeline.prompt_guard import shape_violations

from product.service import calc_plan as plan_mod
from product.service.formula.workbook import formula_r1c1
from product.service.triage_headers import label_text
from product.service.triage_model import PROMPT_SEPARATOR, ModelTriageError, _context_mod, parse_model_stdout

ROOT = Path(__file__).resolve().parents[2]
SCHEMA_PATH = ROOT / "ax-agent" / "model-output" / "missing_tab.schema.json"
NODE = "findings"
APPLICATION = "guildops-service"
WORK_UNIT = "missing_tab"
MAX_ATTEMPTS = 3  # D88
MAX_SHAPES = 3
MAX_HEADERS = 8


def schema() -> dict:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def _headers(tab: dict) -> list[str]:
    rows: dict[int, list[tuple[int, str]]] = {}
    for cell in tab["cells"].values():
        if cell.get("has_formula") or cell["row"] > 5:
            continue
        value = cell.get("cache")
        if isinstance(value, str) and value.strip():
            rows.setdefault(cell["row"], []).append((cell["col"], value))
    for row in sorted(rows):
        if len(rows[row]) >= 2:
            labels = [label_text(text) for _col, text in sorted(rows[row])]
            return [text for text in labels if text][:MAX_HEADERS]
    return []


def _shape(text: str, col: int, row: int, missing: str, positions: dict[str, int]) -> str | None:
    shape = formula_r1c1(text, col, row)
    for name, index in sorted(positions.items(), key=lambda kv: -len(kv[0])):
        shape = shape.replace(f"'{name}'!", f"T{index}!").replace(f"{name}!", f"T{index}!")
    shape = shape.replace(f"'{missing}'!", "T0!").replace(f"{missing}!", "T0!")
    return None if shape_violations(shape) else shape


def payload(prepared: list[dict], found: dict[str, dict]) -> tuple[list[dict], dict[str, str]]:
    positions = {tab["name"]: int(tab["position"]) for tab in prepared}
    by_name = {tab["name"]: tab for tab in prepared}
    candidates = [
        {"tab_ref": f"T{positions[tab['name']]}", "tab": label_text(tab["name"]), "headers": _headers(tab), "columns": tab["max_col"]}
        for tab in prepared
    ]
    items, ids = [], {}
    for n, (missing, entry) in enumerate(sorted(found.items()), start=1):
        item_id = f"m{n}"
        ids[item_id] = missing
        shapes, functions = [], set()
        for key in sorted(entry["cells"]):
            tab = by_name[key[0]]
            info = next((i for i in tab["work"].values() if (i["item"]["col"], i["item"]["row"]) == (key[1], key[2])), None)
            if info is None:
                continue
            functions |= plan_mod._functions(info)
            if len(shapes) < MAX_SHAPES:
                shape = _shape(info["item"].get("formula") or "", key[1], key[2], missing, positions)
                if shape and shape not in shapes:
                    shapes.append(shape)
        items.append(
            {
                "id": item_id,
                "tab": label_text(missing),
                "shapes": shapes,
                "functions": sorted(functions),
                "columns": [f"c{c}" for c in range(1, entry["max_col"] + 1)][-6:],
                "from": sorted(f"T{positions[name]}" for name in entry["from"]),
                "candidates": candidates,
            }
        )
    return items, ids


def choose(state, prepared: list[dict], cost: dict) -> tuple[dict[str, dict], dict, list[tuple[str, str, int]]]:
    """missing tab -> {"id", "target", "source"}; model answer when valid, else the rule candidate."""
    from pipeline.models import CLIENT_OVERRIDE

    found = plan_mod.missing_tab_refs(prepared)
    if not found:
        return {}, cost, []
    items, ids = payload(prepared, found)
    by_ref = {f"T{int(tab['position'])}": tab["name"] for tab in prepared}
    out = {}
    for item_id, missing in ids.items():
        rule = plan_mod.rule_candidate(missing, found[missing], prepared)
        out[missing] = {"id": item_id, "target": rule, "source": "rule" if rule else "none"}
    mode = state.get("model") or "none"
    if mode == "none":
        return out, cost, []
    text, digest = _context_mod().render_context(NODE, APPLICATION, WORK_UNIT)
    body = json.dumps(items, ensure_ascii=False, indent=2, sort_keys=True)
    prompt = f"{text.rstrip()}\n{PROMPT_SEPARATOR}\n{body}\n"
    key = hashlib.sha256((digest + json.dumps(items, ensure_ascii=False, sort_keys=True)).encode("utf-8")).hexdigest()
    cache_path = Path(state["model_cache_dir"]) / "missing-tab" / f"{key}.json"
    meter = UsageMeter()
    codes: list[tuple[str, str, int]] = []
    answer = None
    if cache_path.is_file():
        answer = json.loads(cache_path.read_text(encoding="utf-8")).get("items") or []
    elif mode != "cache":
        sink = jsonl_sink(Path(state["work_dir"]) / state["guild"] / "model_usage.jsonl")
        runner = build_runner(mode, schema(), meter=meter, sink=sink, client=CLIENT_OVERRIDE["client"],
                              profile_name=state.get("model_profile"))
        errors = []
        for _attempt in range(MAX_ATTEMPTS):
            try:
                answer, _meta = parse_model_stdout(runner(prompt))
                break
            except ModelTriageError as exc:
                errors.append(exc.code)
                if exc.code == "prompt_guard":
                    break
        if answer is None:
            codes.append(("model_failed", f"missing_tab:{errors[-1] if errors else 'runner'}", 1))
        else:
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            cache_path.write_text(json.dumps({"hash": key, "items": answer}, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                                  encoding="utf-8")
    for row in answer or []:
        if not isinstance(row, dict) or row.get("id") not in ids:
            continue
        missing = ids[row["id"]]
        ref = row.get("tab_ref")
        if ref is None:
            out[missing] = {"id": row["id"], "target": None, "source": "model"}
        elif ref in by_ref and by_ref[ref] != missing:
            out[missing] = {"id": row["id"], "target": by_ref[ref], "source": "model"}
    return out, meter.merge_into(cost), codes
