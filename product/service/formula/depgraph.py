"""Formula dependency graph with range nodes (2026-12-02, NEXT 0b).

Before: a formula that reads a range got one edge per formula cell in the range. A column where every row reads the
whole column (`COUNTIF($E$2:$E$4801,E2)`, a full-column SUMIF) made rows × rows edges: 23M sets for 4800 rows, and
the topological sort, the unsupported propagation and `prove` walked them all (big_shape `--lookups` 1.0 did not
finish in 45 minutes).

Now a read is kept as intervals of the sorted formula rows of a column. Traversals go through a segment tree over
those rows: an interval is covered by O(log n) tree nodes, a tree node depends on its two halves, a formula depends on
the nodes that cover its reads. Edges are O(n log n) per column.

The graph means exactly what the per-cell sets meant, nothing looser:
- a formula depends on every *other* formula cell inside the ranges it reads. A range that holds the formula's own cell
  leaves that one cell out (the old `dep != key`): the interval is split around it, so no tree node a formula reads
  contains the formula itself. Evaluation still sees the self read and returns `circular` there, as before.
- a real cycle (A reads B, B reads A, through ranges or not) is still a cycle: tree nodes only collect cells upward to
  the formulas that read them, so a path through tree nodes is a path of real reads.
- `deps_of(key)` gives the same set the old code built, `dep_count(key)` its size (the definition's `graph.edges`),
  and `topo(..., sort_key=)` the same order as the old min-heap sort (a tree node is released the moment its last
  pending cell is, so the cells that are ready at each step are the same).
"""

from __future__ import annotations

import heapq
from bisect import bisect_left, bisect_right
from collections import deque
from collections.abc import Mapping


class RangeGraph:
    def __init__(self, formula_by_col: dict, keys) -> None:
        """formula_by_col: (sheet, col) -> sorted rows of the formula cells; keys: every formula cell, in order."""
        self.rows = formula_by_col
        self.keys = list(keys)
        self.keyset = set(self.keys)
        self.single: dict = {}  # key -> explicit deps (spill anchor, array anchor), kept exactly as given
        self._raw: dict = {}  # key -> [(colkey, lo, hi)] before merging
        self.spans: dict = {}  # key -> {colkey: [(lo, hi)]} merged, sorted, own index removed
        self._seg_ids: dict = {}
        self._children: list = []  # seg id -> (child, child); a child is a cell key (leaf) or a seg id
        self._size: list = []  # seg id -> cells under it (a child is always smaller than its parent)
        self._pred: dict | None = None
        self._succ: dict | None = None

    # building

    def add_single(self, key, dep) -> None:
        self.single.setdefault(key, set()).add(dep)

    def add_range(self, key, sheet: str, c1: int, c2: int, r1: int, r2: int) -> None:
        """Every formula cell of (sheet, c1..c2, r1..r2), already clipped to the tab."""
        raw = self._raw.setdefault(key, [])
        for col in range(c1, c2 + 1):
            colkey = (sheet, col)
            rows = self.rows.get(colkey)
            if not rows:
                continue
            lo = bisect_left(rows, r1)
            hi = bisect_right(rows, r2) - 1
            if lo <= hi:
                raw.append((colkey, lo, hi))

    def finish(self) -> RangeGraph:
        for key, raw in self._raw.items():
            by_col: dict = {}
            for colkey, lo, hi in raw:
                by_col.setdefault(colkey, []).append((lo, hi))
            merged_by_col = {}
            for colkey, parts in by_col.items():
                parts.sort()
                merged = []
                for lo, hi in parts:
                    if merged and lo <= merged[-1][1] + 1:
                        if hi > merged[-1][1]:
                            merged[-1] = (merged[-1][0], hi)
                    else:
                        merged.append((lo, hi))
                if colkey == (key[0], key[1]):
                    own = self._index(colkey, key[2])
                    if own is not None:
                        cut = []
                        for lo, hi in merged:
                            if lo <= own <= hi:
                                if lo <= own - 1:
                                    cut.append((lo, own - 1))
                                if own + 1 <= hi:
                                    cut.append((own + 1, hi))
                            else:
                                cut.append((lo, hi))
                        merged = cut
                if merged:
                    merged_by_col[colkey] = merged
            if merged_by_col:
                self.spans[key] = merged_by_col
        self._raw = {}
        return self

    def _index(self, colkey, row: int):
        rows = self.rows.get(colkey) or []
        i = bisect_left(rows, row)
        return i if i < len(rows) and rows[i] == row else None

    def _covered(self, key, dep) -> bool:
        """Is `dep` (a cell) inside one of key's spans?"""
        spans = self.spans.get(key)
        if not spans or not isinstance(dep, tuple) or len(dep) != 3:
            return False
        parts = spans.get((dep[0], dep[1]))
        if not parts:
            return False
        i = self._index((dep[0], dep[1]), dep[2])
        return i is not None and any(lo <= i <= hi for lo, hi in parts)

    # the same sets the per-cell graph had

    def deps_of(self, key) -> set:
        out = set(self.single.get(key) or ())
        for colkey, parts in (self.spans.get(key) or {}).items():
            rows = self.rows[colkey]
            sheet, col = colkey
            for lo, hi in parts:
                out.update((sheet, col, row) for row in rows[lo : hi + 1])
        return out

    def dep_count(self, key) -> int:
        n = sum(hi - lo + 1 for parts in (self.spans.get(key) or {}).values() for lo, hi in parts)
        return n + sum(1 for dep in self.single.get(key) or () if not self._covered(key, dep))

    def edge_count(self) -> int:
        return sum(self.dep_count(key) for key in self.keys)

    # segment tree

    def _node(self, colkey, idx: int, lo: int, hi: int):
        if lo == hi:
            return (colkey[0], colkey[1], self.rows[colkey][lo])
        found = self._seg_ids.get((colkey, idx))
        if found is not None:
            return found
        nid = len(self._children)
        self._seg_ids[(colkey, idx)] = nid
        self._children.append(None)
        self._size.append(hi - lo + 1)
        mid = (lo + hi) // 2
        self._children[nid] = (self._node(colkey, 2 * idx, lo, mid), self._node(colkey, 2 * idx + 1, mid + 1, hi))
        return nid

    def _cover(self, colkey, lo: int, hi: int) -> list:
        n = len(self.rows[colkey])
        out = []
        stack = [(1, 0, n - 1)]
        while stack:
            idx, l, r = stack.pop()
            if r < lo or l > hi:
                continue
            if lo <= l and r <= hi:
                out.append(self._node(colkey, idx, l, r))
                continue
            mid = (l + r) // 2
            stack.append((2 * idx + 1, mid + 1, r))
            stack.append((2 * idx, l, mid))
        return out

    def _edges(self) -> None:
        if self._pred is not None:
            return
        pred: dict = {}
        succ: dict = {}
        for key in self.keys:
            nodes = []
            for colkey, parts in (self.spans.get(key) or {}).items():
                for lo, hi in parts:
                    nodes.extend(self._cover(colkey, lo, hi))
            for dep in self.single.get(key) or ():
                if not self._covered(key, dep):
                    nodes.append(dep)
            if nodes:
                pred[key] = nodes
                for node in nodes:
                    succ.setdefault(node, []).append(key)
        for nid, (left, right) in enumerate(self._children):
            succ.setdefault(left, []).append(nid)
            succ.setdefault(right, []).append(nid)
        self._pred = pred
        self._succ = succ

    def _seg_pending(self, members) -> list[int]:
        pending = [0] * len(self._children)
        # children before parents: a subtree can be made before its parent (another read covered it first), so the
        # id says nothing about the order; the size does
        for nid in sorted(range(len(self._children)), key=self._size.__getitem__):
            count = 0
            for child in self._children[nid]:
                if isinstance(child, int):
                    count += pending[child] > 0
                else:
                    count += child in members
            pending[nid] = count
        return pending

    # traversals

    def topo(self, members, sort_key=None) -> tuple[list, list]:
        """(order, leftover) of the cells in `members` (an ordered iterable). A dependency outside `members` counts as
        done. sort_key=None: first ready, first out (the evaluation order); else the smallest ready cell by sort_key
        first (the definition's order hash)."""
        self._edges()
        members = list(members)
        member_set = set(members)
        pending = self._seg_pending(member_set)
        indeg = {}
        for key in members:
            n = 0
            for node in self._pred.get(key) or ():
                if isinstance(node, int):
                    n += pending[node] > 0
                else:
                    n += node in member_set
            indeg[key] = n
        if sort_key is None:
            ready = deque(key for key in members if indeg[key] == 0)
            take, put = ready.popleft, ready.append
        else:
            heap = [(sort_key(key), key) for key in members if indeg[key] == 0]
            heapq.heapify(heap)

            def take():
                return heapq.heappop(heap)[1]

            def put(key):
                heapq.heappush(heap, (sort_key(key), key))

            ready = heap
        succ = self._succ
        order = []
        while ready:
            key = take()
            order.append(key)
            stack = [key]
            while stack:
                node = stack.pop()
                for nxt in succ.get(node) or ():
                    if isinstance(nxt, int):
                        if pending[nxt] > 0:
                            pending[nxt] -= 1
                            if pending[nxt] == 0:
                                stack.append(nxt)
                    elif nxt in indeg:
                        indeg[nxt] -= 1
                        if indeg[nxt] == 0:
                            put(nxt)
        done = set(order)
        return order, [key for key in members if key not in done]

    def down(self, seeds, allow=None) -> set:
        """Cells that read any seed, directly or through other cells (seeds themselves only when reached again).
        allow(cell) False: the cell is neither returned nor walked through."""
        self._edges()
        succ = self._succ
        found: set = set()
        seen_seg: set = set()
        stack = list(seeds)
        while stack:
            node = stack.pop()
            for nxt in succ.get(node) or ():
                if isinstance(nxt, int):
                    if nxt not in seen_seg:
                        seen_seg.add(nxt)
                        stack.append(nxt)
                elif nxt not in found and (allow is None or allow(nxt)):
                    found.add(nxt)
                    stack.append(nxt)
        return found

    def direct_dependents(self, cell) -> set:
        """Cells whose own reads hold `cell` (the old reverse[cell])."""
        self._edges()
        succ = self._succ
        out: set = set()
        stack = [cell]
        seen_seg: set = set()
        while stack:
            node = stack.pop()
            for nxt in succ.get(node) or ():
                if isinstance(nxt, int):
                    if nxt not in seen_seg:
                        seen_seg.add(nxt)
                        stack.append(nxt)
                else:
                    out.add(nxt)
        return out

    def up(self, seeds, *, stop=None, keep=None) -> set:
        """seeds and every cell they read, directly or through other cells. stop(cell): kept, its reads not followed.
        keep(cell) False: a read cell left out (and not followed)."""
        self._edges()
        pred = self._pred
        kept: set = set()
        seen_seg: set = set()
        stack = list(seeds)
        while stack:
            node = stack.pop()
            if isinstance(node, int):
                for child in self._children[node]:
                    if isinstance(child, int):
                        if child not in seen_seg:
                            seen_seg.add(child)
                            stack.append(child)
                    elif child not in kept and (keep is None or keep(child)):
                        stack.append(child)
                continue
            if node in kept:
                continue
            kept.add(node)
            if stop is not None and stop(node):
                continue
            for dep in pred.get(node) or ():
                if isinstance(dep, int):
                    if dep not in seen_seg:
                        seen_seg.add(dep)
                        stack.append(dep)
                elif dep not in kept and (keep is None or keep(dep)):
                    stack.append(dep)
        return kept


class DepsView(Mapping):
    """key -> the set of cells it reads, built on demand (the old `deps` dict, read only). `.graph` is the graph."""

    def __init__(self, graph: RangeGraph) -> None:
        self.graph = graph

    def __getitem__(self, key):
        if key not in self.graph.keyset:
            raise KeyError(key)
        return self.graph.deps_of(key)

    def __iter__(self):
        return iter(self.graph.keys)

    def __len__(self) -> int:
        return len(self.graph.keys)

    def __contains__(self, key) -> bool:
        return key in self.graph.keyset


class ReverseView(Mapping):
    """cell -> the cells that read it, built on demand (the old `reverse`, read only); a cell nobody reads gives an
    empty set from .get, like the old defaultdict."""

    def __init__(self, graph: RangeGraph) -> None:
        self.graph = graph

    def __getitem__(self, key):
        found = self.graph.direct_dependents(key)
        if not found:
            raise KeyError(key)
        return found

    def get(self, key, default=None):
        found = self.graph.direct_dependents(key)
        return found if found else (set() if default is None else default)

    def __iter__(self):
        self.graph._edges()
        return iter([node for node in self.graph._succ if not isinstance(node, int) and self.graph.direct_dependents(node)])

    def __len__(self) -> int:
        return sum(1 for _ in self)
