"""Connect local workbooks once. Adapters fill spec fields. Ledger stays empty."""

from __future__ import annotations

from pathlib import Path

from adapters import EXTRACTORS
from adapters.common import BANK_SHEETS, POWER_SHEETS, load_contract
from adapters.lordsnine import POINT_SHEETS
from service.pipeline import file_hash, persist_extracted_specs
from service.sheet_records import FILE_GUILDS, load_local_workbooks
from service.workbook_index import DEFAULT_FILES, sheet_names
from service.xlsx_cells import sheet_cells


def essential_sheet(game_key: str, name: str) -> bool:
    if name in POWER_SHEETS.get(game_key, ()) or name in BANK_SHEETS.get(game_key, ()):
        return True
    if game_key == "lordsnine" and (name in POINT_SHEETS or name.startswith("보탐 포인트") or name.startswith("보탐포인트")):
        return True
    return False


def ingest_workbook_essentials(conn, path: Path, guild_id: str, game_key: str) -> int:
    extract = EXTRACTORS.get(game_key)
    if extract is None or not path.is_file():
        return 0
    contract = load_contract()
    digest = file_hash(path.read_bytes())
    loaded = 0
    with conn:
        for name in sheet_names(path):
            if not essential_sheet(game_key, name):
                continue
            extracted = extract(contract, name, sheet_cells(path, name), digest)
            if not extracted["proposal"].get("mappings"):
                continue
            persist_extracted_specs(conn, guild_id, name, extracted["payload"])
            loaded += 1
    return loaded


def connect_local_workbooks(conn, files: tuple[Path, ...] | None = None) -> list[dict]:
    reports = load_local_workbooks(conn, files)
    mapping = {name: (guild_id, game_key) for name, guild_id, game_key in FILE_GUILDS}
    for path in files or DEFAULT_FILES:
        if not path.is_file():
            continue
        bound = mapping.get(path.name)
        if not bound:
            continue
        ingest_workbook_essentials(conn, path, bound[0], bound[1])
    return reports
