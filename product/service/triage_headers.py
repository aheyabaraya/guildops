"""Header lines for triage model input. Data cells never leave this module unredacted."""

from __future__ import annotations

import re

from product.service.formula.values import a1, parse_a1
from product.service.sheet_fidelity import ref_bounds
from product.service.triage_vocab import VOCAB, normalize_vocab_token

REDACT = "[가림]"
NUMBER_MARK = "[숫자]"
DATE_MARK = "[날짜]"
ALLOWED_MARKS = frozenset({REDACT, NUMBER_MARK, DATE_MARK})

_DATE_RE = (
    r"(?:"
    r"\d{4}년(?:\d{1,2}월(?:\d{1,2}일?)?)?"
    r"|\d{1,2}월\d{1,2}일?"
    r"|\d{1,2}월"
    r"|\d{1,2}일"
    r"|\d+주차"
    r"|\d{4}[-./]\d{1,2}[-./]\d{1,2}"
    r"|\d{1,2}[./]\d{1,2}\s*[~\-]\s*\d{1,2}[./]\d{1,2}"
    r")"
)
# A punctuation run stops before a mask so "([가림])" scans as punct, mark, punct.
_PUNCT_RE = r"(?:(?!\[(?:가림|숫자|날짜)\])[()\[\]{}<>/\\|@#$%^&*+=~`'\",.:;!?_·ㆍ—–-])+"
_SCAN_RE = re.compile(
    rf"(?P<mark>\[(?:가림|숫자|날짜)\])"
    rf"|(?P<date>{_DATE_RE})"
    rf"|(?P<number>\d+(?:\.\d+)?)"
    rf"|(?P<space>\s+)"
    rf"|(?P<punct>{_PUNCT_RE})"
    rf"|(?P<word>[^\s()\[\]{{}}<>/\\|@#$%^&*+=~`'\",.:;!?_·ㆍ—–-]+)"
)
_JAMO_RE = re.compile(r"^[\u1100-\u11FF\u3131-\u318E\uA960-\uA97F\uD7B0-\uD7FF]+$")


def split_label(text: str) -> list[tuple[str, str]]:
    parts: list[tuple[str, str]] = []
    for match in _SCAN_RE.finditer(text or ""):
        kind = match.lastgroup or "word"
        raw = match.group(0)
        if kind == "word":
            parts.extend(_split_number_boundaries(raw))
        else:
            parts.append((kind, raw))
    return parts


def _split_number_boundaries(word: str) -> list[tuple[str, str]]:
    pieces: list[tuple[str, str]] = []
    buf = []
    mode = None
    for char in word:
        digit = char.isdigit()
        next_mode = "number" if digit else "word"
        if mode is None:
            mode = next_mode
            buf.append(char)
            continue
        if next_mode != mode:
            raw = "".join(buf)
            pieces.append(("number" if mode == "number" else "word", raw))
            buf = [char]
            mode = next_mode
        else:
            buf.append(char)
    if buf:
        raw = "".join(buf)
        pieces.append(("number" if mode == "number" else "word", raw))
    return pieces


def _is_jamo_token(text: str) -> bool:
    return bool(text) and _JAMO_RE.fullmatch(text) is not None


def _is_repeated_token(text: str) -> bool:
    if len(text) < 2:
        return False
    folded = text.casefold()
    return len(set(folded)) == 1


def _redact_word(word: str) -> str:
    if normalize_vocab_token(word) in VOCAB:
        return word
    if _is_jamo_token(word) or _is_repeated_token(word):
        return REDACT
    return REDACT


LABEL_MAX = 60
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")


def label_text(text: str) -> str:
    """D86: a sheet label goes to the model as written; only whitespace, control chars and length are cleaned."""
    clean = _CONTROL_RE.sub(" ", text or "")
    clean = " ".join(clean.split())
    return clean[:LABEL_MAX]


def redact_label(text: str) -> str:
    if not text:
        return text
    parts = split_label(text)
    out: list[str] = []
    changed = False
    for kind, raw in parts:
        if kind in {"space", "punct"}:
            out.append(raw)
            continue
        if kind == "mark":
            out.append(raw)
            continue
        if kind == "date":
            out.append(DATE_MARK)
            changed = True
            continue
        if kind == "number":
            out.append(NUMBER_MARK)
            changed = True
            continue
        replaced = _redact_word(raw)
        if replaced != raw:
            changed = True
        out.append(replaced)
    if not changed:
        return text
    return "".join(out)


def _cell_text(item: dict) -> str | None:
    if item.get("has_formula"):
        return None
    if item.get("cache_kind") != "string":
        return None
    cache = item.get("cache")
    if not isinstance(cache, str):
        return None
    text = cache.strip()
    return text or None


def _nearest_text_above(cells: dict, col: int, row: int) -> str | None:
    best = None
    best_row = -1
    for item in cells.values():
        if item.get("col") != col:
            continue
        if int(item.get("row") or 0) >= row:
            continue
        text = _cell_text(item)
        if not text:
            continue
        item_row = int(item["row"])
        if item_row > best_row:
            best_row = item_row
            best = text
    return best


def _block_header_texts(prepared: dict, cells_spec: str) -> list[str]:
    if not cells_spec or cells_spec == "*":
        return []
    bounds = ref_bounds(cells_spec)  # the block's first row without listing its cells (speed, 2026-12-01)
    if not bounds:
        return []
    c1, min_row, c2, _r2 = bounds
    cols = list(range(c1, c2 + 1))
    sheet_cells = prepared.get("cells") or {}
    found = []
    seen = set()
    for col in cols:
        item = sheet_cells.get(a1(col, min_row))
        if not item:
            continue
        text = _cell_text(item)
        if text and text not in seen:
            seen.add(text)
            found.append(text)
    return found


def _family_header_texts(prepared: dict, family: dict) -> list[str]:
    loc = parse_a1(family.get("anchor") or "")
    if loc is None:
        return []
    col, row = loc
    text = _nearest_text_above(prepared.get("cells") or {}, col, row)
    return [text] if text else []


def headers_for_binding(
    prepared: list[dict],
    definition: dict,
    items: list[dict],
    merges_by_tab: dict[str, list[str]] | None = None,
    *,
    mode: str = "raw",
) -> dict[str, list[str]]:
    """Header texts per item. mode="raw" (D86, default) keeps the written label; "masked" is the old D81 allowlist."""
    merges_by_tab = merges_by_tab or {}
    shape = label_text if mode == "raw" else redact_label
    prepared_by_name = {tab["name"]: tab for tab in prepared}
    tabs = list(definition.get("tabs") or [])
    tabs_by_name = {tab["name"]: tab for tab in tabs}
    families_by_id = {family.get("id"): family for family in definition.get("families") or []}
    out: dict[str, list[str]] = {}
    for item in items:
        tab_name = item.get("tab") or ""
        prepared_tab = prepared_by_name.get(tab_name) or {}
        kind = item.get("type")
        raw: list[str] = []
        if kind == "input_range":
            raw = _block_header_texts(prepared_tab, item.get("cells") or "")
        elif kind == "family":
            fam_id = (item.get("id") or "").split(":", 1)[-1]
            family = families_by_id.get(fam_id) or {}
            raw = _family_header_texts(prepared_tab, family)
        elif kind == "reference_table":
            raw = _block_header_texts(prepared_tab, item.get("cells") or "")
        elif kind == "tab":
            from product.service.triage import input_blocks_for_tab

            tab = tabs_by_name.get(tab_name) or {}
            blocks, collapsed = input_blocks_for_tab(tab, merges_by_tab.get(tab_name) or [])
            if not collapsed:
                seen = set()
                for cells in blocks:
                    for text in _block_header_texts(prepared_tab, cells):
                        if text not in seen:
                            seen.add(text)
                            raw.append(text)
        out[item["id"]] = [shape(text) for text in raw]
    return out
