"""Read local xlsx cells. Does not write workbooks into the repository."""

from __future__ import annotations

import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree

NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
CELL_REF = re.compile(r"([A-Z]+)(\d+)")
OPEN_COUNT = 0


def reset_open_count() -> None:
    global OPEN_COUNT
    OPEN_COUNT = 0


def open_count() -> int:
    return OPEN_COUNT


def open_zip(path: Path) -> zipfile.ZipFile:
    global OPEN_COUNT
    OPEN_COUNT += 1
    return zipfile.ZipFile(path)


def touch_workbook(path: Path) -> None:
    """Open the workbook for connect/record. GET dashboard must not call this."""
    with open_zip(path) as book:
        book.namelist()


def _shared_strings(book: zipfile.ZipFile) -> list[str]:
    if "xl/sharedStrings.xml" not in book.namelist():
        return []
    root = ElementTree.fromstring(book.read("xl/sharedStrings.xml"))
    values = []
    for item in root.findall("m:si", NS):
        texts = [
            node.text or ""
            for node in item.iter("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}t")
        ]
        values.append("".join(texts))
    return values


def sheet_cells(path: Path, sheet: str) -> dict[str, str]:
    with open_zip(path) as book:
        workbook = ElementTree.fromstring(book.read("xl/workbook.xml"))
        rels = ElementTree.fromstring(book.read("xl/_rels/workbook.xml.rels"))
        rid = ""
        for node in workbook.findall("m:sheets/m:sheet", NS):
            if node.attrib.get("name") == sheet:
                rid = node.attrib.get(REL, "")
                break
        if not rid:
            return {}
        target = ""
        for rel in rels:
            if rel.attrib.get("Id") == rid:
                target = rel.attrib.get("Target", "")
                break
        part = target[1:] if target.startswith("/") else "xl/" + target.lstrip("/")
        strings = _shared_strings(book)
        worksheet = ElementTree.fromstring(book.read(part))
        cells: dict[str, str] = {}
        for node in worksheet.findall(".//m:c", NS):
            ref = node.attrib.get("r", "")
            value = node.find("m:v", NS)
            if not ref or value is None or value.text is None:
                continue
            if node.attrib.get("t") == "s":
                try:
                    cells[ref] = strings[int(value.text)]
                except (ValueError, IndexError):
                    continue
            else:
                cells[ref] = value.text
        return cells


def max_row(cells: dict[str, str]) -> int:
    last = 0
    for ref in cells:
        match = CELL_REF.match(ref)
        if match:
            last = max(last, int(match.group(2)))
    return last
