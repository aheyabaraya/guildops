"""Supported Excel/Sheets functions. Standard library only."""

from __future__ import annotations

import re

from product.service.formula.parser import Ref
from product.service.formula.references import fn_indirect, fn_offset
from product.service.formula.values import (
    MISSING,
    Array,
    BLANK,
    ExcelError,
    Range,
    Unsupported,
    first_error,
    is_blank,
    is_bool,
    is_empty_string,
    is_error,
    is_missing_sheet_ref,
    is_number,
    is_text,
    is_unsupported,
    looks_like_other_date,
    numbers_equal,
    parse_iso_date_serial,
    parse_number_text,
    round_significant,
    to_bool,
    to_number,
    to_text,
    trunc_decimal,
)

SUPPORTED = (
    "IF",
    "IFERROR",
    "AND",
    "OR",
    "NOT",
    "ISNUMBER",
    "NA",
    "COUNTIF",
    "COUNTIFS",
    "COUNTA",
    "SUM",
    "SUMIF",
    "SUMIFS",
    "VLOOKUP",
    "XLOOKUP",
    "TRUNC",
    "ROUNDDOWN",
    "SUBSTITUTE",
    "VALUE",
    "FILTER",
    "SORT",
    "SEQUENCE",
    "ARRAYFORMULA",
    "QUERY",
    "INDIRECT",
    "OFFSET",
)
DISPLAY_ONLY = ("SPARKLINE",)
SUPPORTED_SET = set(SUPPORTED)
DISPLAY_SET = set(DISPLAY_ONLY)


def present(value) -> bool:
    return not (value is MISSING or value is None)


def scalarize(value):
    if isinstance(value, Array):
        return value.top_left()
    return value


def flatten_args(args, ctx, *, keep_range=False):
    out = []
    for arg in args:
        if arg is MISSING:
            continue
        if is_missing_sheet_ref(arg):
            out.append(ExcelError("#REF!"))
            continue
        if isinstance(arg, Range) and not keep_range:
            out.extend(ctx.range_flat(arg))
        elif isinstance(arg, Array) and not keep_range:
            for row in arg.rows:
                out.extend(row)
        else:
            out.append(arg)
    return out


def as_matrix(value, ctx):
    if is_missing_sheet_ref(value):
        return [[ExcelError("#REF!")]]
    if isinstance(value, Range):
        return ctx.range_matrix(value)
    if isinstance(value, Array):
        return [list(row) for row in value.rows]
    return [[value]]


def matrix_to_array(rows):
    return Array([list(row) for row in rows])


def in_array_context(ctx) -> bool:
    return bool(getattr(ctx, "array_context", False))


def _is_multi(value) -> bool:
    if isinstance(value, Range):
        return value.width > 1 or value.height > 1
    if isinstance(value, Array):
        return value.width > 1 or value.height > 1
    return False


def _as_array_value(value, ctx):
    if is_missing_sheet_ref(value):
        return matrix_to_array([[ExcelError("#REF!")]])
    if isinstance(value, Range):
        return matrix_to_array(ctx.range_matrix(value))
    return value


def _broadcast_apply(values, ctx, impl):
    arrs = []
    for value in values:
        if value is MISSING:
            arrs.append(MISSING)
        else:
            arrs.append(_as_array_value(value, ctx))
    shapes = []
    for value in arrs:
        if isinstance(value, Array) and (value.height > 1 or value.width > 1):
            shapes.append((value.height, value.width))
    if not shapes:
        scalars = []
        for value in arrs:
            if value is MISSING:
                scalars.append(MISSING)
            elif isinstance(value, Array):
                scalars.append(value.top_left())
            else:
                scalars.append(value)
        return impl(scalars)
    height = max(item[0] for item in shapes)
    width = max(item[1] for item in shapes)
    for shape in shapes:
        if shape[0] not in {1, height} or shape[1] not in {1, width}:
            return ExcelError("#VALUE!")
    rows = []
    for r in range(height):
        row = []
        for c in range(width):
            scalars = []
            for value in arrs:
                if value is MISSING:
                    scalars.append(MISSING)
                elif isinstance(value, Array):
                    rr = 0 if value.height == 1 else r
                    cc = 0 if value.width == 1 else c
                    scalars.append(value.at(rr, cc))
                else:
                    scalars.append(value)
            row.append(impl(scalars))
        rows.append(row)
    return matrix_to_array(rows)


def _if_from_values(cond, then_val, else_val, ctx):
    if is_unsupported(cond) or is_error(cond):
        return cond
    if _is_multi(cond):
        matrix = as_matrix(cond, ctx)
        then_m = as_matrix(then_val, ctx)
        else_m = as_matrix(else_val, ctx)
        rows = []
        for r, row in enumerate(matrix):
            out_row = []
            for c, item in enumerate(row):
                if is_unsupported(item) or is_error(item):
                    out_row.append(item)
                    continue
                flag = to_bool(item)
                if is_unsupported(flag) or is_error(flag):
                    out_row.append(flag)
                    continue
                chosen = then_m if flag else else_m
                rr = r if r < len(chosen) else 0
                cc = c if chosen and c < len(chosen[rr]) else 0
                out_row.append(chosen[rr][cc] if chosen and chosen[rr] else BLANK)
            rows.append(out_row)
        return matrix_to_array(rows)
    flag = to_bool(cond if not isinstance(cond, Array) else cond.top_left())
    if is_unsupported(flag) or is_error(flag):
        return flag
    chosen = then_val if flag else else_val
    if isinstance(chosen, Array) and chosen.height == 1 and chosen.width == 1:
        return chosen.top_left()
    return chosen


def fn_if(args, ctx):
    if not args:
        return ExcelError("#VALUE!")
    cond = ctx.eval(args[0])
    if is_unsupported(cond) or is_error(cond):
        return cond
    if _is_multi(cond) and not in_array_context(ctx):
        return ExcelError("#VALUE!")
    if _is_multi(cond):
        then_node = args[1] if len(args) > 1 else None
        else_node = args[2] if len(args) > 2 else None
        then_val = ctx.eval(then_node) if then_node is not None else True
        else_val = ctx.eval(else_node) if else_node is not None else False
        return _if_from_values(cond, then_val, else_val, ctx)
    flag = to_bool(cond if not isinstance(cond, Array) else cond.top_left())
    if is_unsupported(flag) or is_error(flag):
        return flag
    if flag:
        if len(args) < 2:
            return True
        return ctx.eval(args[1])
    if len(args) < 3:
        return False
    return ctx.eval(args[2])


def fn_iferror(args, ctx):
    if not args:
        return ExcelError("#VALUE!")
    value = ctx.eval(args[0])
    fallback = args[1] if len(args) > 1 else None

    def replace(item):
        if is_error(item) or is_missing_sheet_ref(item):
            return ctx.eval(fallback) if fallback is not None else BLANK
        return item

    if is_missing_sheet_ref(value) or isinstance(value, (Array, Range)):
        matrix = as_matrix(value, ctx)
        return matrix_to_array([[replace(item) for item in row] for row in matrix])
    if is_unsupported(value):
        return value
    return replace(value)


def _logical_reduce(args, ctx, want_and: bool):
    if not args:
        return ExcelError("#VALUE!")
    saw = False
    result = True if want_and else False
    for arg in args:
        value = ctx.eval(arg)
        if is_unsupported(value):
            return value
        items = flatten_args([value], ctx)
        for item in items:
            if is_unsupported(item):
                return item
            if is_error(item):
                return item
            if isinstance(value, (Range, Array)) and (is_text(item) or is_blank(item)):
                continue
            if is_blank(item):
                continue
            if is_text(item) and not isinstance(value, (Range, Array)):
                return ExcelError("#VALUE!")
            flag = to_bool(item)
            if is_error(flag) or is_unsupported(flag):
                return flag
            saw = True
            if want_and:
                result = result and flag
            else:
                result = result or flag
    if not saw:
        return ExcelError("#VALUE!")
    return result


def fn_and(args, ctx):
    return _logical_reduce(args, ctx, True)


def fn_or(args, ctx):
    return _logical_reduce(args, ctx, False)


def fn_not(args, ctx):
    if not args:
        return ExcelError("#VALUE!")
    value = scalarize(ctx.eval(args[0]))
    if is_unsupported(value) or is_error(value):
        return value
    flag = to_bool(value)
    if is_unsupported(flag) or is_error(flag):
        return flag
    return not flag


def fn_isnumber(args, ctx):
    if not args:
        return ExcelError("#VALUE!")
    value = scalarize(ctx.eval(args[0]))
    if is_unsupported(value):
        return value
    return is_number(value)


def fn_na(args, ctx):
    return ExcelError("#N/A")


def _counta_present(item, *, range_like: bool) -> bool:
    if is_blank(item):
        return False
    if range_like and is_empty_string(item):
        return False
    return True


def fn_counta(args, ctx):
    total = 0
    for arg in args:
        if isinstance(arg, Ref):
            rng = ctx.clip_ref(arg)
            if is_missing_sheet_ref(rng):
                total += 1
                continue
            if is_unsupported(rng) or is_error(rng):
                return rng
            items = ctx.range_flat(rng) if isinstance(rng, Range) else [rng]
            for item in items:
                if is_unsupported(item):
                    return item
                if _counta_present(item, range_like=True):
                    total += 1
            continue
        value = ctx.eval(arg)
        if is_unsupported(value):
            return value
        if isinstance(value, Range):
            for item in ctx.range_flat(value):
                if _counta_present(item, range_like=True):
                    total += 1
        elif isinstance(value, Array):
            for item in [cell for row in value.rows for cell in row]:
                if _counta_present(item, range_like=True):
                    total += 1
        else:
            if _counta_present(value, range_like=False):
                total += 1
    return float(total)


def _sum_item(item, *, direct: bool):
    if is_unsupported(item):
        return item
    if is_error(item):
        return item
    if is_blank(item):
        return 0.0
    if direct:
        if is_empty_string(item):
            return ExcelError("#VALUE!")
        number = to_number(item)
        if is_unsupported(number) or is_error(number):
            return number
        return float(number)
    if is_number(item):
        return float(item)
    return 0.0


def _sum_values(items, *, direct: bool):
    total = 0.0
    for item in items:
        part = _sum_item(item, direct=direct)
        if is_unsupported(part) or is_error(part):
            return part
        total += part
    return total


def fn_sum(args, ctx):
    total = 0.0
    for arg in args:
        if isinstance(arg, Ref):
            rng = ctx.clip_ref(arg)
            if is_missing_sheet_ref(rng):
                return ExcelError("#REF!")
            if is_unsupported(rng) or is_error(rng):
                return rng
            items = ctx.range_flat(rng) if isinstance(rng, Range) else [rng]
            part = _sum_values(items, direct=False)
            if is_unsupported(part) or is_error(part):
                return part
            total += part
            continue
        value = ctx.eval(arg)
        if is_unsupported(value):
            return value
        if isinstance(value, Range):
            part = _sum_values(ctx.range_flat(value), direct=False)
        elif isinstance(value, Array):
            part = _sum_values([cell for row in value.rows for cell in row], direct=False)
        else:
            part = _sum_item(value, direct=True)
        if is_unsupported(part) or is_error(part):
            return part
        total += part
    return total


_OPS = (">=", "<=", "<>", ">", "<", "=")


def _criteria_tuple(criteria):
    if is_unsupported(criteria) or is_error(criteria):
        return criteria
    criteria = scalarize(criteria)
    if is_blank(criteria):
        return ("never", None)
    if is_bool(criteria) or is_number(criteria):
        return ("=", criteria)
    if not is_text(criteria):
        return ("=", criteria)
    text = criteria
    if text == "":
        return ("blank", None)
    for op in _OPS:
        if text.startswith(op):
            rest = text[len(op) :]
            if rest == "" and op in {"=", "<>"}:
                return ("blank" if op == "=" else "nonblank", None)
            operand = _operand_from_text(rest)
            return (op, operand)
    if not _has_wildcard(text):
        stripped = text.strip()
        if parse_iso_date_serial(stripped) is None and not looks_like_other_date(stripped):
            parsed = parse_number_text(text)
            if is_number(parsed):
                return ("=", float(parsed))
    return ("=", text)


def _operand_from_text(text: str):
    number = parse_number_text(text)
    if is_number(number):
        return float(number)
    return text


def _has_wildcard(text: str) -> bool:
    escaped = False
    for char in text:
        if escaped:
            if char in "*?":
                return True
            escaped = False
            continue
        if char == "~":
            escaped = True
            continue
        if char in "*?":
            return True
    return False


def _wildcard_re(pattern: str):
    out = []
    index = 0
    length = len(pattern)
    while index < length:
        char = pattern[index]
        if char == "~" and index + 1 < length:
            out.append(re.escape(pattern[index + 1]))
            index += 2
            continue
        if char == "*":
            out.append(".*")
        elif char == "?":
            out.append(".")
        else:
            out.append(re.escape(char))
        index += 1
    return re.compile("^" + "".join(out) + "$", re.DOTALL | re.IGNORECASE)


def criteria_match(value, criteria) -> bool:
    parsed = _criteria_tuple(criteria)
    if is_unsupported(parsed) or is_error(parsed):
        return False
    op, operand = parsed
    if op == "never":
        return False
    if op == "blank":
        return is_blank(value) or is_empty_string(value)
    if op == "nonblank":
        return not (is_blank(value) or is_empty_string(value))
    if is_error(value) or is_unsupported(value):
        return False
    if op == "=":
        return _equal_criteria(value, operand)
    if op == "<>":
        return not _equal_criteria(value, operand)
    if is_number(operand):
        if not is_number(value):
            return False
        return _cmp_op(float(value), float(operand), op)
    left = "" if is_blank(value) else (str(value) if not is_bool(value) else ("TRUE" if value else "FALSE"))
    right = "" if operand is None else str(operand)
    folded = (left.casefold(), right.casefold())
    if op == ">":
        return folded[0] > folded[1]
    if op == "<":
        return folded[0] < folded[1]
    if op == ">=":
        return folded[0] >= folded[1]
    if op == "<=":
        return folded[0] <= folded[1]
    return False


def _equal_criteria(value, operand) -> bool:
    if is_number(operand):
        if is_number(value):
            return numbers_equal(float(value), float(operand))
        if is_text(value):
            number = parse_number_text(value)
            return is_number(number) and numbers_equal(float(number), float(operand))
        return False
    if is_bool(operand):
        return is_bool(value) and value is operand
    text = "" if operand is None else str(operand)
    if _has_wildcard(text):
        if is_blank(value):
            return _wildcard_re(text).match("") is not None
        if is_number(value) or is_bool(value):
            return False
        if not is_text(value):
            return False
        return _wildcard_re(text).match(value) is not None
    if is_blank(value) or is_empty_string(value):
        return text == ""
    if is_number(value):
        number = parse_number_text(text)
        return is_number(number) and numbers_equal(float(value), float(number))
    if is_bool(value):
        return text.casefold() == ("true" if value else "false")
    if is_text(value):
        return value.casefold() == text.casefold()
    return False


def _cmp_op(left: float, right: float, op: str) -> bool:
    if op == ">":
        return left > right and not numbers_equal(left, right)
    if op == "<":
        return left < right and not numbers_equal(left, right)
    if op == ">=":
        return left > right or numbers_equal(left, right)
    if op == "<=":
        return left < right or numbers_equal(left, right)
    return False


def _pair_columns(range_val, ctx):
    matrix = as_matrix(range_val, ctx)
    if not matrix:
        return []
    height = len(matrix)
    width = len(matrix[0]) if matrix else 0
    cols = []
    for c in range(width):
        cols.append([matrix[r][c] if c < len(matrix[r]) else BLANK for r in range(height)])
    return cols, height


def _crit_key(criteria):
    if is_unsupported(criteria):
        return ("u", criteria.reason)
    if is_error(criteria):
        return ("e", criteria.code)
    if is_blank(criteria):
        return ("b",)
    if is_bool(criteria) or is_number(criteria) or is_text(criteria):
        return ("v", criteria)
    return ("x", id(criteria))


def _range_key(value):
    if is_missing_sheet_ref(value):
        return ("missing_sheet",)
    if isinstance(value, Range):
        return ("r", value.sheet, value.c1, value.r1, value.c2, value.r2)
    return ("o", id(value))


def _countif_compute(rng, criteria, ctx):
    if is_unsupported(rng) or is_error(rng):
        return rng
    if is_unsupported(criteria):
        return criteria
    if is_error(criteria) or is_blank(criteria):
        return 0.0
    key = ("COUNTIF", _range_key(rng), _crit_key(criteria))
    cached = ctx._fn_cache.get(key)
    if cached is not None:
        return cached
    items = flatten_args([rng], ctx)
    result = float(sum(1 for item in items if criteria_match(item, criteria)))
    ctx._fn_cache[key] = result
    return result


def fn_countif(args, ctx):
    if len(args) < 2:
        return ExcelError("#VALUE!")
    rng = ctx.eval(args[0])
    criteria = ctx.eval(args[1])
    if is_missing_sheet_ref(rng):
        return ExcelError("#REF!")
    if is_unsupported(rng) or is_error(rng):
        return rng
    if is_unsupported(criteria):
        return criteria
    if in_array_context(ctx) and _is_multi(criteria):
        return _broadcast_apply([criteria], ctx, lambda vals: _countif_compute(rng, vals[0], ctx))
    return _countif_compute(rng, criteria, ctx)


def _countifs_compute(pairs, ctx):
    height = None
    cache_parts = ["COUNTIFS"]
    computed = []
    for rng, criteria in pairs:
        if is_unsupported(rng):
            return rng
        if is_unsupported(criteria):
            return criteria
        if is_error(rng):
            return rng
        cache_parts.append(_range_key(rng))
        cache_parts.append(_crit_key(criteria))
        matrix = as_matrix(rng, ctx)
        flat = [cell for row in matrix for cell in row]
        if height is None:
            height = len(flat)
        elif len(flat) != height:
            return ExcelError("#VALUE!")
        computed.append((flat, criteria))
    for _flat, criteria in computed:
        if is_error(criteria) or is_blank(criteria):
            return 0.0
    key = tuple(cache_parts)
    cached = ctx._fn_cache.get(key)
    if cached is not None:
        return cached
    if not computed:
        return 0.0
    total = 0
    for index in range(height):
        if all(criteria_match(flat[index], crit) for flat, crit in computed):
            total += 1
    result = float(total)
    ctx._fn_cache[key] = result
    return result


def fn_countifs(args, ctx):
    if len(args) < 2 or len(args) % 2 != 0:
        return ExcelError("#VALUE!")
    ranges = []
    criteria_list = []
    for i in range(0, len(args), 2):
        rng = ctx.eval(args[i])
        criteria = ctx.eval(args[i + 1])
        if is_unsupported(rng):
            return rng
        if is_error(rng) and not is_missing_sheet_ref(rng):
            return rng
        if is_unsupported(criteria):
            return criteria
        ranges.append(rng)
        criteria_list.append(criteria)
    if in_array_context(ctx) and any(_is_multi(item) for item in criteria_list):
        return _broadcast_apply(
            criteria_list,
            ctx,
            lambda vals: _countifs_compute(list(zip(ranges, vals)), ctx),
        )
    return _countifs_compute(list(zip(ranges, criteria_list)), ctx)


def _sumif_compute(rng, criteria, sum_rng, ctx, *, explicit_sum: bool):
    if is_unsupported(rng) or is_unsupported(sum_rng) or is_unsupported(criteria):
        return rng if is_unsupported(rng) else (sum_rng if is_unsupported(sum_rng) else criteria)
    if explicit_sum and is_missing_sheet_ref(sum_rng):
        return ExcelError("#N/A")
    if is_error(rng) and not is_missing_sheet_ref(rng):
        return rng
    if is_error(sum_rng) and not is_missing_sheet_ref(sum_rng):
        return sum_rng
    if is_error(criteria) or is_blank(criteria):
        return 0.0
    key = ("SUMIF", _range_key(rng), _crit_key(criteria), _range_key(sum_rng), explicit_sum)
    cached = ctx._fn_cache.get(key)
    if cached is not None:
        return cached
    keys = flatten_args([rng], ctx)
    values = flatten_args([sum_rng], ctx)
    length = min(len(keys), len(values))
    total = 0.0
    for index in range(length):
        if criteria_match(keys[index], criteria):
            part = _sum_item(values[index], direct=False)
            if is_unsupported(part) or is_error(part):
                return part
            total += part
    ctx._fn_cache[key] = total
    return total


def fn_sumif(args, ctx):
    if len(args) < 2:
        return ExcelError("#VALUE!")
    rng = ctx.eval(args[0])
    criteria = ctx.eval(args[1])
    explicit_sum = len(args) > 2 and args[2] is not MISSING
    sum_rng = ctx.eval(args[2]) if explicit_sum else rng
    if is_unsupported(rng) or is_unsupported(sum_rng) or is_unsupported(criteria):
        return rng if is_unsupported(rng) else (sum_rng if is_unsupported(sum_rng) else criteria)
    if explicit_sum and is_missing_sheet_ref(sum_rng):
        return ExcelError("#N/A")
    if is_error(rng) and not is_missing_sheet_ref(rng):
        return rng
    if is_error(sum_rng) and not is_missing_sheet_ref(sum_rng):
        return sum_rng
    if in_array_context(ctx) and _is_multi(criteria):
        return _broadcast_apply(
            [criteria],
            ctx,
            lambda vals: _sumif_compute(rng, vals[0], sum_rng, ctx, explicit_sum=explicit_sum),
        )
    return _sumif_compute(rng, criteria, sum_rng, ctx, explicit_sum=explicit_sum)


def _sumifs_compute(sum_rng, pairs, ctx):
    if is_unsupported(sum_rng):
        return sum_rng
    if is_missing_sheet_ref(sum_rng):
        return ExcelError("#N/A")
    if is_error(sum_rng):
        return sum_rng
    computed = []
    sums = flatten_args([sum_rng], ctx)
    for rng, criteria in pairs:
        if is_unsupported(rng) or is_unsupported(criteria):
            return rng if is_unsupported(rng) else criteria
        if is_error(rng) and not is_missing_sheet_ref(rng):
            return rng
        keys = flatten_args([rng], ctx)
        if len(keys) != len(sums):
            return ExcelError("#VALUE!")
        computed.append((keys, criteria))
    for _keys, criteria in computed:
        if is_error(criteria) or is_blank(criteria):
            return 0.0
    total = 0.0
    for index, item in enumerate(sums):
        if all(criteria_match(keys[index], crit) for keys, crit in computed):
            part = _sum_item(item, direct=False)
            if is_unsupported(part) or is_error(part):
                return part
            total += part
    return total


def fn_sumifs(args, ctx):
    if len(args) < 3 or (len(args) - 1) % 2 != 0:
        return ExcelError("#VALUE!")
    sum_rng = ctx.eval(args[0])
    if is_unsupported(sum_rng):
        return sum_rng
    if is_missing_sheet_ref(sum_rng):
        return ExcelError("#N/A")
    if is_error(sum_rng):
        return sum_rng
    ranges = []
    criteria_list = []
    for i in range(1, len(args), 2):
        rng = ctx.eval(args[i])
        criteria = ctx.eval(args[i + 1])
        if is_unsupported(rng) or is_unsupported(criteria):
            return rng if is_unsupported(rng) else criteria
        ranges.append(rng)
        criteria_list.append(criteria)
    if in_array_context(ctx) and any(_is_multi(item) for item in criteria_list):
        return _broadcast_apply(
            criteria_list,
            ctx,
            lambda vals: _sumifs_compute(sum_rng, list(zip(ranges, vals)), ctx),
        )
    return _sumifs_compute(sum_rng, list(zip(ranges, criteria_list)), ctx)


def fn_vlookup(args, ctx):
    if len(args) < 3:
        return ExcelError("#VALUE!")
    lookup = scalarize(ctx.eval(args[0]))
    table = ctx.eval(args[1])
    col = scalarize(ctx.eval(args[2]))
    approx = True
    if len(args) > 3 and args[3] is not MISSING:
        raw = scalarize(ctx.eval(args[3]))
        if is_unsupported(raw) or is_error(raw):
            return raw
        flag = to_bool(raw) if not is_number(raw) else (float(raw) != 0)
        if is_error(flag) or is_unsupported(flag):
            return flag
        approx = bool(flag) if is_bool(flag) else float(raw) != 0
        if is_number(raw):
            approx = float(raw) != 0
    if is_unsupported(lookup) or is_error(lookup):
        return lookup
    if is_missing_sheet_ref(table):
        return ExcelError("#REF!")
    if is_unsupported(table) or is_error(table):
        return table
    if is_unsupported(col) or is_error(col):
        return col
    col_n = to_number(col)
    if is_unsupported(col_n) or is_error(col_n):
        return col_n
    col_i = int(col_n)
    matrix = as_matrix(table, ctx)
    if not matrix:
        return ExcelError("#N/A")
    width = len(matrix[0]) if matrix else 0
    if col_i < 1:
        return ExcelError("#VALUE!")
    if col_i > width:
        return ExcelError("#REF!")
    first = [row[0] if row else BLANK for row in matrix]
    if approx:
        index = _approx_last_le(first, lookup)
        if index is None:
            return ExcelError("#N/A")
        row = matrix[index]
        return row[col_i - 1] if col_i - 1 < len(row) else ExcelError("#REF!")
    if is_blank(lookup):
        return ExcelError("#N/A")
    for row in matrix:
        key = row[0] if row else BLANK
        if _lookup_equal(key, lookup):
            return row[col_i - 1] if col_i - 1 < len(row) else ExcelError("#REF!")
    return ExcelError("#N/A")


def _approx_last_le(keys, lookup):
    if is_blank(lookup):
        lookup = 0.0
    last = None
    for index, key in enumerate(keys):
        if is_error(key) or is_unsupported(key):
            continue
        cmp = _ordered_cmp(key, lookup)
        if cmp is None:
            continue
        if cmp <= 0:
            last = index
        else:
            break
    return last


def _ordered_cmp(left, right):
    if is_number(left) and (is_number(right) or is_blank(right)):
        rv = 0.0 if is_blank(right) else float(right)
        if numbers_equal(float(left), rv):
            return 0
        return -1 if float(left) < rv else 1
    if is_text(left) and is_text(right):
        a, b = left.casefold(), right.casefold()
        if a == b:
            return 0
        return -1 if a < b else 1
    if is_number(left) and is_text(right):
        return -1
    if is_text(left) and is_number(right):
        return 1
    return None


def _lookup_equal(key, lookup) -> bool:
    if is_text(lookup) and _has_wildcard(str(lookup)):
        if not is_text(key):
            return False
        return _wildcard_re(str(lookup)).match(key) is not None
    if is_number(lookup) and is_number(key):
        return numbers_equal(float(key), float(lookup))
    if is_text(lookup) and is_text(key):
        return key.casefold() == lookup.casefold()
    if is_bool(lookup) and is_bool(key):
        return key is lookup
    if is_blank(key) and is_blank(lookup):
        return True
    return False


def fn_xlookup(args, ctx):
    if len(args) < 3:
        return ExcelError("#VALUE!")
    lookup = scalarize(ctx.eval(args[0]))
    lookup_rng = ctx.eval(args[1])
    return_rng = ctx.eval(args[2])
    if_not_found = args[3] if len(args) > 3 and args[3] is not MISSING else None
    match_mode = 0
    search_mode = 1
    if len(args) > 4 and args[4] is not MISSING:
        raw = scalarize(ctx.eval(args[4]))
        if is_unsupported(raw) or is_error(raw):
            return raw
        number = to_number(raw)
        if is_error(number) or is_unsupported(number):
            return number
        match_mode = int(number)
    if len(args) > 5 and args[5] is not MISSING:
        raw = scalarize(ctx.eval(args[5]))
        if is_unsupported(raw) or is_error(raw):
            return raw
        number = to_number(raw)
        if is_error(number) or is_unsupported(number):
            return number
        search_mode = int(number)
    if match_mode not in {0, -1, 1, 2} or search_mode not in {1, -1}:
        return Unsupported("xlookup_mode")
    if is_unsupported(lookup) or is_error(lookup):
        return lookup
    if is_missing_sheet_ref(lookup_rng) or is_missing_sheet_ref(return_rng):
        return ExcelError("#REF!")
    if is_unsupported(lookup_rng) or is_error(lookup_rng):
        return lookup_rng
    if is_unsupported(return_rng) or is_error(return_rng):
        return return_rng
    if match_mode in {0, 2} and is_blank(lookup):
        if if_not_found is not None:
            return ctx.eval(if_not_found)
        return ExcelError("#N/A")
    keys_m = as_matrix(lookup_rng, ctx)
    rets_m = as_matrix(return_rng, ctx)
    keys = [cell for row in keys_m for cell in row]
    lookup_h = len(keys_m)
    lookup_w = len(keys_m[0]) if keys_m else 0
    ret_h = len(rets_m)
    ret_w = len(rets_m[0]) if rets_m else 0
    if ret_h == 1 and lookup_h != 1:
        rets = [rets_m[0][i] if i < len(rets_m[0]) else BLANK for i in range(len(keys))]
    elif ret_w == 1:
        rets = [rets_m[i][0] if i < len(rets_m) else BLANK for i in range(len(keys))]
    else:
        rets = [cell for row in rets_m for cell in row]
    if len(rets) < len(keys):
        rets = rets + [BLANK] * (len(keys) - len(rets))
    indices = range(len(keys)) if search_mode == 1 else range(len(keys) - 1, -1, -1)
    found = None
    approx_best = None
    for index in indices:
        key = keys[index]
        if match_mode == 2:
            ok = _lookup_equal(key, lookup) if not is_text(lookup) else (
                is_text(key) and _wildcard_re(str(lookup)).match(key) is not None
            )
            if ok:
                found = index
                break
        elif match_mode == 0:
            if _lookup_equal(key, lookup):
                found = index
                break
        else:
            if _lookup_equal(key, lookup):
                found = index
                break
            cmp = _ordered_cmp(key, lookup)
            if cmp is None:
                continue
            if match_mode == -1 and cmp <= 0:
                if approx_best is None:
                    approx_best = index
                else:
                    prev = _ordered_cmp(keys[approx_best], key)
                    if prev is not None and prev < 0:
                        approx_best = index
            if match_mode == 1 and cmp >= 0:
                if approx_best is None:
                    approx_best = index
                else:
                    prev = _ordered_cmp(key, keys[approx_best])
                    if prev is not None and prev < 0:
                        approx_best = index
    if found is None:
        found = approx_best
    if found is None:
        if if_not_found is not None:
            return ctx.eval(if_not_found)
        return ExcelError("#N/A")
    value = rets[found]
    if ret_h > 1 and ret_w > 1:
        if lookup_w == 1:
            row = list(rets_m[found]) if found < ret_h else [BLANK] * ret_w
            return matrix_to_array([row])
        if lookup_h == 1:
            return matrix_to_array(
                [[row[found] if found < len(row) else BLANK] for row in rets_m]
            )
    return value


def _trunc_scalar(vals):
    value = scalarize(vals[0])
    digits = 0
    if len(vals) > 1 and vals[1] is not MISSING:
        raw = scalarize(vals[1])
        if is_unsupported(raw) or is_error(raw):
            return raw
        number = to_number(raw)
        if is_error(number) or is_unsupported(number):
            return number
        digits = int(number)
    if is_unsupported(value) or is_error(value):
        return value
    if isinstance(value, Range):
        return ExcelError("#VALUE!")
    number = to_number(value)
    if is_error(number) or is_unsupported(number):
        return number
    return trunc_decimal(round_significant(float(number), 15), digits)


def fn_trunc(args, ctx):
    if not args:
        return ExcelError("#VALUE!")
    values = [ctx.eval(arg) if arg is not MISSING else MISSING for arg in args]
    if in_array_context(ctx):
        return _broadcast_apply(values, ctx, _trunc_scalar)
    return _trunc_scalar([scalarize(item) if item is not MISSING else MISSING for item in values])


def fn_rounddown(args, ctx):
    if len(args) < 2:
        return ExcelError("#VALUE!")
    return fn_trunc(args, ctx)


def _substitute_scalar(vals):
    text = scalarize(vals[0])
    old = scalarize(vals[1])
    new = scalarize(vals[2])
    instance = None
    if len(vals) > 3 and vals[3] is not MISSING:
        raw = scalarize(vals[3])
        if is_unsupported(raw) or is_error(raw):
            return raw
        number = to_number(raw)
        if is_error(number) or is_unsupported(number):
            return number
        instance = int(number)
        if instance < 1:
            return ExcelError("#VALUE!")
    err = first_error(text, old, new)
    if err is not None:
        return err
    if isinstance(text, Range) or isinstance(old, Range) or isinstance(new, Range):
        return ExcelError("#VALUE!")
    text_s = to_text(text)
    old_s = to_text(old)
    new_s = to_text(new)
    err = first_error(text_s, old_s, new_s)
    if err is not None:
        return err
    if old_s == "":
        return text_s
    if instance is None:
        return text_s.replace(old_s, new_s)
    parts = text_s.split(old_s)
    if len(parts) - 1 < instance:
        return text_s
    return old_s.join(parts[:instance]) + new_s + old_s.join(parts[instance:])


def fn_substitute(args, ctx):
    if len(args) < 3:
        return ExcelError("#VALUE!")
    values = [ctx.eval(arg) if arg is not MISSING else MISSING for arg in args]
    if in_array_context(ctx):
        return _broadcast_apply(values, ctx, _substitute_scalar)
    return _substitute_scalar([scalarize(item) if item is not MISSING else MISSING for item in values])


def _value_scalar(value):
    value = scalarize(value)
    if is_unsupported(value) or is_error(value):
        return value
    if isinstance(value, Range):
        return ExcelError("#VALUE!")
    if is_number(value):
        return float(value)
    if is_blank(value):
        return 0.0
    if is_bool(value):
        return ExcelError("#VALUE!")
    if is_text(value):
        return parse_number_text(value)
    return ExcelError("#VALUE!")


def fn_value(args, ctx):
    if not args:
        return ExcelError("#VALUE!")
    value = ctx.eval(args[0])
    if in_array_context(ctx):
        return _broadcast_apply([value], ctx, lambda vals: _value_scalar(vals[0]))
    return _value_scalar(value)


def _filter_flag(value):
    if is_unsupported(value) or is_error(value):
        return None
    if is_bool(value):
        return bool(value)
    if is_number(value):
        return float(value) != 0
    return None


def fn_filter(args, ctx):
    if len(args) < 2:
        return ExcelError("#VALUE!")
    array = ctx.eval(args[0])
    if is_missing_sheet_ref(array):
        return ExcelError("#REF!")
    if is_unsupported(array) or is_error(array):
        return array
    matrix = as_matrix(array, ctx)
    if not matrix:
        return ExcelError("#N/A")
    height = len(matrix)
    width = len(matrix[0]) if matrix else 0
    masks = []
    for arg in args[1:]:
        if arg is MISSING:
            continue
        include = ctx.eval(arg)
        if is_unsupported(include):
            return include
        mask_m = as_matrix(include, ctx)
        mask_h = len(mask_m)
        mask_w = len(mask_m[0]) if mask_m else 0
        if mask_w == 1 and mask_h == height:
            masks.append(("row", mask_m))
        elif mask_h == 1 and mask_w == width:
            masks.append(("col", mask_m))
        else:
            return ExcelError("#N/A")
    if not masks:
        return ExcelError("#N/A")
    kinds = {item[0] for item in masks}
    if len(kinds) > 1:
        return ExcelError("#N/A")
    kind = next(iter(kinds))
    rows_out = []
    if kind == "row":
        for r in range(height):
            keep = True
            for _, mask_m in masks:
                flag = mask_m[r][0] if mask_m[r] else BLANK
                truth = _filter_flag(flag)
                if truth is None:
                    return ExcelError("#N/A")
                if not truth:
                    keep = False
            if keep:
                rows_out.append(list(matrix[r]))
    else:
        keep_cols = []
        for c in range(width):
            keep = True
            for _, mask_m in masks:
                flag = mask_m[0][c] if c < len(mask_m[0]) else BLANK
                truth = _filter_flag(flag)
                if truth is None:
                    return ExcelError("#N/A")
                if not truth:
                    keep = False
            keep_cols.append(keep)
        if not any(keep_cols):
            return ExcelError("#N/A")
        for row in matrix:
            rows_out.append([row[c] for c in range(width) if keep_cols[c]])
    if not rows_out:
        return ExcelError("#N/A")
    return matrix_to_array(rows_out)


def _sort_is_ascending(raw):
    if is_unsupported(raw) or is_error(raw):
        return raw
    if is_bool(raw):
        return bool(raw)
    number = to_number(raw)
    if is_error(number) or is_unsupported(number):
        return number
    return float(number) != 0


def fn_sort(args, ctx):
    if not args:
        return ExcelError("#VALUE!")
    array = ctx.eval(args[0])
    if is_unsupported(array) or is_error(array):
        return array
    matrix = as_matrix(array, ctx)
    if not matrix:
        return matrix_to_array(matrix)
    if len(matrix) == 1 and len(matrix[0]) == 1:
        only = matrix[0][0]
        if is_unsupported(only) or is_error(only):
            return only
    for row in matrix:
        for item in row:
            if is_unsupported(item):
                return item
    width = len(matrix[0]) if matrix else 0
    specs = []
    rest = args[1:]
    if not rest:
        specs.append((1, True))
    else:
        index = 0
        while index < len(rest):
            if rest[index] is MISSING:
                index += 1
                continue
            raw = scalarize(ctx.eval(rest[index]))
            if is_unsupported(raw) or is_error(raw):
                return raw
            number = to_number(raw)
            if is_error(number) or is_unsupported(number):
                return number
            col_i = int(number)
            ascending = True
            if index + 1 < len(rest) and rest[index + 1] is not MISSING:
                asc_raw = scalarize(ctx.eval(rest[index + 1]))
                flag = _sort_is_ascending(asc_raw)
                if is_error(flag) or is_unsupported(flag):
                    return flag
                ascending = bool(flag)
                index += 2
            else:
                index += 1
            specs.append((col_i, ascending))
    if not specs:
        specs.append((1, True))
    out = [list(row) for row in matrix]
    primary = specs[0][0] - 1
    if primary < 0 or primary >= width:
        return ExcelError("#VALUE!")
    out = [
        row
        for row in out
        if not _sort_blank(row[primary] if primary < len(row) else BLANK)
    ]
    for col_i, ascending in reversed(specs):
        if col_i < 1 or col_i > width:
            return ExcelError("#VALUE!")
        col = col_i - 1

        def value_of(row, c=col):
            return row[c] if c < len(row) else BLANK

        values = []
        errors = []
        for row in out:
            if is_error(value_of(row)):
                errors.append(row)
            else:
                values.append(row)

        def key_row(row, c=col):
            return _sort_key(row[c] if c < len(row) else BLANK)

        values.sort(key=key_row, reverse=not ascending)
        out = values + errors if ascending else errors + values
    if not out:
        return matrix_to_array([])
    return matrix_to_array(out)


def _sort_blank(value) -> bool:
    return is_blank(value) or is_empty_string(value)


def _sort_key(value):
    if is_blank(value) or is_empty_string(value):
        return (3, 0, "")
    if is_error(value):
        return (4, 0, value.code)
    if is_number(value):
        return (0, float(value), "")
    if is_text(value):
        return (1, 0, value.casefold())
    if is_bool(value):
        return (2, 1 if value else 0, "")
    return (5, 0, str(value))


def fn_sequence(args, ctx):
    if not args:
        return ExcelError("#VALUE!")
    rows = scalarize(ctx.eval(args[0]))
    cols = 1
    start = 1.0
    step = 1.0
    if is_unsupported(rows) or is_error(rows):
        return rows
    rows_n = to_number(rows)
    if is_error(rows_n) or is_unsupported(rows_n):
        return rows_n
    if len(args) > 1 and args[1] is not MISSING:
        raw = scalarize(ctx.eval(args[1]))
        if is_unsupported(raw) or is_error(raw):
            return raw
        number = to_number(raw)
        if is_error(number) or is_unsupported(number):
            return number
        cols = int(number)
    if len(args) > 2 and args[2] is not MISSING:
        raw = scalarize(ctx.eval(args[2]))
        if is_unsupported(raw) or is_error(raw):
            return raw
        number = to_number(raw)
        if is_error(number) or is_unsupported(number):
            return number
        start = float(number)
    if len(args) > 3 and args[3] is not MISSING:
        raw = scalarize(ctx.eval(args[3]))
        if is_unsupported(raw) or is_error(raw):
            return raw
        number = to_number(raw)
        if is_error(number) or is_unsupported(number):
            return number
        step = float(number)
    height = int(rows_n)
    width = int(cols)
    if height < 1 or width < 1:
        return ExcelError("#NUM!")
    out = []
    current = start
    for _r in range(height):
        row = []
        for _c in range(width):
            row.append(current)
            current += step
        out.append(row)
    return matrix_to_array(out)


def fn_arrayformula(args, ctx):
    if not args:
        return ExcelError("#VALUE!")
    previous = getattr(ctx, "array_context", False)
    ctx.array_context = True
    try:
        return ctx.eval(args[0])
    finally:
        ctx.array_context = previous


def fn_query(args, ctx):
    from product.service.formula.query import evaluate_query

    return evaluate_query(args, ctx)


DISPATCH = {
    "IF": fn_if,
    "IFERROR": fn_iferror,
    "AND": fn_and,
    "OR": fn_or,
    "NOT": fn_not,
    "ISNUMBER": fn_isnumber,
    "NA": fn_na,
    "COUNTIF": fn_countif,
    "COUNTIFS": fn_countifs,
    "COUNTA": fn_counta,
    "SUM": fn_sum,
    "SUMIF": fn_sumif,
    "SUMIFS": fn_sumifs,
    "VLOOKUP": fn_vlookup,
    "XLOOKUP": fn_xlookup,
    "TRUNC": fn_trunc,
    "ROUNDDOWN": fn_rounddown,
    "SUBSTITUTE": fn_substitute,
    "VALUE": fn_value,
    "FILTER": fn_filter,
    "SORT": fn_sort,
    "SEQUENCE": fn_sequence,
    "ARRAYFORMULA": fn_arrayformula,
    "QUERY": fn_query,
    "INDIRECT": fn_indirect,
    "OFFSET": fn_offset,
}
