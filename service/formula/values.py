"""Excel-like values, coercion, comparison, and A1 addresses."""

from __future__ import annotations

import math
import re
import unicodedata
from datetime import date
from decimal import Decimal, ROUND_DOWN, ROUND_HALF_UP

NEAR_INT = 1e-9
REL_EPS = 1e-9

ERROR_CODES = (
    "#N/A",
    "#REF!",
    "#DIV/0!",
    "#VALUE!",
    "#NAME?",
    "#NUM!",
    "#NULL!",
    "#CALC!",
    "#SPILL!",
    "#ERROR!",
)

CACHE_ERROR_TEXTS = (
    "#DIV/0!",
    "#N/A",
    "#REF!",
    "#VALUE!",
    "#NAME?",
    "#NUM!",
    "#NULL!",
    "#ERROR!",
)

_ADDR_RE = re.compile(r"^(\$?)([A-Za-z]{1,3})(\$?)([0-9]{1,7})$")
_COL_RE = re.compile(r"^(\$?)([A-Za-z]{1,3})$")
_ROW_RE = re.compile(r"^(\$?)([0-9]{1,7})$")
_ISO_DATE_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")
_OTHER_DATE_RE = re.compile(
    r"(?ix)("
    r"\d{1,4}/\d{1,2}/\d{1,4}"
    r"|\d{1,2}:\d{2}"
    r"|\d{4}-\d{2}-\d{2}[T ]"
    r"|\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b"
    r")"
)
_EXCEL_EPOCH = date(1899, 12, 30)


class ExcelError:
    __slots__ = ("code",)

    def __init__(self, code: str):
        self.code = normalize_error(code)

    def __eq__(self, other):
        return isinstance(other, ExcelError) and self.code == other.code

    def __hash__(self):
        return hash(self.code)

    def __repr__(self):
        return f"ExcelError({self.code!r})"


class Unsupported:
    __slots__ = ("reason",)

    def __init__(self, reason: str):
        self.reason = reason

    def __eq__(self, other):
        return isinstance(other, Unsupported) and self.reason == other.reason

    def __repr__(self):
        return f"Unsupported({self.reason!r})"


class BlankType:
    __slots__ = ()

    def __repr__(self):
        return "BLANK"

    def __bool__(self):
        return False


BLANK = BlankType()


class MissingSheetRef:
    """A ref to a workbook-missing tab. Google treats this as a 1×1 range of #REF!."""

    __slots__ = ()

    @property
    def width(self) -> int:
        return 1

    @property
    def height(self) -> int:
        return 1

    def __eq__(self, other):
        return isinstance(other, MissingSheetRef)

    def __hash__(self):
        return hash("MissingSheetRef")

    def __repr__(self):
        return "MissingSheetRef()"


MISSING_SHEET_REF = MissingSheetRef()


def is_missing_sheet_ref(value) -> bool:
    return isinstance(value, MissingSheetRef)


class Array:
    __slots__ = ("rows",)

    def __init__(self, rows):
        self.rows = rows or [[]]

    @property
    def height(self) -> int:
        return len(self.rows)

    @property
    def width(self) -> int:
        if not self.rows:
            return 0
        return max(len(row) for row in self.rows)

    def top_left(self):
        if not self.rows or not self.rows[0]:
            return BLANK
        return self.rows[0][0]

    def at(self, r: int, c: int):
        if r < 0 or r >= len(self.rows):
            return ExcelError("#N/A")
        row = self.rows[r]
        if c < 0 or c >= len(row):
            return ExcelError("#N/A")
        return row[c]

    def __eq__(self, other):
        return isinstance(other, Array) and self.rows == other.rows

    def __repr__(self):
        return f"Array({self.rows!r})"


def cell_read_value(value):
    if isinstance(value, Array):
        return value.top_left()
    return value


class Range:
    __slots__ = ("sheet", "c1", "r1", "c2", "r2")

    def __init__(self, sheet: str, c1: int, r1: int, c2: int, r2: int):
        if c1 > c2:
            c1, c2 = c2, c1
        if r1 > r2:
            r1, r2 = r2, r1
        self.sheet = sheet
        self.c1 = c1
        self.r1 = r1
        self.c2 = c2
        self.r2 = r2

    @property
    def height(self) -> int:
        return self.r2 - self.r1 + 1

    @property
    def width(self) -> int:
        return self.c2 - self.c1 + 1

    def __eq__(self, other):
        return (
            isinstance(other, Range)
            and self.sheet == other.sheet
            and (self.c1, self.r1, self.c2, self.r2) == (other.c1, other.r1, other.c2, other.r2)
        )

    def __repr__(self):
        return f"Range({self.sheet!r},{col_letters(self.c1)}{self.r1}:{col_letters(self.c2)}{self.r2})"


class MissingType:
    __slots__ = ()

    def __repr__(self):
        return "MISSING"


MISSING = MissingType()


def normalize_error(code: str) -> str:
    raw = (code or "").strip().upper()
    if not raw.startswith("#"):
        raw = "#" + raw
    mapping = {item.upper(): item for item in ERROR_CODES}
    mapping["#NA"] = "#N/A"
    mapping["#N/A"] = "#N/A"
    mapping["#NAME!"] = "#NAME?"
    mapping["#DIV/0"] = "#DIV/0!"
    mapping["#DIV0!"] = "#DIV/0!"
    mapping["#REF"] = "#REF!"
    mapping["#VALUE"] = "#VALUE!"
    mapping["#NUM"] = "#NUM!"
    mapping["#NULL"] = "#NULL!"
    mapping["#CALC"] = "#CALC!"
    mapping["#SPILL"] = "#SPILL!"
    mapping["#ERROR"] = "#ERROR!"
    mapping["#ERROR!"] = "#ERROR!"
    return mapping.get(raw, code if code.startswith("#") else "#" + code)


def resolve_sheet_name(name: str | None, available) -> str | None:
    """Exact sheet title, then NFC, then case-insensitive NFC. None if missing."""
    if name is None:
        return None
    names = list(available)
    if not names:
        return None
    if name in names:
        return name
    name_nfc = unicodedata.normalize("NFC", name)
    nfc_hits = [item for item in names if unicodedata.normalize("NFC", item) == name_nfc]
    if len(nfc_hits) == 1:
        return nfc_hits[0]
    if len(nfc_hits) > 1:
        return sorted(nfc_hits)[0]
    folded = name_nfc.casefold()
    case_hits = [
        item for item in names if unicodedata.normalize("NFC", item).casefold() == folded
    ]
    if len(case_hits) == 1:
        return case_hits[0]
    if len(case_hits) > 1:
        return sorted(case_hits)[0]
    return None


def col_num(letters: str) -> int:
    n = 0
    for ch in letters.upper():
        if not ("A" <= ch <= "Z"):
            return 0
        n = n * 26 + (ord(ch) - 64)
    return n


def col_letters(n: int) -> str:
    if n <= 0:
        return "A"
    chars = []
    while n > 0:
        n, rem = divmod(n - 1, 26)
        chars.append(chr(65 + rem))
    return "".join(reversed(chars))


def parse_a1(addr: str) -> tuple[int, int] | None:
    raw = addr or ""
    n = len(raw)
    if n < 2:
        return None
    i = 0
    if raw[0] == "$":
        i = 1
    col = 0
    letters = 0
    while i < n:
        o = ord(raw[i])
        if 65 <= o <= 90:
            col = col * 26 + (o - 64)
        elif 97 <= o <= 122:
            col = col * 26 + (o - 96)
        else:
            break
        letters += 1
        i += 1
        if letters > 3:
            return None
    if col < 1 or i >= n:
        return None
    if raw[i] == "$":
        i += 1
        if i >= n:
            return None
    row = 0
    digits = 0
    while i < n:
        o = ord(raw[i])
        if 48 <= o <= 57:
            row = row * 10 + (o - 48)
            digits += 1
            i += 1
            if digits > 7:
                return None
        else:
            return None
    if row < 1 or digits < 1:
        return None
    return col, row


def a1(col: int, row: int) -> str:
    return f"{col_letters(col)}{row}"


def parse_ref_token(text: str):
    raw = text or ""
    match = _ADDR_RE.match(raw)
    if match:
        col = col_num(match.group(2))
        row = int(match.group(4))
        return {
            "kind": "cell",
            "c1": col,
            "r1": row,
            "abs_c": bool(match.group(1)),
            "abs_r": bool(match.group(3)),
        }
    match = _COL_RE.match(raw)
    if match and col_num(match.group(2)) >= 1:
        return {
            "kind": "col",
            "c1": col_num(match.group(2)),
            "abs_c": bool(match.group(1)),
        }
    match = _ROW_RE.match(raw)
    if match:
        return {
            "kind": "row",
            "r1": int(match.group(2)),
            "abs_r": bool(match.group(1)),
        }
    return None


def is_error(value) -> bool:
    return isinstance(value, ExcelError)


def is_unsupported(value) -> bool:
    return isinstance(value, Unsupported)


def is_blank(value) -> bool:
    return value is BLANK or value is None or value is MISSING


def is_empty_string(value) -> bool:
    return isinstance(value, str) and value == ""


def is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def is_bool(value) -> bool:
    return isinstance(value, bool)


def is_text(value) -> bool:
    return isinstance(value, str)


def first_error(*values):
    for value in values:
        if isinstance(value, ExcelError):
            return value
        if isinstance(value, Unsupported):
            return value
    return None


def to_number(value, *, blank_as_zero: bool = True):
    if isinstance(value, ExcelError) or isinstance(value, Unsupported):
        return value
    if isinstance(value, MissingSheetRef):
        return ExcelError("#REF!")
    if isinstance(value, Array):
        return to_number(value.top_left(), blank_as_zero=blank_as_zero)
    if isinstance(value, Range):
        return ExcelError("#VALUE!")
    if is_blank(value):
        return 0.0 if blank_as_zero else ExcelError("#VALUE!")
    if is_bool(value):
        return 1.0 if value else 0.0
    if is_number(value):
        return float(value)
    if is_text(value):
        return parse_number_text(value)
    return ExcelError("#VALUE!")


def parse_iso_date_serial(text: str):
    match = _ISO_DATE_RE.fullmatch(text or "")
    if not match:
        return None
    year, month, day = int(match.group(1)), int(match.group(2)), int(match.group(3))
    try:
        parsed = date(year, month, day)
    except ValueError:
        return None
    return float((parsed - _EXCEL_EPOCH).days)


def looks_like_other_date(text: str) -> bool:
    raw = text or ""
    if _ISO_DATE_RE.fullmatch(raw):
        return False
    return _OTHER_DATE_RE.search(raw) is not None


def parse_numeric_literal(text: str) -> float:
    """Parse a formula number token. Extra digits beyond 15 significant are dropped."""
    raw = (text or "").strip()
    if raw == "":
        return 0.0
    try:
        parsed = Decimal(raw)
    except Exception:
        return float(raw)
    if parsed == 0:
        return 0.0
    sign, digits, exp = parsed.as_tuple()
    digits = list(digits)
    if len(digits) > 15:
        extra = len(digits) - 15
        digits = digits[:15]
        exp += extra
    truncated = Decimal((sign, tuple(digits or (0,)), exp))
    return float(truncated)


def round_significant(value: float, sig: int = 15) -> float:
    """Round a float to `sig` significant decimal digits, Google Sheets style."""
    if not math.isfinite(value):
        return value
    if value == 0:
        return 0.0
    number = Decimal.from_float(float(value))
    if number == 0:
        return 0.0
    magnitude = abs(number)
    quant = Decimal(1).scaleb(magnitude.adjusted() - (sig - 1))
    rounded = magnitude.quantize(quant, rounding=ROUND_HALF_UP)
    if number < 0:
        rounded = -rounded
    return float(rounded)


def decimal_significant(value: float, sig: int = 15) -> Decimal:
    if not math.isfinite(value) or value == 0:
        return Decimal(0)
    number = Decimal.from_float(float(value))
    if number == 0:
        return Decimal(0)
    magnitude = abs(number)
    quant = Decimal(1).scaleb(magnitude.adjusted() - (sig - 1))
    rounded = magnitude.quantize(quant, rounding=ROUND_HALF_UP)
    if number < 0:
        rounded = -rounded
    return rounded


def parse_number_text(text: str):
    original = (text or "").strip()
    if original == "":
        return 0.0
    iso = parse_iso_date_serial(original)
    if iso is not None:
        return iso
    if looks_like_other_date(original):
        return Unsupported("date_text_format")
    raw = original
    pct = raw.endswith("%")
    if pct:
        raw = raw[:-1].strip()
    if raw == "":
        return ExcelError("#VALUE!")
    if re.fullmatch(r"[+-]?\d{1,3}(,\d{3})+(\.\d+)?([eE][+-]?\d+)?", raw):
        raw = raw.replace(",", "")
    try:
        number = float(raw)
    except ValueError:
        return ExcelError("#VALUE!")
    if not math.isfinite(number):
        return ExcelError("#NUM!")
    if pct:
        number /= 100.0
    return number


def to_bool(value):
    if isinstance(value, ExcelError) or isinstance(value, Unsupported):
        return value
    if isinstance(value, MissingSheetRef):
        return ExcelError("#REF!")
    if isinstance(value, Array):
        return to_bool(value.top_left())
    if is_blank(value):
        return False
    if is_bool(value):
        return value
    if is_number(value):
        return value != 0
    if is_empty_string(value):
        return False
    if is_text(value):
        return ExcelError("#VALUE!")
    return ExcelError("#VALUE!")


def to_text(value) -> str | ExcelError | Unsupported:
    if isinstance(value, ExcelError) or isinstance(value, Unsupported):
        return value
    if isinstance(value, MissingSheetRef):
        return ExcelError("#REF!")
    if isinstance(value, Array):
        return to_text(value.top_left())
    if is_blank(value):
        return ""
    if is_bool(value):
        return "TRUE" if value else "FALSE"
    if is_number(value):
        return number_to_text(value)
    if is_text(value):
        return value
    return ExcelError("#VALUE!")


def number_to_text(value: float) -> str:
    if not math.isfinite(value) or value == 0 or abs(value) == 0:
        return "0"
    rounded = decimal_significant(float(value), 15)
    if rounded == 0:
        return "0"
    magnitude = abs(rounded)
    if magnitude >= Decimal("1e21"):
        exp = magnitude.adjusted()
        mantissa = magnitude.scaleb(-exp)
        text = format(mantissa, "f").rstrip("0").rstrip(".")
        if text == "":
            text = "0"
        sign = "-" if rounded < 0 else ""
        return f"{sign}{text}E{exp:+d}"
    text = format(rounded, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    if text in {"", "-0", "-0.0", "0.0"}:
        return "0"
    return text


def as_python_number(value: float):
    if abs(value - round(value)) < NEAR_INT and abs(value) < 2**53:
        return int(round(value))
    return value


def flatten_matrix(rows):
    out = []
    for row in rows:
        out.extend(row)
    return out


def type_rank(value) -> int:
    if is_blank(value) or is_number(value):
        return 0
    if is_empty_string(value) or is_text(value):
        return 1
    if is_bool(value):
        return 2
    return 3


def numbers_equal(a: float, b: float) -> bool:
    if is_near_int(a) and is_near_int(b):
        return int(round(a)) == int(round(b))
    return abs(a - b) <= REL_EPS * max(1.0, abs(a), abs(b))


def is_near_int(value: float) -> bool:
    return abs(value - round(value)) < NEAR_INT


def compare_values(left, right) -> int | ExcelError | Unsupported:
    """Return -1, 0, 1 like Excel comparison, or an error."""
    err = first_error(left, right)
    if err is not None:
        return err
    if isinstance(left, Array):
        left = left.top_left()
    if isinstance(right, Array):
        right = right.top_left()
    left_c, right_c = _prep_compare(left, right)
    err = first_error(left_c, right_c)
    if err is not None:
        return err
    rank_l = type_rank(left_c)
    rank_r = type_rank(right_c)
    if rank_l != rank_r:
        return -1 if rank_l < rank_r else 1
    if is_bool(left_c) and is_bool(right_c):
        if left_c == right_c:
            return 0
        return -1 if (not left_c and right_c) else 1
    if is_number(left_c) and is_number(right_c):
        if numbers_equal(float(left_c), float(right_c)):
            return 0
        return -1 if float(left_c) < float(right_c) else 1
    ls = "" if is_blank(left_c) else str(left_c)
    rs = "" if is_blank(right_c) else str(right_c)
    folded_l = ls.casefold()
    folded_r = rs.casefold()
    if folded_l == folded_r:
        return 0
    return -1 if folded_l < folded_r else 1


def _prep_compare(left, right):
    if is_blank(left) and is_number(right):
        return 0.0, right
    if is_number(left) and is_blank(right):
        return left, 0.0
    if is_blank(left) and (is_text(right) or is_blank(right)):
        return "", "" if is_blank(right) else right
    if (is_text(left) or is_blank(left)) and is_blank(right):
        return "" if is_blank(left) else left, ""
    if is_blank(left) and is_bool(right):
        return 0.0, right
    if is_bool(left) and is_blank(right):
        return left, 0.0
    return left, right


def equal_values(left, right) -> bool | ExcelError | Unsupported:
    cmp = compare_values(left, right)
    if isinstance(cmp, (ExcelError, Unsupported)):
        return cmp
    return cmp == 0


def trunc_decimal(value: float, digits: int) -> float:
    number = Decimal(repr(float(value)))
    if digits >= 0:
        quant = Decimal("1").scaleb(-digits)
        return float(number.quantize(quant, rounding=ROUND_DOWN))
    factor = Decimal("1").scaleb(-digits)
    return float((number / factor).to_integral_value(rounding=ROUND_DOWN) * factor)


def fidelity_match(computed, cache, cache_kind: str) -> bool:
    if isinstance(computed, Unsupported):
        return False
    if isinstance(computed, MissingSheetRef):
        computed = ExcelError("#REF!")
    if isinstance(computed, Array):
        computed = computed.top_left()
    if is_blank(computed):
        if cache_kind == "number" and is_number(cache) and numbers_equal(float(cache), 0.0):
            return True
        if cache_kind == "string" and cache == "":
            return True
        if is_blank(cache) or cache is None:
            return True
        if cache_kind == "boolean" and cache is False:
            return False
        return False
    if isinstance(computed, ExcelError):
        if cache_kind == "error" and isinstance(cache, ExcelError) and cache.code == computed.code:
            return True
        if cache_kind == "string" and is_text(cache) and cache in CACHE_ERROR_TEXTS and cache == computed.code:
            return True
        return False
    if is_bool(computed):
        return cache_kind == "boolean" and is_bool(cache) and cache is computed
    if is_number(computed):
        if cache_kind != "number" or not is_number(cache):
            return False
        return numbers_equal(float(computed), float(cache))
    if is_text(computed):
        return cache_kind == "string" and is_text(cache) and computed == cache
    return False


def public_shape(value):
    if isinstance(value, Unsupported):
        return {"unsupported": value.reason}
    if isinstance(value, MissingSheetRef):
        return {"error": "#REF!"}
    if isinstance(value, ExcelError):
        return {"error": value.code}
    if isinstance(value, Array):
        return {"array": [[_public_cell(item) for item in row] for row in value.rows]}
    if isinstance(value, Range):
        return {"error": "#VALUE!"}
    return _public_cell(value)


def _public_cell(value):
    if isinstance(value, Unsupported):
        return {"unsupported": value.reason}
    if isinstance(value, ExcelError):
        return {"error": value.code}
    if is_blank(value):
        return None
    if is_number(value):
        return as_python_number(float(value))
    if is_bool(value) or is_text(value):
        return value
    return value


def expect_equal(got, expect) -> bool:
    if isinstance(expect, dict) and "error" in expect:
        return isinstance(got, ExcelError) and got.code == expect["error"]
    if isinstance(expect, dict) and "unsupported" in expect:
        return isinstance(got, Unsupported) and got.reason == expect["unsupported"]
    if isinstance(expect, dict) and "array" in expect:
        if not isinstance(got, Array):
            return False
        got_shape = public_shape(got)["array"]
        return _array_expect_equal(got_shape, expect["array"])
    shaped = public_shape(got)
    if isinstance(shaped, dict):
        return False
    if is_number(expect) and is_number(shaped):
        return numbers_equal(float(expect), float(shaped))
    return shaped == expect


def _array_expect_equal(got, expect) -> bool:
    if len(got) != len(expect):
        return False
    for grow, erow in zip(got, expect):
        if len(grow) != len(erow):
            return False
        for gv, ev in zip(grow, erow):
            if isinstance(ev, dict) or isinstance(gv, dict):
                if gv != ev:
                    return False
            elif is_number(ev) and is_number(gv):
                if not numbers_equal(float(ev), float(gv)):
                    return False
            elif gv != ev:
                return False
    return True
