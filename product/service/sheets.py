"""GuildOps sheets MCP handlers. GET dashboard must not call this module."""

from __future__ import annotations

import json
from pathlib import Path

from examples.adapters.common import BANK_SHEETS
from product.service.pipeline import ServiceError, file_hash, require_role

ROOT = Path(__file__).resolve().parents[2]
SCHEMA_PATH = ROOT / "ax-agent" / "mcp" / "sheets.json"
CALL_COUNT = 0
BOOKS: dict[str, dict[str, dict[str, str]]] = {}

ATTENDANCE_TABS = frozenset(
    {
        "출석✅",
        "게릴라쟁 참여 기록",
        "인터보스 보탐 참여 기록",
        "보스 참여 기록",
        "synthetic-attendance",
    }
)
SALE_TABS = frozenset(
    {
        "보스 전리품 내역",
        "보스탐 전리품 기록",
        "정산예정품목(거래기록)",
        "synthetic-loot",
    }
)
MONEY_MARKERS = ("합계", "은행", "잔여", "잔액", "분배금", "입출금")


def load_schema() -> dict:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def tool_names() -> tuple[str, ...]:
    return tuple(tool["name"] for tool in load_schema()["tools"])


def reset() -> None:
    global CALL_COUNT
    CALL_COUNT = 0
    BOOKS.clear()


def call_count() -> int:
    return CALL_COUNT


def seed_book(sheet_id: str, tabs: dict[str, dict[str, str]]) -> None:
    BOOKS[sheet_id] = {name: dict(cells) for name, cells in tabs.items()}


def book_cells(sheet_id: str, tab: str) -> dict[str, str]:
    return dict(BOOKS.get(sheet_id, {}).get(tab, {}))


def _touch() -> None:
    global CALL_COUNT
    CALL_COUNT += 1


def _secret_id(sheet_id: str) -> bool:
    lowered = (sheet_id or "").lower()
    return any(token in lowered for token in ("token", "credential", ".env"))


def _bank_tab(tab: str) -> bool:
    if any(marker in tab for marker in MONEY_MARKERS):
        return True
    for names in BANK_SHEETS.values():
        if tab in names:
            return True
    return False


def handle(name: str, arguments: dict | None = None, conn=None) -> dict:
    arguments = arguments or {}
    allowed = tool_names()
    if name not in allowed:
        return {"ok": False, "reason": "tool_not_allowed"}
    if name == "connect_sheet":
        return connect_sheet(
            conn,
            arguments.get("guild_id", ""),
            arguments.get("actor_id", ""),
            arguments.get("sheet_id", ""),
        )
    if name == "pull_sheet":
        return pull_sheet(conn, arguments.get("guild_id", ""))
    if name == "record_participation":
        return record_participation(
            conn,
            arguments.get("guild_id", ""),
            arguments.get("tab", ""),
            arguments.get("cell", ""),
            arguments.get("value", ""),
        )
    return record_sale(
        conn,
        arguments.get("guild_id", ""),
        arguments.get("tab", ""),
        arguments.get("cell", ""),
        arguments.get("value", ""),
    )


def connect_sheet(conn, guild_id: str, actor_id: str, sheet_id: str) -> dict:
    require_role(conn, guild_id, actor_id, {"operator"})
    sheet_id = (sheet_id or "").strip()
    if not sheet_id or _secret_id(sheet_id) or "/" in sheet_id or sheet_id.endswith(".xlsx"):
        raise ServiceError("workbook_missing")
    if sheet_id not in BOOKS:
        raise ServiceError("workbook_missing")
    from product.service.ingest import _now

    digest = file_hash(sheet_id.encode("utf-8"))
    with conn:
        conn.execute(
            """INSERT INTO source_workbooks
               (guild_id, path, sheet_id, last_sync_at, last_file_hash, connected_by)
               VALUES (?, '', ?, ?, ?, ?)
               ON CONFLICT(guild_id) DO UPDATE SET
                 sheet_id = excluded.sheet_id,
                 last_sync_at = excluded.last_sync_at,
                 last_file_hash = excluded.last_file_hash,
                 connected_by = excluded.connected_by""",
            (guild_id, sheet_id, _now(), digest, actor_id),
        )
    pulled = pull_sheet(conn, guild_id)
    return {"ok": True, "connected": True, "sheet_id": sheet_id, "pulled": pulled.get("pulled")}


def pull_sheet(conn, guild_id: str) -> dict:
    from product.service.ingest import source_row, _now

    row = source_row(conn, guild_id)
    if row is None or not row["sheet_id"]:
        return {"ok": False, "pulled": False, "reason": "not_connected"}
    sheet_id = row["sheet_id"]
    book = BOOKS.get(sheet_id)
    if book is None:
        return {"ok": False, "pulled": False, "reason": "missing_sheet"}
    guild = conn.execute("SELECT game_key FROM guilds WHERE guild_id = ?", (guild_id,)).fetchone()
    if guild is None:
        return {"ok": False, "pulled": False, "reason": "guild_missing"}
    from product.service.ingest import ingest_sheet_cells

    _touch()
    digest = file_hash(sheet_id.encode("utf-8"))
    loaded = 0
    with conn:
        for tab, cells in book.items():
            loaded += ingest_sheet_cells(conn, guild_id, guild["game_key"], tab, cells, digest)
        conn.execute(
            "UPDATE source_workbooks SET last_sync_at = ?, last_file_hash = ? WHERE guild_id = ?",
            (_now(), digest, guild_id),
        )
    return {"ok": True, "pulled": True, "sheet_id": sheet_id, "tabs": list(book), "loaded": loaded}


def _write_ops(conn, guild_id: str, tab: str, cell: str, value: str, allowed_tabs: frozenset[str]) -> dict:
    from product.service.ingest import source_row, _now

    row = source_row(conn, guild_id)
    if row is None or not row["sheet_id"]:
        return {"ok": False, "written": False, "reason": "not_connected"}
    if _bank_tab(tab) or tab not in allowed_tabs:
        return {"ok": False, "written": False, "reason": "cell_not_ops"}
    if not cell or any(marker in cell for marker in MONEY_MARKERS):
        return {"ok": False, "written": False, "reason": "cell_not_ops"}
    sheet_id = row["sheet_id"]
    book = BOOKS.get(sheet_id)
    if book is None or tab not in book:
        return {"ok": False, "written": False, "reason": "missing_sheet"}
    _touch()
    book[tab][cell] = str(value)
    with conn:
        conn.execute(
            "UPDATE source_workbooks SET last_sync_at = ? WHERE guild_id = ?",
            (_now(), guild_id),
        )
    return {"ok": True, "written": True, "tab": tab, "cell": cell, "value": str(value)}


def record_participation(conn, guild_id: str, tab: str, cell: str, value: str) -> dict:
    return _write_ops(conn, guild_id, tab, cell, value, ATTENDANCE_TABS)


def record_sale(conn, guild_id: str, tab: str, cell: str, value: str) -> dict:
    return _write_ops(conn, guild_id, tab, cell, value, SALE_TABS)


def record_connected(conn, guild_id: str, kind: str) -> dict:
    if kind == "attendance":
        written = record_participation(conn, guild_id, "synthetic-attendance", "B2", "참석")
        return {"touched": bool(written.get("written")), "kind": kind, **written}
    if kind == "schedule":
        written = record_participation(conn, guild_id, "synthetic-attendance", "C2", "일정")
        return {"touched": bool(written.get("written")), "kind": kind, **written}
    if kind == "sale":
        written = record_sale(conn, guild_id, "synthetic-loot", "H2", "내판")
        return {"touched": bool(written.get("written")), "kind": kind, **written}
    return {"touched": False, "reason": "kind_not_ops"}


def main() -> int:
    schema = load_schema()
    print("guildops-sheets")
    print("tools: " + ",".join(tool["name"] for tool in schema["tools"]))
    print("posting: refused")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
