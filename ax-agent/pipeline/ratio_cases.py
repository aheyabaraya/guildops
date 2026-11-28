"""Ratio cases: synthetic guilds shaped like the three real ones, with the engine's answer for each ratio change.

The real sheets keep their ratios in different places: Zeus-style (two weight input cells plus a number written inside a
formula), Hit2-style (no weight cells, three numbers written inside two formula families) and Lordsnine-style (no weight
cells, one or two numbers in each of several weekly settlement tabs, every tab its own). A platform that applies an
approved ratio must reach each of these, not only the first. This module builds one synthetic workbook per shape, runs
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


SHAPES = {
    "zeus_like": ("두 가중치 입력 칸(전투력·참여) + 수식 안 숫자 하나", zeus_like),
    "hit2_like": ("가중치 칸 없음, 수식 안 숫자 셋(두 수식 묶음)", hit2_like),
    "lordsnine_like": ("가중치 칸 없음, 주차 탭마다 자기 수식 안 숫자(여섯 개)", lordsnine_like),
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

    def independent(self, edits: dict | None = None, scale: list | None = None) -> dict:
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
    lifted = [r for r in policy_mod.lifted_of(case.policy())]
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
                    "multiplies": "participation_or_power_share" if r["group"] == "weights" else "formula_result",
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
