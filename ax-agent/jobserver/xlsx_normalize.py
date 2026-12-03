"""Deterministic xlsx bytes for Google Sheets link fetches (D108).

Google's `export?format=xlsx` shuffles `xl/sharedStrings.xml` on every download, so the
same cells produce different zip bytes and different `t="s"` indices. 068 begin and the
pipeline `frame` node both hash those bytes, so a re-fetch of an unchanged sheet queued a
new job. This module rewrites the export after the fetch and before the queue:

- shared strings in first-use order (workbook.xml sheet order, then row/column);
- unused strings keep their original relative order at the end;
- zip entry order stays; each entry's timestamp is 1980-01-01; compression is fixed;
- other XML is left byte-for-byte (styles, formulas, cached values). docProps created /
  modified timestamps are pinned when present.

Unknown structure (no sharedStrings, broken XML) returns the original bytes. Normalization
improves the unchanged check; it is not an input requirement. File uploads do not call this.
"""

from __future__ import annotations

import io
import re
import zipfile
from xml.etree import ElementTree

ZIP_STAMP = (1980, 1, 1, 0, 0, 0)
COMPRESS_LEVEL = 6
FIXED_TIME = b"1980-01-01T00:00:00Z"
REL_ID = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
A1 = re.compile(r"^([A-Z]+)(\d+)$")
SST_OPEN = re.compile(rb"<((?:[\w.-]+:)?sst)\b[^>]*?/?>", re.IGNORECASE)
SST_COUNT_ATTR = re.compile(rb"""\s+(count|uniqueCount)=(?:"[^"]*"|'[^']*')""")
CELL_S = re.compile(
    rb'(<c\b(?=[^>]*\bt=["\']s["\'])[^>]*>)(.*?)(</c>)',
    re.DOTALL,
)
CELL_V = re.compile(rb"(<v\b[^>]*>)(\s*)(\d+)(\s*)(</v>)")
DOC_TIME = re.compile(
    rb"(<(?:[\w.-]+:)?(?:created|modified)\b[^>]*>)([^<]*)(</(?:[\w.-]+:)?(?:created|modified)>)",
    re.IGNORECASE,
)
TAG = re.compile(
    rb"<(/?)(?:[A-Za-z_][\w.-]*:)?([A-Za-z_][\w.-]*)"
    rb"(?:[^>/\"']|\"[^\"]*\"|'[^']*')*(/)?>"
)


class _Unknown(Exception):
    """Structure this module will not rewrite; the caller keeps the original bytes."""


def normalize_xlsx(data: bytes) -> bytes:
    """Return deterministic xlsx bytes, or `data` unchanged when the structure is unknown."""
    try:
        return _normalize(data)
    except Exception:
        return data


def _normalize(data: bytes) -> bytes:
    if not data or data[:4] != b"PK\x03\x04":
        raise _Unknown()
    with zipfile.ZipFile(io.BytesIO(data)) as book:
        names = [info.filename for info in book.infolist()]
        if not names:
            raise _Unknown()
        parts = {name.replace("\\", "/"): book.read(info) for name, info in zip(names, book.infolist())}
    sst_key = _shared_strings_key(parts)
    if sst_key is None:
        raise _Unknown()
    sst_xml = parts[sst_key]
    prefix, sis, suffix = _split_si(sst_xml)
    sst_root = ElementTree.fromstring(sst_xml)
    et_si = sum(1 for child in list(sst_root) if _local(child.tag) == "si")
    if et_si != len(sis):
        raise _Unknown()
    listed = _sheet_part_keys(parts)
    listed_set = set(listed)
    extra_sheets = [key for key in parts if _is_worksheet(key) and key not in listed_set]
    uses: list[tuple[int, int, int, str]] = []
    tree_counts: dict[str, int] = {}
    for key in listed + extra_sheets:
        xml = parts[key]
        root = ElementTree.fromstring(xml)
        first, total = _sheet_string_cells(root)
        tree_counts[key] = total
        if key not in listed_set:
            continue
        for row, col, index in first:
            uses.append((row, col, index, key))
    for _row, _col, index, _key in uses:
        if index < 0 or index >= len(sis):
            raise _Unknown()
    mapping, new_sis, used_refs = _reorder(sis, uses)
    new_sst = _sst_xml(prefix, new_sis, suffix, used_refs, len(new_sis))
    rewritten: dict[str, bytes] = {sst_key: new_sst}
    for key, total in tree_counts.items():
        new_xml, n = _rewrite_sheet(parts[key], mapping)
        if n != total:
            raise _Unknown()
        rewritten[key] = new_xml
    out_parts: list[tuple[str, bytes]] = []
    for name in names:
        key = name.replace("\\", "/")
        payload = rewritten.get(key, parts[key])
        if key.startswith("docProps/") and key.endswith(".xml"):
            payload = DOC_TIME.sub(lambda m: m.group(1) + FIXED_TIME + m.group(3), payload)
        out_parts.append((name, payload))
    return _pack(out_parts)


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _a1(ref: str) -> tuple[int, int] | None:
    """(row, col) 1-based."""
    found = A1.match((ref or "").upper())
    if not found:
        return None
    col = 0
    for ch in found.group(1):
        col = col * 26 + (ord(ch) - 64)
    return int(found.group(2)), col


def _rel_id(el) -> str:
    direct = el.attrib.get(REL_ID)
    if direct:
        return direct
    for key, val in el.attrib.items():
        if _local(key) == "id":
            return val
    return ""


def _zip_part(target: str, keys: set[str]) -> str:
    raw = (target or "").replace("\\", "/")
    if not raw or ".." in raw.split("/"):
        raise _Unknown()
    if raw.startswith("/"):
        part = raw.lstrip("/")
    elif raw.startswith("xl/"):
        part = raw
    else:
        part = "xl/" + raw.lstrip("/")
    if part not in keys:
        raise _Unknown()
    return part


def _load_rels(parts: dict[str, bytes]) -> dict[str, str]:
    xml = parts.get("xl/_rels/workbook.xml.rels")
    if not xml:
        return {}
    root = ElementTree.fromstring(xml)
    rels = {}
    for rel in list(root):
        rid = rel.attrib.get("Id") or ""
        target = rel.attrib.get("Target") or ""
        if rid:
            rels[rid] = target
    return rels


def _shared_strings_key(parts: dict[str, bytes]) -> str | None:
    rels_xml = parts.get("xl/_rels/workbook.xml.rels")
    if rels_xml:
        root = ElementTree.fromstring(rels_xml)
        for rel in list(root):
            kind = rel.attrib.get("Type") or ""
            if kind.endswith("/sharedStrings"):
                return _zip_part(rel.attrib.get("Target") or "", set(parts))
    if "xl/sharedStrings.xml" in parts:
        return "xl/sharedStrings.xml"
    return None


def _sheet_part_keys(parts: dict[str, bytes]) -> list[str]:
    workbook = parts.get("xl/workbook.xml")
    if not workbook:
        raise _Unknown()
    root = ElementTree.fromstring(workbook)
    rels = _load_rels(parts)
    keys = []
    sheets_el = None
    for child in list(root):
        if _local(child.tag) == "sheets":
            sheets_el = child
            break
    if sheets_el is None:
        raise _Unknown()
    for node in list(sheets_el):
        if _local(node.tag) != "sheet":
            continue
        rid = _rel_id(node)
        target = rels.get(rid) or ""
        keys.append(_zip_part(target, set(parts)))
    return keys


def _is_worksheet(name: str) -> bool:
    key = name.replace("\\", "/")
    return "/worksheets/" in key and key.endswith(".xml") and "/_rels/" not in key


def _cell_string_index(cell) -> int | None:
    if cell.attrib.get("t") != "s":
        return None
    v_text = None
    for child in list(cell):
        if _local(child.tag) == "v" and child.text is not None:
            v_text = child.text.strip()
            break
    if v_text is None:
        return None
    if not v_text.isdigit():
        raise _Unknown()
    return int(v_text)


def _sheet_string_cells(root) -> tuple[list[tuple[int, int, int]], int]:
    """sheetData cells as (row, col, index) for first-use, and t=s numeric <v> count in the tree."""
    total = 0
    for cell in root.iter():
        if _local(cell.tag) != "c":
            continue
        if _cell_string_index(cell) is None:
            continue
        total += 1
    first: list[tuple[int, int, int]] = []
    sheet_data = None
    for child in root.iter():
        if _local(child.tag) == "sheetData":
            sheet_data = child
            break
    if sheet_data is None:
        return first, total
    for row in list(sheet_data):
        if _local(row.tag) != "row":
            continue
        for cell in list(row):
            if _local(cell.tag) != "c":
                continue
            index = _cell_string_index(cell)
            if index is None:
                continue
            pos = _a1(cell.attrib.get("r") or "")
            if pos is None:
                raise _Unknown()
            first.append((pos[0], pos[1], index))
    first.sort(key=lambda item: (item[0], item[1]))
    return first, total


def _reorder(sis: list[bytes], uses: list[tuple[int, int, int, str]]) -> tuple[dict[int, int], list[bytes], int]:
    """Map old index -> new index. First-use is `uses` order (sheet list, then row/col). Unused keep relative order."""
    seen: list[int] = []
    in_seen: set[int] = set()
    for _row, _col, index, _key in uses:
        if index not in in_seen:
            in_seen.add(index)
            seen.append(index)
    unused = [i for i in range(len(sis)) if i not in in_seen]
    new_order = seen + unused
    mapping = {old: new for new, old in enumerate(new_order)}
    new_sis = [sis[old] for old in new_order]
    return mapping, new_sis, len(uses)


def _sst_xml(prefix: bytes, sis: list[bytes], suffix: bytes, count: int, unique: int) -> bytes:
    found = SST_OPEN.search(prefix)
    if not found:
        raise _Unknown()
    open_tag = found.group(0)
    stripped = SST_COUNT_ATTR.sub(b"", open_tag)
    attrs = f' count="{count}" uniqueCount="{unique}"'.encode()
    if stripped.endswith(b"/>"):
        new_open = stripped[:-2] + attrs + b"/>"
    elif stripped.endswith(b">"):
        new_open = stripped[:-1] + attrs + b">"
    else:
        raise _Unknown()
    new_prefix = prefix[: found.start()] + new_open + prefix[found.end() :]
    return new_prefix + b"".join(sis) + suffix


def _split_si(xml: bytes) -> tuple[bytes, list[bytes], bytes]:
    slices: list[tuple[int, int]] = []
    i = 0
    n = len(xml)
    while i < n:
        lt = xml.find(b"<", i)
        if lt < 0:
            break
        skipped = _skip_special(xml, lt)
        if skipped is not None:
            i = skipped
            continue
        m = TAG.match(xml, lt)
        if not m:
            raise _Unknown()
        is_end = bool(m.group(1))
        name = m.group(2)
        empty = bool(m.group(3))
        if name == b"si" and not is_end:
            if empty:
                slices.append((lt, m.end()))
                i = m.end()
                continue
            end = _match_end(xml, m.end(), b"si")
            slices.append((lt, end))
            i = end
            continue
        i = m.end()
    if not slices:
        return xml, [], b""
    prefix = xml[: slices[0][0]]
    suffix = xml[slices[-1][1] :]
    sis = [xml[a:b] for a, b in slices]
    return prefix, sis, suffix


def _skip_special(xml: bytes, lt: int) -> int | None:
    if xml.startswith(b"<!--", lt):
        end = xml.find(b"-->", lt + 4)
        if end < 0:
            raise _Unknown()
        return end + 3
    if xml.startswith(b"<?", lt):
        end = xml.find(b"?>", lt + 2)
        if end < 0:
            raise _Unknown()
        return end + 2
    if xml.startswith(b"<![CDATA[", lt):
        end = xml.find(b"]]>", lt + 9)
        if end < 0:
            raise _Unknown()
        return end + 3
    if xml.startswith(b"<!DOCTYPE", lt) or xml.startswith(b"<!doctype", lt):
        raise _Unknown()
    return None


def _match_end(xml: bytes, start: int, local: bytes) -> int:
    depth = 1
    i = start
    n = len(xml)
    while depth > 0:
        lt = xml.find(b"<", i)
        if lt < 0:
            raise _Unknown()
        skipped = _skip_special(xml, lt)
        if skipped is not None:
            i = skipped
            continue
        m = TAG.match(xml, lt)
        if not m:
            raise _Unknown()
        if m.group(2) == local:
            if m.group(1):
                depth -= 1
                if depth == 0:
                    return m.end()
            elif not m.group(3):
                depth += 1
        i = m.end()
        if i > n:
            raise _Unknown()
    raise _Unknown()


def _rewrite_sheet(xml: bytes, mapping: dict[int, int]) -> tuple[bytes, int]:
    n = 0

    def cell_repl(match: re.Match[bytes]) -> bytes:
        nonlocal n
        body = match.group(2)
        found = CELL_V.search(body)
        if not found:
            return match.group(0)
        old = int(found.group(3))
        if old not in mapping:
            raise _Unknown()
        n += 1
        new_body = body[: found.start()] + found.group(1) + found.group(2) + str(mapping[old]).encode() + found.group(4) + found.group(5) + body[found.end() :]
        return match.group(1) + new_body + match.group(3)

    return CELL_S.sub(cell_repl, xml), n


def _pack(entries: list[tuple[str, bytes]]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as book:
        for name, payload in entries:
            info = zipfile.ZipInfo(filename=name, date_time=ZIP_STAMP)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 0
            info.external_attr = 0
            book.writestr(info, payload, compress_type=zipfile.ZIP_DEFLATED, compresslevel=COMPRESS_LEVEL)
    return buf.getvalue()
