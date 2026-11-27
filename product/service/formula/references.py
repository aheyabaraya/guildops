"""Reference-returning functions (INDIRECT, OFFSET) and defined names. Standard library only.

Runtime: both functions build a reference and read it like a written reference.
Static reads (for dependency graphs): constant arguments resolve to the exact
reference; anything else depends on the whole target tab, or on every tab when
the tab itself is not known before running (ALL_SHEETS).
"""

from __future__ import annotations

import re

from product.service.formula.parser import (
    MAX_SENTINEL_COL,
    MAX_SENTINEL_ROW,
    BinOp,
    Bool,
    Call,
    Missing,
    Name,
    Number,
    ParseError,
    Ref,
    String,
    UnaryOp,
    ArrayLit,
    Percent,
    parse_formula,
    strip_future_prefixes,
    walk,
)
from product.service.formula.values import (
    Array,
    ExcelError,
    Range,
    Unsupported,
    is_blank,
    is_error,
    is_unsupported,
    to_bool,
    to_number,
    to_text,
)

ALL_SHEETS = "*"
REF_FUNCTIONS = ("INDIRECT", "OFFSET")
_R1C1_RE = re.compile(r"^R(\d+)C(\d+)(?::R(\d+)C(\d+))?$", re.IGNORECASE)
_R1C1_RELATIVE_RE = re.compile(r"R\[|C\[|^R$|^C$|^R:|^C:", re.IGNORECASE)
MAX_NAME_DEPTH = 8


# ---------------------------------------------------------------- defined names


def parse_defined_names(names: dict | None) -> dict:
    """{name: target text} -> {UPPER name: parsed node}. Unparseable targets become #REF!."""
    out = {}
    for name, target in (names or {}).items():
        text = str(target or "").strip()
        if text.startswith("="):
            text = text[1:]
        try:
            node = parse_formula("=" + text) if text else None
        except ParseError:
            node = None
        if node is None:
            from product.service.formula.parser import Err

            node = Err("#REF!")
        out[str(name).upper()] = node
    return out


def substitute_names(node, names_ast: dict, depth: int = 0):
    """Replace known Name nodes with their target node. Unknown names stay Name."""
    if not names_ast or node is None:
        return node
    if isinstance(node, Name):
        if node.sheet is None and node.name.upper() in names_ast and depth < MAX_NAME_DEPTH:
            return substitute_names(names_ast[node.name.upper()], names_ast, depth + 1)
        return node
    if isinstance(node, Call):
        return Call(node.name, [substitute_names(arg, names_ast, depth) for arg in node.args])
    if isinstance(node, BinOp):
        return BinOp(node.op, substitute_names(node.left, names_ast, depth), substitute_names(node.right, names_ast, depth))
    if isinstance(node, UnaryOp):
        return UnaryOp(node.op, substitute_names(node.expr, names_ast, depth))
    if isinstance(node, Percent):
        return Percent(substitute_names(node.expr, names_ast, depth))
    if isinstance(node, ArrayLit):
        return ArrayLit([[substitute_names(item, names_ast, depth) for item in row] for row in node.rows])
    return node


def has_names(node) -> bool:
    return any(isinstance(item, Name) for item in walk(node)) if node is not None else False


# ---------------------------------------------------------------- text -> Ref


def _split_sheet(text: str) -> tuple[str | None, str] | None:
    if "!" not in text:
        return None, text
    if text.startswith("'"):
        end = 1
        name = []
        while end < len(text):
            ch = text[end]
            if ch == "'":
                if end + 1 < len(text) and text[end + 1] == "'":
                    name.append("'")
                    end += 2
                    continue
                break
            name.append(ch)
            end += 1
        if end >= len(text) or end + 1 >= len(text) or text[end + 1] != "!":
            return None
        return "".join(name), text[end + 2 :]
    sheet, _, rest = text.rpartition("!")
    return sheet, rest


def ref_from_text(text: str, a1_style: bool = True):
    """Reference text -> Ref, or ExcelError('#REF!'), or Unsupported for relative R1C1."""
    body = (text or "").strip()
    if not body:
        return ExcelError("#REF!")
    if a1_style:
        try:
            node = parse_formula("=" + body)
        except ParseError:
            return ExcelError("#REF!")
        if isinstance(node, Ref):
            return node
        return ExcelError("#REF!")
    split = _split_sheet(body)
    if split is None:
        return ExcelError("#REF!")
    sheet, rest = split
    if _R1C1_RELATIVE_RE.search(rest):
        return Unsupported("indirect_r1c1_relative")
    match = _R1C1_RE.match(rest)
    if not match:
        return ExcelError("#REF!")
    r1, c1 = int(match.group(1)), int(match.group(2))
    r2 = int(match.group(3)) if match.group(3) else r1
    c2 = int(match.group(4)) if match.group(4) else c1
    if min(r1, c1, r2, c2) < 1:
        return ExcelError("#REF!")
    return Ref(
        sheet=sheet,
        c1=min(c1, c2),
        r1=min(r1, r2),
        c2=max(c1, c2),
        r2=max(r1, r2),
        abs_c1=True,
        abs_r1=True,
        abs_c2=True,
        abs_r2=True,
    )


# ---------------------------------------------------------------- runtime


def _scalar(value, ctx):
    if isinstance(value, Range):
        if value.width == 1 and value.height == 1:
            return ctx.cell_value(value.sheet, value.c1, value.r1)
        return ctx.cell_value(value.sheet, value.c1, value.r1)
    if isinstance(value, Array):
        return value.top_left()
    return value


def _ctx_names(ctx) -> dict:
    return getattr(ctx, "names", None) or {}


def _with_sheet(ref: Ref, ctx):
    """Resolve the sheet part against the workbook. Missing tab -> #REF!."""
    if ref.sheet is None:
        sheet = ctx.current_sheet
    else:
        sheet = ctx.resolve_sheet(ref.sheet)
        if sheet is None:
            return ExcelError("#REF!")
    return Ref(
        sheet=sheet,
        c1=ref.c1,
        r1=ref.r1,
        c2=ref.c2,
        r2=ref.r2,
        abs_c1=ref.abs_c1,
        abs_r1=ref.abs_r1,
        abs_c2=ref.abs_c2,
        abs_r2=ref.abs_r2,
        whole_col=ref.whole_col,
        whole_row=ref.whole_row,
    )


def reference_of(node, ctx, depth: int = 0):
    """AST node that must produce a reference -> Ref with a resolved sheet, or an error value."""
    if depth > MAX_NAME_DEPTH:
        return ExcelError("#REF!")
    if isinstance(node, Ref):
        return _with_sheet(node, ctx)
    if isinstance(node, Name):
        target = _ctx_names(ctx).get(node.name.upper()) if node.sheet is None else None
        if target is None:
            return Unsupported("defined_name")
        return reference_of(target, ctx, depth + 1)
    if isinstance(node, Call):
        name = strip_future_prefixes(node.name)
        if name == "INDIRECT":
            return indirect_ref(node.args, ctx)
        if name == "OFFSET":
            return offset_ref(node.args, ctx)
    value = ctx.eval(node)
    if is_unsupported(value) or is_error(value):
        return value
    return ExcelError("#VALUE!")


def indirect_ref(args, ctx):
    if not args or len(args) > 2:
        return ExcelError("#N/A")
    text = _scalar(ctx.eval(args[0]), ctx)
    if is_unsupported(text) or is_error(text):
        return text
    a1_style = True
    if len(args) == 2 and not isinstance(args[1], Missing):
        flag = _scalar(ctx.eval(args[1]), ctx)
        if is_unsupported(flag) or is_error(flag):
            return flag
        flag = to_bool(flag)
        if is_unsupported(flag) or is_error(flag):
            return flag
        a1_style = bool(flag)
    if is_blank(text) or isinstance(text, (bool, float, int)):
        return ExcelError("#REF!")
    text = to_text(text)
    if is_unsupported(text) or is_error(text):
        return text
    stripped = str(text).strip()
    named = _ctx_names(ctx).get(stripped.upper())
    if named is not None:
        return reference_of(named, ctx, 1)
    ref = ref_from_text(stripped, a1_style)
    if not isinstance(ref, Ref):
        return ref
    return _with_sheet(ref, ctx)


def _offset_int(node, ctx, default):
    if node is None or isinstance(node, Missing):
        return default
    value = _scalar(ctx.eval(node), ctx)
    if is_unsupported(value) or is_error(value):
        return value
    if is_blank(value):
        return 0
    number = to_number(value)
    if is_unsupported(number) or is_error(number):
        return number
    return int(float(number))


def offset_ref(args, ctx):
    if len(args) < 3 or len(args) > 5:
        return ExcelError("#N/A")
    base = reference_of(args[0], ctx)
    if not isinstance(base, Ref):
        return base
    rows = _offset_int(args[1], ctx, 0)
    if not isinstance(rows, int):
        return rows
    cols = _offset_int(args[2], ctx, 0)
    if not isinstance(cols, int):
        return cols
    base_h = base.r2 - base.r1 + 1
    base_w = base.c2 - base.c1 + 1
    height = _offset_int(args[3] if len(args) > 3 else None, ctx, base_h)
    if not isinstance(height, int):
        return height
    width = _offset_int(args[4] if len(args) > 4 else None, ctx, base_w)
    if not isinstance(width, int):
        return width
    if height == 0 or width == 0:
        return ExcelError("#VALUE!")
    if height < 0 or width < 0:
        return Unsupported("offset_negative_size")
    r1 = base.r1 + rows
    c1 = base.c1 + cols
    r2 = r1 + height - 1
    c2 = c1 + width - 1
    if r1 < 1 or c1 < 1 or r2 > MAX_SENTINEL_ROW or c2 > MAX_SENTINEL_COL:
        return ExcelError("#REF!")
    whole_col = base.whole_col and rows == 0 and height == base_h
    whole_row = base.whole_row and cols == 0 and width == base_w
    return Ref(sheet=base.sheet, c1=c1, r1=r1, c2=c2, r2=r2, whole_col=whole_col, whole_row=whole_row)


def fn_indirect(args, ctx):
    from product.service.formula.evaluate import eval_ref

    ref = indirect_ref(args, ctx)
    if not isinstance(ref, Ref):
        return ref
    return eval_ref(ref, ctx)


def fn_offset(args, ctx):
    from product.service.formula.evaluate import eval_ref

    ref = offset_ref(args, ctx)
    if not isinstance(ref, Ref):
        return ref
    return eval_ref(ref, ctx)


# ---------------------------------------------------------------- static reads


class _NotConst(Exception):
    pass


def _const(node):
    if isinstance(node, Number):
        return node.value
    if isinstance(node, String):
        return node.value
    if isinstance(node, Bool):
        return node.value
    if isinstance(node, UnaryOp) and node.op in {"-", "+"}:
        value = _const(node.expr)
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            raise _NotConst()
        return -value if node.op == "-" else value
    if isinstance(node, BinOp) and node.op == "&":
        left = _const(node.left)
        right = _const(node.right)
        return _const_text(left) + _const_text(right)
    raise _NotConst()


def _const_text(value) -> str:
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def whole_sheet_ref(sheet: str | None) -> Ref:
    return Ref(
        sheet=sheet,
        c1=1,
        r1=1,
        c2=MAX_SENTINEL_COL,
        r2=MAX_SENTINEL_ROW,
        abs_c1=True,
        abs_r1=True,
        abs_c2=True,
        abs_r2=True,
        whole_col=True,
        whole_row=True,
    )


def _static_ref(node, names_ast, depth=0):
    """Best static reference for a reference-producing node: Ref (exact or whole tab)."""
    if depth > MAX_NAME_DEPTH:
        return whole_sheet_ref(ALL_SHEETS)
    if isinstance(node, Ref):
        return node
    if isinstance(node, Name):
        target = (names_ast or {}).get(node.name.upper()) if node.sheet is None else None
        if target is None:
            return whole_sheet_ref(ALL_SHEETS)
        return _static_ref(target, names_ast, depth + 1)
    if isinstance(node, Call):
        name = strip_future_prefixes(node.name)
        if name == "INDIRECT":
            return _static_indirect(node.args, names_ast, depth)
        if name == "OFFSET":
            return _static_offset(node.args, names_ast, depth)
    return whole_sheet_ref(ALL_SHEETS)


def _static_indirect(args, names_ast, depth):
    if not args:
        return whole_sheet_ref(ALL_SHEETS)
    try:
        text = _const(args[0])
        a1_style = True
        if len(args) > 1 and not isinstance(args[1], Missing):
            flag = _const(args[1])
            a1_style = bool(flag) if not isinstance(flag, str) else flag.upper() == "TRUE"
    except _NotConst:
        return whole_sheet_ref(ALL_SHEETS)
    text = _const_text(text).strip()
    named = (names_ast or {}).get(text.upper())
    if named is not None:
        return _static_ref(named, names_ast, depth + 1)
    ref = ref_from_text(text, a1_style)
    if isinstance(ref, Ref):
        return ref
    return whole_sheet_ref(ALL_SHEETS)


def _static_offset(args, names_ast, depth):
    if len(args) < 3:
        return whole_sheet_ref(ALL_SHEETS)
    base = _static_ref(args[0], names_ast, depth + 1)
    exact = not (base.whole_col and base.whole_row)
    try:
        rows = int(float(_const(args[1]))) if not isinstance(args[1], Missing) else 0
        cols = int(float(_const(args[2]))) if not isinstance(args[2], Missing) else 0
        height = (
            int(float(_const(args[3]))) if len(args) > 3 and not isinstance(args[3], Missing) else base.r2 - base.r1 + 1
        )
        width = (
            int(float(_const(args[4]))) if len(args) > 4 and not isinstance(args[4], Missing) else base.c2 - base.c1 + 1
        )
    except (_NotConst, ValueError, TypeError):
        exact = False
    if not exact or height < 1 or width < 1:
        return whole_sheet_ref(base.sheet)
    r1 = base.r1 + rows
    c1 = base.c1 + cols
    if r1 < 1 or c1 < 1:
        return whole_sheet_ref(base.sheet)
    return Ref(sheet=base.sheet, c1=c1, r1=r1, c2=c1 + width - 1, r2=r1 + height - 1)


def collect_read_refs(node, names_ast: dict | None = None) -> list[Ref]:
    """Every reference a formula may read: written refs plus static INDIRECT/OFFSET/name reads.

    A Ref with sheet ALL_SHEETS means "any tab" (the tab is chosen while running).
    """
    found = []
    if node is None:
        return found
    for item in walk(node):
        if isinstance(item, Ref):
            found.append(item)
        elif isinstance(item, Name):
            found.append(_static_ref(item, names_ast))
        elif isinstance(item, Call) and strip_future_prefixes(item.name) in REF_FUNCTIONS:
            found.append(_static_ref(item, names_ast))
    return found


def is_all_sheets(ref: Ref) -> bool:
    return ref.sheet == ALL_SHEETS
