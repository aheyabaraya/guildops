"""Excel-like formula tokenizer and parser."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from product.service.formula.values import (
    normalize_error,
    parse_numeric_literal,
    parse_ref_token,
)

FUTURE_PREFIXES = ("_XLFN.", "_XLWS.", "_XLL.")
ERROR_RE = re.compile(
    r"#(N/A|REF!|DIV/0!|VALUE!|NAME\?|NUM!|NULL!|CALC!|SPILL!|ERROR!|GETTING_DATA)",
    re.IGNORECASE,
)
NUMBER_RE = re.compile(r"(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?")


@dataclass
class Number:
    value: float


@dataclass
class String:
    value: str


@dataclass
class Bool:
    value: bool


@dataclass
class Err:
    code: str


@dataclass
class Ref:
    sheet: str | None
    c1: int
    r1: int
    c2: int
    r2: int
    abs_c1: bool = False
    abs_r1: bool = False
    abs_c2: bool = False
    abs_r2: bool = False
    whole_col: bool = False
    whole_row: bool = False


@dataclass
class Name:
    name: str
    sheet: str | None = None


@dataclass
class Call:
    name: str
    args: list = field(default_factory=list)


@dataclass
class BinOp:
    op: str
    left: object
    right: object


@dataclass
class UnaryOp:
    op: str
    expr: object


@dataclass
class Percent:
    expr: object


@dataclass
class ArrayLit:
    rows: list


@dataclass
class Missing:
    pass


class ParseError(Exception):
    def __init__(self, message: str = "parse"):
        super().__init__(message)
        self.message = message


@dataclass
class Token:
    kind: str
    value: object
    pos: int


def strip_future_prefixes(name: str) -> str:
    text = (name or "").upper()
    while text:
        matched = False
        for prefix in FUTURE_PREFIXES:
            if text.startswith(prefix):
                text = text[len(prefix) :]
                matched = True
                break
            bare = prefix[1:]
            if text.startswith(bare):
                text = text[len(bare) :]
                matched = True
                break
        if not matched:
            break
    return text


def tokenize(text: str) -> list[Token]:
    body = text or ""
    if body.startswith("="):
        body = body[1:]
    tokens: list[Token] = []
    index = 0
    length = len(body)
    while index < length:
        char = body[index]
        if char.isspace():
            index += 1
            continue
        if char == '"':
            chunks: list[str] = []
            index += 1
            while index < length:
                cur = body[index]
                if cur == '"':
                    if index + 1 < length and body[index + 1] == '"':
                        chunks.append('"')
                        index += 2
                        continue
                    index += 1
                    break
                chunks.append(cur)
                index += 1
            else:
                raise ParseError("unterminated_string")
            tokens.append(Token("STR", "".join(chunks), index))
            continue
        if char == "'":
            chunks = []
            index += 1
            while index < length:
                cur = body[index]
                if cur == "'":
                    if index + 1 < length and body[index + 1] == "'":
                        chunks.append("'")
                        index += 2
                        continue
                    index += 1
                    break
                chunks.append(cur)
                index += 1
            else:
                raise ParseError("unterminated_sheet")
            tokens.append(Token("SHEET", "".join(chunks), index))
            continue
        if char == "#":
            match = ERROR_RE.match(body, index)
            if match:
                tokens.append(Token("ERR", normalize_error(match.group(0)), index))
                index = match.end()
                continue
        if char.isdigit() or (char == "." and index + 1 < length and body[index + 1].isdigit()):
            match = NUMBER_RE.match(body, index)
            if match:
                tokens.append(Token("NUM", parse_numeric_literal(match.group(0)), index))
                index = match.end()
                continue
        if char == "<":
            if index + 1 < length and body[index + 1] == ">":
                tokens.append(Token("OP", "<>", index))
                index += 2
                continue
            if index + 1 < length and body[index + 1] == "=":
                tokens.append(Token("OP", "<=", index))
                index += 2
                continue
            tokens.append(Token("OP", "<", index))
            index += 1
            continue
        if char == ">":
            if index + 1 < length and body[index + 1] == "=":
                tokens.append(Token("OP", ">=", index))
                index += 2
                continue
            tokens.append(Token("OP", ">", index))
            index += 1
            continue
        if char in "+-*/^&=%:,;(){}!":
            kind = {
                "(": "LPAREN",
                ")": "RPAREN",
                "{": "LBRACE",
                "}": "RBRACE",
                ",": "COMMA",
                ";": "SEMI",
                "!": "BANG",
            }.get(char, "OP")
            tokens.append(Token(kind, char, index))
            index += 1
            continue
        if char == "$" or char.isalpha() or char == "_" or ord(char) > 127:
            start = index
            index += 1
            while index < length:
                nxt = body[index]
                if nxt.isalnum() or nxt in "._$" or ord(nxt) > 127:
                    index += 1
                    continue
                break
            raw = body[start:index]
            upper = raw.upper()
            if upper == "TRUE":
                tokens.append(Token("BOOL", True, start))
            elif upper == "FALSE":
                tokens.append(Token("BOOL", False, start))
            else:
                tokens.append(Token("IDENT", raw, start))
            continue
        raise ParseError(f"char:{char}")
    tokens.append(Token("EOF", None, index))
    return tokens


class Parser:
    def __init__(self, tokens: list[Token]):
        self.tokens = tokens
        self.i = 0

    @property
    def cur(self) -> Token:
        return self.tokens[self.i]

    def peek_kind(self) -> str:
        return self.cur.kind

    def peek_val(self):
        return self.cur.value

    def eat(self, kind: str | None = None, value=None) -> Token:
        token = self.cur
        if kind is not None and token.kind != kind:
            raise ParseError(f"expected:{kind}")
        if value is not None and token.value != value:
            raise ParseError(f"expected:{value}")
        self.i += 1
        return token

    def parse(self):
        node = self.parse_comparison()
        if self.peek_kind() != "EOF":
            raise ParseError("trailing")
        return node

    def parse_comparison(self):
        node = self.parse_concat()
        while self.peek_kind() == "OP" and self.peek_val() in {"=", "<>", "<", ">", "<=", ">="}:
            op = self.eat("OP").value
            node = BinOp(op, node, self.parse_concat())
        return node

    def parse_concat(self):
        node = self.parse_add()
        while self.peek_kind() == "OP" and self.peek_val() == "&":
            self.eat("OP")
            node = BinOp("&", node, self.parse_add())
        return node

    def parse_add(self):
        node = self.parse_mul()
        while self.peek_kind() == "OP" and self.peek_val() in {"+", "-"}:
            op = self.eat("OP").value
            node = BinOp(op, node, self.parse_mul())
        return node

    def parse_mul(self):
        node = self.parse_power()
        while self.peek_kind() == "OP" and self.peek_val() in {"*", "/"}:
            op = self.eat("OP").value
            node = BinOp(op, node, self.parse_power())
        return node

    def parse_power(self):
        node = self.parse_percent()
        if self.peek_kind() == "OP" and self.peek_val() == "^":
            self.eat("OP")
            node = BinOp("^", node, self.parse_power())
        return node

    def parse_percent(self):
        node = self.parse_unary()
        while self.peek_kind() == "OP" and self.peek_val() == "%":
            self.eat("OP")
            node = Percent(node)
        return node

    def parse_unary(self):
        if self.peek_kind() == "OP" and self.peek_val() in {"+", "-"}:
            op = self.eat("OP").value
            return UnaryOp(op, self.parse_unary())
        return self.parse_range()

    def parse_range(self):
        node = self.parse_atom()
        while self.peek_kind() == "OP" and self.peek_val() == ":":
            self.eat("OP")
            node = combine_range(node, self.parse_atom())
        return node

    def parse_atom(self):
        kind = self.peek_kind()
        if kind == "NUM":
            return Number(self.eat("NUM").value)
        if kind == "STR":
            return String(self.eat("STR").value)
        if kind == "BOOL":
            return Bool(self.eat("BOOL").value)
        if kind == "ERR":
            return Err(self.eat("ERR").value)
        if kind == "LPAREN":
            self.eat("LPAREN")
            node = self.parse_comparison()
            self.eat("RPAREN")
            return node
        if kind == "LBRACE":
            return self.parse_array()
        if kind == "SHEET":
            sheet = self.eat("SHEET").value
            self.eat("BANG")
            return self.parse_ref_or_name(sheet)
        if kind == "IDENT":
            raw = self.eat("IDENT").value
            if self.peek_kind() == "BANG":
                self.eat("BANG")
                return self.parse_ref_or_name(raw)
            if self.peek_kind() == "LPAREN":
                return self.parse_call(raw)
            return ident_to_node(raw, None)
        raise ParseError(f"atom:{kind}")

    def parse_call(self, raw: str) -> Call:
        name = strip_future_prefixes(raw)
        self.eat("LPAREN")
        args = []
        if self.peek_kind() != "RPAREN":
            args.append(self.parse_arg())
            while self.peek_kind() == "COMMA":
                self.eat("COMMA")
                if self.peek_kind() in {"RPAREN", "COMMA"}:
                    args.append(Missing())
                    continue
                args.append(self.parse_arg())
        self.eat("RPAREN")
        return Call(name, args)

    def parse_arg(self):
        return self.parse_comparison()

    def parse_array(self) -> ArrayLit:
        self.eat("LBRACE")
        rows = []
        row = [self.parse_comparison()]
        while self.peek_kind() in {"COMMA", "SEMI"}:
            sep = self.eat().kind
            if sep == "SEMI":
                rows.append(row)
                row = [self.parse_comparison()]
            else:
                row.append(self.parse_comparison())
        rows.append(row)
        self.eat("RBRACE")
        width = len(rows[0])
        if any(len(item) != width for item in rows):
            raise ParseError("array_shape")
        return ArrayLit(rows)

    def parse_ref_or_name(self, sheet: str | None):
        if self.peek_kind() == "IDENT":
            raw = self.eat("IDENT").value
            return ident_to_node(raw, sheet)
        if self.peek_kind() == "NUM":
            value = self.eat("NUM").value
            if value != int(value):
                raise ParseError("row_ref")
            token = f"{int(value)}"
            parsed = parse_ref_token(token)
            return ref_from_parsed(parsed, sheet)
        raise ParseError("ref")


def ident_to_node(raw: str, sheet: str | None):
    parsed = parse_ref_token(raw)
    if parsed:
        return ref_from_parsed(parsed, sheet)
    return Name(raw, sheet)


def ref_from_parsed(parsed: dict, sheet: str | None) -> Ref:
    if parsed["kind"] == "cell":
        return Ref(
            sheet=sheet,
            c1=parsed["c1"],
            r1=parsed["r1"],
            c2=parsed["c1"],
            r2=parsed["r1"],
            abs_c1=parsed["abs_c"],
            abs_r1=parsed["abs_r"],
            abs_c2=parsed["abs_c"],
            abs_r2=parsed["abs_r"],
        )
    if parsed["kind"] == "col":
        return Ref(
            sheet=sheet,
            c1=parsed["c1"],
            r1=1,
            c2=parsed["c1"],
            r2=MAX_SENTINEL_ROW,
            abs_c1=parsed["abs_c"],
            abs_r1=True,
            abs_c2=parsed["abs_c"],
            abs_r2=True,
            whole_col=True,
        )
    return Ref(
        sheet=sheet,
        c1=1,
        r1=parsed["r1"],
        c2=MAX_SENTINEL_COL,
        r2=parsed["r1"],
        abs_c1=True,
        abs_r1=parsed["abs_r"],
        abs_c2=True,
        abs_r2=parsed["abs_r"],
        whole_row=True,
    )


MAX_SENTINEL_COL = 16384
MAX_SENTINEL_ROW = 1048576


def combine_range(left, right) -> Ref:
    left_ref = _as_corner(left)
    right_ref = _as_corner(right)
    if left_ref is None or right_ref is None:
        raise ParseError("range")
    sheet = left_ref.sheet or right_ref.sheet
    whole_col = left_ref.whole_col or right_ref.whole_col
    whole_row = left_ref.whole_row or right_ref.whole_row
    return Ref(
        sheet=sheet,
        c1=left_ref.c1,
        r1=left_ref.r1,
        c2=right_ref.c2,
        r2=right_ref.r2,
        abs_c1=left_ref.abs_c1,
        abs_r1=left_ref.abs_r1,
        abs_c2=right_ref.abs_c2,
        abs_r2=right_ref.abs_r2,
        whole_col=whole_col,
        whole_row=whole_row,
    )


def _as_corner(node):
    if isinstance(node, Ref):
        return node
    if isinstance(node, Number) and node.value == int(node.value) and node.value >= 1:
        row = int(node.value)
        return Ref(
            sheet=None,
            c1=1,
            r1=row,
            c2=MAX_SENTINEL_COL,
            r2=row,
            abs_c1=True,
            abs_r1=False,
            abs_c2=True,
            abs_r2=False,
            whole_row=True,
        )
    if isinstance(node, Name) and node.sheet is None:
        parsed = parse_ref_token(node.name)
        if parsed:
            return ref_from_parsed(parsed, None)
    return None


def parse_formula(formula: str):
    tokens = tokenize(formula)
    return Parser(tokens).parse()


def walk(node):
    yield node
    if isinstance(node, (BinOp,)):
        yield from walk(node.left)
        yield from walk(node.right)
    elif isinstance(node, (UnaryOp, Percent)):
        yield from walk(node.expr)
    elif isinstance(node, Call):
        for arg in node.args:
            yield from walk(arg)
    elif isinstance(node, ArrayLit):
        for row in node.rows:
            for item in row:
                yield from walk(item)


def collect_calls(node) -> list[str]:
    names = []
    for item in walk(node):
        if isinstance(item, Call):
            names.append(strip_future_prefixes(item.name))
    return names


def collect_names(node) -> list[str]:
    found = []
    for item in walk(node):
        if isinstance(item, Name):
            found.append(item.name)
    return found


def shift_node(node, dcol: int, drow: int):
    if isinstance(node, Ref):
        return shift_ref(node, dcol, drow)
    if isinstance(node, Number):
        return Number(node.value)
    if isinstance(node, String):
        return String(node.value)
    if isinstance(node, Bool):
        return Bool(node.value)
    if isinstance(node, Err):
        return Err(node.code)
    if isinstance(node, Name):
        return Name(node.name, node.sheet)
    if isinstance(node, Missing):
        return Missing()
    if isinstance(node, Call):
        return Call(node.name, [shift_node(arg, dcol, drow) for arg in node.args])
    if isinstance(node, BinOp):
        return BinOp(node.op, shift_node(node.left, dcol, drow), shift_node(node.right, dcol, drow))
    if isinstance(node, UnaryOp):
        return UnaryOp(node.op, shift_node(node.expr, dcol, drow))
    if isinstance(node, Percent):
        return Percent(shift_node(node.expr, dcol, drow))
    if isinstance(node, ArrayLit):
        return ArrayLit([[shift_node(item, dcol, drow) for item in row] for row in node.rows])
    return node


def shift_ref(node: Ref, dcol: int, drow: int):
    def shift_col(col, absolute, whole_row):
        if whole_row or absolute:
            return col
        return col + dcol

    def shift_row(row, absolute, whole_col):
        if whole_col or absolute:
            return row
        return row + drow

    c1 = shift_col(node.c1, node.abs_c1, node.whole_row)
    c2 = shift_col(node.c2, node.abs_c2, node.whole_row)
    r1 = shift_row(node.r1, node.abs_r1, node.whole_col)
    r2 = shift_row(node.r2, node.abs_r2, node.whole_col)
    if c1 < 1 or c2 < 1 or r1 < 1 or r2 < 1:
        return Err("#REF!")
    return Ref(
        sheet=node.sheet,
        c1=c1,
        r1=r1,
        c2=c2,
        r2=r2,
        abs_c1=node.abs_c1,
        abs_r1=node.abs_r1,
        abs_c2=node.abs_c2,
        abs_r2=node.abs_r2,
        whole_col=node.whole_col,
        whole_row=node.whole_row,
    )


def collect_refs(node) -> list[Ref]:
    found = []
    for item in walk(node):
        if isinstance(item, Ref):
            found.append(item)
    return found
