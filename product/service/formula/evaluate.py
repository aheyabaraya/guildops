"""Evaluate parsed Excel-like formulas against workbook input values."""

from __future__ import annotations

import math

from product.service.formula.functions import DISPATCH, DISPLAY_SET, SUPPORTED_SET
from product.service.formula.parser import (
    ArrayLit,
    BinOp,
    Bool,
    Call,
    Err,
    Missing,
    Name,
    Number,
    Percent,
    Ref,
    String,
    UnaryOp,
    collect_calls,
    collect_names,
    collect_refs,
    parse_formula,
    ParseError,
)
from product.service.formula.references import MAX_NAME_DEPTH, parse_defined_names, substitute_names
from product.service.formula.values import (
    Array,
    BLANK,
    ExcelError,
    MISSING_SHEET_REF,
    Range,
    Unsupported,
    a1,
    cell_read_value,
    first_error,
    is_error,
    is_missing_sheet_ref,
    is_unsupported,
    parse_a1,
    public_shape,
    resolve_sheet_name,
    to_number,
    to_text,
)


class NeedCell(Exception):
    def __init__(self, sheet: str, col: int, row: int):
        super().__init__(f"{sheet}!{a1(col, row)}")
        self.sheet = sheet
        self.col = col
        self.row = row


class Context:
    def __init__(
        self,
        current_sheet: str,
        inputs: dict,
        dims: dict,
        formulas=None,
        memo=None,
        visiting=None,
        names=None,
    ):
        self.current_sheet = current_sheet
        self.names = names or {}
        self._name_depth = 0
        self.inputs = inputs
        self.dims = dims
        self.formulas = formulas or {}
        self.memo = memo if memo is not None else {}
        self.visiting = visiting if visiting is not None else set()
        self._range_cache: dict = {}
        self._fn_cache: dict = {}
        self._sheet_names = None
        self._sheet_resolve: dict = {}
        self.array_context = False

    def eval(self, node):
        return eval_node(node, self)

    def dim(self, sheet: str) -> tuple[int, int]:
        return self.dims.get(sheet, (1, 1))

    def sheet_names(self) -> set[str]:
        if self._sheet_names is None:
            names = set(self.dims)
            names.update(self.inputs)
            self._sheet_names = names
        return self._sheet_names

    def resolve_sheet(self, name: str | None) -> str | None:
        if name is None:
            return self.current_sheet
        if name in self._sheet_resolve:
            return self._sheet_resolve[name]
        resolved = resolve_sheet_name(name, self.sheet_names())
        self._sheet_resolve[name] = resolved
        return resolved

    def clip_ref(self, ref: Ref):
        if ref.sheet is None:
            sheet = self.current_sheet
        else:
            sheet = self.resolve_sheet(ref.sheet)
            if sheet is None:
                return MISSING_SHEET_REF
        max_col, max_row = self.dim(sheet)
        c1, c2 = ref.c1, ref.c2
        r1, r2 = ref.r1, ref.r2
        if ref.whole_col:
            r1, r2 = 1, max(max_row, 1)
        if ref.whole_row:
            c1, c2 = 1, max(max_col, 1)
        c1 = max(1, c1)
        r1 = max(1, r1)
        c2 = min(c2, max(max_col, 1))
        r2 = min(r2, max(max_row, 1))
        if c1 > c2 or r1 > r2:
            return Range(sheet, c1, r1, c1, r1)
        return Range(sheet, c1, r1, c2, r2)

    def cell_value(self, sheet: str, col: int, row: int):
        key = (sheet, col, row)
        if key in self.memo:
            return cell_read_value(self.memo[key])
        if key in self.formulas:
            if key in self.visiting:
                return Unsupported("circular")
            raise NeedCell(sheet, col, row)
        values = self.inputs.get(sheet) or {}
        if (col, row) in values:
            return cell_read_value(values[(col, row)])
        addr = a1(col, row)
        if addr in values:
            return cell_read_value(values[addr])
        return BLANK

    def range_cell(self, sheet: str, col: int, row: int):
        value = self.cell_value(sheet, col, row)
        if isinstance(value, Array):
            raise AssertionError(f"range matrix contains Array at {sheet}!{a1(col, row)}")
        return value

    def range_matrix(self, rng: Range):
        key = (rng.sheet, rng.c1, rng.r1, rng.c2, rng.r2)
        cached = self._range_cache.get(key)
        if cached is not None:
            return cached
        rows = []
        for row in range(rng.r1, rng.r2 + 1):
            items = []
            for col in range(rng.c1, rng.c2 + 1):
                items.append(self.range_cell(rng.sheet, col, row))
            rows.append(items)
        self._range_cache[key] = rows
        return rows

    def range_flat(self, rng: Range):
        matrix = self.range_matrix(rng)
        out = []
        for row in matrix:
            out.extend(row)
        return out


def json_to_value(raw):
    if raw is None:
        return BLANK
    if isinstance(raw, dict):
        if "error" in raw:
            return ExcelError(raw["error"])
        if "unsupported" in raw:
            return Unsupported(raw["unsupported"])
        if "array" in raw:
            return Array([[json_to_value(item) for item in row] for row in raw["array"]])
    if isinstance(raw, bool):
        return raw
    if isinstance(raw, (int, float)):
        return float(raw)
    if isinstance(raw, str):
        return raw
    return raw


def sheets_from_workbook_values(workbook_values: dict):
    inputs = {}
    dims = {}
    for sheet, cells in (workbook_values or {}).items():
        parsed = {}
        max_col = 1
        max_row = 1
        for addr, raw in (cells or {}).items():
            loc = parse_a1(addr)
            if loc is None:
                continue
            col, row = loc
            parsed[(col, row)] = json_to_value(raw)
            if col > max_col:
                max_col = col
            if row > max_row:
                max_row = row
        inputs[sheet] = parsed
        dims[sheet] = (max_col, max_row)
    return inputs, dims


def eval_node(node, ctx: Context):
    if node is None or isinstance(node, Missing):
        return BLANK
    if isinstance(node, Number):
        return node.value
    if isinstance(node, String):
        return node.value
    if isinstance(node, Bool):
        return node.value
    if isinstance(node, Err):
        return ExcelError(node.code)
    if isinstance(node, Name):
        return eval_name(node, ctx)
    if isinstance(node, Ref):
        return eval_ref(node, ctx)
    if isinstance(node, Percent):
        return apply_percent(eval_node(node.expr, ctx))
    if isinstance(node, UnaryOp):
        return apply_unary(node.op, eval_node(node.expr, ctx), ctx)
    if isinstance(node, BinOp):
        return apply_binop(node.op, eval_node(node.left, ctx), eval_node(node.right, ctx), ctx)
    if isinstance(node, ArrayLit):
        rows = []
        for row in node.rows:
            items = []
            for item in row:
                value = eval_node(item, ctx)
                if is_unsupported(value):
                    return value
                items.append(value)
            rows.append(items)
        return Array(rows)
    if isinstance(node, Call):
        return eval_call(node, ctx)
    return ExcelError("#VALUE!")


def eval_name(node: Name, ctx: Context):
    target = (getattr(ctx, "names", None) or {}).get(node.name.upper()) if node.sheet is None else None
    if target is None or ctx._name_depth >= MAX_NAME_DEPTH:
        return Unsupported("defined_name")
    ctx._name_depth += 1
    try:
        return eval_node(target, ctx)
    finally:
        ctx._name_depth -= 1


def eval_ref(node: Ref, ctx: Context):
    rng = ctx.clip_ref(node)
    if is_missing_sheet_ref(rng):
        single = (
            not node.whole_col
            and not node.whole_row
            and node.c1 == node.c2
            and node.r1 == node.r2
        )
        if single:
            return ExcelError("#REF!")
        return rng
    if is_error(rng) or is_unsupported(rng):
        return rng
    if rng.width == 1 and rng.height == 1:
        return ctx.cell_value(rng.sheet, rng.c1, rng.r1)
    return rng


def eval_call(node: Call, ctx: Context):
    name = (node.name or "").upper()
    if name in DISPLAY_SET:
        return Unsupported(f"function:{name}")
    if name not in SUPPORTED_SET:
        return Unsupported(f"function:{name}")
    fn = DISPATCH.get(name)
    if fn is None:
        return Unsupported(f"function:{name}")
    return fn(node.args, ctx)


def apply_percent(value):
    if is_unsupported(value) or is_error(value):
        return value
    if isinstance(value, (Array, Range)):
        return map_values(value, apply_percent)
    number = to_number(value)
    if is_unsupported(number) or is_error(number):
        return number
    return float(number) / 100.0


def apply_unary(op: str, value, ctx: Context):
    if is_unsupported(value) or is_error(value):
        return value
    if isinstance(value, Range):
        value = Array(ctx.range_matrix(value))
    if isinstance(value, Array):
        return Array([[apply_unary(op, item, ctx) for item in row] for row in value.rows])
    if op == "+":
        return to_number(value)
    number = to_number(value)
    if is_unsupported(number) or is_error(number):
        return number
    return -float(number)


def apply_binop(op: str, left, right, ctx: Context):
    if op in {"+", "-", "*", "/", "^"}:
        return arithmetic(op, left, right, ctx)
    if op == "&":
        return concat(left, right, ctx)
    return compare(op, left, right, ctx)


def _as_array(value, ctx: Context):
    if is_missing_sheet_ref(value):
        return Array([[ExcelError("#REF!")]])
    if isinstance(value, Range):
        return Array(ctx.range_matrix(value))
    if isinstance(value, Array):
        return value
    return None


def map_values(value, fn):
    if isinstance(value, Array):
        return Array([[fn(item) for item in row] for row in value.rows])
    return fn(value)


def broadcast(left, right, ctx: Context):
    la = _as_array(left, ctx)
    ra = _as_array(right, ctx)
    if la is None and ra is None:
        return None
    if la is None:
        la = Array([[left]])
    if ra is None:
        ra = Array([[right]])
    h = max(la.height, ra.height)
    w = max(la.width, ra.width)
    if not _broadcast_ok(la.height, ra.height) or not _broadcast_ok(la.width, ra.width):
        return ExcelError("#VALUE!")
    rows = []
    for r in range(h):
        row = []
        for c in range(w):
            lv = _take(la, r, c)
            rv = _take(ra, r, c)
            row.append((lv, rv))
        rows.append(row)
    return rows


def _broadcast_ok(a: int, b: int) -> bool:
    return a == b or a == 1 or b == 1


def _take(arr: Array, r: int, c: int):
    rr = 0 if arr.height == 1 else r
    cc = 0 if arr.width == 1 else c
    if rr >= arr.height or cc >= arr.width:
        return ExcelError("#N/A")
    row = arr.rows[rr]
    if cc >= len(row):
        return ExcelError("#N/A")
    return row[cc]


def arithmetic(op: str, left, right, ctx: Context):
    err = first_error(
        left if not isinstance(left, (Array, Range)) and not is_missing_sheet_ref(left) else None,
        right if not isinstance(right, (Array, Range)) and not is_missing_sheet_ref(right) else None,
    )
    if err is not None:
        return err
    pairs = broadcast(left, right, ctx)
    if pairs is None:
        return arith_scalar(op, left, right)
    if is_error(pairs) or is_unsupported(pairs):
        return pairs
    rows = []
    for row in pairs:
        out = []
        for lv, rv in row:
            out.append(arith_scalar(op, lv, rv))
        rows.append(out)
    return Array(rows)


def arith_scalar(op: str, left, right):
    if is_unsupported(left) or is_unsupported(right):
        return left if is_unsupported(left) else right
    if is_error(left) or is_error(right):
        return left if is_error(left) else right
    ln = to_number(left)
    rn = to_number(right)
    if is_unsupported(ln) or is_error(ln):
        return ln
    if is_unsupported(rn) or is_error(rn):
        return rn
    a = float(ln)
    b = float(rn)
    try:
        if op == "+":
            return a + b
        if op == "-":
            return a - b
        if op == "*":
            return a * b
        if op == "/":
            if b == 0:
                return ExcelError("#DIV/0!")
            return a / b
        if op == "^":
            if a == 0 and b == 0:
                return ExcelError("#NUM!")
            if a < 0 and abs(b - round(b)) > 1e-12:
                return ExcelError("#NUM!")
            return math.pow(a, b)
    except OverflowError:
        return ExcelError("#NUM!")
    return ExcelError("#VALUE!")


def concat(left, right, ctx: Context):
    pairs = broadcast(left, right, ctx)
    if pairs is None:
        return concat_scalar(left, right)
    if is_error(pairs) or is_unsupported(pairs):
        return pairs
    rows = [[concat_scalar(lv, rv) for lv, rv in row] for row in pairs]
    return Array(rows)


def concat_scalar(left, right):
    if is_unsupported(left) or is_unsupported(right):
        return left if is_unsupported(left) else right
    if is_error(left) or is_error(right):
        return left if is_error(left) else right
    ls = to_text(left)
    rs = to_text(right)
    if is_unsupported(ls) or is_error(ls):
        return ls
    if is_unsupported(rs) or is_error(rs):
        return rs
    return str(ls) + str(rs)


def compare(op: str, left, right, ctx: Context):
    pairs = broadcast(left, right, ctx)
    if pairs is None:
        return compare_scalar(op, left, right)
    if is_error(pairs) or is_unsupported(pairs):
        return pairs
    rows = [[compare_scalar(op, lv, rv) for lv, rv in row] for row in pairs]
    return Array(rows)


def compare_scalar(op: str, left, right):
    from product.service.formula.values import compare_values

    if is_unsupported(left) or is_unsupported(right):
        return left if is_unsupported(left) else right
    if is_error(left) or is_error(right):
        return left if is_error(left) else right
    if isinstance(left, Array):
        left = left.top_left()
    if isinstance(right, Array):
        right = right.top_left()
    cmp = compare_values(left, right)
    if is_unsupported(cmp) or is_error(cmp):
        return cmp
    if op == "=":
        return cmp == 0
    if op == "<>":
        return cmp != 0
    if op == "<":
        return cmp < 0
    if op == ">":
        return cmp > 0
    if op == "<=":
        return cmp <= 0
    if op == ">=":
        return cmp >= 0
    return ExcelError("#VALUE!")


def ast_has_missing_sheet(ast, sheet_names) -> bool:
    if ast is None:
        return False
    names = sheet_names if isinstance(sheet_names, (set, dict, list, tuple)) else list(sheet_names)
    for ref in collect_refs(ast):
        if ref.sheet is not None and resolve_sheet_name(ref.sheet, names) is None:
            return True
    return False


def ast_unsupported(node) -> Unsupported | None:
    try:
        for name in collect_calls(node):
            if name in DISPLAY_SET:
                return Unsupported(f"function:{name}")
            if name not in SUPPORTED_SET:
                return Unsupported(f"function:{name}")
        names = collect_names(node)
        if names:
            return Unsupported("defined_name")
    except ParseError:
        return Unsupported("parse")
    return None


def evaluate_formula(formula, sheet, workbook_values, names=None):
    """Public engine entry. Returns a Python value, Array, ExcelError, or Unsupported.

    names: optional {defined name: target text} (workbook-level named ranges).
    """
    try:
        ast = parse_formula(formula)
    except ParseError:
        return Unsupported("parse")
    names_ast = parse_defined_names(names)
    ast = substitute_names(ast, names_ast)
    flagged = ast_unsupported(ast)
    if flagged is not None and flagged.reason.startswith("function:"):
        return flagged
    inputs, dims = sheets_from_workbook_values(workbook_values)
    if sheet not in inputs:
        inputs[sheet] = {}
        dims[sheet] = (1, 1)
    ctx = Context(sheet, inputs, dims, names=names_ast)
    if flagged is not None and flagged.reason == "defined_name":
        return flagged
    try:
        result = eval_node(ast, ctx)
    except NeedCell:
        return Unsupported("depends_on_unsupported")
    return normalize_result(result)


def normalize_result(result):
    if is_missing_sheet_ref(result):
        return ExcelError("#REF!")
    if isinstance(result, Range):
        if result.width == 1 and result.height == 1:
            return result
        return Array([[BLANK]])
    if isinstance(result, float) and not isinstance(result, bool):
        if math.isnan(result) or math.isinf(result):
            return ExcelError("#NUM!")
        return result
    return result


def evaluate_to_shape(formula, sheet, workbook_values):
    return public_shape(evaluate_formula(formula, sheet, workbook_values))
