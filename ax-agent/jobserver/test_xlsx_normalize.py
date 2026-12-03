"""Deterministic xlsx bytes for Google Sheets link fetches.

Bad cases that must fail: two synthetic workbooks with the same cells and shuffled
sharedStrings normalizing to different bytes; a rewrite that changes a string, number,
formula, or cached value; a one-cell edit that still hashes the same; missing
sharedStrings or broken XML raising instead of returning the original bytes.

Synthetic workbooks only. The real Google export is never fetched.
"""

from __future__ import annotations

import io
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from xml.etree import ElementTree
from xml.sax.saxutils import escape

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for extra in (str(HERE.parent), str(ROOT)):
    if extra not in sys.path:
        sys.path.insert(0, extra)

from jobserver.xlsx_normalize import ZIP_STAMP, normalize_xlsx  # noqa: E402
from product.service.sheet_fidelity import read_xlsx  # noqa: E402
from product.service.test_sheet_inventory import write_xlsx  # noqa: E402

NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
ALPHA = "synth-alpha"
BETA = "synth-beta"
GAMMA = "synth-gamma"
UNUSED = "synth-unused"
OMEGA = "synth-omega"


def _sst(strings: list[str], count: int | None = None) -> str:
    unique = len(strings)
    used = unique if count is None else count
    body = "".join(f"<si><t>{escape(text)}</t></si>" for text in strings)
    return (
        f'<?xml version="1.0" encoding="UTF-8"?>'
        f'<sst xmlns="{NS}" count="{used}" uniqueCount="{unique}">{body}</sst>'
    )


def _core(created: str, modified: str) -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
        'xmlns:dcterms="http://purl.org/dc/terms/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
        f'<dcterms:created xsi:type="dcterms:W3CDTF">{created}</dcterms:created>'
        f'<dcterms:modified xsi:type="dcterms:W3CDTF">{modified}</dcterms:modified>'
        "</cp:coreProperties>"
    )


def pack_book(strings: list[str], index: dict[str, int], *, extra: dict | None = None, omega: bool = False) -> bytes:
    """Two synthetic tabs. `index` maps ALPHA/BETA/GAMMA (and UNUSED) to SST slots. XML cell order on SynthA is C then A then B."""
    a_idx = index[OMEGA] if omega else index[ALPHA]
    sheets = [
        {
            "name": "SynthA",
            "cells": [
                {"r": "C1", "t": "s", "v": str(a_idx)},
                {"r": "A1", "t": "s", "v": str(a_idx)},
                {"r": "B1", "t": "s", "v": str(index[BETA])},
                {"r": "D1", "v": "42"},
                {"r": "E1", "f": "SUM(1,2)", "v": "3"},
            ],
        },
        {
            "name": "SynthB",
            "cells": [
                {"r": "B2", "t": "s", "v": str(index[BETA])},
                {"r": "A1", "t": "s", "v": str(index[GAMMA])},
            ],
        },
    ]
    payload = {"xl/sharedStrings.xml": _sst(strings, count=5)}
    payload.update(extra or {})
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "synth.xlsx"
        write_xlsx(path, sheets, extra=payload)
        return path.read_bytes()


def shuffled_pair() -> tuple[bytes, bytes, bytes]:
    """Same cells, two SST orders, plus a one-cell edit. First-use order is alpha, beta, gamma, unused."""
    first_strings = [UNUSED, GAMMA, ALPHA, BETA]
    first_index = {UNUSED: 0, GAMMA: 1, ALPHA: 2, BETA: 3}
    second_strings = [BETA, UNUSED, ALPHA, GAMMA]
    second_index = {BETA: 0, UNUSED: 1, ALPHA: 2, GAMMA: 3}
    extra_a = {"docProps/core.xml": _core("2026-01-01T00:00:00Z", "2026-01-02T00:00:00Z")}
    extra_b = {"docProps/core.xml": _core("2026-06-01T12:00:00Z", "2026-06-02T12:00:00Z")}
    left = pack_book(first_strings, first_index, extra=extra_a)
    right = pack_book(second_strings, second_index, extra=extra_b)
    changed_strings = [UNUSED, GAMMA, OMEGA, BETA]
    changed_index = {UNUSED: 0, GAMMA: 1, OMEGA: 2, BETA: 3, ALPHA: 2}
    changed = pack_book(changed_strings, changed_index, extra=extra_a, omega=True)
    return left, right, changed


def _snapshot(data: bytes) -> dict:
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "book.xlsx"
        path.write_bytes(data)
        book = read_xlsx(path, 0)
    out = {}
    for tab in book["tabs"]:
        for addr, item in tab["cells"].items():
            cache = item["cache"]
            if hasattr(cache, "code"):
                cache = ("error", cache.code)
            out[(tab["name"], addr)] = (item["formula"], cache, item["cell_type"], item["cache_kind"])
    return out


def _sst_texts(data: bytes) -> list[str]:
    with zipfile.ZipFile(io.BytesIO(data)) as book:
        root = ElementTree.fromstring(book.read("xl/sharedStrings.xml"))
    texts = []
    for item in list(root):
        if item.tag.rsplit("}", 1)[-1] != "si":
            continue
        texts.append("".join((node.text or "") for node in item.iter() if node.tag.rsplit("}", 1)[-1] == "t"))
    return texts


class NormalizeTest(unittest.TestCase):
    def test_shuffled_shared_strings_normalize_to_the_same_bytes(self):
        left, right, changed = shuffled_pair()
        self.assertNotEqual(left, right)
        n_left = normalize_xlsx(left)
        n_right = normalize_xlsx(right)
        self.assertEqual(n_left, n_right)
        self.assertEqual(_sst_texts(n_left), [ALPHA, BETA, GAMMA, UNUSED])

    def test_cell_values_match_the_repo_reader_before_and_after(self):
        left, right, _changed = shuffled_pair()
        for raw in (left, right):
            normalized = normalize_xlsx(raw)
            self.assertEqual(_snapshot(raw), _snapshot(normalized))
            self.assertEqual(_snapshot(raw)[("SynthA", "A1")][1], ALPHA)
            self.assertEqual(_snapshot(raw)[("SynthA", "D1")][1], 42.0)
            self.assertEqual(_snapshot(raw)[("SynthA", "E1")][0], "SUM(1,2)")
            self.assertEqual(_snapshot(raw)[("SynthA", "E1")][1], 3.0)
            self.assertEqual(_snapshot(raw)[("SynthB", "A1")][1], GAMMA)

    def test_a_one_cell_edit_normalizes_to_different_bytes(self):
        left, _right, changed = shuffled_pair()
        self.assertNotEqual(normalize_xlsx(left), normalize_xlsx(changed))
        self.assertEqual(_snapshot(changed)[("SynthA", "A1")][1], OMEGA)

    def test_unused_strings_keep_their_original_relative_order(self):
        # only ALPHA is used; UNUSED_2 then UNUSED stay in that relative order after ALPHA
        u1, u2 = "synth-u1", "synth-u2"
        sheets = [{"name": "SynthA", "cells": [{"r": "A1", "t": "s", "v": "1"}]}]
        sst = _sst([u2, ALPHA, u1], count=1)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "u.xlsx"
            write_xlsx(path, sheets, extra={"xl/sharedStrings.xml": sst})
            data = path.read_bytes()
        self.assertEqual(_sst_texts(normalize_xlsx(data)), [ALPHA, u2, u1])

    def test_zip_timestamps_and_entry_order_are_fixed(self):
        left, right, _ = shuffled_pair()
        normalized = normalize_xlsx(left)
        with zipfile.ZipFile(io.BytesIO(left)) as original, zipfile.ZipFile(io.BytesIO(normalized)) as book:
            self.assertEqual([info.filename for info in original.infolist()], [info.filename for info in book.infolist()])
            for info in book.infolist():
                self.assertEqual(info.date_time, ZIP_STAMP)
                self.assertEqual(info.compress_type, zipfile.ZIP_DEFLATED)
                self.assertEqual(info.create_system, 0)
        self.assertEqual(normalize_xlsx(left), normalize_xlsx(right))

    def test_missing_shared_strings_and_broken_xml_keep_the_original_bytes(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "n.xlsx"
            write_xlsx(path, [{"name": "SynthA", "cells": [{"r": "A1", "v": "1"}]}])
            bare = path.read_bytes()
        self.assertIs(normalize_xlsx(bare), bare)
        broken_sst = pack_book([UNUSED, GAMMA, ALPHA, BETA], {UNUSED: 0, GAMMA: 1, ALPHA: 2, BETA: 3})
        with zipfile.ZipFile(io.BytesIO(broken_sst)) as src:
            names = [(info.filename, src.read(info.filename)) for info in src.infolist()]
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as book:
            for name, payload in names:
                if name.replace("\\", "/") == "xl/sharedStrings.xml":
                    payload = b"<sst><si><t>oops"
                book.writestr(name, payload)
        broken = out.getvalue()
        self.assertIs(normalize_xlsx(broken), broken)
        self.assertEqual(normalize_xlsx(b"not a zip"), b"not a zip")
        self.assertEqual(normalize_xlsx(b""), b"")


if __name__ == "__main__":
    unittest.main()
