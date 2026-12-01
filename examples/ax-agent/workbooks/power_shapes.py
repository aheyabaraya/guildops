"""Synthetic workbooks shaped like the two real sheets where the power column was chosen wrong (2026-12-01).

Structure only, synthetic names and values. Nothing here comes from a real guild; commit this generator, never its
output (an .xlsx stays local).

- `zeus_weekly`: a decoy ranking tab (`전투력 TOP 5`, its name column holds a handful of guild names repeated, plus an
  item name and a warehouse label), a status tab with plain headers that are not a member's power (`전투력 미확인`,
  `참여점수 TOP`, `클래스별 전투력 현황`), a roster tab without power, and a weekly distribution tab:
  `G = $E$4*J/SUM(J) + $H$4*C/SUM(C)`, `J = 2^((B-100000)/$K$4)`, `I = ROUNDDOWN($B$4*$H$4*C/SUM(C),0)`, where E4 is
  labelled `전투력 비중` and H4 `참여 비중`. The raw power is column B (J is derived from it), C is participation.
- `hit2_spec`: no distribution formula (SUM families only); the only power-like header is `스펙(공명방)`.

    python3 examples/ax-agent/workbooks/power_shapes.py zeus --out var/qa/synthetic-zeus-weekly.xlsx
    python3 examples/ax-agent/workbooks/power_shapes.py hit2 --out var/qa/synthetic-hit2-spec.xlsx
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


SHAPES = {"zeus": zeus_weekly, "hit2": hit2_spec}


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
