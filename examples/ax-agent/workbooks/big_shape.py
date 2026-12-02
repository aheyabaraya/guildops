"""Synthetic workbook with the *shape* of a big real guild book (speed work, 2026-12-01). Synthetic values only.

The real book that took 7–13 min to analyse had: 25 tabs, one tab whose sheet XML is ~57 MB because a huge
range (about 2000 × 1216) is formatted but almost empty, other tabs up to ~4800 rows, ~23.5k formula results,
~8.6k referenced inputs and ~117 formula families. This writes a book with the same shape and nothing from it:

- `설정`: a few constants.
- `서식큰탭`: a small table in the top-left and a 2000 × 1216 range of styled empty cells (`<c r=.. s="1"/>`).
- `기록01`…`기록04`: 4800/1500/600/400-row records — name, three numbers, and formula columns (sum, scaled by a
  constant on `설정`, IF band, TRUNC) written per cell like a Google Sheets export, with correct cached values.
- `요약`: one row per summary formula over the record tabs (SUM/COUNTIF/SUMIF/VLOOKUP with distinct constants), so
  every row is its own formula family.
- `메모01`…: plain data tabs (no formulas) of 1000–3000 rows to reach 25 tabs.

Commit this generator, never its output (write it under `var/`).

    python3 examples/ax-agent/workbooks/big_shape.py --out var/speed/big-shape.xlsx
    python3 examples/ax-agent/workbooks/big_shape.py --out var/speed/small.xlsx --scale 0.1
"""

from __future__ import annotations

import argparse
import math
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG = "http://schemas.openxmlformats.org/package/2006/relationships"

SCALE_K = 3  # 설정!B1
BAND = 50  # 설정!B2


def col_letter(index: int) -> str:
    out = ""
    while index:
        index, rem = divmod(index - 1, 26)
        out = chr(65 + rem) + out
    return out


def _esc(text) -> str:
    return escape(str(text), {'"': "&quot;"})


def _num(value) -> str:
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return repr(value) if isinstance(value, float) else str(value)


def c_str(ref: str, text: str) -> str:
    return f'<c r="{ref}" t="inlineStr"><is><t>{_esc(text)}</t></is></c>'


def c_num(ref: str, value) -> str:
    return f'<c r="{ref}"><v>{_num(value)}</v></c>'


def c_formula(ref: str, formula: str, value) -> str:
    if isinstance(value, str):
        return f'<c r="{ref}" t="str"><f>{_esc(formula)}</f><v>{_esc(value)}</v></c>'
    return f'<c r="{ref}"><f>{_esc(formula)}</f><v>{_num(value)}</v></c>'


def _value(seed: int, row: int, col: int) -> int:
    return (seed * 7919 + row * 104729 + col * 1299709) % 97 + 1


def _sheet_xml(rows: list[str], dimension: str | None = None) -> str:
    dim = f'<dimension ref="{dimension}"/>' if dimension else ""
    return f'<?xml version="1.0" encoding="UTF-8"?><worksheet xmlns="{NS}">{dim}<sheetData>{"".join(rows)}</sheetData></worksheet>'


def settings_tab() -> str:
    rows = [
        f'<row r="1">{c_str("A1", "배율")}{c_num("B1", SCALE_K)}</row>',
        f'<row r="2">{c_str("A2", "기준")}{c_num("B2", BAND)}</row>',
    ]
    return _sheet_xml(rows)


def wide_tab(height: int, width: int) -> str:
    """A small table top-left, then height × width styled empty cells (the 57 MB tab's shape)."""
    rows = []
    last = col_letter(width)
    for r in range(1, height + 1):
        cells = []
        for c in range(1, width + 1):
            ref = f"{col_letter(c)}{r}"
            if r <= 20 and c <= 5:
                cells.append(c_str(ref, f"합성{r}-{c}") if c == 1 else c_num(ref, _value(9, r, c)))
            else:
                cells.append(f'<c r="{ref}" s="1"/>')
        rows.append(f'<row r="{r}" spans="1:{width}" s="1" customFormat="1">{"".join(cells)}</row>')
    return _sheet_xml(rows, f"A1:{last}{height}")


def record_tab(seed: int, n: int, lookups: bool = False) -> tuple[str, dict]:
    """Header + n rows: A name, B..D numbers, E=SUM(B:D), F=E*설정!$B$1, G=IF(E>설정!$B$2,"상","하"), H=TRUNC(F/(seed+2)).
    `lookups` (2026-12-02, implement timing) adds the per-row whole-column pattern guild sheets use for counts and
    shares: I=COUNTIF($E$2:$E$last,E{r}) and J=SUMIF($G$2:$G$last,G{r},$H$2:$H$last), so each row reads the whole column."""
    head = ["닉네임", "점수1", "점수2", "점수3", "합계", "배율합", "등급", "몫"] + (["같은합계", "등급몫합"] if lookups else [])
    rows = [f'<row r="1">{"".join(c_str(f"{col_letter(i + 1)}1", h) for i, h in enumerate(head))}</row>']
    data = {}
    div = seed + 2
    last = n + 1
    for r in range(2, n + 2):
        b, c, d = (_value(seed, r, k) for k in (2, 3, 4))
        e = b + c + d
        f = e * SCALE_K
        g = "상" if e > BAND else "하"
        h = math.trunc(f / div)
        name = f"합성{seed:02d}-{r - 1:05d}"
        data[r] = (name, e, f, g, h)
    same_e: dict = {}
    grade_h: dict = {}
    for _name, e, _f, g, h in data.values():
        same_e[e] = same_e.get(e, 0) + 1
        grade_h[g] = grade_h.get(g, 0) + h
    for r in range(2, n + 2):
        name, e, f, g, h = data[r]
        b, c, d = (_value(seed, r, k) for k in (2, 3, 4))
        extra = (
            c_formula(f"I{r}", f"COUNTIF($E$2:$E${last},E{r})", same_e[e])
            + c_formula(f"J{r}", f"SUMIF($G$2:$G${last},G{r},$H$2:$H${last})", grade_h[g])
        ) if lookups else ""
        rows.append(
            f'<row r="{r}">'
            + c_str(f"A{r}", name)
            + c_num(f"B{r}", b)
            + c_num(f"C{r}", c)
            + c_num(f"D{r}", d)
            + c_formula(f"E{r}", f"SUM(B{r}:D{r})", e)
            + c_formula(f"F{r}", f"E{r}*설정!$B$1", f)
            + c_formula(f"G{r}", f'IF(E{r}>설정!$B$2,"상","하")', g)
            + c_formula(f"H{r}", f"TRUNC(F{r}/{div})", h)
            + extra
            + "</row>"
        )
    return _sheet_xml(rows), data


def summary_tab(records: dict[str, tuple[int, dict]], families: int) -> str:
    """One row per formula, each with its own constant → its own family."""
    rows = [f'<row r="1">{c_str("A1", "항목")}{c_str("B1", "값")}</row>']
    names = sorted(records)
    kinds = ("SUM", "COUNTIF", "SUMIF", "VLOOKUP")
    for i in range(families):
        r = i + 2
        tab = names[i % len(names)]
        n, data = records[tab]
        last = n + 1
        kind = kinds[i % len(kinds)]
        k = 10 + i
        if kind == "SUM":
            formula = f"SUM({tab}!E2:E{last})+{k}"
            value = sum(v[1] for v in data.values()) + k
        elif kind == "COUNTIF":
            threshold = 100 + (i % 150)
            formula = f'COUNTIF({tab}!E2:E{last},">{threshold}")'
            value = sum(1 for v in data.values() if v[1] > threshold)
        elif kind == "SUMIF":
            formula = f'SUMIF({tab}!G2:G{last},"상",{tab}!H2:H{last})*{k}'
            value = sum(v[4] for v in data.values() if v[3] == "상") * k
        else:
            row = 2 + (i * 37) % n
            key = data[row][0]
            formula = f'VLOOKUP("{key}",{tab}!A2:H{last},6,FALSE)+{k}'
            value = data[row][2] + k
        rows.append(f'<row r="{r}">{c_str(f"A{r}", f"합성항목{i + 1}")}{c_formula(f"B{r}", formula, value)}</row>')
    return _sheet_xml(rows)


def memo_tab(seed: int, n: int) -> str:
    rows = [f'<row r="1">{c_str("A1", "메모")}{c_str("B1", "값1")}{c_str("C1", "값2")}</row>']
    for r in range(2, n + 2):
        rows.append(f'<row r="{r}">{c_str(f"A{r}", f"합성메모{seed}-{r}")}{c_num(f"B{r}", _value(seed, r, 2))}{c_num(f"C{r}", _value(seed, r, 3))}</row>')
    return _sheet_xml(rows)


def build(out: Path, scale: float = 1.0, lookups: bool = False) -> dict:
    """`lookups`: the record tabs also carry the per-row whole-column COUNTIF/SUMIF columns (see record_tab)."""

    def s(n: int) -> int:
        return max(4, int(n * scale))

    sheets: list[tuple[str, str]] = [("설정", settings_tab()), ("서식큰탭", wide_tab(s(2000), max(8, int(1216 * min(1.0, scale)))))]
    records: dict[str, tuple[int, dict]] = {}
    for seed, n in enumerate((4800, 1500, 600, 400), start=1):
        name = f"기록{seed:02d}"
        xml, data = record_tab(seed, s(n), lookups)
        records[name] = (s(n), data)
        sheets.append((name, xml))
    sheets.append(("요약", summary_tab(records, max(8, int(117 * min(1.0, scale))))))
    memo_rows = (3000, 2500, 2000, 1800, 1500, 1200, 1000, 1000, 1000, 1000, 1000, 1000, 1000, 1000, 1000, 1000, 1000, 1000)
    for seed, n in enumerate(memo_rows, start=1):
        sheets.append((f"메모{seed:02d}", memo_tab(seed, s(n))))
    out.parent.mkdir(parents=True, exist_ok=True)
    tags = "".join(f'<sheet name="{_esc(n)}" sheetId="{i}" r:id="rId{i}"/>' for i, (n, _x) in enumerate(sheets, start=1))
    rels = "".join(
        f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i}.xml"/>'
        for i in range(1, len(sheets) + 1)
    )
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as book:
        book.writestr(
            "_rels/.rels",
            f'<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="{PKG}"><Relationship Id="rId1" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>',
        )
        book.writestr("xl/workbook.xml", f'<?xml version="1.0" encoding="UTF-8"?><workbook xmlns="{NS}" xmlns:r="{REL}"><sheets>{tags}</sheets></workbook>')
        book.writestr("xl/_rels/workbook.xml.rels", f'<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="{PKG}">{rels}</Relationships>')
        sizes = {}
        for i, (name, xml) in enumerate(sheets, start=1):
            payload = xml.encode("utf-8")
            sizes[name] = len(payload)
            book.writestr(f"xl/worksheets/sheet{i}.xml", payload)
    return {"tabs": len(sheets), "xml_bytes": sizes, "file_bytes": out.stat().st_size}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", required=True)
    parser.add_argument("--scale", type=float, default=1.0, help="row-count scale (1.0 = the real book's shape)")
    parser.add_argument("--lookups", action="store_true", help="add per-row whole-column COUNTIF/SUMIF columns to the record tabs")
    args = parser.parse_args(argv)
    info = build(Path(args.out), args.scale, args.lookups)
    biggest = max(info["xml_bytes"].values())
    print(f"{args.out}: {info['tabs']} tabs, {info['file_bytes'] / 1e6:.1f} MB zipped, biggest sheet XML {biggest / 1e6:.1f} MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
