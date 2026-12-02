"""Range reads as intervals in the formula dependency graph (2026-12-02, NEXT 0b). Synthetic values only.

The graph must mean what the per-cell sets meant: a range that holds the formula's own cell is still circular when
computed, a cycle through a range is still a cycle, the definition's edge count and order hash do not move. And a
column where every row reads the whole column must not cost rows x rows.
"""

from __future__ import annotations

import random
import tempfile
import time
import unittest
from collections import defaultdict, deque
from pathlib import Path

from product.service.calc_runtime import build_definition
from product.service.formula.depgraph import RangeGraph
from product.service.formula.workbook import _topo_order, dependents_of_input, load_prepared
from product.service.test_sheet_inventory import write_xlsx


def _compute(cells: list[dict]):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "book.xlsx"
        write_xlsx(path, [{"name": "S", "cells": cells}])
        built = build_definition("zeus", path)
        _raw, prepared = load_prepared(path)
    return built, prepared


class RangeReadsKeepCircularTest(unittest.TestCase):
    def test_a_range_holding_its_own_cell_is_still_circular(self):
        cells = [{"r": f"A{i}", "v": str(i)} for i in range(1, 4)]
        cells.append({"r": "A4", "f": "SUM(A1:A5)", "v": "6"})
        # every row reads the whole column, its own cell included
        cells += [{"r": f"B{i}", "f": f"SUM($B$1:$B$3)+A{i}", "v": "0"} for i in range(1, 4)]
        built, _prepared = _compute(cells)
        status, reasons = built["computed"]["status"], built["computed"]["reasons"]
        for key in [("S", 1, 4), ("S", 2, 1), ("S", 2, 2), ("S", 2, 3)]:
            self.assertEqual((status[key], reasons.get(key)), ("unsupported", "circular"), key)

    def test_a_cycle_through_a_range_is_detected_and_its_readers_are_not_computed(self):
        cells = [{"r": "A1", "v": "1"}]
        cells += [{"r": "C1", "f": "SUM(D1:D3)", "v": "3"}, {"r": "D1", "f": "A1", "v": "1"}, {"r": "D2", "f": "C1+1", "v": "2"}]
        cells += [{"r": "E1", "f": "C1*2", "v": "6"}]
        built, _prepared = _compute(cells)
        status, reasons = built["computed"]["status"], built["computed"]["reasons"]
        self.assertEqual((status[("S", 3, 1)], reasons.get(("S", 3, 1))), ("unsupported", "circular"))
        self.assertEqual((status[("S", 4, 2)], reasons.get(("S", 4, 2))), ("unsupported", "circular"))
        self.assertEqual(status[("S", 5, 1)], "unsupported")
        self.assertEqual(status[("S", 4, 1)], "match")  # inside the cycle's range, not on the cycle

    def test_a_column_reading_the_whole_column_is_not_rows_times_rows(self):
        n = 3000
        cells = []
        for i in range(1, n + 1):
            a = i % 7
            same = sum(1 for j in range(1, n + 1) if j % 7 == a)
            cells += [
                {"r": f"A{i}", "v": str(a)},
                {"r": f"B{i}", "f": f"A{i}*2", "v": str(a * 2)},
                {"r": f"C{i}", "f": f"COUNTIF($B$1:$B${n},B{i})", "v": str(same)},
            ]
        start = time.perf_counter()
        built, prepared = _compute(cells)
        took = time.perf_counter() - start
        computed = built["computed"]
        self.assertTrue(all(computed["status"][("S", 3, i)] == "match" for i in range(1, n + 1)))
        # The definition still counts one edge per (reader, formula cell read): n x n, as before.
        self.assertEqual(built["definition"]["graph"]["edges"], n * n)
        graph = computed["graph"]
        graph._edges()
        stored = sum(len(v) for v in graph._succ.values())
        self.assertLess(stored, 64 * n, "a whole-column read must be O(log n) nodes per reader, not one edge per cell")
        self.assertLess(took, 120, took)
        affected = dependents_of_input(prepared, "S", 1, 5)
        self.assertIn(("S", 2, 5), affected)
        self.assertTrue(all(("S", 3, i) in affected for i in range(1, n + 1)))
        self.assertNotIn(("S", 2, 6), affected)


def _brute(keys, single, reads):
    """The old per-cell sets: every formula cell inside a read, the formula itself left out."""
    by_col = defaultdict(list)
    for key in keys:
        by_col[(key[0], key[1])].append(key[2])
    deps = {key: set(single.get(key) or ()) for key in keys}
    for key, items in reads.items():
        for sheet, c1, c2, r1, r2 in items:
            for col in range(c1, c2 + 1):
                for row in by_col.get((sheet, col)) or ():
                    if r1 <= row <= r2 and (sheet, col, row) != key:
                        deps[key].add((sheet, col, row))
    return deps


class RangeGraphMatchesPerCellSetsTest(unittest.TestCase):
    def test_random_graphs_give_the_same_sets_order_counts_and_walks(self):
        rng = random.Random(20261202)
        for case in range(300):
            sheets = ["S", "T"]
            height = rng.choice([4, 12, 40])
            keys = []
            for sheet in sheets:
                for col in range(1, 4):
                    for row in range(1, height + 1):
                        if rng.random() < 0.55:
                            keys.append((sheet, col, row))
            rng.shuffle(keys)
            keyset = set(keys)
            single, reads = {}, {}
            for key in keys:
                if rng.random() < 0.08:
                    single[key] = {rng.choice(keys)} if keys else set()
                    continue
                items = []
                for _ in range(rng.randint(0, 3)):
                    sheet = rng.choice(sheets)
                    c1 = rng.randint(1, 3)
                    c2 = rng.randint(c1, 3)
                    r1 = rng.randint(1, height)
                    r2 = rng.randint(r1, min(height, r1 + rng.choice([0, 1, 3, height])))
                    items.append((sheet, c1, c2, r1, r2))
                reads[key] = items
            by_col = defaultdict(list)
            for key in keys:
                by_col[(key[0], key[1])].append(key[2])
            for rows in by_col.values():
                rows.sort()
            graph = RangeGraph(by_col, keys)
            for key, deps in single.items():
                for dep in deps:
                    graph.add_single(key, dep)
            for key, items in reads.items():
                for item in items:
                    graph.add_range(key, *item)
            graph.finish()
            want = _brute(keys, single, reads)
            for key in keys:
                self.assertEqual(graph.deps_of(key), want[key], (case, key))
                self.assertEqual(graph.dep_count(key), len(want[key]), (case, key))

            def sort_key(item):
                return ({"S": 1, "T": 2}[item[0]], item[1], item[2], item[0])

            self.assertEqual(graph.topo(keys, sort_key=sort_key)[0], _topo_order(want, {"S": 1, "T": 2}), case)
            members = [key for key in keys if rng.random() < 0.8]
            member_set = set(members)
            indeg = {key: sum(1 for dep in want[key] if dep in member_set) for key in members}
            reverse = defaultdict(set)
            for key, deps in want.items():
                for dep in deps:
                    reverse[dep].add(key)
            queue = deque(key for key in members if indeg[key] == 0)
            done = set()
            while queue:
                key = queue.popleft()
                done.add(key)
                for nxt in reverse[key]:
                    if nxt in indeg:
                        indeg[nxt] -= 1
                        if indeg[nxt] == 0:
                            queue.append(nxt)
            order, leftover = graph.topo(members)
            self.assertEqual(set(order), done, case)
            self.assertEqual(set(leftover), member_set - done, case)
            position = {key: i for i, key in enumerate(order)}
            for key in order:  # a valid order: every read member comes first
                self.assertTrue(all(position[dep] < position[key] for dep in want[key] if dep in position and dep != key), case)
            seeds = set(rng.sample(keys, min(3, len(keys)))) if keys else set()
            seen, stack = set(), list(seeds)
            while stack:
                cur = stack.pop()
                for nxt in reverse[cur]:
                    if nxt not in seen:
                        seen.add(nxt)
                        stack.append(nxt)
            self.assertEqual(graph.down(seeds), seen, case)
            for key in keys[:5]:
                self.assertEqual(graph.direct_dependents(key), reverse[key], case)
            stop = set(rng.sample(keys, min(2, len(keys)))) if keys else set()
            kept, stack = set(), list(seeds)
            while stack:
                cur = stack.pop()
                if cur in kept:
                    continue
                kept.add(cur)
                if cur in stop:
                    continue
                stack.extend(dep for dep in want.get(cur) or () if dep not in kept and dep in keyset)
            self.assertEqual(graph.up(seeds, stop=lambda k: k in stop, keep=lambda k: k in keyset), kept, case)


if __name__ == "__main__":
    unittest.main()
