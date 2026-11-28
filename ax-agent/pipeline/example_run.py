"""A synthetic guild workbook run through ax-agent, for showing how it works (no real data).

Run: product/bin/ax-pipeline example-run [--model local|none] [--out DIR]
Writes the workbook, the run folder and the HTML previews (steps, bundles, distribution policy, operator guide).
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from pipeline import run_pipeline
from pipeline import preview as preview_mod
from pipeline.review import store_review
from product.service.formula.values import a1
from product.service.test_sheet_inventory import write_xlsx

GUILD = "예시길드"
MEMBERS = [f"합성캐릭터{i}" for i in range(1, 7)]
POWER = [120, 340, 210, 90, 500, 260]
DAYS = 8


def sheets() -> list[dict]:
    roster = [{"r": "A1", "t": "str", "v": "캐릭터"}, {"r": "B1", "t": "str", "v": "클래스"}, {"r": "C1", "t": "str", "v": "전투력"}]
    for i, (name, power) in enumerate(zip(MEMBERS, POWER), start=2):
        roster += [{"r": f"A{i}", "t": "str", "v": name}, {"r": f"B{i}", "t": "str", "v": "전사"}, {"r": f"C{i}", "v": str(power)}]
    grid = [{"r": "A1", "t": "str", "v": "이름"}] + [{"r": f"{a1(c, 1)}", "t": "str", "v": f"1/{c - 1}일 보탐"} for c in range(2, DAYS + 2)]
    attend = []
    for i, name in enumerate(MEMBERS, start=2):
        grid.append({"r": f"A{i}", "t": "str", "v": name})
        marks = 0
        for c in range(2, DAYS + 2):
            on = (i * 3 + c) % 3 != 0
            marks += on
            grid.append({"r": a1(c, i), "t": "b", "v": "1" if on else "0"})
        attend.append(marks)
    last = a1(DAYS + 1, 2)
    grid += [{"r": f"{a1(DAYS + 2, 1)}", "t": "str", "v": "참여 횟수"}]
    for i in range(2, len(MEMBERS) + 2):
        grid.append({"r": a1(DAYS + 2, i), "f": f"COUNTIF(B{i}:{a1(DAYS + 1, i)},TRUE)", "v": str(attend[i - 2])})
    weights = [
        {"r": "A1", "t": "str", "v": "분배 비율 설정"},
        {"r": "A2", "t": "str", "v": "전투력 비율"}, {"r": "B2", "v": "0.5"},
        {"r": "A3", "t": "str", "v": "참여 비율"}, {"r": "B3", "v": "0.5"},
        {"r": "A5", "t": "str", "v": "안내: 전투력 60 / 참여 40"},
    ]
    budget = 100000
    split = [{"r": "A1", "t": "str", "v": "이름"}, {"r": "B1", "t": "str", "v": "전투력"}, {"r": "C1", "t": "str", "v": "참여"}, {"r": "D1", "t": "str", "v": "분배 다이아"},
             {"r": "E1", "t": "str", "v": "지급 다이아"}, {"r": "F1", "t": "str", "v": "나눌 다이아"}, {"r": "F2", "v": str(budget)}]
    tp, ta = sum(POWER), sum(attend)
    for i, (name, power, att) in enumerate(zip(MEMBERS, POWER, attend), start=2):
        share = int(budget * (0.5 * power / tp + 0.5 * att / ta))
        split += [{"r": f"A{i}", "t": "str", "v": name}, {"r": f"B{i}", "v": str(power)}, {"r": f"C{i}", "v": str(att)},
                  {"r": f"D{i}", "f": f"ROUNDDOWN($F$2*('분배 비율 설정'!$B$2*B{i}/SUM($B$2:$B$7)+'분배 비율 설정'!$B$3*C{i}/SUM($C$2:$C$7)),0)", "v": str(share)},
                  {"r": f"E{i}", "f": f"ROUNDDOWN(D{i}*0.9,0)", "v": str(int(share * 0.9))}]
    sales = []
    for day in ("1월 3일", "1월 5일"):
        rows = [{"r": "A1", "t": "str", "v": "아이템명"}, {"r": "B1", "t": "str", "v": "획득자"}, {"r": "C1", "t": "str", "v": "구매자"}, {"r": "D1", "t": "str", "v": "나눌 비용"}]
        for i in range(2, 6):
            rows += [{"r": f"A{i}", "t": "str", "v": f"합성아이템{i}"}, {"r": f"B{i}", "t": "str", "v": MEMBERS[i % 6]}, {"r": f"C{i}", "t": "str", "v": MEMBERS[(i + 2) % 6]}, {"r": f"D{i}", "v": str(i * 1000)}]
        sales.append({"name": f"보탐 판매 기록 {day}", "cells": rows})
    ledger = [{"r": "A1", "t": "str", "v": "입금"}, {"r": "B1", "t": "str", "v": "출금"}]
    for i in range(2, 6):
        ledger += [{"r": f"A{i}", "v": str(i * 500)}, {"r": f"B{i}", "v": str(i * 100)}]
    ledger += [{"r": "C1", "t": "str", "v": "잔액"}, {"r": "C2", "f": "SUM(A2:A5)-SUM(B2:B5)", "v": str(sum(i * 500 for i in range(2, 6)) - sum(i * 100 for i in range(2, 6)))}]
    memo = [{"r": "A1", "t": "str", "v": "길드 공지: 보탐은 밤 10시"}]
    return [
        {"name": "길드원 명단", "cells": roster}, {"name": "보스 참여", "cells": grid}, {"name": "분배 비율 설정", "cells": weights},
        {"name": "분배 계산", "cells": split}, *sales, {"name": "은행 입출금", "cells": ledger}, {"name": "공지 메모", "cells": memo},
    ]


def build(out: Path | None = None, model: str = "none", profile: str = "") -> Path:
    out = Path(out) if out else Path(tempfile.mkdtemp(prefix="ax-example-"))
    out.mkdir(parents=True, exist_ok=True)
    xlsx = out / "예시길드.xlsx"
    write_xlsx(xlsx, sheets())
    result = run_pipeline(
        {
            "guild": GUILD, "game": "zeus", "workbook_ref": str(xlsx), "model": model, "model_profile": profile,
            "work_dir": str(out / "work"), "model_cache_dir": str(out / "cache"), "review_store": str(out / "reviews"),
        }
    )
    if model == "none" and result.get("status") == "needs_review" and result.get("packet_hash"):
        # Without a model nothing answers the unresolved items. A fixed synthetic review stands in for the review
        # model (money items stay in the bank, the rest is original view) so the run can confirm and write its
        # distribution policy, the way the example guide's fixed review does.
        packet = json.loads((out / "work" / GUILD / "packets" / GUILD / f"{result['packet_hash']}.json").read_text(encoding="utf-8"))
        changes = []
        for item in packet["items"]:
            if item["decision"] != "unresolved":
                continue
            if item.get("money_chain") or item.get("money_candidate"):
                change = {"decision": "keep", "slot": "bank.settlements", "feature": None, "part": None}
            else:
                change = {"decision": "keep", "slot": "guild.source", "feature": None, "part": None}
            change.update({"id": item["id"], "reason": "synthetic_review", "evidence": "synthetic"})
            changes.append(change)
        store_review(out / "reviews", {"packet_hash": result["packet_hash"], "reviewer": "agent-review", "changes": changes})
        result = run_pipeline(
            {
                "guild": GUILD, "game": "zeus", "workbook_ref": str(xlsx), "model": model, "model_profile": profile,
                "work_dir": str(out / "work"), "model_cache_dir": str(out / "cache"), "review_store": str(out / "reviews"),
            }
        )
    run_dir = out / "work" / GUILD / "runs" / result["run_id"]
    preview_mod.build(run_dir)
    return run_dir
