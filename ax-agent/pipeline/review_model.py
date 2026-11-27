"""Review model for the stop point (D82): evidence in, apply-review changes out.

Evidence per item: masked tab name and headers, R1C1 shapes with tab references turned into
T<n> and literals already masked, which tabs it reads, money flags, current assignment.
Output is schema-forced (`agent_review.schema.json`), checked item by item with the same
validation the server uses, cached by input hash, and only then written as a review file.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from pipeline.models import UsageMeter, build_runner, jsonl_sink
from pipeline.prompt_guard import shape_violations

from product.service.triage import validate_item_decision
from product.service.triage_headers import label_text
from product.service.triage_model import (
    PROMPT_SEPARATOR,
    ModelTriageError,
    _context_mod,
    opaque_id_maps,
    parse_model_stdout,
    rewrite_model_reason,
)

ROOT = Path(__file__).resolve().parents[2]
SCHEMA_PATH = ROOT / "ax-agent" / "model-output" / "agent_review.schema.json"
NODE = "human_packet"
APPLICATION = "guildops-service"
WORK_UNIT = "agent_review"
REVIEWER = "agent-review"
MAX_ATTEMPTS = 3  # D88: first try + at most two automatic retries
MAX_SHAPES = 3
MAX_HEADERS = 5
EVIDENCE = frozenset({"header", "formula_shape", "dependency", "money_flag", "tab_kind", "placement", "functions", "duplicate"})
SHEET_REF_RE = re.compile(r"'((?:[^']|'')+)'!|(?<![\w.\]\"'])([^\W\d][\w.]*)!")


def schema() -> dict:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def sanitize_shape(shape: str, positions: dict[str, int]) -> str | None:
    """Tab names in a shape become T<n> (T0 for a tab not in this workbook). None if still unsafe."""

    def swap(match: re.Match) -> str:
        name = match.group(1).replace("''", "'") if match.group(1) is not None else match.group(2)
        return f"T{positions.get(name, 0)}!"

    text = SHEET_REF_RE.sub(swap, shape or "")
    return None if shape_violations(text) else text


def origin_token(proposed_by: str) -> str:
    text = str(proposed_by or "")
    if text.startswith("rule(model_failed"):
        return "model_failed"
    if text.startswith("model_rejected"):
        return "model_rejected"
    if text == "model":
        return "model"
    return "rule"


def _safe_label(text: str) -> str:
    return label_text(text or "")


def review_payload(packet: dict, definition: dict, forward: dict[str, str], feedback: dict[str, str] | None = None) -> list[dict]:
    """feedback: item id -> `rejected` | `still_unresolved` from the previous attempt (D88 retry)."""
    feedback = feedback or {}
    tabs = definition.get("tabs") or []
    positions = {tab["name"]: index for index, tab in enumerate(tabs, start=1)}
    tab_by_name = {tab["name"]: tab for tab in tabs}
    families = {family.get("id"): family for family in definition.get("families") or []}
    by_tab_families: dict[str, list[dict]] = {}
    for family in definition.get("families") or []:
        by_tab_families.setdefault(family.get("tab") or "", []).append(family)
    read_by: dict[str, set[str]] = {}
    for family in definition.get("families") or []:
        for name in family.get("depends_on_tabs") or []:
            if name != family.get("tab"):
                read_by.setdefault(name, set()).add(f"T{positions.get(family.get('tab') or '', 0)}")
    peers: dict[str, list[str]] = {}
    money_in_tab: dict[str, int] = {}
    for item in packet.get("items") or []:
        name = item.get("tab") or ""
        peers.setdefault(name, []).append(forward[item["id"]])
        if item.get("type") == "family" and (item.get("money_chain") or item.get("money_candidate")):
            money_in_tab[name] = money_in_tab.get(name, 0) + 1
    payload = []
    for item in packet.get("items") or []:
        tab_name = item.get("tab") or ""
        tab = tab_by_name.get(tab_name) or {}
        if item.get("type") == "family":
            fam_id = (item.get("id") or "").split(":", 1)[-1]
            members = [families[fam_id]] if fam_id in families else []
        elif item.get("type") == "tab":
            members = by_tab_families.get(tab_name, [])
        else:
            members = []
        shapes, reads, functions = [], set(), set()
        for family in members:
            functions.update(family.get("functions") or [])
            for name in family.get("depends_on_tabs") or []:
                reads.add(f"T{positions.get(name, 0)}")
            if len(shapes) < MAX_SHAPES:
                clean = sanitize_shape(family.get("r1c1") or "", positions)
                if clean:
                    shapes.append(clean)
        payload.append(
            {
                "id": forward[item["id"]],
                "type": item.get("type"),
                "tab": _safe_label(tab_name),
                "tab_ref": f"T{positions.get(tab_name, 0)}",
                "tab_kind": tab.get("calc_role") or "none",
                "headers": [_safe_label(text) for text in (item.get("headers") or [])[:MAX_HEADERS]],
                "decision": item.get("decision"),
                "slot": item.get("slot"),
                "feature": item.get("feature"),
                "part": item.get("part"),
                "origin": origin_token(item.get("proposed_by")),
                "money_chain": bool(item.get("money_chain")),
                "money_candidate": bool(item.get("money_candidate")),
                "functions": sorted(functions)[:20],
                "shapes": shapes,
                "reads": sorted(reads),
                "read_by": sorted(read_by.get(tab_name, set())),
                "tab_money_families": money_in_tab.get(tab_name, 0),
                "tab_peers": [peer for peer in peers.get(tab_name, []) if peer != forward[item["id"]]][:30],
            }
        )
        if item["id"] in feedback:
            payload[-1]["feedback"] = feedback[item["id"]]
    return payload


def build_prompt(payload: list[dict]) -> tuple[str, str]:
    text, digest = _context_mod().render_context(NODE, APPLICATION, WORK_UNIT)
    body = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True)
    return f"{text.rstrip()}\n{PROMPT_SEPARATOR}\n{body}\n", digest


def input_hash(payload: list[dict], context_digest: str) -> str:
    blob = context_digest + json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def _snapshot(item: dict) -> tuple:
    return (item.get("decision"), item.get("slot"), item.get("feature"), item.get("part"))


def changes_from_proposals(packet: dict, raw_items: list, reverse: dict[str, str]) -> tuple[list[dict], list[str]]:
    """Keep only proposals that pass the server's own item validation and change something.

    Returns (changes, rejected ids). An unknown or malformed id counts as rejected with id "".
    """
    by_id = {item["id"]: item for item in packet.get("items") or []}
    seen: set[str] = set()
    changes: list[dict] = []
    rejected: list[str] = []
    for raw in raw_items or []:
        if not isinstance(raw, dict) or not isinstance(raw.get("id"), str):
            rejected.append("")
            continue
        item_id = reverse.get(raw["id"], raw["id"])
        item = by_id.get(item_id)
        if item is None or item_id in seen:
            rejected.append("")
            continue
        seen.add(item_id)
        patch = {
            "decision": raw.get("decision"),
            "slot": raw.get("slot"),
            "feature": raw.get("feature"),
            "part": raw.get("part"),
            "reason": rewrite_model_reason(raw.get("reason"), reverse) or "agent_review",
        }
        if patch["decision"] in {"keep", "discard", "unresolved"}:
            patch["part"] = None
        if (patch["decision"], patch["slot"], patch["feature"], patch["part"]) == _snapshot(item):
            continue
        if validate_item_decision(item, patch, proposed_by="human"):
            rejected.append(item_id)
            continue
        evidence = [code for code in (raw.get("evidence") or []) if code in EVIDENCE]
        changes.append(dict(patch, id=item_id, evidence=",".join(sorted(set(evidence))) or "model"))
    return changes, rejected


def still_unresolved(packet: dict, changes: list[dict]) -> list[str]:
    changed = {change["id"]: change["decision"] for change in changes}
    return [
        item["id"]
        for item in packet.get("items") or []
        if changed.get(item["id"], item.get("decision")) == "unresolved"
    ]


def model_review(state, packet: dict, definition: dict, digest: str, cost: dict):
    """Returns (review | None, cost, issue_codes, attempts).

    D88: if a reply leaves unresolved items or proposes changes the server refuses, ask again with
    that feedback on the items, at most twice more. The best attempt (fewest unresolved, then
    fewest refused) becomes the review. None only when every attempt failed to answer.
    """
    from pipeline.models import CLIENT_OVERRIDE

    forward, reverse = opaque_id_maps(packet.get("items") or [])
    cache_dir = Path(state["model_cache_dir"]) / "review-model"
    meter = UsageMeter()
    sink = jsonl_sink(Path(state["work_dir"]) / state["guild"] / "model_usage.jsonl")
    runner = None
    feedback: dict[str, str] = {}
    best = None
    errors: list[str] = []
    attempts = 0
    while attempts < MAX_ATTEMPTS:
        attempts += 1
        payload = review_payload(packet, definition, forward, feedback)
        prompt, context_digest = build_prompt(payload)
        # The attempt number is part of the key: a retry never replays the previous answer,
        # and a later rerun of the same run replays each attempt as it was.
        key = input_hash(payload, context_digest + (f"#attempt{attempts}" if attempts > 1 else ""))
        cache_path = cache_dir / f"{key}.json"
        if cache_path.is_file():
            raw_items = json.loads(cache_path.read_text(encoding="utf-8")).get("items") or []
        else:
            if runner is None:
                runner = build_runner(
                    state.get("model") or "none", schema(), meter=meter, sink=sink,
                    client=CLIENT_OVERRIDE["client"], profile_name=state.get("model_profile"),
                )
            try:
                raw_items, _meta = parse_model_stdout(runner(prompt))
            except ModelTriageError as exc:
                errors.append(exc.code)
                if exc.code in {"prompt_guard"}:
                    break
                continue
            cache_dir.mkdir(parents=True, exist_ok=True)
            cache_path.write_text(json.dumps({"hash": key, "items": raw_items}, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        changes, rejected = changes_from_proposals(packet, raw_items, reverse)
        remaining = still_unresolved(packet, changes)
        score = (len(remaining), len(rejected))
        if best is None or score < best[0]:
            best = (score, changes, key, rejected)
        if not remaining and not rejected:
            break
        feedback = {item_id: "still_unresolved" for item_id in remaining}
        feedback.update({item_id: "rejected" for item_id in rejected if item_id})
    codes: list[tuple[str, str, int]] = []
    if best is None:
        codes.append(("model_failed", f"review:{errors[-1] if errors else 'runner'}", 1))
        return None, meter.merge_into(cost), codes, attempts
    _score, changes, key, rejected = best
    if rejected:
        codes.append(("model_rejected", "review", len(rejected)))
    review = {"attempts": attempts, "changes": changes, "input_hash": key, "packet_hash": digest, "reviewer": REVIEWER}
    return review, meter.merge_into(cost), codes, attempts
