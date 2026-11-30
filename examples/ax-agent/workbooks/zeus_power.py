"""Synthetic g-zeus-shaped workbook with an equipment-score column (H1, 2026-11-30). Synthetic names and values only.

The guild workbook keeps each member's equipment score (장비 점수) on the member tab, and that number is the
member's combat power. This writes a small book with the same shape for local runs and tester walkthroughs:

- `길드원` (roster): 닉네임 · 직업 · 장비 점수, one row per synthetic character of the g-zeus seed
- `보스참여` (attendance): 닉네임 · two synthetic bosses (1 = present)
- `분배` (distribution): 닉네임 · 참여 횟수 (formula over 보스참여) · 분배금 (formula over a synthetic pot)

Nothing here comes from a real guild. Commit this generator, never its output (an .xlsx is a binary and stays local).

    python3 examples/ax-agent/workbooks/zeus_power.py --out var/qa/synthetic-zeus-power.xlsx
    python3 examples/ax-agent/workbooks/zeus_power.py --out /tmp/x.xlsx --blank synthetic-zeus-echo --header 전투력
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from product.service.test_sheet_inventory import write_xlsx  # noqa: E402  (the repo's dependency-free xlsx writer)

# The g-zeus seed characters (product/db/v07/003_seed_synthetic.sql; echo was added on the hosted g-zeus by a roster
# save) and synthetic equipment scores. The scores are chosen so a 60/40 split is easy to check by hand.
MEMBERS = (
    ("synthetic-zeus-alpha", "합성직업A", 1000),
    ("synthetic-zeus-bravo", "합성직업B", 3000),
    ("synthetic-zeus-charlie", "합성직업C", 6000),
    ("synthetic-zeus-echo", "합성직업A", 2000),
)
POWER_HEADER = "장비 점수"
POT = 1000  # synthetic 분배 pot on the distribution tab


def sheets(*, header: str = POWER_HEADER, blank: tuple[str, ...] = (), members=MEMBERS) -> list[dict]:
    n = len(members)
    last = n + 1
    roster = [
        {"r": "A1", "t": "str", "v": "닉네임"},
        {"r": "B1", "t": "str", "v": "직업"},
        {"r": "C1", "t": "str", "v": header},
    ]
    attend = [
        {"r": "A1", "t": "str", "v": "닉네임"},
        {"r": "B1", "t": "str", "v": "합성보스1"},
        {"r": "C1", "t": "str", "v": "합성보스2"},
    ]
    split = [
        {"r": "A1", "t": "str", "v": "닉네임"},
        {"r": "B1", "t": "str", "v": "참여 횟수"},
        {"r": "C1", "t": "str", "v": "분배금"},
        {"r": "E1", "t": "str", "v": "분배 총액"},
        {"r": "F1", "v": str(POT)},
    ]
    counts = []
    for row, (name, job, score) in enumerate(members, start=2):
        roster += [{"r": f"A{row}", "t": "str", "v": name}, {"r": f"B{row}", "t": "str", "v": job}]
        if name not in blank:
            roster.append({"r": f"C{row}", "v": str(score)})
        first, second = 1, (1 if row % 2 == 0 else 0)
        counts.append(first + second)
        attend += [{"r": f"A{row}", "t": "str", "v": name}, {"r": f"B{row}", "v": str(first)}, {"r": f"C{row}", "v": str(second)}]
    total = sum(counts)
    for row, (name, _job, _score) in enumerate(members, start=2):
        count = counts[row - 2]
        share = (POT * count) // total
        split += [
            {"r": f"A{row}", "t": "str", "v": name},
            {"r": f"B{row}", "f": f"SUM(보스참여!B{row}:C{row})", "v": str(count)},
            {"r": f"C{row}", "f": f"ROUNDDOWN($F$1*B{row}/SUM($B$2:$B${last}),0)", "v": str(share)},
        ]
    return [
        {"name": "길드원", "cells": roster},
        {"name": "보스참여", "cells": attend},
        {"name": "분배", "cells": split},
    ]


def write(path: Path, **kw) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    write_xlsx(path, sheets(**kw))
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", required=True, help="where to write the .xlsx (keep it out of git, e.g. under var/)")
    parser.add_argument("--header", default=POWER_HEADER, help="header text of the power column (default 장비 점수)")
    parser.add_argument("--blank", action="append", default=[], help="leave this character's score cell empty")
    args = parser.parse_args(argv)
    out = write(Path(args.out), header=args.header, blank=tuple(args.blank))
    print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
