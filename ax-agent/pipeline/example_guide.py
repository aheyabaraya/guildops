"""Build the repository example of the operator guide from a synthetic workbook (no real data).

Run: product/bin/ax-pipeline example-guide  -> goals/streams/A-operator-guide-example.html
The agent review here is a fixed synthetic review, standing in for the review model.
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from pipeline import ROOT, run_pipeline
from pipeline.guide import render_html
from pipeline.review import store_review

OUT = ROOT / "goals" / "streams" / "A-operator-guide-example.html"
GUILD = "예시길드"
# The synthetic agent review: what a reviewer would decide for each example tab.
TAB_DECISIONS = {
    "길드원 명단": {"tab": ("keep", "guild.roster", None, None), "input_range": ("keep", "guild.roster", None, None)},
    "보스 참여": {"tab": ("keep", "guild.participation", None, None), "input_range": ("combine", None, "attendance", "input")},
    "분배 계산": {"tab": ("combine", None, "distribution", "result")},
    "판매 입찰": {"tab": ("combine", None, "item_price", "input"), "input_range": ("combine", None, "item_price", "input")},
    "은행 입출금": {"tab": ("combine", None, "bank_ledger", "result"), "input_range": ("combine", None, "bank_ledger", "input"),
                "family": ("combine", None, "bank_ledger", "calc")},
    "공지 메모": {"tab": ("keep", "memo", None, None), "input_range": ("keep", "memo", None, None)},
}


def sheets() -> list[dict]:
    names = [f"합성캐릭터{i}" for i in range(1, 4)]
    roster = [{"r": "A1", "t": "str", "v": "캐릭터"}, {"r": "B1", "t": "str", "v": "클래스"}]
    attend = [{"r": "A1", "t": "str", "v": "이름"}, {"r": "B1", "t": "str", "v": "보스 참여"}]
    split = [{"r": "A1", "t": "str", "v": "이름"}, {"r": "B1", "t": "str", "v": "분배 다이아"}]
    for i, name in enumerate(names, start=2):
        roster += [{"r": f"A{i}", "t": "str", "v": name}, {"r": f"B{i}", "t": "str", "v": "전사"}]
        attend += [{"r": f"A{i}", "t": "str", "v": name}, {"r": f"B{i}", "v": str(i)}]
        split += [{"r": f"A{i}", "t": "str", "v": name}, {"r": f"B{i}", "f": f"'보스 참여'!B{i}*100", "v": str(i * 100)}]
    split += [{"r": "B5", "f": "SUM(B2:B4)", "v": "900"}]
    return [
        {"name": "길드원 명단", "cells": roster},
        {"name": "보스 참여", "cells": attend},
        {"name": "분배 계산", "cells": split},
        {"name": "판매 입찰", "cells": [{"r": "A1", "t": "str", "v": "아이템"}, {"r": "B1", "t": "str", "v": "내판"}, {"r": "A2", "t": "str", "v": "영웅 반지"}, {"r": "B2", "v": "2500"}]},
        {"name": "은행 입출금", "cells": [{"r": "A1", "t": "str", "v": "입금"}, {"r": "A2", "v": "900"}, {"r": "A3", "v": "300"}, {"r": "A4", "f": "SUM(A2:A3)", "v": "1200"}]},
        {"name": "시세", "cells": [{"r": "A1", "t": "str", "v": "시세"}, {"r": "B1", "f": "GOOGLEFINANCE(A1)", "v": "1"}]},
        {"name": "공지 메모", "cells": [{"r": "A1", "t": "str", "v": "공지"}]},
    ]


def build(out: Path = OUT) -> Path:
    from product.service.test_sheet_inventory import write_xlsx  # synthetic writer used by the tests

    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        xlsx = base / "example.xlsx"
        write_xlsx(xlsx, sheets())
        request = {"guild": GUILD, "game": "zeus", "workbook_ref": str(xlsx), "model": "none",
                   "work_dir": str(base / "work"), "model_cache_dir": str(base / "cache"), "review_store": str(base / "reviews")}
        first = run_pipeline(request)
        packet = json.loads((base / "work" / GUILD / "packets" / GUILD / f"{first['packet_hash']}.json").read_text(encoding="utf-8"))
        changes = []
        for item in packet["items"]:
            target = (TAB_DECISIONS.get(item.get("tab") or "") or {}).get(item.get("type"))
            if not target:
                continue
            decision, slot, feature, part = target
            if (item["decision"], item["slot"], item["feature"], item["part"]) == target:
                continue
            changes.append({"id": item["id"], "decision": decision, "slot": slot, "feature": feature, "part": part,
                            "reason": "human_decision", "evidence": "synthetic example"})
        store_review(base / "reviews", {"packet_hash": first["packet_hash"], "reviewer": "agent-review", "changes": changes})
        result = run_pipeline(request)
        guide = json.loads((base / "work" / GUILD / "runs" / result["run_id"] / "operator_guide.json").read_text(encoding="utf-8"))
    note = "합성 예시예요. 실제 길드 이름·캐릭터·금액이 아니에요. 화면 색과 배치는 GuildOps 면(face) 토큰을 따랐어요."
    out.write_text(render_html(guide, standalone=False, example_note=note), encoding="utf-8")
    return out
