"""Local stop-point packet: build a value-free review JSON and serve it on 127.0.0.1."""

from __future__ import annotations

import argparse
import copy
import hashlib
import html
import importlib.util
import json
import secrets
import sys
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from product.service.calc_runtime import CalcRuntimeError, cmd_confirm
from product.service.calc_store import DEFAULT_DB, connect, current_definition
from product.service.formula.workbook import load_prepared
from product.service.sheet_fidelity import FidelityError, fidelity_workbook
from product.service.sheet_inventory import GAMES
from product.service.triage import (
    DECISIONS,
    DISCARD_REASON_VALUES,
    FEATURE_PARTS,
    FEATURES,
    HUMAN_DISCARD_REASONS,
    SHEET_NATIVE_FEATURES,
    SLOTS,
    TriageError,
    apply_item_decision,
    dumps_binding,
    finalize_binding,
    money_locked,
    validate_item_decision,
)
from product.service.triage_headers import headers_for_binding

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PACKETS = ROOT / "var" / "packets"
LOOPBACK_HOSTS = frozenset({"127.0.0.1"})
ITEM_FIELDS = (
    "id",
    "type",
    "tab",
    "cells",
    "decision",
    "slot",
    "feature",
    "part",
    "reason",
    "proposed_by",
    "money_chain",
    "money_candidate",
)
MAX_HEADERS = 5
DECISION_LABELS = {
    "keep": "살림",
    "combine": "조합",
    "discard": "버림",
    "unresolved": "미정",
}
PART_LABELS = {
    "input": "입력",
    "reference": "기준표",
    "calc": "계산",
    "result": "결과",
}

_CHECKER = None


class PacketError(Exception):
    def __init__(self, message: str, code: int = 1):
        super().__init__(message)
        self.code = code


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def canonical_hash(doc: dict) -> str:
    blob = json.dumps(doc, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def dumps_packet(doc: dict) -> str:
    return json.dumps(doc, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def safe_guild(slug: str) -> str:
    if not slug or "/" in slug or "\\" in slug or slug in {".", ".."}:
        raise PacketError("bad_guild")
    return slug


def _checker():
    global _CHECKER
    if _CHECKER is None:
        spec = importlib.util.spec_from_file_location(
            "guildops_check_node_output_packet",
            ROOT / "ax-agent" / "check_node_output.py",
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _CHECKER = module
    return _CHECKER


def check_binding(binding: dict, definition: dict | None = None) -> list[str]:
    return _checker().check_artifact("service_binding", binding, definition)


def binding_items_from_packet(packet: dict) -> list[dict]:
    items = []
    for item in packet.get("items") or []:
        row = {key: item.get(key) for key in ITEM_FIELDS}
        items.append(row)
    return items


def binding_from_packet(packet: dict) -> dict:
    return finalize_binding(binding_items_from_packet(packet), packet.get("definition_hash") or "")


def money_summary_for(items: list[dict]) -> dict:
    money = [item for item in items if money_locked(item)]
    return {
        "total": len(money),
        "unresolved": sum(1 for item in money if item.get("decision") == "unresolved"),
    }


def refresh_packet(packet: dict) -> None:
    items = list(packet.get("items") or [])
    binding = finalize_binding(binding_items_from_packet(packet), packet.get("definition_hash") or "")
    packet["coverage"] = binding["coverage"]
    packet["unresolved"] = [
        item["id"] for item in items if item.get("decision") == "unresolved"
    ]
    packet["money_summary"] = money_summary_for(items)
    packet["binding_hash"] = canonical_hash(
        {
            "coverage": binding["coverage"],
            "definition_hash": binding.get("definition_hash") or "",
            "features": binding.get("features") or {},
            "items": binding.get("items") or [],
            "kind": "service_binding",
            "schema_version": "1",
        }
    )


def packet_hash(packet: dict) -> str:
    return canonical_hash(packet)


def _copy_item(item: dict, headers: list[str]) -> dict:
    row = {key: item.get(key) for key in ITEM_FIELDS}
    row["headers"] = list(headers or [])[:MAX_HEADERS]
    row["money_chain"] = bool(item.get("money_chain"))
    row["money_candidate"] = bool(item.get("money_candidate"))
    return row


def _load_definition(db_path: Path, guild: str) -> dict:
    conn = connect(db_path)
    try:
        row = current_definition(conn, guild)
    finally:
        conn.close()
    if row is None:
        raise PacketError("missing_definition")
    return json.loads(row["definition_json"])


def build_packet(
    *,
    game: str,
    guild: str,
    db_path: Path,
    binding_path: Path,
    xlsx: Path,
    report: dict | None = None,
    prepared: list[dict] | None = None,
    blocked_families: dict | None = None,
) -> dict:
    """report/prepared let the ax-agent pipeline reuse what earlier nodes already computed.
    blocked_families (D91): families the engine cannot reproduce -> families downstream of them.
    With it, confirm checks strict only on what the confirmed calculation needs."""
    guild = safe_guild(guild)
    if not xlsx.is_file():
        raise PacketError("missing workbook: 1")
    if not binding_path.is_file():
        raise PacketError("missing_binding")
    try:
        binding = json.loads(binding_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise PacketError("bad_binding") from exc
    try:
        if report is None:
            report = fidelity_workbook(xlsx, game, 1)
        if prepared is None:
            _raw, prepared = load_prepared(xlsx)
    except FidelityError as exc:
        raise PacketError(str(exc)) from exc
    definition = _load_definition(db_path, guild)
    digest = definition.get("definition_hash") or ""
    if binding.get("definition_hash") and binding.get("definition_hash") != digest:
        raise PacketError("definition_hash")
    merges_by_tab = {tab["name"]: list(tab.get("merges") or []) for tab in prepared}
    header_map = headers_for_binding(
        prepared, definition, binding.get("items") or [], merges_by_tab
    )
    coverage = report.get("coverage") or {}
    items = [
        _copy_item(item, header_map.get(item.get("id") or "") or [])
        for item in binding.get("items") or []
    ]
    packet = {
        "binding_hash": "",
        "coverage": dict(binding.get("coverage") or {}),
        "definition_hash": digest,
        "fidelity": {
            "blocked": int(coverage.get("blocked") or 0),
            "display_only": int(coverage.get("display_only") or 0),
            "formula_cells": int(coverage.get("formula_cells") or 0),
            "strict_pass": bool(report.get("complete")),
            "verified": int(coverage.get("verified") or 0),
        },
        **({"strict_scope": {"blocked_families": blocked_families}} if blocked_families is not None else {}),
        "guild": guild,
        "items": items,
        "missing_sheet_refs": int(report.get("missing_sheet_refs") or 0),
        "money_summary": {},
        "unresolved": [],
    }
    refresh_packet(packet)
    return packet


def write_packet(packet: dict, packets_dir: Path) -> tuple[Path, str]:
    guild = safe_guild(packet.get("guild") or "")
    digest = packet_hash(packet)
    folder = packets_dir / guild
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{digest}.json"
    path.write_text(dumps_packet(packet), encoding="utf-8")
    (folder / "CURRENT").write_text(digest + "\n", encoding="utf-8")
    return path, digest


def _display_out(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(ROOT))
    except ValueError:
        return str(path)


def render_build_summary(packet: dict, path: Path, digest: str) -> str:
    coverage = packet.get("coverage") or {}
    fidelity = packet.get("fidelity") or {}
    money = packet.get("money_summary") or {}
    return (
        f"packet {digest}\n"
        f"strict {'PASS' if fidelity.get('strict_pass') else 'FAIL'}, "
        f"formula_cells {fidelity.get('formula_cells', 0)}, "
        f"verified {fidelity.get('verified', 0)}, "
        f"display_only {fidelity.get('display_only', 0)}, "
        f"blocked {fidelity.get('blocked', 0)}, "
        f"missing_sheet_refs {packet.get('missing_sheet_refs', 0)}\n"
        f"items {coverage.get('total', 0)}, keep {coverage.get('keep', 0)}, "
        f"combine {coverage.get('combine', 0)}, discard {coverage.get('discard', 0)}, "
        f"unresolved {coverage.get('unresolved', 0)}\n"
        f"money {money.get('total', 0)}, money_unresolved {money.get('unresolved', 0)}\n"
        f"output: {_display_out(path)}\n"
    )


def load_packet_file(packets_dir: Path, guild: str) -> dict:
    folder = packets_dir / safe_guild(guild)
    working = folder / "working.json"
    if working.is_file():
        return json.loads(working.read_text(encoding="utf-8"))
    current = folder / "CURRENT"
    if current.is_file():
        digest = current.read_text(encoding="utf-8").strip()
        path = folder / f"{digest}.json"
        if path.is_file():
            return json.loads(path.read_text(encoding="utf-8"))
    raise PacketError("missing_packet")


def allowed_constants() -> dict:
    return {
        "decisions": list(DECISIONS),
        "discard_reasons": list(DISCARD_REASON_VALUES),
        "features": list(FEATURES),
        "human_discard_reasons": list(HUMAN_DISCARD_REASONS),
        "parts": list(FEATURE_PARTS),
        "sheet_native_features": list(SHEET_NATIVE_FEATURES),
        "slots": list(SLOTS),
    }


def _options(values, labels=None, selected=None, exclude=()) -> str:
    parts = []
    for value in values:
        if value in exclude:
            continue
        label = (labels or {}).get(value, value)
        sel = " selected" if value == selected else ""
        parts.append(
            f'<option value="{html.escape(str(value), quote=True)}"{sel}>'
            f"{html.escape(str(label))}</option>"
        )
    return "".join(parts)


def _item_snapshot(item: dict) -> dict:
    return {
        "decision": item.get("decision"),
        "feature": item.get("feature"),
        "part": item.get("part"),
        "proposed_by": item.get("proposed_by"),
        "reason": item.get("reason"),
        "slot": item.get("slot"),
    }


def render_page(packet: dict, token: str) -> str:
    coverage = packet.get("coverage") or {}
    fidelity = packet.get("fidelity") or {}
    money = packet.get("money_summary") or {}
    items = list(packet.get("items") or [])
    unresolved = [item for item in items if item.get("decision") == "unresolved"]
    discarded = [item for item in items if item.get("decision") == "discard"]
    keep_items = [item for item in items if item.get("decision") == "keep"]
    constants = allowed_constants()
    strict = "PASS" if fidelity.get("strict_pass") else "FAIL"
    confirm_ok = (
        int(coverage.get("unresolved") or 0) == 0
        and int(money.get("unresolved") or 0) == 0
        and not any(
            money_locked(item) and item.get("decision") == "discard" for item in items
        )
        and bool(fidelity.get("strict_pass"))
    )
    payload = json.dumps(
        {"constants": constants, "packet": packet, "token": token},
        ensure_ascii=False,
        separators=(",", ":"),
    ).replace("<", "\\u003c")

    def item_block(item: dict) -> str:
        item_id = item.get("id") or ""
        locked = money_locked(item)
        headers = list(item.get("headers") or [])[:MAX_HEADERS]
        header_text = ", ".join(headers) if headers else "—"
        decision = item.get("decision") or "unresolved"
        exclude_discard = ("discard",) if locked else ()
        slot_select = _options(SLOTS, selected=item.get("slot"))
        feature_select = _options(FEATURES, selected=item.get("feature"))
        part_select = _options(FEATURE_PARTS, PART_LABELS, selected=item.get("part"))
        reason_select = _options(
            HUMAN_DISCARD_REASONS,
            selected=item.get("reason") if item.get("reason") in HUMAN_DISCARD_REASONS else None,
        )
        money_mark = "돈" if locked else ""
        return (
            f'<article class="item" data-id="{html.escape(item_id, quote=True)}" '
            f'data-money="{1 if locked else 0}">'
            f"<p><strong>{html.escape(item.get('tab') or '')}</strong> "
            f"{html.escape(item.get('cells') or '')}</p>"
            f"<p>머리글 {html.escape(header_text)}</p>"
            f'<p><label>결정 <select name="decision">'
            f"{_options(DECISIONS, DECISION_LABELS, selected=decision, exclude=exclude_discard)}"
            f"</select></label></p>"
            f'<p class="slot-row"><label>자리 <select name="slot">{slot_select}</select></label></p>'
            f'<p class="feature-row"><label>기능 <select name="feature">{feature_select}</select></label> '
            f'<label>부분 <select name="part">{part_select}</select></label></p>'
            f'<p class="reason-row"><label>버림 이유 <select name="reason">{reason_select}</select></label></p>'
            f"<p>이유 {html.escape(str(item.get('reason') or ''))} · "
            f"제안자 {html.escape(str(item.get('proposed_by') or ''))}"
            f"{' · ' + money_mark if money_mark else ''}</p>"
            f"</article>"
        )

    unresolved_html = (
        "".join(item_block(item) for item in unresolved)
        if unresolved
        else "<p>미정 항목이 없다.</p>"
    )
    feature_sections = []
    by_feature: dict[str, dict[str, list]] = {}
    for item in items:
        if item.get("decision") != "combine":
            continue
        feature = item.get("feature")
        if feature not in FEATURES:
            continue
        part = item.get("part") if item.get("part") in FEATURE_PARTS else "calc"
        by_feature.setdefault(feature, {name: [] for name in FEATURE_PARTS})[part].append(item)
    shown_features = list(dict.fromkeys([*SHEET_NATIVE_FEATURES, *by_feature.keys()]))
    for feature in shown_features:
        native = (
            '<p class="native">시트 기준 그대로 사용</p>'
            if feature in SHEET_NATIVE_FEATURES
            else ""
        )
        groups = []
        buckets = by_feature.get(feature) or {name: [] for name in FEATURE_PARTS}
        for part in FEATURE_PARTS:
            rows = buckets.get(part) or []
            body = "".join(item_block(item) for item in rows) or "<p>없음</p>"
            groups.append(f"<h4>{html.escape(PART_LABELS[part])}</h4>{body}")
        feature_sections.append(
            f"<section class='feature' data-feature='{html.escape(feature, quote=True)}'>"
            f"<h3>{html.escape(feature)}</h3>{native}{''.join(groups)}</section>"
        )
    slot_sections = []
    by_slot: dict[str, list] = {}
    for item in keep_items:
        slot = item.get("slot") or ""
        by_slot.setdefault(slot, []).append(item)
    for slot in SLOTS:
        rows = by_slot.get(slot) or []
        if not rows:
            continue
        slot_sections.append(
            f"<section class='slot' data-slot='{html.escape(slot, quote=True)}'>"
            f"<h3>{html.escape(slot)}</h3>"
            f"{''.join(item_block(item) for item in rows)}</section>"
        )
    discard_html = (
        "".join(
            item_block(item)
            + "<p>원본 보기에는 남는다.</p>"
            for item in discarded
        )
        if discarded
        else "<p>버린 항목이 없다.</p>"
    )
    hidden_selects = (
        f'<select id="all-decisions" hidden>{_options(DECISIONS, DECISION_LABELS)}</select>'
        f'<select id="all-slots" hidden>{_options(SLOTS)}</select>'
        f'<select id="all-features" hidden>{_options(FEATURES)}</select>'
        f'<select id="all-parts" hidden>{_options(FEATURE_PARTS, PART_LABELS)}</select>'
        f'<select id="all-discard-reasons" hidden>{_options(DISCARD_REASON_VALUES)}</select>'
        f'<select id="all-human-discard-reasons" hidden>{_options(HUMAN_DISCARD_REASONS)}</select>'
    )
    disabled = "" if confirm_ok else " disabled"
    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>정지점 확인</title>
<style>
body {{ margin: 0; font-family: sans-serif; line-height: 1.4; }}
main {{ padding: 0.75rem; max-width: 100%; }}
h1, h2, h3, h4 {{ font-size: 1.05rem; }}
.table-wrap {{ overflow-x: auto; max-width: 100%; }}
table {{ width: 100%; border-collapse: collapse; }}
th, td {{ text-align: left; padding: 0.35rem; vertical-align: top; word-break: break-word; }}
select, input, button {{ max-width: 100%; font: inherit; }}
.item {{ border-bottom: 1px solid #ccc; padding: 0.5rem 0; }}
.native {{ font-weight: 600; }}
#confirm-btn:disabled {{ opacity: 0.5; }}
</style>
</head>
<body>
<main>
<section id="summary">
<h1>정지점 확인</h1>
<div class="table-wrap">
<table>
<tbody>
<tr><th>수식 칸</th><td>{int(fidelity.get("formula_cells") or 0)}</td></tr>
<tr><th>검증</th><td>{int(fidelity.get("verified") or 0)}</td></tr>
<tr><th>표시 전용</th><td>{int(fidelity.get("display_only") or 0)}</td></tr>
<tr><th>막힘</th><td>{int(fidelity.get("blocked") or 0)}</td></tr>
<tr><th>엄격 관문</th><td id="strict-gate">{html.escape(strict)}</td></tr>
<tr><th>없는 탭 참조</th><td>{int(packet.get("missing_sheet_refs") or 0)}</td></tr>
<tr><th>항목</th><td>{int(coverage.get("total") or 0)}</td></tr>
<tr><th>살림</th><td>{int(coverage.get("keep") or 0)}</td></tr>
<tr><th>조합</th><td>{int(coverage.get("combine") or 0)}</td></tr>
<tr><th>버림</th><td>{int(coverage.get("discard") or 0)}</td></tr>
<tr><th>미정</th><td id="unresolved-count">{int(coverage.get("unresolved") or 0)}</td></tr>
<tr><th>돈 항목</th><td>{int(money.get("total") or 0)}</td></tr>
<tr><th>돈 미정</th><td>{int(money.get("unresolved") or 0)}</td></tr>
</tbody>
</table>
</div>
</section>
<section id="unresolved"><h2>미정</h2>{unresolved_html}</section>
<section id="by-feature"><h2>기능별 보기(조합)</h2>{''.join(feature_sections)}</section>
<section id="by-slot"><h2>자리별 보기(살림)</h2>{''.join(slot_sections)}</section>
<section id="discarded"><h2>버림 목록</h2><p>원본 보기에는 남는다.</p>{discard_html}</section>
<section id="confirm">
<h2>확정</h2>
<p><label>확인자 <input id="actor" name="actor" autocomplete="off"></label></p>
<p><button type="button" id="confirm-btn"{disabled}>이 분류로 확정</button></p>
<p id="confirmed-hash"></p>
</section>
{hidden_selects}
</main>
<script type="application/json" id="triage-constants">{json.dumps(constants, ensure_ascii=False, sort_keys=True)}</script>
<script>
const DATA = {payload};
const TOKEN = DATA.token;
let packetHash = {json.dumps(packet_hash(packet))};
function tokenUrl(path) {{
  return path + (path.indexOf("?") >= 0 ? "&" : "?") + "token=" + encodeURIComponent(TOKEN);
}}
function rowPayload(row) {{
  const decision = row.querySelector('[name=decision]').value;
  const body = {{
    decision: decision,
    slot: null,
    feature: null,
    part: null,
    reason: null
  }};
  if (decision === "keep") body.slot = row.querySelector('[name=slot]').value;
  if (decision === "combine") {{
    body.feature = row.querySelector('[name=feature]').value;
    body.part = row.querySelector('[name=part]').value;
  }}
  if (decision === "discard") body.reason = row.querySelector('[name=reason]').value;
  return body;
}}
async function saveRow(row) {{
  const id = row.getAttribute("data-id");
  const res = await fetch(tokenUrl("/items/" + encodeURIComponent(id)), {{
    method: "POST",
    headers: {{"Content-Type": "application/json"}},
    body: JSON.stringify(rowPayload(row))
  }});
  const data = await res.json();
  if (!res.ok) {{
    row.setAttribute("data-error", data.reason || "error");
    return;
  }}
  packetHash = data.packet_hash;
  const count = document.getElementById("unresolved-count");
  if (count && data.coverage) count.textContent = data.coverage.unresolved;
  const btn = document.getElementById("confirm-btn");
  if (btn && data.coverage) btn.disabled = data.coverage.unresolved !== 0;
}}
document.querySelectorAll("article.item").forEach((row) => {{
  row.querySelectorAll("select").forEach((sel) => {{
    sel.addEventListener("change", () => saveRow(row));
  }});
}});
document.getElementById("confirm-btn").addEventListener("click", async () => {{
  const actor = document.getElementById("actor").value;
  const res = await fetch(tokenUrl("/confirm"), {{
    method: "POST",
    headers: {{"Content-Type": "application/json"}},
    body: JSON.stringify({{packet_hash: packetHash, actor: actor}})
  }});
  const data = await res.json();
  const out = document.getElementById("confirmed-hash");
  if (res.ok) {{
    out.textContent = data.confirmed_hash || "";
  }} else {{
    out.textContent = data.reason || "error";
  }}
}});
</script>
</body>
</html>
"""


class PacketState:
    def __init__(
        self,
        packet: dict,
        *,
        db_path: Path,
        packets_dir: Path,
        definition: dict,
        token: str | None = None,
        original: dict | None = None,
    ):
        self.lock = threading.Lock()
        self.packet = packet
        self.original = original if original is not None else {
            item["id"]: _item_snapshot(item) for item in packet.get("items") or []
        }
        self.db_path = Path(db_path)
        self.packets_dir = Path(packets_dir)
        self.definition = definition
        self.token = token or secrets.token_urlsafe(32)
        self.confirmed = False
        self.confirmed_hash = ""
        refresh_packet(self.packet)

    @property
    def guild(self) -> str:
        return self.packet.get("guild") or ""

    def current_hash(self) -> str:
        return packet_hash(self.packet)

    def persist_working(self) -> None:
        folder = self.packets_dir / safe_guild(self.guild)
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "working.json").write_text(dumps_packet(self.packet), encoding="utf-8")

    def patch_item(self, item_id: str, patch: dict) -> tuple[int, dict]:
        with self.lock:
            if self.confirmed:
                return 409, {"ok": False, "reason": "already_confirmed"}
            found = None
            for item in self.packet.get("items") or []:
                if item.get("id") == item_id:
                    found = item
                    break
            if found is None:
                return 404, {"ok": False, "reason": "unknown_item"}
            code = apply_item_decision(found, patch, proposed_by="human")
            if code:
                return 400, {"ok": False, "reason": code}
            refresh_packet(self.packet)
            self.persist_working()
            return 200, {
                "ok": True,
                "coverage": self.packet.get("coverage"),
                "item": found,
                "money_summary": self.packet.get("money_summary"),
                "packet_hash": self.current_hash(),
                "unresolved": self.packet.get("unresolved"),
            }

    def confirm(self, packet_digest: str, actor: str) -> tuple[int, dict]:
        actor = (actor or "").strip()
        if not actor or len(actor) > 80:
            return 400, {"ok": False, "reason": "bad_actor"}
        with self.lock:
            if self.confirmed:
                return 409, {"ok": False, "reason": "already_confirmed"}
            current = self.current_hash()
            if packet_digest != current:
                return 409, {"ok": False, "reason": "stale_packet_hash"}
            unresolved = list(self.packet.get("unresolved") or [])
            if unresolved:
                return 409, {"ok": False, "reason": "unresolved_items"}
            if any(
                money_locked(item) and item.get("decision") == "discard"
                for item in self.packet.get("items") or []
            ):
                return 409, {"ok": False, "reason": "money_chain_discard"}
            if not (self.packet.get("fidelity") or {}).get("strict_pass"):
                from product.service.calc_plan import scoped_strict_ok

                scope = (self.packet.get("strict_scope") or {}).get("blocked_families")
                if not scoped_strict_ok(scope, self.packet.get("items") or []):
                    return 409, {"ok": False, "reason": "strict_fail"}
            binding = binding_from_packet(self.packet)
            reasons = check_binding(binding, self.definition)
            if reasons:
                return 409, {"ok": False, "reason": reasons[0]}
            folder = self.packets_dir / safe_guild(self.guild)
            folder.mkdir(parents=True, exist_ok=True)
            confirmed_path = folder / f"confirmed-{current}.json"
            confirmed_path.write_text(dumps_binding(binding), encoding="utf-8")
            changes = []
            for item in self.packet.get("items") or []:
                before = self.original.get(item["id"])
                after = _item_snapshot(item)
                if before != after:
                    changes.append({"after": after, "before": before, "id": item["id"]})
            log = {
                "actor": actor,
                "changes": changes,
                "confirmed_at": now_iso(),
                "definition_hash": self.packet.get("definition_hash"),
                "guild": self.guild,
                "packet_hash": current,
            }
            (folder / f"edits-{current}.json").write_text(
                json.dumps(log, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )
            try:
                cmd_confirm(
                    self.guild,
                    self.db_path,
                    self.packet.get("definition_hash") or "",
                    actor,
                    confirmed_path,
                )
            except CalcRuntimeError as exc:
                return 409, {"ok": False, "reason": str(exc)}
            self.confirmed = True
            self.confirmed_hash = current
            return 200, {
                "ok": True,
                "confirmed_hash": current,
                "definition_hash": self.packet.get("definition_hash"),
            }


class PacketHandler(BaseHTTPRequestHandler):
    server_version = "GuildOpsPacket/0.1"

    def log_message(self, format, *args):
        return

    def _state(self) -> PacketState:
        return self.server.state

    def _origin(self) -> str:
        port = self.server.server_address[1]
        return f"http://127.0.0.1:{port}"

    def _parsed(self):
        return urlparse(self.path)

    def _token_ok(self) -> bool:
        token = (parse_qs(self._parsed().query).get("token") or [""])[0]
        expected = self._state().token
        return bool(token) and secrets.compare_digest(token, expected)

    def _send(self, code: int, body: bytes, content_type: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, code: int, payload: dict) -> None:
        blob = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
        self._send(code, blob, "application/json; charset=utf-8")

    def _reject_token(self) -> None:
        parsed = self._parsed()
        if parsed.path in {"/", "/index.html", "/packet"}:
            self._send(401, b"token_required\n", "text/plain; charset=utf-8")
            return
        self._send_json(401, {"ok": False, "reason": "token_required"})

    def do_GET(self):
        if not self._token_ok():
            self._reject_token()
            return
        path = unquote(self._parsed().path)
        state = self._state()
        if path in {"/", "/index.html"}:
            page = render_page(state.packet, state.token)
            self._send(200, page.encode("utf-8"), "text/html; charset=utf-8")
            return
        if path == "/packet":
            self._send_json(
                200,
                {"ok": True, "packet": state.packet, "packet_hash": state.current_hash()},
            )
            return
        self._send(404, b"missing\n", "text/plain; charset=utf-8")

    def _post_guards(self) -> bool:
        if not self._token_ok():
            self._send_json(401, {"ok": False, "reason": "token_required"})
            return False
        origin = self.headers.get("Origin")
        if origin != self._origin():
            self._send_json(403, {"ok": False, "reason": "origin"})
            return False
        ctype = (self.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
        if ctype != "application/json":
            self._send_json(415, {"ok": False, "reason": "content_type"})
            return False
        return True

    def _read_json(self):
        try:
            length = int(self.headers.get("Content-Length") or "0")
        except ValueError:
            self._send_json(400, {"ok": False, "reason": "bad_json"})
            return None
        if length < 0 or length > 1_000_000:
            self._send_json(400, {"ok": False, "reason": "bad_json"})
            return None
        raw = self.rfile.read(length)
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._send_json(400, {"ok": False, "reason": "bad_json"})
            return None
        if not isinstance(payload, dict):
            self._send_json(400, {"ok": False, "reason": "bad_json"})
            return None
        return payload

    def do_POST(self):
        if not self._post_guards():
            return
        path = unquote(self._parsed().path)
        payload = self._read_json()
        if payload is None:
            return
        state = self._state()
        if path.startswith("/items/"):
            item_id = path[len("/items/") :]
            code, body = state.patch_item(item_id, payload)
            self._send_json(code, body)
            return
        if path == "/confirm":
            code, body = state.confirm(str(payload.get("packet_hash") or ""), str(payload.get("actor") or ""))
            self._send_json(code, body)
            return
        self._send_json(404, {"ok": False, "reason": "missing"})


class PacketServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, addr, state: PacketState):
        self.state = state
        super().__init__(addr, PacketHandler)


def start_server(state: PacketState, host: str = "127.0.0.1", port: int = 8770) -> PacketServer:
    if host not in LOOPBACK_HOSTS:
        raise PacketError("non_loopback")
    return PacketServer((host, port), state)


def cmd_build(game: str, guild: str, db_path: Path, binding_path: Path, xlsx: Path, packets_dir: Path) -> str:
    packet = build_packet(
        game=game,
        guild=guild,
        db_path=db_path,
        binding_path=binding_path,
        xlsx=xlsx,
    )
    path, digest = write_packet(packet, packets_dir)
    return render_build_summary(packet, path, digest)


def _review_patch(change: dict) -> dict:
    return {
        "decision": change.get("decision"),
        "feature": change.get("feature"),
        "part": change.get("part"),
        "reason": change.get("reason"),
        "slot": change.get("slot"),
    }


def _dump_review_error(reason: str, failures: list[dict] | None = None) -> str:
    payload = {"failures": failures or [], "ok": False, "reason": reason}
    return json.dumps(payload, ensure_ascii=False, sort_keys=True)


def _load_review(path: Path) -> dict:
    if not path.is_file():
        raise PacketError("missing_review")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise PacketError("bad_review") from exc
    if not isinstance(data, dict):
        raise PacketError("bad_review")
    return data


def cmd_apply_review(
    guild: str,
    review_path: Path,
    actor: str,
    db_path: Path,
    packets_dir: Path,
) -> str:
    guild = safe_guild(guild)
    actor = (actor or "").strip()
    if not actor or len(actor) > 80:
        raise PacketError(_dump_review_error("bad_actor"))
    packet = load_packet_file(packets_dir, guild)
    definition = _load_definition(db_path, guild)
    review = _load_review(review_path)
    current = packet_hash(packet)
    if str(review.get("packet_hash") or "") != current:
        raise PacketError(_dump_review_error("stale_packet_hash"))
    changes = review.get("changes")
    if not isinstance(changes, list):
        raise PacketError(_dump_review_error("bad_review"))
    items_by_id = {item.get("id"): item for item in packet.get("items") or []}
    failures = []
    normalized = []
    for change in changes:
        if not isinstance(change, dict):
            failures.append({"id": "", "reason": "bad_review"})
            continue
        item_id = change.get("id")
        if not isinstance(item_id, str) or not item_id:
            failures.append({"id": "", "reason": "unknown_item"})
            continue
        item = items_by_id.get(item_id)
        if item is None:
            failures.append({"id": item_id, "reason": "unknown_item"})
            continue
        patch = _review_patch(change)
        code = validate_item_decision(item, patch, proposed_by="human")
        if code:
            failures.append({"id": item_id, "reason": code})
            continue
        normalized.append((item_id, patch, change))
    if failures:
        raise PacketError(_dump_review_error("review_invalid", failures))
    original_snaps = {item["id"]: _item_snapshot(item) for item in packet.get("items") or []}
    work = copy.deepcopy(packet)
    work_by_id = {item.get("id"): item for item in work.get("items") or []}
    review_changes = []
    for item_id, patch, change in normalized:
        found = work_by_id[item_id]
        before = _item_snapshot(found)
        apply_item_decision(found, patch, proposed_by=actor)
        review_changes.append(
            {
                "after": _item_snapshot(found),
                "before": before,
                "evidence": change.get("evidence") or "",
                "id": item_id,
                "reason": found.get("reason"),
            }
        )
    refresh_packet(work)
    state = PacketState(
        work,
        db_path=db_path,
        packets_dir=packets_dir,
        definition=definition,
        original=original_snaps,
    )
    code, body = state.confirm(state.current_hash(), actor)
    if code != 200:
        raise PacketError(_dump_review_error(str(body.get("reason") or "confirm_failed")))
    confirmed_hash = str(body.get("confirmed_hash") or state.confirmed_hash)
    log = {
        "actor": actor,
        "changes": review_changes,
        "confirmed_at": now_iso(),
        "definition_hash": work.get("definition_hash"),
        "guild": guild,
        "packet_hash": confirmed_hash,
        "reviewer": str(review.get("reviewer") or actor),
        "source_packet_hash": current,
    }
    folder = packets_dir / guild
    folder.mkdir(parents=True, exist_ok=True)
    review_out = folder / f"review-{confirmed_hash}.json"
    review_out.write_text(json.dumps(log, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return (
        f"confirmed {confirmed_hash}\n"
        f"review {_display_out(review_out)}\n"
    )


def cmd_serve(guild: str, packets_dir: Path, db_path: Path, host: str, port: int) -> int:
    if host not in LOOPBACK_HOSTS:
        raise PacketError("non_loopback")
    packet = load_packet_file(packets_dir, guild)
    definition = _load_definition(db_path, guild)
    state = PacketState(packet, db_path=db_path, packets_dir=packets_dir, definition=definition)
    server = start_server(state, host=host, port=port)
    bound = server.server_address[1]
    url = f"http://127.0.0.1:{bound}/?token={state.token}"
    sys.stdout.write(url + "\n")
    sys.stdout.flush()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.shutdown()
    finally:
        server.server_close()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="product.service.packet")
    sub = parser.add_subparsers(dest="cmd", required=True)

    build_p = sub.add_parser("build")
    build_p.add_argument("--game", required=True, choices=list(GAMES))
    build_p.add_argument("--guild", required=True)
    build_p.add_argument("--db", default=str(DEFAULT_DB))
    build_p.add_argument("--binding", required=True)
    build_p.add_argument("--packets-dir", default=str(DEFAULT_PACKETS))
    build_p.add_argument("xlsx")

    serve_p = sub.add_parser("serve")
    serve_p.add_argument("--guild", required=True)
    serve_p.add_argument("--port", type=int, default=8770)
    serve_p.add_argument("--host", default="127.0.0.1")
    serve_p.add_argument("--db", default=str(DEFAULT_DB))
    serve_p.add_argument("--packets-dir", default=str(DEFAULT_PACKETS))

    review_p = sub.add_parser("apply-review")
    review_p.add_argument("--guild", required=True)
    review_p.add_argument("--review", required=True)
    review_p.add_argument("--actor", default="agent-review")
    review_p.add_argument("--db", default=str(DEFAULT_DB))
    review_p.add_argument("--packets-dir", default=str(DEFAULT_PACKETS))

    args = parser.parse_args(argv)
    try:
        if args.cmd == "build":
            text = cmd_build(
                args.game,
                args.guild,
                Path(args.db),
                Path(args.binding),
                Path(args.xlsx),
                Path(args.packets_dir),
            )
            sys.stdout.write(text)
            return 0
        if args.cmd == "apply-review":
            text = cmd_apply_review(
                args.guild,
                Path(args.review),
                args.actor,
                Path(args.db),
                Path(args.packets_dir),
            )
            sys.stdout.write(text)
            return 0
        return cmd_serve(
            args.guild,
            Path(args.packets_dir),
            Path(args.db),
            args.host,
            args.port,
        )
    except PacketError as exc:
        sys.stderr.write(str(exc) + "\n")
        return exc.code
    except TriageError as exc:
        sys.stderr.write(str(exc) + "\n")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
