"""Same results before and after the speed work (2026-12-01): a digest of every analysis output on synthetic books.

Writes a corpus of synthetic workbooks (the big-book shape at small scales, the synthetic layout cases, the power
shapes, and edge cases for blank styled cells: inside an array formula's range, colliding with a real cell, empty
`<c></c>`, a `t` attribute with no value) and prints, per book, the hashes the graph depends on: the inventory
document, the fidelity report, the calc definition, every computed value and status, the non-blank inputs in order,
the tab extents, the formula order and the first-pass bundles. Run it on two checkouts and diff the output.

    python3 examples/ax-agent/workbooks/speed_golden.py --dir var/speed/golden > var/speed/after.txt
    PYTHONPATH=<old checkout> python3 <old checkout>/examples/ax-agent/workbooks/speed_golden.py --dir … > before.txt
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
for extra in (ROOT, ROOT / "ax-agent"):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"


def _h(value) -> str:
    text = json.dumps(value, ensure_ascii=False, sort_keys=True, default=repr)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def _raw_book(path: Path, sheets: list[tuple[str, str]]) -> None:
    """Sheets as raw sheetData XML (for shapes the dict writer cannot express)."""
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    pkg = "http://schemas.openxmlformats.org/package/2006/relationships"
    tags = "".join(f'<sheet name="{n}" sheetId="{i}" r:id="rId{i}"/>' for i, (n, _x) in enumerate(sheets, start=1))
    rels = "".join(
        f'<Relationship Id="rId{i}" Type="{rel}/worksheet" Target="worksheets/sheet{i}.xml"/>' for i in range(1, len(sheets) + 1)
    )
    with zipfile.ZipFile(path, "w") as book:
        book.writestr("_rels/.rels", f'<?xml version="1.0"?><Relationships xmlns="{pkg}"><Relationship Id="rId1" Type="{rel}/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        book.writestr("xl/workbook.xml", f'<?xml version="1.0"?><workbook xmlns="{NS}" xmlns:r="{rel}"><sheets>{tags}</sheets></workbook>')
        book.writestr("xl/_rels/workbook.xml.rels", f'<?xml version="1.0"?><Relationships xmlns="{pkg}">{rels}</Relationships>')
        for i, (_n, xml) in enumerate(sheets, start=1):
            book.writestr(f"xl/worksheets/sheet{i}.xml", f'<?xml version="1.0"?><worksheet xmlns="{NS}"><sheetData>{xml}</sheetData></worksheet>')


EDGE = {
    # a blank styled cell inside an array formula's range (it becomes an array child)
    "array_over_blank": [("A", '<row r="1"><c r="A1"><v>1</v></c><c r="B1" s="1"/><c r="C1" s="2"/></row>'
                               '<row r="2"><c r="A2"><v>2</v></c><c r="B2"><f t="array" ref="B2:B3">A1:A2*2</f><v>2</v></c><c r="C2" s="1"/></row>'
                               '<row r="3"><c r="B3" s="1"/><c r="C3"><f>SUM(A1:B3)</f><v>9</v></c><c r="D9" s="4"/></row>')],
    # the same address twice: a blank styled cell and then a value (the later one wins)
    "collision": [("A", '<row r="1"><c r="A1" s="1"/><c r="A1"><v>5</v></c><c r="B1"><f>A1*2</f><v>10</v></c><c r="C1" s="1"/></row>')],
    # empty <c></c>, a t attribute without a value, attributes in another order, a far blank extent
    "odd_blanks": [("A", '<row r="1"><c r="A1"><v>3</v></c><c r="B1"></c><c r="C1" t="s"/><c s="3" r="D1"/><c r="E1" s="1" t="n"/></row>'
                         '<row r="2"><c r="A2"><f>A1+COUNTA(A1:Z40)</f><v>4</v></c><c r="Z40" s="9"/></row>'),
                   ("B", '<row r="1"><c r="A1"><f>SUM(A!A:A)+COUNTIF(A!B1:Z40,"")</f><v>7</v></c></row>'
                         '<row r="3"><c r="B3" s="2"/><c r="C3" s="2"/></row><row r="4"><c r="B4" s="2"/><c r="C4" s="2"/></row>')],
    # range reads as intervals (2026-12-02, NEXT 0b): a range holding its own cell, every row reading the whole column
    # with itself inside, a cycle through a range and its reader, a cell inside the cycle's range but not on it
    "self_range": [("A", '<row r="1"><c r="A1"><v>1</v></c><c r="B1"><f>SUM($B$1:$B$3)+A1</f><v>0</v></c><c r="C1"><f>SUM(D1:D3)</f><v>3</v></c>'
                         '<c r="D1"><f>A1</f><v>1</v></c><c r="E1"><f>C1*2</f><v>6</v></c></row>'
                         '<row r="2"><c r="A2"><v>2</v></c><c r="B2"><f>SUM($B$1:$B$3)+A2</f><v>0</v></c><c r="D2"><f>C1+1</f><v>2</v></c></row>'
                         '<row r="3"><c r="A3"><v>3</v></c><c r="B3"><f>SUM($B$1:$B$3)+A3</f><v>0</v></c><c r="D3"><f>COUNTIF(A1:A3,"&gt;1")</f><v>2</v></c></row>'
                         '<row r="4"><c r="A4"><f>SUM(A1:A5)</f><v>6</v></c></row>')],
}


def build_corpus(out: Path) -> list[tuple[str, Path, str]]:
    """Books already in `out` are kept as they are (zip timestamps change the sha256 that every hash includes)."""
    import importlib.util

    from product.service.test_sheet_inventory import write_xlsx

    out.mkdir(parents=True, exist_ok=True)
    books: list[tuple[str, Path, str]] = []

    def load(name: str):
        spec = importlib.util.spec_from_file_location(f"speed_golden_{name}", Path(__file__).parent / f"{name}.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    big = load("big_shape")
    for scale in (0.02, 0.05, 0.1):
        path = out / f"big-{scale}.xlsx"
        path.exists() or big.build(path, scale)
        books.append((path.name, path, "zeus"))
    for scale in (0.02, 0.05):  # every row reads the whole column (COUNTIF/SUMIF, 2026-12-02)
        path = out / f"big-lookups-{scale}.xlsx"
        path.exists() or big.build(path, scale, True)
        books.append((path.name, path, "zeus"))
    zp = load("zeus_power")
    path = out / "zeus-power.xlsx"
    path.exists() or write_xlsx(path, zp.sheets())
    books.append((path.name, path, "zeus"))
    from pipeline import synthetic_formats as fmt

    for name in sorted(n for n in dir(fmt) if not n.startswith("_") and callable(getattr(fmt, n)) and n != "annotations"):
        try:
            sheets = getattr(fmt, name)()
        except TypeError:
            continue
        if not isinstance(sheets, list) or not sheets or not isinstance(sheets[0], dict) or "cells" not in sheets[0]:
            continue
        path = out / f"fmt-{name}.xlsx"
        path.exists() or write_xlsx(path, sheets)
        books.append((path.name, path, "zeus"))
    from pipeline import example_run

    path = out / "example-run.xlsx"
    path.exists() or write_xlsx(path, example_run.sheets())
    books.append((path.name, path, "zeus"))
    for name, sheets in EDGE.items():
        path = out / f"edge-{name}.xlsx"
        path.exists() or _raw_book(path, sheets)
        books.append((path.name, path, "zeus"))
    return books


def digest(path: Path, game: str) -> dict:
    from pipeline import bundles as bundle_mod
    from product.service.calc_runtime import build_definition
    from product.service.formula.workbook import encode_value
    from product.service.sheet_fidelity import fidelity_document, fidelity_workbook
    from product.service.sheet_inventory import inventory_document, inventory_workbook

    out: dict = {}
    book = inventory_workbook(path, game, 1)
    out["inventory"] = _h(inventory_document([book]))
    built = build_definition(game, path)
    out["definition_hash"] = built["definition"]["definition_hash"]
    out["fidelity"] = _h(fidelity_document([fidelity_workbook(path, game, 1, built=built)]))
    computed = built["computed"]
    out["status"] = _h(sorted((list(k), v) for k, v in computed["status"].items()))
    out["values"] = _h(sorted((list(k), encode_value(v)) for k, v in computed["computed"].items()))
    out["reasons"] = _h(sorted((list(k), v) for k, v in computed["reasons"].items()))
    out["deps"] = _h(sorted((list(k), sorted(list(d) for d in v)) for k, v in computed["deps"].items()))
    prepared = built["prepared"]
    out["extents"] = _h([(t["name"], t["max_col"], t["max_row"]) for t in prepared])
    out["inputs"] = _h([(t["name"], [(list(k), encode_value(v)) for k, v in t["inputs"].items() if encode_value(v)[0] != "blank"]) for t in prepared])
    out["work_order"] = _h([(t["name"], list(t["work"])) for t in prepared])
    out["text_cells"] = _h([(t["name"], [(a, c.get("cache_kind"), repr(c.get("cache")), c.get("has_formula")) for a, c in t["cells"].items() if c.get("has_formula") or c.get("has_cache")]) for t in prepared])
    out["bundles"] = _h(bundle_mod.first_pass({"tabs": book.get("tabs") or []}, prepared))
    return out


def graph_digest(path: Path, game: str) -> dict:
    """The whole graph (model none) in a throwaway work folder: what it decides and stores."""
    import tempfile

    from pipeline import run_pipeline

    with tempfile.TemporaryDirectory() as tmp:
        result = run_pipeline({"guild": "g-golden", "game": game, "workbook_ref": str(path), "model": "none", "work_dir": f"{tmp}/work",
                               "model_cache_dir": f"{tmp}/cache", "review_store": f"{tmp}/reviews"})
        out = {key: result.get(key) for key in ("status", "confirmed_hash", "definition_hash", "strict_pass")}
        out["issues"] = _h(sorted(json.dumps({k: v for k, v in row.items() if k not in {"id", "message", "fix_prompt"}}, sort_keys=True, ensure_ascii=False)
                                  for row in result.get("issues") or []))
        runs = sorted(Path(tmp, "work", "g-golden", "runs").glob("*/service_binding.json"))
        if runs:
            binding = json.loads(runs[-1].read_text(encoding="utf-8"))
            out["binding_items"] = _h(binding.get("items"))
        return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dir", required=True)
    parser.add_argument("--graph", action="store_true", help="digest the whole graph run (model none) instead")
    args = parser.parse_args(argv)
    for name, path, game in build_corpus(Path(args.dir)):
        try:
            row = graph_digest(path, game) if args.graph else digest(path, game)
        except Exception as exc:  # a book the engine refuses is a result too
            row = {"error": f"{type(exc).__name__}: {exc}"[:200]}
        print(name, json.dumps(row, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
