"""Synthetic workbooks shaped like the two real sheets where the power column was chosen wrong (2026-12-01).

Structure only, synthetic names and values. Nothing here comes from a real guild; commit this generator, never its
output (an .xlsx stays local).

- `zeus_weekly`: a decoy ranking tab (`전투력 TOP 5`, its name column holds a handful of guild names repeated, plus an
  item name and a warehouse label), a status tab with plain headers that are not a member's power (`전투력 미확인`,
  `참여점수 TOP`, `클래스별 전투력 현황`), a roster tab without power, and a weekly distribution tab:
  `G = $E$4*J/SUM(J) + $H$4*C/SUM(C)`, `J = 2^((B-100000)/$K$4)`, `I = ROUNDDOWN($B$4*$H$4*C/SUM(C),0)`, where E4 is
  labelled `전투력 비중` and H4 `참여 비중`. The raw power is column B (J is derived from it), C is participation.
- `hit2_spec`: no distribution formula (SUM families only); the only power-like header is `스펙(공명방)`.
- `hit2_parties` (2026-12-01, the real Hit2 layout as a supervisor's structure-only description gave it): a 38 x 15 tab
  whose header row 5 holds four side-by-side parties (공명방), each a name column and a `스펙(공명방)` column (D, G, K, N),
  the 스펙 cells empty; a decoy records tab (a boss log with repeating names and numbers, no power word) and a sales tab
  with a SUM. `hit2_parties_filled` is the same with every 스펙 cell typed. `--name-header` changes the parties' name
  header (a word no rule knows makes the name column an inferred one).

    python3 examples/ax-agent/workbooks/power_shapes.py zeus --out var/qa/synthetic-zeus-weekly.xlsx
    python3 examples/ax-agent/workbooks/power_shapes.py hit2 --out var/qa/synthetic-hit2-spec.xlsx
    python3 examples/ax-agent/workbooks/power_shapes.py hit2-parties --out var/qa/synthetic-hit2-parties.xlsx
    python3 examples/ax-agent/workbooks/power_shapes.py hit2-parties-filled --out var/qa/synthetic-hit2-parties-filled.xlsx
"""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from product.service.test_sheet_inventory import write_xlsx  # noqa: E402  (the repo's dependency-free xlsx writer)

# (name, raw power or None, participation or None). One member has no power typed yet but took part; one has neither.
ZEUS_MEMBERS = (
    ("synthetic-week-alpha", 120000, 3),
    ("synthetic-week-bravo", 135000, 5),
    ("synthetic-week-charlie", 150000, 2),
    ("synthetic-week-delta", 110000, 4),
    ("synthetic-week-echo", None, 1),
    ("synthetic-week-foxtrot", 128000, 0),
)
ZEUS_EMPTY_ROWS = 2  # formula rows below the last member (the real sheet fills its formulas past the members)
ZEUS_FIRST = 11
ZEUS_POT = 100000
ZEUS_W_POWER = 0.6
ZEUS_W_PART = 0.4
ZEUS_SCALE = 50000
DECOY_GUILDS = ("합성길드-가", "합성길드-나", "합성길드-다", "합성길드-라")
DECOY_ROWS = 40
DECOY_ITEM = "합성아이템-검"
DECOY_STORE = "합성창고"
WEEKLY_TAB = "합성 1주차"
DECOY_TAB = "합성 전투력 랭킹"

HIT2_MEMBERS = (
    ("synthetic-spec-alpha", 410),
    ("synthetic-spec-bravo", 520),
    ("synthetic-spec-charlie", 630),
    ("synthetic-spec-delta", 480),
)
HIT2_HEADER = "스펙(공명방)"
HIT2_TAB = "합성 공명방"


def _s(ref: str, text: str) -> dict:
    return {"r": ref, "t": "str", "v": text}


def _n(ref: str, value) -> dict:
    return {"r": ref, "v": repr(value) if isinstance(value, float) else str(value)}


def _f(ref: str, formula: str, value) -> dict:
    return {"r": ref, "f": formula, "v": repr(float(value)) if isinstance(value, float) else str(value)}


def zeus_weekly(members=ZEUS_MEMBERS) -> list[dict]:
    first = ZEUS_FIRST
    last = first + len(members) + ZEUS_EMPTY_ROWS - 1
    rows = list(members) + [("", None, None)] * ZEUS_EMPTY_ROWS
    powers = [p or 0 for _n_, p, _c in rows]
    parts = [c or 0 for _n_, _p, c in rows]
    js = [2 ** ((p - 100000) / ZEUS_SCALE) for p in powers]
    sum_j, sum_c = sum(js), sum(parts)
    weekly = [
        _s("A1", "합성 주간 분배"),
        _s("A4", "분배 총액"), _n("B4", ZEUS_POT),
        _s("D4", "전투력 비중"), _n("E4", ZEUS_W_POWER),
        _s("G4", "참여 비중"), _n("H4", ZEUS_W_PART),
        _s("J4", "전투력 계수"), _n("K4", ZEUS_SCALE),
        _s("A10", "닉네임"), _s("B10", "전투력"), _s("C10", "참여"),
        _s("G10", "분배 비율"), _s("I10", "참여 분배"), _s("J10", "전투력 점수"),
    ]
    for offset, (name, power, part) in enumerate(rows):
        r = first + offset
        if name:
            weekly.append(_s(f"A{r}", name))
        if power is not None:
            weekly.append(_n(f"B{r}", power))
        if part is not None:
            weekly.append(_n(f"C{r}", part))
        g = ZEUS_W_POWER * js[offset] / sum_j + ZEUS_W_PART * parts[offset] / sum_c
        weekly += [
            _f(f"G{r}", f"$E$4*J{r}/SUM($J${first}:$J${last})+$H$4*C{r}/SUM($C${first}:$C${last})", g),
            _f(f"I{r}", f"ROUNDDOWN($B$4*$H$4*C{r}/SUM($C${first}:$C${last}),0)", math.floor(ZEUS_POT * ZEUS_W_PART * parts[offset] / sum_c)),
            _f(f"J{r}", f"2^((B{r}-100000)/$K$4)", js[offset]),
        ]
    # The decoy: a ranking whose name-labelled column holds guild names (and an item, and a warehouse label).
    decoy = [_s("A1", "캐릭터"), _s("B1", "전투력 TOP 5"), _s("C1", "주차")]
    labels = [DECOY_GUILDS[i % len(DECOY_GUILDS)] for i in range(DECOY_ROWS)] + [DECOY_ITEM, DECOY_STORE]
    for offset, label in enumerate(labels):
        r = 2 + offset
        decoy += [_s(f"A{r}", label), _n(f"B{r}", 200000 - offset * 100), _n(f"C{r}", 1 + offset // 5)]
    status = [
        _s("A1", "클래스별 전투력 현황"),
        _s("A3", "닉네임"), _s("B3", "전투력 미확인"), _s("C3", "참여점수 TOP"),
    ]
    for offset, (name, _power, part) in enumerate(members):
        status += [_s(f"A{4 + offset}", name), _n(f"B{4 + offset}", 1 if _power is None else 0), _n(f"C{4 + offset}", part or 0)]
    roster = [_s("A1", "닉네임"), _s("B1", "직업")]
    for offset, (name, _power, _part) in enumerate(members):
        roster += [_s(f"A{2 + offset}", name), _s(f"B{2 + offset}", "합성직업")]
    return [
        {"name": DECOY_TAB, "cells": decoy},
        {"name": "합성 현황", "cells": status},
        {"name": "합성 길드원", "cells": roster},
        {"name": WEEKLY_TAB, "cells": weekly},
    ]


def hit2_spec(members=HIT2_MEMBERS, header: str = HIT2_HEADER) -> list[dict]:
    spec = [_s("A1", "합성 공명방 정리"), _s("A2", "번호"), _s("B2", "캐릭터명"), _s("C2", "직업"), _s("D2", header)]
    for offset, (name, value) in enumerate(members):
        r = 3 + offset
        spec += [_n(f"A{r}", offset + 1), _s(f"B{r}", name), _s(f"C{r}", "합성직업"), _n(f"D{r}", value)]
    sales = [_s("A1", "품목"), _s("B1", "판매가")]
    prices = (100, 250, 175)
    for offset, price in enumerate(prices):
        sales += [_s(f"A{2 + offset}", f"합성품목{offset + 1}"), _n(f"B{2 + offset}", price)]
    sales += [_s(f"A{2 + len(prices)}", "합계"), _f(f"B{2 + len(prices)}", f"SUM(B2:B{1 + len(prices)})", sum(prices))]
    return [{"name": "합성 판매", "cells": sales}, {"name": HIT2_TAB, "cells": spec}]


PARTY_TAB = "합성 공명방 편성"
PARTY_HEADER_ROW = 5
PARTY_FIRST = 6
PARTY_LAST_ROW = 38
PARTY_NAME_HEADER = "캐릭터명"
# (name column, 스펙 column) per party, left to right: C/D, F/G, J/K, M/N (a 번호 column before party 1 and 3, a gap
# column E/H/L, a 비고 column O), 15 columns in all.
PARTY_COLUMNS = (("C", "D"), ("F", "G"), ("J", "K"), ("M", "N"))
PARTY_SIZES = (8, 8, 7, 6)  # the parties are not all full
RECORDS_TAB = "합성 보스 기록"


def party_members() -> list[list[tuple[str, int]]]:
    """Synthetic members per party: (name, 스펙)."""
    out = []
    for party, size in enumerate(PARTY_SIZES, start=1):
        out.append([(f"synthetic-party{party}-{chr(ord('a') + i)}", 300 + 37 * party + 11 * i) for i in range(size)])
    return out


def hit2_parties(filled: bool = False, name_header: str = PARTY_NAME_HEADER, header: str = HIT2_HEADER) -> list[dict]:
    parties = party_members()
    tab = [_s("A1", "합성 공명방 편성표"), _s("O1", "합성 메모")]
    for party, (name_col, spec_col) in enumerate(PARTY_COLUMNS, start=1):
        tab += [_s(f"{name_col}3", f"{party}공명방"), _s(f"{name_col}{PARTY_HEADER_ROW}", name_header),
                _s(f"{spec_col}{PARTY_HEADER_ROW}", header)]
    tab += [_s(f"B{PARTY_HEADER_ROW}", "번호"), _s(f"I{PARTY_HEADER_ROW}", "번호"), _s(f"O{PARTY_HEADER_ROW}", "비고")]
    for party, ((name_col, spec_col), members) in enumerate(zip(PARTY_COLUMNS, parties), start=1):
        for offset, (name, spec) in enumerate(members):
            r = PARTY_FIRST + offset
            tab.append(_s(f"{name_col}{r}", name))
            if filled:
                tab.append(_n(f"{spec_col}{r}", spec))
            if party in (1, 3):
                tab.append(_n(f"{'B' if party == 1 else 'I'}{r}", offset + 1))
    tab.append(_s(f"O{PARTY_LAST_ROW}", "합성 끝"))  # the tab runs to row 38 like the real one
    # The decoy: a boss log. A name-labelled column whose names repeat (one row per member per boss), numbers beside it,
    # no power word anywhere.
    records = [_s("A1", "날짜"), _s("B1", "보스"), _s("C1", "닉네임"), _s("D1", "참여점수")]
    everyone = [name for members in parties for name, _spec in members]
    for offset in range(24):
        r = 2 + offset
        records += [_s(f"A{r}", f"합성-{1 + offset // 8}일"), _s(f"B{r}", f"합성보스{1 + offset % 3}"),
                    _s(f"C{r}", everyone[offset % 6]), _n(f"D{r}", 1 + offset % 4)]
    sales = [_s("A1", "품목"), _s("B1", "판매가")]
    prices = (100, 250, 175)
    for offset, price in enumerate(prices):
        sales += [_s(f"A{2 + offset}", f"합성품목{offset + 1}"), _n(f"B{2 + offset}", price)]
    sales += [_s(f"A{2 + len(prices)}", "합계"), _f(f"B{2 + len(prices)}", f"SUM(B2:B{1 + len(prices)})", sum(prices))]
    return [{"name": RECORDS_TAB, "cells": records}, {"name": "합성 판매", "cells": sales}, {"name": PARTY_TAB, "cells": tab}]


SHAPES = {
    "zeus": zeus_weekly,
    "hit2": hit2_spec,
    "hit2-parties": hit2_parties,
    "hit2-parties-filled": lambda: hit2_parties(filled=True),
}


def write(path: Path, shape: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    write_xlsx(path, SHAPES[shape]())
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("shape", choices=sorted(SHAPES))
    parser.add_argument("--out", required=True, help="where to write the .xlsx (keep it out of git, e.g. under var/)")
    args = parser.parse_args(argv)
    print(write(Path(args.out), args.shape))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
