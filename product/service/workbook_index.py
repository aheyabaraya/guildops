"""Index local guild workbooks by hash and sheet count. Does not read cell values into the repo."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "var" / "workbook-index.json"
DEFAULT_FILES = (
    Path("/Users/yuminseog/Downloads/제우스 낭만연합 시트.xlsx"),
    Path("/Users/yuminseog/Downloads/로드나인 군단장.xlsx"),
    Path("/Users/yuminseog/Downloads/멸공을 위하여 시즌.xlsx"),
)
NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def sheet_names(path: Path) -> list[str]:
    from product.service.xlsx_cells import open_zip

    with open_zip(path) as book:
        root = ElementTree.fromstring(book.read("xl/workbook.xml"))
    return [node.attrib.get("name", "") for node in root.findall("m:sheets/m:sheet", NS)]


def index_file(path: Path) -> dict:
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    names = sheet_names(path)
    return {
        "file_name": path.name,
        "sha256": digest,
        "sheet_count": len(names),
        "sheet_names": names,
    }


def main() -> None:
    rows = []
    for path in DEFAULT_FILES:
        if not path.is_file():
            raise SystemExit(f"missing workbook: {path.name}")
        rows.append(index_file(path))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"files": rows}, ensure_ascii=False, indent=2), encoding="utf-8")
    print("guildops-workbook-index")
    print(f"files: {len(rows)}")
    print(f"sheets: {sum(row['sheet_count'] for row in rows)}")
    print("cell_values_written: no")
    print(f"output: {OUT}")


if __name__ == "__main__":
    main()
