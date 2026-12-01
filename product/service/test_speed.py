"""Speed work (2026-12-01): the readers and the engine on a big book's shape. Synthetic values only.

A real book with a 2000 x 1216 formatted-but-empty range and ~23k formulas took 7-13 min in the evidence and
findings nodes. These tests call the shipped entry points (read_xlsx, load_prepared, build_definition,
compute_workbook, compact_coords) and fail if a bare styled cell becomes a cell item again, if a sheet where a
bare cell matters is not read the old way, or if the engine goes back to quadratic work per formula.
"""

from __future__ import annotations

import tempfile
import time
import unittest
import zipfile
from pathlib import Path

from product.service.calc_runtime import build_definition
from product.service.formula.workbook import compact_coords, load_prepared
from product.service.sheet_fidelity import compute_workbook, read_xlsx
from product.service.sheet_inventory import inventory_workbook

NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG = "http://schemas.openxmlformats.org/package/2006/relationships"


def col_letter(index: int) -> str:
    out = ""
    while index:
        index, rem = divmod(index - 1, 26)
        out = chr(65 + rem) + out
    return out


def write_book(path: Path, sheets: list[tuple[str, str]]) -> None:
    tags = "".join(f'<sheet name="{n}" sheetId="{i}" r:id="rId{i}"/>' for i, (n, _x) in enumerate(sheets, start=1))
    rels = "".join(
        f'<Relationship Id="rId{i}" Type="{REL}/worksheet" Target="worksheets/sheet{i}.xml"/>' for i in range(1, len(sheets) + 1)
    )
    with zipfile.ZipFile(path, "w") as book:
        book.writestr("_rels/.rels", f'<?xml version="1.0"?><Relationships xmlns="{PKG}"><Relationship Id="rId1" Type="{REL}/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        book.writestr("xl/workbook.xml", f'<?xml version="1.0"?><workbook xmlns="{NS}" xmlns:r="{REL}"><sheets>{tags}</sheets></workbook>')
        book.writestr("xl/_rels/workbook.xml.rels", f'<?xml version="1.0"?><Relationships xmlns="{PKG}">{rels}</Relationships>')
        for i, (_n, rows) in enumerate(sheets, start=1):
            book.writestr(f"xl/worksheets/sheet{i}.xml", f'<?xml version="1.0"?><worksheet xmlns="{NS}"><sheetData>{rows}</sheetData></worksheet>')


def styled_block(rows: int, cols: int, skip: set[tuple[int, int]] = frozenset(), first_row: int = 1) -> dict[int, list[str]]:
    out: dict[int, list[str]] = {}
    for r in range(first_row, first_row + rows):
        out[r] = [f'<c r="{col_letter(c)}{r}" s="1"/>' for c in range(1, cols + 1) if (c, r) not in skip]
    return out


class Book:
    def __init__(self, case: unittest.TestCase):
        self.dir = tempfile.TemporaryDirectory()
        case.addCleanup(self.dir.cleanup)

    def write(self, sheets: list[tuple[str, dict[int, list[str]]]]) -> Path:
        path = Path(self.dir.name) / "book.xlsx"
        rendered = []
        for name, rows in sheets:
            rendered.append((name, "".join(f'<row r="{r}">{"".join(cells)}</row>' for r, cells in sorted(rows.items()))))
        write_book(path, rendered)
        return path


def covered(ranges: list[str]) -> list[tuple[int, int]]:
    from product.service.sheet_fidelity import expand_ref

    out = []
    for item in ranges:
        out.extend(expand_ref(item))
    return out


class CompactCoordsTest(unittest.TestCase):
    def test_spans_and_cells_give_the_same_rectangles(self):
        cells = [(c, r) for r in range(1, 4) for c in range(1, 4)]
        self.assertEqual(compact_coords(cells), ["A1:C3"])
        self.assertEqual(compact_coords([], {1: [(1, 3)], 2: [(1, 3)], 3: [(1, 3)]}), ["A1:C3"])
        self.assertEqual(compact_coords([(1, 1)], {1: [(2, 3)], 2: [(1, 3)]}), ["A1:C2"])

    def test_greedy_row_major_cover(self):
        # row 1: A..C, row 2: A..B -> A1:C1 first (B2 cannot extend C), then A2:B2
        self.assertEqual(compact_coords([(1, 1), (2, 1), (3, 1), (1, 2), (2, 2)]), ["A1:C1", "A2:B2"])
        # a hole splits the lower rows: A1:C2 then A3, C3
        self.assertEqual(compact_coords([(c, r) for r in range(1, 4) for c in range(1, 4) if (c, r) != (2, 3)]), ["A1:C2", "A3", "C3"])
        self.assertEqual(compact_coords([]), [])
        self.assertEqual(compact_coords([(5, 7), (5, 7)]), ["E7"])

    def test_every_cell_once_on_random_shapes(self):
        import random

        rng = random.Random(20261201)
        for _ in range(200):
            cells = {(rng.randint(1, 9), rng.randint(1, 9)) for _ in range(rng.randint(0, 50))}
            runs: dict[int, list[tuple[int, int]]] = {}
            for r in range(10, 10 + rng.randint(0, 4)):
                a = rng.randint(1, 6)
                runs[r] = [(a, a + rng.randint(0, 5))]
            want = sorted(cells | {(c, r) for r, spans in runs.items() for a, b in spans for c in range(a, b + 1)})
            got = covered(compact_coords(list(cells), runs))
            self.assertEqual(sorted(got), want)
            self.assertEqual(len(got), len(set(got)), "rectangles overlap")

    def test_a_2000_by_1216_block_is_one_rectangle_quickly(self):
        runs = {r: [(1, 1216)] for r in range(21, 2001)}
        start = time.perf_counter()
        self.assertEqual(compact_coords([(1, r) for r in range(1, 21)], runs), ["A1:A2000", "B21:ATT2000"])
        self.assertLess(time.perf_counter() - start, 2.0)


class BareCellTest(unittest.TestCase):
    def test_bare_styled_cells_are_not_cell_items_but_keep_the_extent(self):
        rows = styled_block(300, 200, skip={(1, 1), (2, 1), (1, 2)})
        rows[1] = ['<c r="A1" t="inlineStr"><is><t>합성</t></is></c>', '<c r="B1"><v>3</v></c>'] + rows[1]
        rows[2] = ['<c r="A2"><f>B1*2</f><v>6</v></c>'] + rows[2]
        path = Book(self).write([("A", rows)])
        raw = read_xlsx(path, 1)
        tab = raw["tabs"][0]
        self.assertEqual(sorted(tab["cells"]), ["A1", "A2", "B1"])
        _raw, prepared = load_prepared(path)
        self.assertEqual((prepared[0]["max_col"], prepared[0]["max_row"]), (200, 300))
        self.assertEqual(sorted(prepared[0]["inputs"]), [(1, 1), (2, 1)])
        built = build_definition("zeus", path)
        ranges = built["definition"]["tabs"][0]["input_ranges"]
        self.assertEqual(sorted(covered(ranges)), sorted({(c, r) for r in range(1, 301) for c in range(1, 201)} - {(1, 2)}))
        self.assertEqual(built["computed"]["status"][("A", 1, 2)], "match")

    def test_bare_cells_count_nothing_in_the_inventory(self):
        rows = styled_block(50, 40)
        rows[60] = ['<c r="A60"><v>1</v></c>', '<c r="B60"><f>A60+1</f><v>2</v></c>']
        path = Book(self).write([("A", rows)])
        tab = inventory_workbook(path, "zeus", 1)["tabs"][0]
        self.assertEqual((tab["nonempty_cells"], tab["formula_cells"]), (2, 1))

    def test_an_array_formula_over_a_bare_cell_reads_the_sheet_the_old_way(self):
        rows = {
            1: ['<c r="A1"><v>1</v></c>', '<c r="B1"><f t="array" ref="B1:B2">A1:A2*2</f><v>2</v></c>'],
            2: ['<c r="A2"><v>2</v></c>', '<c r="B2" s="1"/>', '<c r="C2" s="1"/>'],
        }
        path = Book(self).write([("A", rows)])
        tab = read_xlsx(path, 1)["tabs"][0]
        self.assertIn("B2", tab["cells"], "the array child must be a cell item")
        self.assertIn("C2", tab["cells"], "the old way keeps every cell")
        self.assertNotIn("blank_runs", tab)
        _raw, prepared = load_prepared(path)
        self.assertEqual(prepared[0]["cells"]["B2"]["formula_type"], "array_spill")

    def test_a_repeated_address_reads_the_sheet_the_old_way(self):
        rows = {1: ['<c r="A1" s="1"/>', '<c r="A1"><v>5</v></c>', '<c r="B1"><f>A1*2</f><v>10</v></c>', '<c r="C1" s="1"/>']}
        path = Book(self).write([("A", rows)])
        tab = read_xlsx(path, 1)["tabs"][0]
        self.assertEqual(tab["cells"]["A1"]["cache"], 5.0)
        self.assertIn("C1", tab["cells"])

    def test_cells_written_other_ways_are_bare_too(self):
        rows = {1: ['<c r="A1"><v>3</v></c>', '<c r="B1"></c>', '<c s="3" r="C1"/>', '<c r="D1" t="s"/>'], 9: ['<c r="Z9" s="9"/>']}
        path = Book(self).write([("A", rows)])
        tab = read_xlsx(path, 1)["tabs"][0]
        self.assertEqual(sorted(tab["cells"]), ["A1", "D1"], "a cell with a type stays a cell item")
        _raw, prepared = load_prepared(path)
        self.assertEqual((prepared[0]["max_col"], prepared[0]["max_row"]), (26, 9))


class LaterNodesOnSpansTest(unittest.TestCase):
    """structure and human_packet used to expand every input range back into cells (2.4M for a blank block),
    once per tab per caller. The same answers come from rectangle bounds and row spans now."""

    def test_input_blocks_keep_the_ranges_and_take_touching_merges(self):
        from product.service.triage import input_blocks_for_tab

        tab = {"input_ranges": ["A1:A2000", "B21:ATT2000"]}
        start = time.perf_counter()
        self.assertEqual(input_blocks_for_tab(tab), (["A1:A2000", "B21:ATT2000"], False))
        self.assertLess(time.perf_counter() - start, 2.0)
        # a merge that touches the inputs widens them; one that does not is left out
        self.assertEqual(input_blocks_for_tab({"input_ranges": ["B2:C3"]}, ["C3:D3", "F9:G9"]), (["B2:C3", "D3"], False))
        self.assertEqual(input_blocks_for_tab({"input_ranges": []}, ["A1:B1"]), ([], False))
        many = {"input_ranges": [f"A{2 * i}" for i in range(1, 60)]}
        self.assertEqual(input_blocks_for_tab(many), (["*"], True))

    def test_block_header_is_the_first_row_of_the_block(self):
        from product.service.triage_headers import _block_header_texts

        cells = {"B21": {"cache": "합성머리", "cache_kind": "string"}, "C21": {"cache": "합성둘", "cache_kind": "string"},
                 "B22": {"cache": "아래", "cache_kind": "string"}}
        start = time.perf_counter()
        self.assertEqual(_block_header_texts({"cells": cells}, "B21:ATT2000"), ["합성머리", "합성둘"])
        self.assertLess(time.perf_counter() - start, 1.0)
        self.assertEqual(_block_header_texts({"cells": cells}, "C21"), ["합성둘"])
        self.assertEqual(_block_header_texts({"cells": cells}, "not a range"), [])

    def test_the_binding_check_covers_rectangles_without_listing_cells(self):
        import importlib.util

        spec = importlib.util.spec_from_file_location("speed_checker", Path(__file__).resolve().parents[2] / "ax-agent" / "check_node_output.py")
        checker = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(checker)
        rect = checker._range_rect
        spans = checker._row_spans
        self.assertEqual(rect("$B$21:ATT2000"), (2, 21, 1216, 2000))
        self.assertEqual(rect("C3"), (3, 3, 3, 3))
        self.assertIsNone(rect("*"))
        start = time.perf_counter()
        needed = spans([rect("A1:ATT2000")])
        self.assertTrue(checker._spans_cover(needed, spans([rect("A1:A2000"), rect("B1:ATT1000"), rect("B1001:ATT2000")])))
        self.assertFalse(checker._spans_cover(needed, spans([rect("A1:A2000"), rect("B1:ATT1000"), rect("B1002:ATT2000")])))
        self.assertLess(time.perf_counter() - start, 2.0)


class EngineNotQuadraticTest(unittest.TestCase):
    """A column of n formulas each reading the row above (a running total) and n reading their own row: the
    reference clipping scanned the whole column per reference and the dependency sort tested membership in a
    list, both n^2. Linear work makes 4x the rows cost about 4x the time; n^2 would be 16x."""

    def _time(self, n: int) -> float:
        rows = {1: ['<c r="A1"><v>1</v></c>', '<c r="B1"><f>A1</f><v>1</v></c>']}
        for r in range(2, n + 1):
            rows[r] = [f'<c r="A{r}"><v>1</v></c>', f'<c r="B{r}"><f>B{r - 1}+A{r}</f><v>{r}</v></c>', f'<c r="C{r}"><f>B{r}*2</f><v>{2 * r}</v></c>']
        path = Book(self).write([("A", rows)])
        _raw, prepared = load_prepared(path)
        best = float("inf")
        for _ in range(3):
            start = time.perf_counter()
            result = compute_workbook(prepared, "excel")
            best = min(best, time.perf_counter() - start)
        self.assertEqual(result["status"][("A", 3, n)], "match")
        return best

    def test_four_times_the_rows_is_not_sixteen_times_the_time(self):
        small = self._time(1500)
        large = self._time(6000)
        self.assertLess(large / small, 9.0, f"{small:.3f}s -> {large:.3f}s")
        self.assertLess(large, 30.0)


if __name__ == "__main__":
    unittest.main()
