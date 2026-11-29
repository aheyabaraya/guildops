"""Ratio cases: synthetic guilds shaped like the three real ones, with the engine's answer for each ratio change.

The real sheets keep their ratios in different places: Zeus-style (two weight input cells plus a number written inside a
formula), Hit2-style (no weight cells, three numbers written inside two formula families) and Lordsnine-style (no weight
cells, one or two numbers in each of several weekly settlement tabs, every tab its own). A platform that applies an
approved ratio must reach each of these, not only the first. A fourth shape (lordsnine_total_like) has the number inside
the formula worked out from a sale total: the same tab holds a typed "total" and a typed "distribution" that the sheet
itself explains (`D = T x (1 - cut)`, `number = trunc(D / sum of the scores)`). Its cases also give what a new record
(a sale total and the scores) must come to, checked against the original workbook with the number set by hand. This module builds one synthetic workbook per shape, runs
it through ax-agent (model none, fixed synthetic review), and writes what the sheet gives for each ratio change:

  python3 ax-agent/pipeline/ratio_cases.py --out examples/ax-agent/ratio_cases/ratio_cases.json

The answer for a scenario is the stored result after `policy.apply_adjustment` (the calc store recomputes the cells that
depend on the changed input), and every answer is checked against an independent recompute: the original workbook with
the same number changed in place (or scaled inside its formula), the whole workbook computed again. The two must be equal
before a case is written. Values are synthetic. Nothing here approves or posts an amount.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for extra in (str(ROOT), str(HERE.parent)):
    if extra not in sys.path:
        sys.path.insert(0, extra)

from pipeline import example_run, run_pipeline  # noqa: E402
from pipeline import policy as policy_mod  # noqa: E402
from pipeline.review import store_review  # noqa: E402
from product.service.calc_lift import literal_nodes  # noqa: E402
from product.service.calc_runtime import cmd_verify  # noqa: E402
from product.service.calc_store import connect, current_definition, list_results  # noqa: E402
from product.service.formula.values import a1, parse_a1  # noqa: E402
from product.service.formula.workbook import cell_family_map, decode_value, formula_graph, load_prepared  # noqa: E402
from product.service.sheet_fidelity import compute_workbook  # noqa: E402
from product.service.test_sheet_inventory import write_xlsx  # noqa: E402

VERSION = "1"
ITEMS = ("합성품목1", "합성품목2", "합성품목3")
PRICES = (10, 20, 30)


NAMES = ("합성인물1", "합성인물2", "합성인물3", "합성인물4", "합성인물5")


def _score_tab(name: str, scores: list[int], number: str, typed: tuple[int, int] | None) -> dict:
    """One weekly tab: a name, a score (typed) and the score times a number written inside the formula. With `typed`
    the tab also holds the sale total and the distribution the sheet's author worked the number out from."""
    cells = [{"r": "A1", "t": "str", "v": "이름"}, {"r": "B1", "t": "str", "v": "점수"}, {"r": "C1", "t": "str", "v": "몫"}]
    for row, (person, score) in enumerate(zip(NAMES, scores), start=2):
        cells += [
            {"r": f"A{row}", "t": "str", "v": person}, {"r": f"B{row}", "v": str(score)},
            {"r": f"C{row}", "f": f"B{row}*{number}", "v": repr(score * float(number))},
        ]
    if typed:
        cells += [
            {"r": "E2", "t": "str", "v": "판매 합계"}, {"r": "F2", "v": str(typed[0])},
            {"r": "E3", "t": "str", "v": "분배금"}, {"r": "F3", "v": str(typed[1])},
        ]
    return {"name": name, "cells": cells}


def _price_tab(name: str, formulas: list[str]) -> dict:
    """One settlement tab: an item column, a price column, and one result column per formula (F is the price)."""
    cells = [{"r": "A1", "t": "str", "v": "품목"}, {"r": "B1", "t": "str", "v": "단가"}]
    for offset, formula in enumerate(formulas):
        col = chr(ord("C") + offset)
        cells.append({"r": f"{col}1", "t": "str", "v": f"몫{offset + 1}"})
        for row, price in enumerate(PRICES, start=2):
            value = eval(formula.replace("B{r}", str(price)))  # noqa: S307 (own constants, synthetic)
            cells.append({"r": f"{col}{row}", "f": formula.replace("{r}", str(row)), "v": repr(value)})
    for row, (item, price) in enumerate(zip(ITEMS, PRICES), start=2):
        cells += [{"r": f"A{row}", "t": "str", "v": item}, {"r": f"B{row}", "v": str(price)}]
    return {"name": name, "cells": cells}


def zeus_like() -> list[dict]:
    return example_run.sheets()


def hit2_like() -> list[dict]:
    return [_price_tab("합성분배표", ["B{r}*1.6*0.7", "B{r}*0.5"])]


def lordsnine_like() -> list[dict]:
    return [
        _price_tab("합성분배 1주", ["B{r}*6.3", "B{r}*10.2"]),
        _price_tab("합성분배 2주", ["B{r}*17.42"]),
        _price_tab("합성분배 3주", ["B{r}*14.88"]),
        _price_tab("합성분배 4주", ["B{r}*7.77", "B{r}*24.41"]),
    ]


def lordsnine_total_like() -> list[dict]:
    # totals 1000 and 500, cut 20% in both: 800 / 45 = 17.77.. and 400 / 26 = 15.38.. cut to two and to one decimal; the
    # third week has no typed total, so its number stays a fixed number
    return [
        _score_tab("합성분배 1주", [7, 11, 13, 5, 9], "17.77", (1000, 800)),
        _score_tab("합성분배 2주", [4, 6, 3, 8, 5], "15.3", (500, 400)),
        _score_tab("합성분배 3주", [2, 3, 4, 5, 6], "9.5", None),
        {"name": "합성명단", "cells": [{"r": "A1", "t": "str", "v": "닉네임"}] + [{"r": f"A{row}", "t": "str", "v": person} for row, person in enumerate(NAMES, start=2)]},
    ]


SHAPES = {
    "zeus_like": ("두 가중치 입력 칸(전투력·참여) + 수식 안 숫자 하나", zeus_like),
    "hit2_like": ("가중치 칸 없음, 수식 안 숫자 셋(두 수식 묶음)", hit2_like),
    "lordsnine_like": ("가중치 칸 없음, 주차 탭마다 자기 수식 안 숫자(여섯 개)", lordsnine_like),
    "lordsnine_total_like": ("가중치 칸 없음, 주차 탭마다 점수 × 수식 안 숫자. 두 탭은 같은 탭의 판매 합계·분배 칸으로 그 숫자가 설명되고(하나의 cut), 한 탭은 설명이 없다", lordsnine_total_like),
}


def _build(name: str, sheets: list[dict], out: Path) -> tuple[Path, str, Path]:
    guild = f"synth-{name}"
    out.mkdir(parents=True, exist_ok=True)
    xlsx = out / f"{name}.xlsx"
    write_xlsx(xlsx, sheets)
    request = {
        "guild": guild, "game": "zeus", "workbook_ref": str(xlsx), "model": "none",
        "work_dir": str(out / "work"), "model_cache_dir": str(out / "cache"), "review_store": str(out / "reviews"),
    }
    result = run_pipeline(request)
    if result.get("status") == "needs_review" and result.get("packet_hash"):
        packet = json.loads((out / "work" / guild / "packets" / guild / f"{result['packet_hash']}.json").read_text(encoding="utf-8"))
        changes = []
        for item in packet["items"]:
            if item["decision"] != "unresolved":
                continue
            slot = "bank.settlements" if item.get("money_chain") or item.get("money_candidate") else "guild.source"
            changes.append({"id": item["id"], "decision": "keep", "slot": slot, "feature": None, "part": None, "reason": "synthetic_review", "evidence": "synthetic"})
        store_review(out / "reviews", {"packet_hash": result["packet_hash"], "reviewer": "agent-review", "changes": changes})
        result = run_pipeline(request)
    if result.get("status") != "confirmed":
        raise RuntimeError(f"{name}: {result.get('status')}")
    return out / "work", guild, xlsx


class _Case:
    def __init__(self, name: str, out: Path):
        sheets = SHAPES[name][1]()
        self.name = name
        self.work, self.guild, self.xlsx = _build(name, sheets, out)
        run = sorted((self.work / self.guild / "runs").iterdir(), key=lambda p: p.stat().st_mtime)[-1]
        self.definition = json.loads((run / "calc_definition.json").read_text(encoding="utf-8"))
        conf = json.loads((self.work / self.guild / "confirmed.json").read_text(encoding="utf-8"))
        path = Path(conf["confirmed_binding"])
        self.binding = json.loads((path if path.is_absolute() else ROOT / path).read_text(encoding="utf-8"))
        self.db = self.work / self.guild / "calc.sqlite"
        self.raw, self.prepared = load_prepared(self.xlsx)
        self.fam_of = cell_family_map(self.definition)
        self.tabs = [t["name"] for t in self.definition["tabs"]]
        fams = {
            pid[4:]
            for feature, wanted in (("distribution", None), ("item_price", {"calc", "result", "input"}))
            for part, ids in (self.binding.get("features", {}).get(feature) or {}).items()
            if wanted is None or part in wanted
            for pid in ids
            if str(pid).startswith("fam:")
        }
        graph = formula_graph(self.prepared)[0]
        self.keys = sorted(k for k in graph if self.fam_of.get((k[0], a1(k[1], k[2]))) in fams)

    def policy(self) -> dict:
        return json.loads(policy_mod.current_path(self.work, self.guild).read_text(encoding="utf-8"))

    def stored(self) -> dict:
        conn = connect(self.db)
        try:
            d = int(current_definition(conn, self.guild)["id"])
            return {(r["tab"], int(r["col"]), int(r["row"])): decode_value(r["kind"], r["num"], r["txt"]) for r in list_results(conn, d)}
        finally:
            conn.close()

    def independent(self, edits: dict | None = None, scale: list | None = None, literals: list | None = None) -> dict:
        _raw, prep = load_prepared(self.xlsx)
        by = {t["name"]: t for t in prep}
        for (tab, col, row), value in (edits or {}).items():
            by[tab]["inputs"][(col, row)] = value
            cell = by[tab]["cells"].get(a1(col, row))
            if cell is not None:
                cell["cache"] = value
        for fam, position, factor in scale or []:
            graph = formula_graph(prep)[0]
            for key, (_t, info) in graph.items():
                if self.fam_of.get((key[0], a1(key[1], key[2]))) == fam and info.get("ast") is not None:
                    nodes = literal_nodes(info["ast"])
                    if position <= len(nodes):
                        nodes[position - 1].value = float(nodes[position - 1].value) * factor
        for fam, position, number in literals or []:
            graph = formula_graph(prep)[0]
            for key, (_t, info) in graph.items():
                if self.fam_of.get((key[0], a1(key[1], key[2]))) == fam and info.get("ast") is not None:
                    nodes = literal_nodes(info["ast"])
                    if position <= len(nodes):
                        nodes[position - 1].value = float(number)
        return compute_workbook(prep, self.raw.get("dialect") or "excel", compare_cache=False).get("computed") or {}

    def shares(self, values: dict) -> list[dict]:
        """Every distribution result cell: the row's label, the cell and the value (rounded for a stable fixture)."""
        by = {t["name"]: t for t in self.prepared}
        out = []
        for tab, col, row in self.keys:
            label_cell = by[tab]["cells"].get(a1(1, row)) or {}
            label = label_cell.get("cache") if isinstance(label_cell.get("cache"), str) else ""
            value = values.get((tab, col, row))
            out.append({"tab_index": self.tabs.index(tab) + 1, "cell": a1(col, row), "label": label, "amount": round(float(value), 6)})
        return out

    def same(self, a: dict, b: dict) -> bool:
        return all(abs(float(a[k]) - float(b[k])) <= 1e-9 for k in self.keys)


def _weight_scenarios(case: _Case, weights: list[dict]) -> list[dict]:
    out = []
    default = {w["key"]: w["pct"] for w in weights}
    sets = [default, {"w1": 70.0, "w2": 30.0}, {"w1": 30.0, "w2": 70.0}, {"w1": 100.0, "w2": 0.0}]
    for chosen in sets:
        policy_mod.apply_adjustment(case.work, case.guild, chosen, "ratio-cases")
        stored = case.stored()
        edits = {}
        for w in weights:
            col, row = parse_a1(w["source"]["cell"])
            edits[(case.tabs[w["source"]["tab_index"] - 1], col, row)] = chosen[w["key"]] / 100.0
        if not case.same(stored, case.independent(edits=edits)):
            raise RuntimeError(f"{case.name}: engine and independent recompute differ for {chosen}")
        out.append({"set": chosen, "shares": case.shares(stored)})
    policy_mod.apply_adjustment(case.work, case.guild, default, "ratio-cases")
    return out


def _factor_scenarios(case: _Case, factors: list[dict]) -> list[dict]:
    policy_mod.apply_lift(case.work, case.guild, [f["key"] for f in factors], "ratio-cases", "ratio-approver")
    lifted = [r for r in policy_mod.lifted_of(case.policy()) if not r.get("derived_by")]  # a derived number is not changed by hand
    out = []
    for ratio in lifted:
        chosen = {ratio["key"]: round(ratio["pct"] * 1.5, 6)}
        policy_mod.apply_adjustment(case.work, case.guild, chosen, "ratio-cases")
        stored = case.stored()
        independent = case.independent(scale=[(ratio["source"]["family"], ratio["source"]["position"], 1.5)])
        if not case.same(stored, independent):
            raise RuntimeError(f"{case.name}: engine and independent recompute differ for {ratio['key']}")
        out.append({"set": chosen, "shares": case.shares(stored)})
        policy_mod.apply_adjustment(case.work, case.guild, {ratio["key"]: ratio["pct"]}, "ratio-cases")
    return out


# A new record into a group whose number the sheet explains: (label, sale total, scores, tab position -> the number a person
# works out by hand, 800 / 8 and 800 / 12 cut to that tab's own decimals). Hand numbers, not a formula of ours.
TOTAL_RECORDS = (
    ("divides_exactly", 1000, {NAMES[0]: 3, NAMES[1]: 5}, {1: 100.0, 2: 100.0}),
    ("leaves_a_remainder", 1000, {NAMES[0]: 3, NAMES[1]: 4, NAMES[2]: 5}, {1: 66.66, 2: 66.6}),
)


def _total_scenarios(case: _Case) -> list[dict]:
    """Each record: the product path (`record_layout.apply`) against the original workbook with the scores typed in, the
    other rows set to 0 and the number inside the formula set by hand. Both must give the same shares; then it is undone."""
    from product.service import record_layout as service

    layout = json.loads((case.work / case.guild / "record_layout.json").read_text(encoding="utf-8"))
    out = []
    for group in layout["groups"]:
        derived = group.get("derived") or {}
        if derived.get("status") != "proven":
            continue
        for label, total, scores, hand in TOTAL_RECORDS:
            record = {"group": group["id"], "total": total, **{f"value:{name}": value for name, value in scores.items()}}
            got = service.apply(case.work, case.guild, "ratio-cases", record, list(NAMES))
            if not got["ok"]:
                raise RuntimeError(f"{case.name}: {group['id']} {label}: {got['unresolved']}")
            edits = {}
            for write in group["writes"]:
                col, row = parse_a1(write["cell"])
                edits[(group["tab"], col, row)] = scores.get(write["field"][len("value:"):], 0)
            number = hand[group["tab_index"]]
            independent = case.independent(edits=edits, literals=[(derived["family"], derived["position"], number)])
            want = []
            for item in group["amounts"]:
                if item["name"] in scores:
                    col, row = parse_a1(item["amount_cell"])
                    want.append({"name": item["name"], "amount": round(float(independent[(group["tab"], col, row)]), 4)})
            shares = [{"name": line["name"], "amount": float(line["amount"])} for line in got["lines"]]
            if sorted(shares, key=lambda x: x["name"]) != sorted(want, key=lambda x: x["name"]) or got["derived"]["rate"] != number:
                raise RuntimeError(f"{case.name}: {group['id']} {label}: engine and independent recompute differ")
            service.restore(case.work, case.guild, "ratio-cases", got["restore"])
            out.append(
                {"tab_index": group["tab_index"], "record": label, "total": total, "scores": scores, "rate": number,
                 "shares": sorted(shares, key=lambda x: x["name"]), "remainder": got["remainder"]}
            )
    return out


def build_cases(out: Path) -> dict:
    cases = []
    for name, (description, _builder) in SHAPES.items():
        case = _Case(name, out / name)
        policy = case.policy()
        weights = [r for r in policy["ratios"] if r["adjustable"] and r["group"] == "weights"]
        factors = [r for r in policy["ratios"] if r["group"] == "factors"]
        baseline = case.shares(case.stored())
        entry = {
            "shape": name,
            "description": description,
            "method": policy["method"],
            "tabs": len(case.tabs),
            "ratios": [
                {
                    "key": r["key"], "group": r["group"], "role": r["role"], "pct": r["pct"], "adjustable": r["adjustable"],
                    "multiplies": {"weights": "participation_or_power_share", "cut": "sale_total_before_split"}.get(r["group"], "formula_result"),
                    "source": {k: r["source"][k] for k in ("kind", "tab_index", "cell")},
                }
                for r in policy["ratios"]
            ],
            "sum_rule": {
                "weights": "adjustable weights add up to 100 (apply_adjustment refuses otherwise)" if weights else "none (no weight cells)",
                "factors": "none: each factor is a multiplier, changed one at a time (after lifting it into an input cell)",
            },
            "baseline_equals_sheet": case.same(case.stored(), {k: _cache(case, k) for k in case.keys}),
            "baseline_shares": baseline,
            "weight_scenarios": _weight_scenarios(case, weights) if weights else [],
        }
        entry["factor_scenarios"] = _factor_scenarios(case, factors) if factors else []
        if any(r["group"] == "cut" for r in policy["ratios"]):
            entry["total_scenarios"] = _total_scenarios(case)
        entry["chain_check"] = "PASS" if cmd_verify(case.guild, case.db)[0] == 0 else "FAIL"
        cases.append(entry)
    return {"kind": "ratio_cases", "schema_version": VERSION, "synthetic": True, "cases": cases}


def _cache(case: _Case, key):
    cell = next(t for t in case.prepared if t["name"] == key[0])["cells"].get(a1(key[1], key[2])) or {}
    return cell.get("cache")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Write the synthetic ratio cases (engine answers).")
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    tmp = Path(tempfile.mkdtemp(prefix="ratio-cases-"))
    try:
        data = build_cases(tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    path = Path(args.out)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote {path} ({len(data['cases'])} cases)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
