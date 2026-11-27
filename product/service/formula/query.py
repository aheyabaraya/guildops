"""Google Visualization Query Language subset used by QUERY()."""

from __future__ import annotations

import re
from functools import cmp_to_key

from product.service.formula.parser import Ref
from product.service.formula.values import (
    MISSING,
    Array,
    BLANK,
    ExcelError,
    Range,
    Unsupported,
    col_letters,
    is_blank,
    is_bool,
    is_empty_string,
    is_error,
    is_missing_sheet_ref,
    is_number,
    is_text,
    is_unsupported,
    numbers_equal,
    to_number,
    to_text,
)

_NUM_RE = re.compile(r"(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?")
_CLAUSE_REASON = {
    "group": "query:group by",
    "pivot": "query:pivot",
    "label": "query:label",
    "format": "query:format",
    "options": "query:options",
}
_CMP_OPS = {"=", "!=", "<>", "<", "<=", ">", ">="}


class _QTok:
    __slots__ = ("kind", "value")

    def __init__(self, kind: str, value=None):
        self.kind = kind
        self.value = value


def _tokenize_query(text: str) -> list[_QTok]:
    body = text or ""
    tokens: list[_QTok] = []
    index = 0
    length = len(body)
    while index < length:
        char = body[index]
        if char.isspace():
            index += 1
            continue
        if char in {'"', "'"}:
            quote = char
            chunks: list[str] = []
            index += 1
            while index < length:
                cur = body[index]
                if cur == quote:
                    if index + 1 < length and body[index + 1] == quote:
                        chunks.append(quote)
                        index += 2
                        continue
                    index += 1
                    break
                chunks.append(cur)
                index += 1
            else:
                raise ValueError("unterminated")
            tokens.append(_QTok("STR", "".join(chunks)))
            continue
        if char.isdigit() or (char == "." and index + 1 < length and body[index + 1].isdigit()):
            match = _NUM_RE.match(body, index)
            if match:
                tokens.append(_QTok("NUM", float(match.group(0))))
                index = match.end()
                continue
        if char == "<":
            if index + 1 < length and body[index + 1] == ">":
                tokens.append(_QTok("OP", "<>"))
                index += 2
                continue
            if index + 1 < length and body[index + 1] == "=":
                tokens.append(_QTok("OP", "<="))
                index += 2
                continue
            tokens.append(_QTok("OP", "<"))
            index += 1
            continue
        if char == ">":
            if index + 1 < length and body[index + 1] == "=":
                tokens.append(_QTok("OP", ">="))
                index += 2
                continue
            tokens.append(_QTok("OP", ">"))
            index += 1
            continue
        if char == "!":
            if index + 1 < length and body[index + 1] == "=":
                tokens.append(_QTok("OP", "!="))
                index += 2
                continue
            raise ValueError("char")
        if char == "=":
            tokens.append(_QTok("OP", "="))
            index += 1
            continue
        if char == "*":
            tokens.append(_QTok("STAR", "*"))
            index += 1
            continue
        if char == "(":
            tokens.append(_QTok("LPAREN", "("))
            index += 1
            continue
        if char == ")":
            tokens.append(_QTok("RPAREN", ")"))
            index += 1
            continue
        if char == ",":
            tokens.append(_QTok("COMMA", ","))
            index += 1
            continue
        if char in "+-":
            tokens.append(_QTok("OP", char))
            index += 1
            continue
        if char.isalpha() or char == "_":
            start = index
            index += 1
            while index < length:
                nxt = body[index]
                if nxt.isalnum() or nxt == "_":
                    index += 1
                    continue
                break
            raw = body[start:index]
            upper = raw.upper()
            if upper == "TRUE":
                tokens.append(_QTok("BOOL", True))
            elif upper == "FALSE":
                tokens.append(_QTok("BOOL", False))
            else:
                tokens.append(_QTok("IDENT", raw))
            continue
        raise ValueError(f"char:{char}")
    tokens.append(_QTok("EOF"))
    return tokens


class _QParser:
    def __init__(self, tokens: list[_QTok]):
        self.tokens = tokens
        self.i = 0

    @property
    def cur(self) -> _QTok:
        return self.tokens[self.i]

    def peek_kind(self) -> str:
        return self.cur.kind

    def peek_ident(self) -> str:
        if self.cur.kind != "IDENT":
            return ""
        return str(self.cur.value).casefold()

    def eat(self, kind: str | None = None) -> _QTok:
        token = self.cur
        if kind is not None and token.kind != kind:
            raise ValueError("expected")
        self.i += 1
        return token

    def eat_ident(self, *names: str) -> str:
        if self.cur.kind != "IDENT":
            raise ValueError("expected")
        got = str(self.cur.value).casefold()
        allowed = {name.casefold() for name in names}
        if allowed and got not in allowed:
            raise ValueError("expected")
        self.i += 1
        return got

    def parse(self) -> dict | Unsupported:
        clauses: dict = {
            "select": None,
            "where": None,
            "order": None,
            "limit": None,
            "offset": None,
        }
        while self.peek_kind() != "EOF":
            if self.peek_kind() != "IDENT":
                return Unsupported("query:parse")
            head = self.peek_ident()
            if head in _CLAUSE_REASON:
                if head == "group":
                    self.eat("IDENT")
                    if self.peek_ident() == "by":
                        return Unsupported("query:group by")
                    return Unsupported("query:group by")
                self.eat("IDENT")
                return Unsupported(_CLAUSE_REASON[head])
            if head == "select":
                self.eat("IDENT")
                selected = self._parse_select()
                if isinstance(selected, Unsupported):
                    return selected
                clauses["select"] = selected
                continue
            if head == "where":
                self.eat("IDENT")
                where = self._parse_or()
                if isinstance(where, Unsupported):
                    return where
                clauses["where"] = where
                continue
            if head == "order":
                self.eat("IDENT")
                if self.peek_ident() != "by":
                    return Unsupported("query:order")
                self.eat("IDENT")
                order = self._parse_order()
                if isinstance(order, Unsupported):
                    return order
                clauses["order"] = order
                continue
            if head == "limit":
                self.eat("IDENT")
                n = self._parse_int("query:limit")
                if isinstance(n, Unsupported):
                    return n
                clauses["limit"] = n
                continue
            if head == "offset":
                self.eat("IDENT")
                n = self._parse_int("query:offset")
                if isinstance(n, Unsupported):
                    return n
                clauses["offset"] = n
                continue
            return Unsupported(f"query:{head}")
        return clauses

    def _parse_select(self):
        if self.peek_kind() == "STAR":
            self.eat("STAR")
            return "*"
        cols = []
        while True:
            if self.peek_kind() == "IDENT":
                name = str(self.eat("IDENT").value)
                if self.peek_kind() == "LPAREN":
                    return Unsupported(f"query:{name.casefold()}")
                cols.append(name)
            elif self.peek_kind() == "STAR":
                return Unsupported("query:select")
            else:
                return Unsupported("query:select")
            if self.peek_kind() == "COMMA":
                self.eat("COMMA")
                continue
            break
        return cols

    def _parse_order(self):
        items = []
        while True:
            if self.peek_kind() != "IDENT":
                return Unsupported("query:order by")
            name = str(self.eat("IDENT").value)
            if self.peek_kind() == "LPAREN":
                return Unsupported(f"query:{name.casefold()}")
            desc = False
            ident = self.peek_ident()
            if ident in {"asc", "desc"}:
                desc = ident == "desc"
                self.eat("IDENT")
            items.append((name, desc))
            if self.peek_kind() == "COMMA":
                self.eat("COMMA")
                continue
            break
        return items

    def _parse_int(self, reason: str = "query:limit"):
        if self.peek_kind() == "OP" and self.cur.value == "-":
            self.eat("OP")
            if self.peek_kind() != "NUM":
                return Unsupported(reason)
            value = -float(self.eat("NUM").value)
        elif self.peek_kind() == "NUM":
            value = float(self.eat("NUM").value)
        else:
            return Unsupported(reason)
        if value != int(value) or int(value) < 0:
            return Unsupported(reason)
        return int(value)

    def _parse_or(self):
        node = self._parse_and()
        if isinstance(node, Unsupported):
            return node
        while self.peek_ident() == "or":
            self.eat("IDENT")
            right = self._parse_and()
            if isinstance(right, Unsupported):
                return right
            node = ("or", node, right)
        return node

    def _parse_and(self):
        node = self._parse_not()
        if isinstance(node, Unsupported):
            return node
        while self.peek_ident() == "and":
            self.eat("IDENT")
            right = self._parse_not()
            if isinstance(right, Unsupported):
                return right
            node = ("and", node, right)
        return node

    def _parse_not(self):
        if self.peek_ident() == "not":
            self.eat("IDENT")
            inner = self._parse_not()
            if isinstance(inner, Unsupported):
                return inner
            return ("not", inner)
        if self.peek_kind() == "LPAREN":
            self.eat("LPAREN")
            inner = self._parse_or()
            if isinstance(inner, Unsupported):
                return inner
            if self.peek_kind() != "RPAREN":
                return Unsupported("query:where")
            self.eat("RPAREN")
            return inner
        return self._parse_compare()

    def _parse_compare(self):
        if self.peek_kind() != "IDENT":
            return Unsupported("query:where")
        name = str(self.eat("IDENT").value)
        if self.peek_kind() == "LPAREN":
            return Unsupported(f"query:{name.casefold()}")
        if self.peek_ident() == "is":
            self.eat("IDENT")
            negated = False
            if self.peek_ident() == "not":
                self.eat("IDENT")
                negated = True
            if self.peek_ident() != "null":
                return Unsupported("query:where")
            self.eat("IDENT")
            return ("is_null", name, negated)
        if self.peek_kind() != "OP" or self.cur.value not in _CMP_OPS:
            return Unsupported("query:where")
        op = self.eat("OP").value
        value = self._parse_value()
        if isinstance(value, Unsupported):
            return value
        return ("cmp", name, op, value)

    def _parse_value(self):
        sign = 1
        if self.peek_kind() == "OP" and self.cur.value in {"+", "-"}:
            if self.cur.value == "-":
                sign = -1
            self.eat("OP")
            if self.peek_kind() != "NUM":
                return Unsupported("query:where")
            return sign * float(self.eat("NUM").value)
        if self.peek_kind() == "NUM":
            return float(self.eat("NUM").value)
        if self.peek_kind() == "STR":
            return self.eat("STR").value
        if self.peek_kind() == "BOOL":
            return self.eat("BOOL").value
        if self.peek_ident() == "null":
            self.eat("IDENT")
            return None
        return Unsupported("query:where")


def parse_query(text: str) -> dict | Unsupported:
    try:
        tokens = _tokenize_query(text)
        parsed = _QParser(tokens).parse()
    except ValueError:
        return Unsupported("query:parse")
    return parsed


def _block_matrix(value, ctx):
    if isinstance(value, Range):
        return ctx.range_matrix(value)
    if isinstance(value, Array):
        return _expand_array(value, ctx)
    return [[value]]


def _expand_array(arr: Array, ctx):
    row_blocks = []
    for row in arr.rows:
        blocks = [_block_matrix(item, ctx) for item in row]
        heights = [len(block) for block in blocks]
        if not heights:
            row_blocks.append([[]])
            continue
        height = max(heights)
        if any(h not in {0, height} for h in heights):
            # ragged height: pad with BLANK
            pass
        width_out = []
        for r in range(max(heights) if heights else 0):
            out_row = []
            for block in blocks:
                if r < len(block):
                    out_row.extend(block[r])
                elif block:
                    out_row.extend([BLANK] * len(block[0]))
            width_out.append(out_row)
        row_blocks.append(width_out)
    if not row_blocks:
        return [[]]
    merged = []
    for block in row_blocks:
        merged.extend(block)
    width = max((len(row) for row in merged), default=0)
    return [list(row) + [BLANK] * (width - len(row)) for row in merged]


def materialize_data(value, ctx):
    if is_unsupported(value) or is_error(value):
        return value
    if isinstance(value, Range):
        matrix = ctx.range_matrix(value)
        names = [col_letters(value.c1 + i) for i in range(value.width)]
        return matrix, names, "range"
    matrix = _block_matrix(value, ctx)
    width = len(matrix[0]) if matrix else 0
    names = [f"Col{i + 1}" for i in range(width)]
    return matrix, names, "array"


def _col_index(name: str, names: list[str]) -> int | None:
    target = name.casefold()
    for index, item in enumerate(names):
        if item.casefold() == target:
            return index
    return None


def _cell_kind(value) -> str | None:
    if is_blank(value) or is_empty_string(value) or is_error(value) or is_unsupported(value):
        return None
    if is_bool(value):
        return "boolean"
    if is_number(value):
        return "number"
    if is_text(value):
        return "text"
    return None


def _majority_type(column) -> str:
    counts = {"number": 0, "text": 0, "boolean": 0}
    for item in column:
        kind = _cell_kind(item)
        if kind:
            counts[kind] += 1
    best = max(counts.values())
    if best == 0:
        return "text"
    # Tie: text first, then number, then boolean.
    if counts["text"] == best:
        return "text"
    if counts["number"] == best:
        return "number"
    return "boolean"


def _nullify(value, col_type: str):
    if is_error(value) or is_unsupported(value):
        return value
    if is_blank(value) or is_empty_string(value):
        return "" if col_type == "text" else None
    if col_type == "number":
        return float(value) if is_number(value) else None
    if col_type == "text":
        if is_text(value):
            return value
        converted = to_text(value)
        if is_error(converted) or is_unsupported(converted):
            return converted
        return str(converted)
    if col_type == "boolean":
        return value if is_bool(value) else None
    return None


def _row_blank(row) -> bool:
    return all(item is None or is_blank(item) or is_empty_string(item) for item in row)


def _drop_trailing_blank(matrix):
    end = len(matrix)
    while end > 0 and _row_blank(matrix[end - 1]):
        end -= 1
    return matrix[:end]


def _header_text(value) -> str:
    if is_blank(value) or is_empty_string(value) or value is None:
        return ""
    if is_error(value) or is_unsupported(value):
        return ""
    text = to_text(value)
    if is_error(text) or is_unsupported(text):
        return ""
    return str(text)


def _query_cmp(left, right, *, fold: bool = False) -> int:
    if left is None and right is None:
        return 0
    if left is None:
        return -1
    if right is None:
        return 1
    if is_error(left) or is_error(right) or is_unsupported(left) or is_unsupported(right):
        ls = getattr(left, "code", str(left))
        rs = getattr(right, "code", str(right))
        if ls == rs:
            return 0
        return -1 if str(ls) < str(rs) else 1
    if is_bool(left) and is_bool(right):
        if left is right:
            return 0
        return -1 if (not left and right) else 1
    if is_number(left) and is_number(right):
        if numbers_equal(float(left), float(right)):
            return 0
        return -1 if float(left) < float(right) else 1
    ls = str(left)
    rs = str(right)
    if fold:
        ls, rs = ls.casefold(), rs.casefold()
    if ls == rs:
        return 0
    return -1 if ls < rs else 1


def _eval_where(node, row: dict):
    if node is None:
        return True
    kind = node[0]
    if kind == "or":
        return _eval_where(node[1], row) or _eval_where(node[2], row)
    if kind == "and":
        return _eval_where(node[1], row) and _eval_where(node[2], row)
    if kind == "not":
        return not _eval_where(node[1], row)
    if kind == "is_null":
        name, negated = node[1], node[2]
        value = row.get(name.casefold(), None)
        is_null = value is None or value == "" or is_blank(value) or is_empty_string(value)
        return (not is_null) if negated else is_null
    if kind == "cmp":
        name, op, expect = node[1], node[2], node[3]
        value = row.get(name.casefold(), None)
        if value is None or expect is None:
            if op in {"=", "!=" , "<>"}:
                equal = value is None and expect is None
                if op == "=":
                    return equal
                return not equal
            return False
        cmp = _query_cmp(value, expect)
        if op == "=":
            return cmp == 0
        if op in {"!=", "<>"}:
            return cmp != 0
        if op == "<":
            return cmp < 0
        if op == ">":
            return cmp > 0
        if op == "<=":
            return cmp <= 0
        if op == ">=":
            return cmp >= 0
        return False
    return False


def _row_dict(values, names: list[str]) -> dict:
    out = {}
    for index, name in enumerate(names):
        out[name.casefold()] = values[index] if index < len(values) else None
    return out


def evaluate_query(args, ctx):
    if len(args) < 2:
        return ExcelError("#VALUE!")
    data_node = args[0]
    if isinstance(data_node, Ref):
        data = ctx.clip_ref(data_node)
    else:
        data = ctx.eval(data_node)
    if is_missing_sheet_ref(data):
        return ExcelError("#REF!")
    if is_unsupported(data) or is_error(data):
        return data
    query_val = ctx.eval(args[1])
    if isinstance(query_val, Array):
        query_val = query_val.top_left()
    if is_unsupported(query_val) or is_error(query_val):
        return query_val
    headers_arg = MISSING
    if len(args) > 2:
        headers_arg = args[2]
    if headers_arg is MISSING or headers_arg is None:
        return Unsupported("query:headers_omitted")
    headers_val = ctx.eval(headers_arg)
    if isinstance(headers_val, Array):
        headers_val = headers_val.top_left()
    if is_unsupported(headers_val) or is_error(headers_val):
        return headers_val
    if is_blank(headers_val):
        return Unsupported("query:headers_omitted")
    headers_n = to_number(headers_val)
    if is_unsupported(headers_n) or is_error(headers_n):
        return Unsupported("query:headers")
    headers = int(headers_n)
    if headers < 0:
        return Unsupported("query:headers")
    query_text = to_text(query_val)
    if is_unsupported(query_text) or is_error(query_text):
        return query_text
    parsed = parse_query(str(query_text))
    if isinstance(parsed, Unsupported):
        return parsed
    table = materialize_data(data, ctx)
    if is_unsupported(table) or is_error(table):
        return table
    matrix, names, _kind = table
    if len(matrix) == 1 and matrix[0] and len(matrix[0]) == 1 and is_error(matrix[0][0]):
        return matrix[0][0]
    header_row = None
    if headers > 0:
        header_src = matrix[:headers]
        matrix = matrix[headers:]
        width_h = len(names)
        joined = []
        for c in range(width_h):
            parts = []
            for row in header_src:
                cell = row[c] if c < len(row) else BLANK
                parts.append(_header_text(cell))
            joined.append(" ".join(parts))
        header_row = joined
    matrix = _drop_trailing_blank(matrix)
    had_data = bool(matrix)
    if not names:
        return ExcelError("#N/A")
    columns = []
    width = len(names)
    for c in range(width):
        columns.append([row[c] if c < len(row) else BLANK for row in matrix])
    types = [_majority_type(col) for col in columns]
    typed_rows = []
    for row in matrix:
        values = []
        for c in range(width):
            cell = row[c] if c < len(row) else BLANK
            values.append(_nullify(cell, types[c]))
        typed_rows.append(values)
    selected = parsed["select"]
    if selected is None:
        selected = "*"
    if selected == "*":
        out_index = list(range(width))
    else:
        out_index = []
        for name in selected:
            found = _col_index(name, names)
            if found is None:
                return ExcelError("#VALUE!")
            out_index.append(found)
    filtered = []
    for values in typed_rows:
        row = _row_dict(values, names)
        if _eval_where(parsed["where"], row):
            filtered.append(values)
    order = parsed["order"]
    if order:
        for name, desc in reversed(order):
            found = _col_index(name, names)
            if found is None:
                return ExcelError("#VALUE!")

            def _cmp(left, right, col=found, descending=desc):
                av = left[col] if col < len(left) else None
                bv = right[col] if col < len(right) else None
                if is_error(av) or is_unsupported(av):
                    av = None
                if is_error(bv) or is_unsupported(bv):
                    bv = None
                result = _query_cmp(av, bv, fold=True)
                return -result if descending else result

            filtered.sort(key=cmp_to_key(_cmp))
    offset = parsed["offset"] or 0
    if offset:
        filtered = filtered[offset:]
    limit = parsed["limit"]
    if limit is not None:
        filtered = filtered[:limit]
    out = []
    if header_row is not None:
        out.append([header_row[i] if i < len(header_row) else "" for i in out_index])
    header_n = len(out)
    for values in filtered:
        out.append([values[i] if i < len(values) else None for i in out_index])
    while len(out) > header_n and _row_blank(out[-1]):
        out.pop()
    if len(out) <= header_n:
        if header_row is not None:
            return Array(out)
        if not had_data or filtered:
            return BLANK
        return ExcelError("#N/A")
    cleaned = []
    for row in out:
        cleaned.append([BLANK if item is None else item for item in row])
    return Array(cleaned)
