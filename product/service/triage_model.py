"""Model overlay for keep/combine/discard. Injected runner in tests. No cell values."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from product.service.triage_headers import headers_for_binding, redact_label

ROOT = Path(__file__).resolve().parents[2]
SCHEMA_PATH = ROOT / "ax-agent" / "model-output" / "feature_split.schema.json"
DEFAULT_CACHE_DIR = ROOT / "var" / "ax-runs" / "triage"
DEFAULT_MODEL = "claude-haiku-5-5"
JSON_ONLY_PROMPT = "출력은 JSON 객체 하나뿐이다. 설명 문장을 쓰지 않는다."
ERROR_DETAIL_LIMIT = 200
PROMPT_SEPARATOR = "-----"
TRIAGE_NODE = "structure"
TRIAGE_APPLICATION = "guildops-service"
TRIAGE_WORK_UNIT = "feature_split"
FENCE_RE = re.compile(r"```json\s*\r?\n(.*?)```", re.DOTALL | re.IGNORECASE)
FORBIDDEN_MODEL_KEYS = {
    "value",
    "values",
    "formula",
    "formula_text",
    "text",
    "amount",
    "nickname",
    "cells_values",
    "cached",
    "computed",
    "literal",
}


class ModelTriageError(Exception):
    """Runner, parse, or shape failure. code is a short token for logs and the CLI."""

    def __init__(self, code: str, detail: str = ""):
        self.code = code
        self.detail = detail or ""
        super().__init__(detail or code)


def clip_error_detail(*parts: str, limit: int = ERROR_DETAIL_LIMIT) -> str:
    for part in parts:
        text = (part or "").strip()
        if text:
            return text[:limit]
    return ""


def _context_mod():
    spec = importlib.util.spec_from_file_location(
        "ax_agent_context_for_node",
        ROOT / "ax-agent" / "context_for_node.py",
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def schema_text() -> str:
    return SCHEMA_PATH.read_text(encoding="utf-8")


def schema_hash() -> str:
    return hashlib.sha256(SCHEMA_PATH.read_bytes()).hexdigest()


def default_local_runner(prompt: str) -> str:
    cmd = [
        "claude",
        "-p",
        "--model",
        DEFAULT_MODEL,
        "--output-format",
        "json",
        "--json-schema",
        schema_text(),
        "--tools",
        "",
        "--strict-mcp-config",
        "--append-system-prompt",
        JSON_ONLY_PROMPT,
    ]
    with tempfile.TemporaryDirectory() as tmp:
        try:
            result = subprocess.run(
                cmd,
                input=prompt,
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
                cwd=tmp,
            )
        except OSError as exc:
            raise ModelTriageError("runner", clip_error_detail(str(exc)) or "runner") from exc
    stdout = result.stdout or ""
    stderr = result.stderr or ""
    loaded = _try_load_json(stdout.strip())
    is_error = result.returncode != 0
    result_text = ""
    if isinstance(loaded, dict) and loaded.get("is_error") is True:
        is_error = True
        if isinstance(loaded.get("result"), str):
            result_text = loaded["result"]
    if is_error:
        raise ModelTriageError("runner", clip_error_detail(stderr, result_text) or "runner")
    if not stdout.strip():
        raise ModelTriageError("parse")
    return stdout


def first_balanced_json(text: str) -> str | None:
    start = None
    for index, char in enumerate(text):
        if char in "{[":
            start = index
            break
    if start is None:
        return None
    depth = 0
    in_str = False
    escape = False
    for index in range(start, len(text)):
        char = text[index]
        if in_str:
            if escape:
                escape = False
            elif char == "\\":
                escape = True
            elif char == '"':
                in_str = False
            continue
        if char == '"':
            in_str = True
            continue
        if char in "{[":
            depth += 1
        elif char in "}]":
            depth -= 1
            if depth == 0:
                return text[start : index + 1]
            if depth < 0:
                return None
    return None


def extract_json_blob(text: str) -> str:
    blob = (text or "").strip()
    if not blob:
        raise ModelTriageError("parse")
    match = FENCE_RE.search(blob)
    if match:
        inner = match.group(1).strip()
        if inner:
            return inner
    found = first_balanced_json(blob)
    if not found:
        raise ModelTriageError("parse")
    return found


def loads_json_payload(text: str):
    blob = extract_json_blob(text)
    try:
        return json.loads(blob)
    except json.JSONDecodeError:
        nested = first_balanced_json(blob)
        if not nested:
            raise ModelTriageError("parse")
        try:
            return json.loads(nested)
        except json.JSONDecodeError as exc:
            raise ModelTriageError("parse") from exc


def _try_load_json(text: str):
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return None


def parse_model_stdout(raw: str) -> tuple[list[dict], dict]:
    text = (raw or "").strip()
    if not text:
        raise ModelTriageError("parse")
    loaded = _try_load_json(text)
    meta: dict = {}
    payload = None
    if isinstance(loaded, dict):
        meta = loaded
        if loaded.get("is_error") is True:
            result = loaded.get("result")
            detail = result if isinstance(result, str) else ""
            raise ModelTriageError("runner", clip_error_detail(detail) or "runner")
        structured = loaded.get("structured_output")
        if isinstance(structured, dict):
            payload = structured
        elif "result" in loaded:
            result = loaded.get("result")
            if isinstance(result, (list, dict)):
                payload = result
            elif isinstance(result, str):
                payload = loads_json_payload(result)
            else:
                raise ModelTriageError("shape")
        elif "items" in loaded:
            payload = loaded
    elif isinstance(loaded, list):
        payload = loaded
    elif loaded is not None:
        raise ModelTriageError("shape")
    if payload is None:
        payload = loads_json_payload(text)
        if isinstance(payload, dict):
            meta = payload
    if isinstance(payload, dict) and isinstance(payload.get("items"), list):
        items = payload["items"]
    elif isinstance(payload, list):
        items = payload
    else:
        raise ModelTriageError("shape")
    return items, meta


def usage_from_meta(meta: dict) -> tuple[int, int, str, float | None]:
    data = meta if isinstance(meta, dict) else {}
    usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
    model_usage = data.get("modelUsage") if isinstance(data.get("modelUsage"), dict) else {}
    model = DEFAULT_MODEL
    if model_usage:
        model = str(next(iter(model_usage)))
    elif data.get("model"):
        model = str(data.get("model"))
    input_tokens = (
        int(usage.get("input_tokens") or 0)
        + int(usage.get("cache_creation_input_tokens") or 0)
        + int(usage.get("cache_read_input_tokens") or 0)
    )
    output_tokens = int(usage.get("output_tokens") or 0)
    cost = data.get("total_cost_usd")
    if cost is not None:
        try:
            cost = float(cost)
        except (TypeError, ValueError):
            cost = None
    return input_tokens, output_tokens, model, cost


def _meta_from_raw(raw: str) -> dict:
    loaded = _try_load_json((raw or "").strip())
    return loaded if isinstance(loaded, dict) else {}


def opaque_id_maps(items: list[dict]) -> tuple[dict[str, str], dict[str, str]]:
    forward: dict[str, str] = {}
    reverse: dict[str, str] = {}
    for index, item in enumerate(items, start=1):
        original = item.get("id")
        if not isinstance(original, str) or not original:
            continue
        opaque = f"i{index:04d}"
        forward[original] = opaque
        reverse[opaque] = original
    return forward, reverse


def resolve_model_id(item_id: str, reverse: dict[str, str]) -> str:
    return reverse.get(item_id, item_id)


def rewrite_model_reason(reason, reverse: dict[str, str]):
    if not isinstance(reason, str):
        return reason
    prefix = "duplicate_of:"
    if reason.startswith(prefix):
        target = reason[len(prefix) :]
        return prefix + reverse.get(target, target)
    return reason


def model_payload_items(
    binding: dict,
    definition: dict,
    headers: dict[str, list[str]],
    *,
    id_map: dict[str, str] | None = None,
) -> list[dict]:
    tabs_by_name = {tab["name"]: tab for tab in definition.get("tabs") or []}
    families_by_id = {family.get("id"): family for family in definition.get("families") or []}
    payload = []
    for item in binding.get("items") or []:
        tab = tabs_by_name.get(item.get("tab") or "") or {}
        fam_id = (item.get("id") or "").split(":", 1)[-1] if item.get("type") == "family" else ""
        family = families_by_id.get(fam_id) or {}
        placement = tab.get("placement")
        original_id = item["id"]
        payload.append(
            {
                "id": (id_map or {}).get(original_id, original_id),
                "type": item.get("type"),
                "tab": redact_label(item.get("tab") or ""),
                "tab_kind": tab.get("calc_role") or "none",
                "placement": placement if isinstance(placement, dict) else None,
                "functions": list(family.get("functions") or []),
                "money_chain": bool(item.get("money_chain")),
                "money_candidate": bool(item.get("money_candidate")),
                "headers": list(headers.get(original_id) or []),
            }
        )
    return payload


def build_prompt(payload_items: list[dict]) -> str:
    context = _context_mod()
    text, _digest = context.render_context(TRIAGE_NODE, TRIAGE_APPLICATION, TRIAGE_WORK_UNIT)
    body = json.dumps(payload_items, ensure_ascii=False, indent=2, sort_keys=True)
    return f"{text.rstrip()}\n{PROMPT_SEPARATOR}\n{body}\n"


def input_hash(payload_items: list[dict], context_hash: str) -> str:
    blob = context_hash + json.dumps(
        payload_items, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def _cache_path(cache_dir: Path, digest: str) -> Path:
    return cache_dir / f"{digest}.json"


def _log_path(cache_dir: Path) -> Path:
    return cache_dir / "calls.jsonl"


def _write_log(cache_dir: Path, row: dict) -> None:
    cache_dir.mkdir(parents=True, exist_ok=True)
    line = json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n"
    with _log_path(cache_dir).open("a", encoding="utf-8") as handle:
        handle.write(line)


def _load_cache(cache_dir: Path, digest: str) -> dict | None:
    path = _cache_path(cache_dir, digest)
    if not path.is_file():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else None


def _store_cache(cache_dir: Path, digest: str, payload: dict) -> None:
    cache_dir.mkdir(parents=True, exist_ok=True)
    path = _cache_path(cache_dir, digest)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _strip_forbidden(proposal: dict) -> dict:
    return {key: value for key, value in proposal.items() if key not in FORBIDDEN_MODEL_KEYS}


def _has_forbidden(proposal: dict) -> bool:
    return any(key in FORBIDDEN_MODEL_KEYS for key in proposal)


def _blank_unresolved_field(value):
    if value is None or value == "" or value == "unresolved":
        return None
    return value


def _proposal_reject_code(proposal: dict, item: dict) -> str | None:
    from product.service.triage import FEATURES, FEATURE_PARTS, SLOTS, discard_reason_ok

    decision = proposal.get("decision")
    slot = proposal.get("slot")
    feature = proposal.get("feature")
    part = proposal.get("part")
    if decision in {"keep", "discard", "unresolved"}:
        part = None
    if decision == "unresolved":
        slot = _blank_unresolved_field(slot)
        feature = _blank_unresolved_field(feature)
        if slot is not None and slot not in SLOTS:
            return "slot_not_allowed"
        if feature is not None and feature not in FEATURES:
            return "feature_not_allowed"
        return None
    if decision == "keep":
        if slot not in SLOTS:
            return "slot_not_allowed"
        if feature is not None and feature not in FEATURES:
            return "feature_not_allowed"
        return None
    if decision == "combine":
        if feature not in FEATURES:
            return "feature_not_allowed"
        if slot is not None and slot not in SLOTS:
            return "slot_not_allowed"
        if part is not None and part not in FEATURE_PARTS:
            return "part_bad"
        return None
    if decision == "discard":
        if item.get("money_chain") or item.get("money_candidate"):
            return "discard_money"
        if not discard_reason_ok(proposal.get("reason")):
            return "discard_reason"
        if slot is not None and slot not in SLOTS:
            return "slot_not_allowed"
        if feature is not None and feature not in FEATURES:
            return "feature_not_allowed"
        return None
    return "part_bad"


def _apply_proposal(item: dict, proposal: dict) -> None:
    decision = proposal.get("decision")
    item["decision"] = decision
    item["reason"] = str(proposal.get("reason") or "model")
    item["proposed_by"] = "model"
    if decision == "keep":
        item["slot"] = proposal.get("slot")
        item["feature"] = None
        item["part"] = None
    elif decision == "combine":
        item["slot"] = None
        item["feature"] = proposal.get("feature")
        item["part"] = proposal.get("part")
    else:
        item["slot"] = None
        item["feature"] = None
        item["part"] = None


def _annotate_reason(item: dict, tag: str) -> None:
    current = str(item.get("reason") or "")
    parts = [part for part in current.split(";") if part]
    if tag in parts:
        return
    parts.append(tag)
    item["reason"] = ";".join(parts)


def mark_model_failed(binding: dict, code: str) -> dict:
    from product.service.triage import finalize_binding

    items = [dict(item) for item in binding.get("items") or []]
    tag = f"rule(model_failed:{code})"
    for item in items:
        item["proposed_by"] = tag
    return finalize_binding(items, binding.get("definition_hash") or "")


def _log_row(
    cache_dir: Path,
    *,
    digest: str,
    model: str,
    input_tokens: int,
    output_tokens: int,
    cost,
    cache_hit: bool,
    error: str | None,
    context_hash: str,
    schema_digest: str,
    error_detail: str | None = None,
) -> None:
    row = {
        "hash": digest,
        "node": TRIAGE_NODE,
        "work_unit": TRIAGE_WORK_UNIT,
        "context_hash": context_hash,
        "schema_hash": schema_digest,
        "model": model,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "total_cost_usd": cost,
        "cache_hit": cache_hit,
        "error": error,
        "ts": datetime.now(timezone.utc).isoformat(),
    }
    detail = clip_error_detail(error_detail or "")
    if detail:
        row["error_detail"] = detail
    _write_log(cache_dir, row)


def apply_model_proposals(
    binding: dict,
    definition: dict,
    prepared: list[dict],
    *,
    runner=None,
    cache_dir: Path | None = None,
    merges_by_tab: dict[str, list[str]] | None = None,
) -> dict:
    apply_model_proposals.extra_rejects = {}
    cache_dir = Path(cache_dir) if cache_dir is not None else DEFAULT_CACHE_DIR
    run = runner or default_local_runner
    headers = headers_for_binding(prepared, definition, binding.get("items") or [], merges_by_tab)
    forward, reverse = opaque_id_maps(binding.get("items") or [])
    payload_items = model_payload_items(binding, definition, headers, id_map=forward)
    context = _context_mod()
    _text, context_digest = context.render_context(
        TRIAGE_NODE, TRIAGE_APPLICATION, TRIAGE_WORK_UNIT
    )
    schema_digest = schema_hash()
    digest = input_hash(payload_items, context_digest)
    prompt = build_prompt(payload_items)

    def write_log(
        *,
        cache_hit,
        error,
        error_detail=None,
        input_tokens=0,
        output_tokens=0,
        cost=None,
        model=DEFAULT_MODEL,
    ):
        _log_row(
            cache_dir,
            digest=digest,
            model=model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cost=cost,
            cache_hit=cache_hit,
            error=error,
            error_detail=error_detail,
            context_hash=context_digest,
            schema_digest=schema_digest,
        )

    cached = _load_cache(cache_dir, digest)
    cache_hit = cached is not None
    raw_items: list | None = None
    input_tokens = 0
    output_tokens = 0
    cost = None
    model = DEFAULT_MODEL
    if cache_hit:
        raw_items = cached.get("items") if isinstance(cached.get("items"), list) else []
        input_tokens = int(cached.get("input_tokens") or 0)
        output_tokens = int(cached.get("output_tokens") or 0)
        cost = cached.get("total_cost_usd")
        model = str(cached.get("model") or DEFAULT_MODEL)
        write_log(
            cache_hit=True,
            error=None,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cost=cost,
            model=model,
        )
    else:
        stdout = ""
        try:
            stdout = run(prompt)
        except ModelTriageError as exc:
            write_log(
                cache_hit=False,
                error=exc.code,
                error_detail=exc.detail if exc.code == "runner" else None,
                model=model,
            )
            raise
        except Exception as exc:
            write_log(
                cache_hit=False,
                error="runner",
                error_detail=clip_error_detail(str(exc)) or None,
                model=model,
            )
            raise ModelTriageError("runner") from exc
        try:
            raw_items, meta = parse_model_stdout(stdout)
            input_tokens, output_tokens, parsed_model, cost = usage_from_meta(meta)
            if parsed_model:
                model = parsed_model
        except ModelTriageError as exc:
            meta = _meta_from_raw(stdout)
            input_tokens, output_tokens, parsed_model, cost = usage_from_meta(meta)
            if parsed_model:
                model = parsed_model
            write_log(
                cache_hit=False,
                error=exc.code,
                error_detail=exc.detail if exc.code == "runner" else None,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                cost=cost,
                model=model,
            )
            raise
        except (json.JSONDecodeError, TypeError, ValueError) as exc:
            meta = _meta_from_raw(stdout)
            input_tokens, output_tokens, parsed_model, cost = usage_from_meta(meta)
            if parsed_model:
                model = parsed_model
            write_log(
                cache_hit=False,
                error="parse",
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                cost=cost,
                model=model,
            )
            raise ModelTriageError("parse") from exc
        _store_cache(
            cache_dir,
            digest,
            {
                "items": raw_items,
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "total_cost_usd": cost,
                "model": model,
                "hash": digest,
            },
        )
        write_log(
            cache_hit=False,
            error=None,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cost=cost,
            model=model,
        )
    items = [dict(item) for item in binding.get("items") or []]
    by_id = {item["id"]: item for item in items}
    seen: set[str] = set()
    reject_codes: dict[str, str] = {}
    extra_unknown = 0
    proposals = []
    for raw in raw_items or []:
        if not isinstance(raw, dict):
            extra_unknown += 1
            continue
        item_id = raw.get("id")
        if not isinstance(item_id, str) or not item_id:
            extra_unknown += 1
            continue
        item_id = resolve_model_id(item_id, reverse)
        if item_id in seen:
            reject_codes[item_id] = "duplicate"
            continue
        seen.add(item_id)
        if item_id not in by_id:
            extra_unknown += 1
            continue
        if _has_forbidden(raw):
            reject_codes[item_id] = "forbidden_key"
            continue
        cleaned = _strip_forbidden(raw)
        cleaned["id"] = item_id
        if "reason" in cleaned:
            cleaned["reason"] = rewrite_model_reason(cleaned.get("reason"), reverse)
        code = _proposal_reject_code(cleaned, by_id[item_id])
        if code:
            reject_codes[item_id] = code
            continue
        proposals.append(cleaned)
    apply_model_proposals.extra_rejects = {"unknown_id": extra_unknown} if extra_unknown else {}
    proposed_by_id = {item["id"]: item for item in proposals}
    for item in items:
        code = reject_codes.get(item["id"])
        if code:
            item["proposed_by"] = f"model_rejected:{code}"
            continue
        proposal = proposed_by_id.get(item["id"])
        if proposal is None:
            _annotate_reason(item, "model_missing")
            continue
        _apply_proposal(item, proposal)
    from product.service.triage import finalize_binding

    return finalize_binding(items, binding.get("definition_hash") or definition.get("definition_hash") or "")


apply_model_proposals.extra_rejects = {}
