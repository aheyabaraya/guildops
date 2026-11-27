"""Connect a local workbook or sheet id once. Adapters fill spec fields. Ledger stays empty."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from examples.adapters import EXTRACTORS
from examples.adapters.common import BANK_SHEETS, POWER_SHEETS, load_contract
from examples.adapters.lordsnine import POINT_SHEETS
from product.service.pipeline import ServiceError, file_hash, persist_extracted_specs, require_role
from product.service.sheet_records import FILE_GUILDS, load_local_workbooks, load_workbook
from product.service.workbook_index import DEFAULT_FILES, sheet_names
from product.service.xlsx_cells import sheet_cells, touch_workbook


def essential_sheet(game_key: str, name: str) -> bool:
    if name in POWER_SHEETS.get(game_key, ()) or name in BANK_SHEETS.get(game_key, ()):
        return True
    if game_key == "lordsnine" and (name in POINT_SHEETS or name.startswith("보탐 포인트") or name.startswith("보탐포인트")):
        return True
    return False


def ingest_sheet_cells(conn, guild_id: str, game_key: str, sheet: str, cells: dict[str, str], digest: str) -> int:
    extract = EXTRACTORS.get(game_key)
    if extract is None or not essential_sheet(game_key, sheet):
        return 0
    contract = load_contract()
    extracted = extract(contract, sheet, cells, digest)
    if not extracted["proposal"].get("mappings"):
        return 0
    persist_extracted_specs(conn, guild_id, sheet, extracted["payload"])
    return 1


def ingest_workbook_essentials(conn, path: Path, guild_id: str, game_key: str) -> int:
    if not path.is_file():
        return 0
    digest = file_hash(path.read_bytes())
    loaded = 0
    with conn:
        for name in sheet_names(path):
            loaded += ingest_sheet_cells(conn, guild_id, game_key, name, sheet_cells(path, name), digest)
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


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def source_row(conn, guild_id: str):
    return conn.execute(
        "SELECT guild_id, path, sheet_id, last_sync_at, last_file_hash, connected_by FROM source_workbooks WHERE guild_id = ?",
        (guild_id,),
    ).fetchone()


def pull_source(conn, guild_id: str) -> dict:
    row = source_row(conn, guild_id)
    if row is None:
        return {"pulled": False, "reason": "not_connected"}
    path = Path(row["path"])
    if not path.is_file():
        return {"pulled": False, "reason": "missing_file"}
    guild = conn.execute("SELECT game_key FROM guilds WHERE guild_id = ?", (guild_id,)).fetchone()
    if guild is None:
        return {"pulled": False, "reason": "guild_missing"}
    load_workbook(conn, path, guild_id, guild["game_key"])
    ingest_workbook_essentials(conn, path, guild_id, guild["game_key"])
    digest = file_hash(path.read_bytes())
    with conn:
        conn.execute(
            "UPDATE source_workbooks SET last_sync_at = ?, last_file_hash = ? WHERE guild_id = ?",
            (_now(), digest, guild_id),
        )
    return {"pulled": True, "path_name": path.name}


def connect_source(conn, guild_id: str, actor_id: str, path_text: str, sheet_id: str = "") -> dict:
    require_role(conn, guild_id, actor_id, {"operator"})
    sheet_id = (sheet_id or "").strip()
    if sheet_id:
        from product.service.sheets import connect_sheet

        return connect_sheet(conn, guild_id, actor_id, sheet_id)
    path = Path((path_text or "").strip()).expanduser()
    lowered = path.name.lower()
    if path.suffix.lower() not in {".xlsx", ".xlsm"} or not path.is_file():
        raise ServiceError("workbook_missing")
    if any(token in lowered for token in ("token", "credential", ".env")):
        raise ServiceError("workbook_missing")
    digest = file_hash(path.read_bytes())
    with conn:
        conn.execute(
            """INSERT INTO source_workbooks
               (guild_id, path, sheet_id, last_sync_at, last_file_hash, connected_by)
               VALUES (?, ?, '', ?, ?, ?)
               ON CONFLICT(guild_id) DO UPDATE SET
                 path = excluded.path,
                 last_sync_at = excluded.last_sync_at,
                 last_file_hash = excluded.last_file_hash,
                 connected_by = excluded.connected_by""",
            (guild_id, str(path), _now(), digest, actor_id),
        )
    pull_source(conn, guild_id)
    return {"connected": True, "path_name": path.name}


def record_source(conn, guild_id: str, kind: str) -> dict:
    row = source_row(conn, guild_id)
    if row is None:
        return {"touched": False, "reason": "not_connected"}
    if row["sheet_id"]:
        from product.service.sheets import record_connected

        return record_connected(conn, guild_id, kind)
    path = Path(row["path"])
    if not path.is_file():
        return {"touched": False, "reason": "missing_file"}
    if kind not in {"attendance", "schedule", "posted_share"}:
        return {"touched": False, "reason": "kind_not_ops"}
    try:
        touch_workbook(path)
    except OSError:
        return {"touched": False, "reason": "write_failed"}
    with conn:
        conn.execute(
            "UPDATE source_workbooks SET last_sync_at = ? WHERE guild_id = ?",
            (_now(), guild_id),
        )
    return {"touched": True, "kind": kind}


def load_connected_sources(conn) -> list[dict]:
    reports = []
    rows = conn.execute("SELECT guild_id FROM source_workbooks ORDER BY guild_id").fetchall()
    for row in rows:
        reports.append(pull_source(conn, row["guild_id"]))
    return reports
