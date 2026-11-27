"""Gate on every model prompt built from a real sheet (D86, which replaced the D81 allowlist).

A prompt is `<context pack>\n-----\n<JSON payload>`. The context pack is repository text. The
payload is the only part built from a sheet. D86 lets tab names and header labels through as
written, so the gate now checks shape instead of vocabulary:
  * only known keys; labels (tab, headers) are short single-line strings;
  * every other string is an opaque id, an enum token, a function name or an R1C1 shape whose
    literals are masked ("…") and whose tab references are T<n>;
  * no other free text: cell values never have a key to ride in on.
Anything else stops the call before it is sent.
"""

from __future__ import annotations

import json
import re

from product.service.triage_headers import LABEL_MAX
from product.service.triage_model import PROMPT_SEPARATOR
from product.service.triage_model import ModelTriageError

LABEL_KEYS = frozenset({"tab", "headers", "header", "labels"})
SHAPE_KEYS = frozenset({"r1c1", "shape", "shapes", "formula_shapes"})
OPAQUE_RE = re.compile(r"^(?:i\d{4,6}|t\d{1,4}|T\d{1,4}|f\d{1,6})$")
TOKEN_RE = re.compile(r"^[a-z][a-z0-9_.:]{0,60}$")
FUNCTION_RE = re.compile(r"^[A-Z][A-Z0-9_.]{0,40}$")
# R1C1 shape: formula syntax only. Quoted sheet names are refused; a bare sheet prefix must be T<n>.
SHAPE_ALLOWED_RE = re.compile(r"^[=A-Za-z0-9_.:,;()\[\]{}+\-*/^&<>!$%\" …]*$")
SHAPE_SHEET_RE = re.compile(r"([A-Za-z_][A-Za-z0-9_.]*)!")


def label_violations(label: str) -> list[str]:
    bad = []
    if not isinstance(label, str):
        return ["type"]
    if len(label) > LABEL_MAX:
        bad.append("long")
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in label):
        bad.append("control")
    return bad


def shape_violations(shape: str) -> list[str]:
    if "'" in shape:
        return ["quoted_sheet"]
    if not SHAPE_ALLOWED_RE.match(shape):
        return ["shape_chars"]
    for match in SHAPE_SHEET_RE.finditer(shape):
        if not re.fullmatch(r"T\d{1,4}", match.group(1)):
            return ["sheet_name"]
    return []


def _walk(value, key: str | None, bad: list[str]) -> None:
    if isinstance(value, dict):
        for child_key, child in value.items():
            if not isinstance(child_key, str) or not (TOKEN_RE.match(child_key) or OPAQUE_RE.match(child_key)):
                bad.append("key")
                continue
            _walk(child, child_key, bad)
        return
    if isinstance(value, list):
        for child in value:
            _walk(child, key, bad)
        return
    if value is None or isinstance(value, (bool, int, float)):
        return
    if not isinstance(value, str):
        bad.append("type")
        return
    if key in LABEL_KEYS:
        if label_violations(value):
            bad.append(f"label:{key}")
        return
    if key in SHAPE_KEYS:
        if shape_violations(value):
            bad.append(f"shape:{key}")
        return
    if value == "" or OPAQUE_RE.match(value) or TOKEN_RE.match(value) or FUNCTION_RE.match(value):
        return
    bad.append(f"text:{key}")


def payload_violations(payload) -> list[str]:
    bad: list[str] = []
    _walk(payload, None, bad)
    return bad


def guard_prompt(prompt: str) -> None:
    """Raise before sending if the sheet-built part of the prompt has any non-allowlisted text."""
    _head, sep, tail = (prompt or "").partition(PROMPT_SEPARATOR)
    if not sep:
        raise ModelTriageError("prompt_guard", "no_separator")
    try:
        payload = json.loads(tail)
    except json.JSONDecodeError as exc:
        raise ModelTriageError("prompt_guard", "payload_json") from exc
    bad = payload_violations(payload)
    if bad:
        raise ModelTriageError("prompt_guard", bad[0])
