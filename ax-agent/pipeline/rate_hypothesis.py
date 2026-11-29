"""Model pointers for the groups no pattern could prove (work unit `rate_hypothesis`, node implement).

The model sees only tab names and headers (D86): for each group still unexplained, which other tab and which column
header the number may have come from. It never sees a cell value and never says a number. The answer is only a pointer:
`rate_evidence` looks where it points with the same proof every pattern has to pass, and a pointer the proof does not
support is dropped and counted.

Off by default (min, 2026-11-29): the step runs only when `GUILDOPS_RATE_HYPOTHESIS=1` is set for the worker, besides a
model being on. Without it nothing is sent to a model for this unit. A pointer that is proven stays in the layout (`derived.evidence`, source
`model_hypothesis`) and is proven again by the next run, so the next upload does not need the model for it.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

from pipeline.models import UsageMeter, build_runner, jsonl_sink

from product.service.triage_headers import label_text
from product.service.triage_model import PROMPT_SEPARATOR, ModelTriageError, _context_mod, parse_model_stdout

ROOT = Path(__file__).resolve().parents[2]
SCHEMA_PATH = ROOT / "ax-agent" / "model-output" / "rate_hypothesis.schema.json"
NODE = "implement"
APPLICATION = "guildops-service"
WORK_UNIT = "rate_hypothesis"
MAX_ATTEMPTS = 3  # D88
MAX_HEADERS = 8
MAX_TABS = 40
ASKED = ("rate_no_evidence", "rate_ambiguous")


ENV_FLAG = "GUILDOPS_RATE_HYPOTHESIS"


def enabled(env=None) -> bool:
    """Explicit opt-in: the pointer step is not part of a normal run."""
    return (os.environ if env is None else env).get(ENV_FLAG, "") == "1"


def schema() -> dict:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def headers_of(tab: dict) -> list[str]:
    rows: dict[int, list[tuple[int, str]]] = {}
    for cell in tab["cells"].values():
        if cell.get("has_formula") or cell["row"] > 5:
            continue
        value = cell.get("cache")
        if isinstance(value, str) and value.strip() and value != "BLANK":
            rows.setdefault(cell["row"], []).append((cell["col"], value))
    for row in sorted(rows):
        if len(rows[row]) >= 2:
            return [text for text in (label_text(t) for _c, t in sorted(rows[row])) if text][:MAX_HEADERS]
    return []


def asked_groups(proposal: dict) -> list[dict]:
    return [
        g for g in ((proposal.get("layout") or {}).get("groups") or [])
        if g["shape"] == "rate_rows" and not g.get("derived") and g.get("rate_facts") and (g.get("rate") or {}).get("reason") in ASKED
    ]


def payload(groups: list[dict], prepared: list[dict]) -> tuple[list[dict], dict, dict]:
    """(items, id -> group key, tab_ref -> (tab index, headers)). Names and headers raw (D86), no values."""
    items, ids, tabs = [], {}, {}
    own = {g["tab"] for g in groups}
    for number, group in enumerate(groups, start=1):
        item_id = f"i{number:04d}"
        tab = prepared[group["tab_index"] - 1]
        items.append({
            "id": item_id, "kind": "group", "tab_ref": f"T{group['tab_index']}", "tab": tab["name"], "headers": headers_of(tab),
            "digits": int(group["rate_facts"]["digits"]), "rows": len(group["amounts"]), "reason": group["rate"]["reason"],
        })
        ids[item_id] = (group["tab"], "".join(ch for ch in group["amounts"][0]["amount_cell"] if ch.isalpha()))
    for index, tab in enumerate(prepared, start=1):
        if tab["name"] in own or len(tabs) >= MAX_TABS:
            continue
        typed = sum(1 for v in tab["inputs"].values() if isinstance(v, (int, float)) and not isinstance(v, bool))
        if typed < 3:
            continue
        heads = headers_of(tab)
        tabs[f"T{index}"] = (index, heads)
        items.append({"id": f"i{9000 + index}", "kind": "tab", "tab_ref": f"T{index}", "tab": tab["name"], "headers": heads})
    return items, ids, tabs


def choose(state, proposal: dict, prepared: list[dict], cost: dict) -> tuple[dict, dict, list[tuple[str, str, int]]]:
    """-> ({group key: hint}, cost, issue codes). A hint is {"tab_index", "column_label"}; the proof decides later."""
    from pipeline.models import CLIENT_OVERRIDE

    groups = asked_groups(proposal)
    mode = state.get("model") or "none"
    if not groups or mode == "none" or not enabled():
        return {}, cost, []
    items, ids, tabs = payload(groups, prepared)
    if not tabs:
        return {}, cost, []
    text, digest = _context_mod().render_context(NODE, APPLICATION, WORK_UNIT)
    body = json.dumps(items, ensure_ascii=False, indent=2, sort_keys=True)
    prompt = f"{text.rstrip()}\n{PROMPT_SEPARATOR}\n{body}\n"
    key = hashlib.sha256((digest + json.dumps(items, ensure_ascii=False, sort_keys=True)).encode("utf-8")).hexdigest()
    cache_path = Path(state["model_cache_dir"]) / "rate-hypothesis" / f"{key}.json"
    meter = UsageMeter()
    codes: list[tuple[str, str, int]] = []
    answer = None
    if cache_path.is_file():
        answer = json.loads(cache_path.read_text(encoding="utf-8")).get("items") or []
    elif mode != "cache":
        sink = jsonl_sink(Path(state["work_dir"]) / state["guild"] / "model_usage.jsonl")
        runner = build_runner(mode, schema(), meter=meter, sink=sink, client=CLIENT_OVERRIDE["client"], profile_name=state.get("model_profile"))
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
            codes.append(("model_failed", f"rate_hypothesis:{errors[-1] if errors else 'runner'}", 1))
        else:
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            cache_path.write_text(json.dumps({"hash": key, "items": answer}, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    hints: dict = {}
    for row in answer or []:
        if not isinstance(row, dict) or row.get("id") not in ids:
            continue
        ref = row.get("source_tab_ref")
        if ref not in tabs:
            continue
        index, heads = tabs[ref]
        label = row.get("column_header")
        hints[ids[row["id"]]] = {"tab_index": index, "column_label": label if label in heads else None}
    return hints, meter.merge_into(cost), codes
