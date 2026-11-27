"""Allowlist gate on every model prompt built from a real sheet (D81, memory: model-input-allowlist).

A prompt is `<context pack>\n-----\n<JSON payload>`. The context pack is repository text. The
payload is the only part built from a sheet, so every string in it must be one of:
  * a label (tab, headers, header) whose word tokens are all in service/triage_vocab.py
    or are the masks [가림] [숫자] [날짜];
  * an opaque id (i0001, t3) or an allowed enum token;
  * ASCII structure text (function names, R1C1 shapes) with no letters run that could be a name
    outside formula syntax: tab references in shapes must already be opaque (T3!).
Anything else stops the call before it is sent.
"""

from __future__ import annotations

import json
import re

from service.triage_headers import ALLOWED_MARKS, split_label
from service.triage_model import PROMPT_SEPARATOR
from service.triage_model import ModelTriageError
from service.triage_vocab import VOCAB, normalize_vocab_token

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
    for kind, raw in split_label(label or ""):
        if kind in {"space", "punct"}:
            continue
        if kind == "mark" and raw in ALLOWED_MARKS:
            continue
        if kind == "word" and normalize_vocab_token(raw) in VOCAB:
            continue
        bad.append(kind)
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
