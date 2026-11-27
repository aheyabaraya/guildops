"""Synthetic workbooks in layouts the three example guilds do not use (A5). Synthetic values only.

Each case gives sheets for product.service.test_sheet_inventory.write_xlsx-style writing and what the graph
must do with it. `PRIVATE` stands in for member names and must never appear in any output.
"""

from __future__ import annotations

PRIVATE = "SYNTH_PRIVATE_합성이름"


def _names(n: int) -> list[str]:
    return [f"{PRIVATE}{i}" for i in range(1, n + 1)]


def header_offset() -> list[dict]:
    """Title rows above the table; header on row 5; totals row with SUM."""
    cells = [
        {"r": "A1", "t": "str", "v": "길드 보스 정산"},
        {"r": "A2", "t": "str", "v": "메모"},
        {"r": "A5", "t": "str", "v": "이름"},
        {"r": "B5", "t": "str", "v": "참여"},
        {"r": "C5", "t": "str", "v": "분배"},
    ]
    for i, name in enumerate(_names(3), start=6):
        cells += [{"r": f"A{i}", "t": "str", "v": name}, {"r": f"B{i}", "v": str(i - 4)}, {"r": f"C{i}", "f": f"B{i}*10", "v": str((i - 4) * 10)}]
    cells += [{"r": "C9", "f": "SUM(C6:C8)", "v": "90"}]
    return [{"name": "보스 정산", "cells": cells}]


def merged_header() -> list[dict]:
    cells = [
        {"r": "A1", "t": "str", "v": "분배 다이아"},
        {"r": "A2", "t": "str", "v": "이름"},
        {"r": "B2", "t": "str", "v": "보스"},
        {"r": "C2", "t": "str", "v": "합계"},
    ]
    for i, name in enumerate(_names(2), start=3):
        cells += [{"r": f"A{i}", "t": "str", "v": name}, {"r": f"B{i}", "v": "5"}, {"r": f"C{i}", "f": f"B{i}*2", "v": "10"}]
    return [{"name": "분배", "cells": cells, "merges": ["A1:C1"]}]


def pivot_summary() -> list[dict]:
    raw = [{"r": "A1", "t": "str", "v": "아이템"}, {"r": "B1", "t": "str", "v": "가격"}]
    rows = [("영웅", 100), ("전설", 300), ("영웅", 50)]
    for i, (grade, price) in enumerate(rows, start=2):
        raw += [{"r": f"A{i}", "t": "str", "v": grade}, {"r": f"B{i}", "v": str(price)}]
    summary = [
        {"r": "A1", "t": "str", "v": "등급"},
        {"r": "B1", "t": "str", "v": "합계"},
        {"r": "A2", "t": "str", "v": "영웅"},
        {"r": "A3", "t": "str", "v": "전설"},
        {"r": "B2", "f": "SUMIF(아이템!$A$2:$A$4,A2,아이템!$B$2:$B$4)", "v": "150"},
        {"r": "B3", "f": "SUMIF(아이템!$A$2:$A$4,A3,아이템!$B$2:$B$4)", "v": "300"},
    ]
    return [{"name": "아이템", "cells": raw}, {"name": "현황", "cells": summary}]


def multi_table() -> list[dict]:
    cells = [
        {"r": "A1", "t": "str", "v": "입금"}, {"r": "A2", "v": "10"}, {"r": "A3", "v": "20"}, {"r": "A4", "f": "SUM(A2:A3)", "v": "30"},
        {"r": "E1", "t": "str", "v": "지급"}, {"r": "E2", "v": "5"}, {"r": "E3", "v": "7"}, {"r": "E4", "f": "SUM(E2:E3)", "v": "12"},
        {"r": "G4", "f": "A4-E4", "v": "18"},
    ]
    return [{"name": "은행", "cells": cells}]


def horizontal() -> list[dict]:
    cells = [{"r": "A1", "t": "str", "v": "이름"}, {"r": "B1", "t": "str", "v": "3월1일"}, {"r": "C1", "t": "str", "v": "3월8일"}, {"r": "D1", "t": "str", "v": "합계"}]
    for i, name in enumerate(_names(3), start=2):
        cells += [{"r": f"A{i}", "t": "str", "v": name}, {"r": f"B{i}", "v": "1"}, {"r": f"C{i}", "v": "0"}, {"r": f"D{i}", "f": f"SUM(B{i}:C{i})", "v": "1"}]
    return [{"name": "출석", "cells": cells}]


def date_tabs() -> list[dict]:
    sheets = []
    for day in ("3월1일", "3월8일", "3월15일"):
        sheets.append({"name": day, "cells": [{"r": "A1", "t": "str", "v": "보스"}, {"r": "B1", "t": "str", "v": "분배"}, {"r": "B2", "v": "10"}]})
    total = "+".join(f"'{day}'!B2" for day in ("3월1일", "3월8일", "3월15일"))
    sheets.append({"name": "합계", "cells": [{"r": "A1", "t": "str", "v": "합계"}, {"r": "B2", "f": total, "v": "30"}]})
    return sheets


def external_function() -> list[dict]:
    """A value read from outside the sheet feeds the distribution: frozen at its upload value (D91)."""
    return [
        {"name": "시세", "cells": [{"r": "A1", "t": "str", "v": "가격"}, {"r": "B1", "f": "GOOGLEFINANCE(A1)", "v": "1"}]},
        {"name": "분배", "cells": [{"r": "A1", "t": "str", "v": "분배"}, {"r": "B1", "f": "시세!B1*2", "v": "2"}]},
    ]


def unsupported_function() -> list[dict]:
    """A function the engine does not compute, inside the distribution itself: never confirmed."""
    return [
        {
            "name": "분배",
            "cells": [
                {"r": "A1", "t": "str", "v": "분배"},
                {"r": "A2", "v": "3"},
                {"r": "A3", "v": "5"},
                {"r": "B2", "f": "MEDIAN(A2:A3)", "v": "4"},
                {"r": "C2", "f": "B2*2", "v": "8"},
            ],
        }
    ]


def missing_tab() -> list[dict]:
    return [{"name": "분배", "cells": [{"r": "A1", "t": "str", "v": "분배"}, {"r": "B1", "f": "'없는탭'!A1*2", "t": "e", "v": "#REF!"}]}]


def wrong_cache() -> list[dict]:
    return [{"name": "분배", "cells": [{"r": "A1", "t": "str", "v": "분배"}, {"r": "A2", "v": "3"}, {"r": "B2", "f": "A2*2", "v": "7"}]}]


def text_only() -> list[dict]:
    return [{"name": "규칙", "cells": [{"r": "A1", "t": "str", "v": "길드 규칙"}, {"r": "A2", "t": "str", "v": PRIVATE}]}]


def hidden_tab() -> list[dict]:
    return [
        {"name": "작업", "state": "hidden", "cells": [{"r": "A1", "v": "1"}, {"r": "B1", "f": "A1+1", "v": "2"}]},
        {"name": "분배", "cells": [{"r": "A1", "t": "str", "v": "분배"}, {"r": "B1", "f": "작업!B1*3", "v": "6"}]},
    ]


def english_layout() -> list[dict]:
    cells = [{"r": "A1", "t": "str", "v": "Name"}, {"r": "B1", "t": "str", "v": "Share"}, {"r": "C1", "t": "str", "v": "Payout"}]
    for i, name in enumerate(_names(2), start=2):
        cells += [{"r": f"A{i}", "t": "str", "v": name}, {"r": f"B{i}", "v": "0.5"}, {"r": f"C{i}", "f": f"B{i}*1000", "v": "500"}]
    return [{"name": "Payout Sheet", "cells": cells}]


# name -> (builder, must_have_issue_kinds, must_not_confirm)
CASES = {
    "header_offset": (header_offset, (), False),
    "merged_header": (merged_header, (), False),
    "pivot_summary": (pivot_summary, (), False),
    "multi_table": (multi_table, (), False),
    "horizontal": (horizontal, (), False),
    "date_tabs": (date_tabs, (), False),
    "external_function": (external_function, ("external_value",), False),
    "unsupported_function": (unsupported_function, ("rejected_function", "view_only_tab"), True),
    "missing_tab": (missing_tab, ("missing_tab_ref",), False),
    "wrong_cache": (wrong_cache, ("wrong_cell", "view_only_tab"), True),
    "text_only": (text_only, (), False),
    "hidden_tab": (hidden_tab, (), False),
    "english_layout": (english_layout, (), False),
}
