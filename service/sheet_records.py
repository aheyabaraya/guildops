"""Load priority source sheets into the local database. Derived calculation sheets stay out."""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from pathlib import Path

from service.pipeline import new_id
from service.workbook_index import DEFAULT_FILES, sheet_names
from service.xlsx_cells import max_row, sheet_cells

FILE_GUILDS = (
    ("제우스 낭만연합 시트.xlsx", "g-zeus", "zeus"),
    ("로드나인 군단장.xlsx", "g-lords", "lordsnine"),
    ("멸공을 위하여 시즌.xlsx", "g-hit", "hit2"),
)

SOURCE_SHEETS = {
    "zeus": {
        "분배금 거래내역": "payout_log",
        "은행 총괄현황판": "bank_board",
        "보스 전리품 내역": "loot_log",
        "게릴라쟁 참여 기록": "raid_log",
        "인터보스 보탐 참여 기록": "raid_log",
        "출석✅": "attendance",
    },
    "lordsnine": {
        "보스 참여 기록": "wide_raid",
        "입출금 내역": "payout_log",
        "은행 총괄현황판": "bank_board",
    },
    "hit2": {
        "보탐 내역(9&10월)": "hunt_blocks",
        "정산예정품목(거래기록)": "trade_log",
        "은행 상황판의 사본": "bank_board",
        "길드원 정보": "roster",
    },
}

DERIVED_MARKERS = ("정산내역", "보탐 포인트", "보탐포인트", "참여율")
AMOUNT = re.compile(r"^-?\d+(?:\.0+)?$")
DATE_TEXT = re.compile(r"^\d{4}-\d{2}-\d{2}")


def derived_sheet(name: str) -> bool:
    return any(marker in name for marker in DERIVED_MARKERS)


def parse_minor(raw) -> int | None:
    text = str(raw or "").strip().replace(",", "")
    if not text or not AMOUNT.match(text):
        return None
    return int(float(text))


def parse_day(raw) -> str:
    text = str(raw or "").strip()
    if DATE_TEXT.match(text):
        return text[:10]
    try:
        serial = float(str(raw).replace(",", ""))
    except ValueError:
        return text[:32]
    if 20000 < serial < 80000:
        return (datetime(1899, 12, 30) + timedelta(days=int(serial))).date().isoformat()
    return text[:32]


def _cell(cells: dict[str, str], col: str, row: int) -> str:
    return str(cells.get(f"{col}{row}", "") or "").strip()


def _insert(conn, guild_id: str, kind: str, occurred_on: str, label: str, amount, sheet: str, cell: str, note: str = "") -> None:
    if not label:
        return
    conn.execute(
        """INSERT INTO sheet_records
           (record_id, guild_id, kind, occurred_on, label, amount_minor, sheet, cell, note)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (new_id("srec"), guild_id, kind, occurred_on or "", label, amount, sheet, cell, note),
    )


def _payout_log(conn, guild_id, sheet, cells, date_col: str) -> None:
    last = max_row(cells)
    for row in range(2, last + 1):
        name = _cell(cells, "B", row)
        amount = parse_minor(_cell(cells, "C", row))
        day = parse_day(_cell(cells, date_col, row))
        memo = _cell(cells, "E", row)
        if not name:
            continue
        _insert(conn, guild_id, "payout", day, name, amount, sheet, f"C{row}", memo)


def _bank_board(conn, guild_id, sheet, cells) -> None:
    last = max_row(cells)
    pairs = (("B", "C"), ("D", "E"), ("F", "G"), ("H", "I"))
    start = 6
    for row in range(start, last + 1):
        for name_col, amount_col in pairs:
            name = _cell(cells, name_col, row)
            if not name or name == "캐릭터명":
                continue
            amount = parse_minor(_cell(cells, amount_col, row))
            _insert(conn, guild_id, "bank", "", name, amount, sheet, f"{amount_col}{row}", "누적")


def _loot_log(conn, guild_id, sheet, cells) -> None:
    last = max_row(cells)
    for row in range(2, last + 1):
        item = _cell(cells, "F", row)
        if not item:
            continue
        year, month, day = _cell(cells, "A", row), _cell(cells, "B", row), _cell(cells, "C", row)
        occurred = ""
        if year.isdigit() and month.isdigit() and day.isdigit():
            occurred = f"{int(year):04d}-{int(month):02d}-{int(day):02d}"
        amount = parse_minor(_cell(cells, "H", row))
        buyer = _cell(cells, "J", row) or item
        _insert(conn, guild_id, "loot", occurred, item, amount, sheet, f"F{row}", buyer)
        if amount is not None:
            _insert(conn, guild_id, "payout", occurred, buyer, amount, sheet, f"H{row}", item)


def _raid_log(conn, guild_id, sheet, cells) -> None:
    last = max_row(cells)
    for row in range(2, last + 1):
        day = parse_day(_cell(cells, "A", row))
        event = _cell(cells, "B", row)
        who = _cell(cells, "C", row)
        if not event and not who:
            continue
        label = who or event
        _insert(conn, guild_id, "raid", day, label, None, sheet, f"A{row}", event)
        if who:
            _insert(conn, guild_id, "participation", day, who, None, sheet, f"C{row}", event)


def _attendance(conn, guild_id, sheet, cells) -> None:
    last = min(max_row(cells), 400)
    for row in range(4, last + 1):
        name = _cell(cells, "B", row)
        if not name or name == "보스이름":
            continue
        _insert(conn, guild_id, "participation", "", name, None, sheet, f"B{row}", "출석")


def _wide_raid(conn, guild_id, sheet, cells) -> None:
    last = min(max_row(cells), 80)
    bosses = []
    for col in "BCDEFGHIJKLMNO":
        boss = _cell(cells, col, 3)
        if boss:
            bosses.append((col, boss))
    day = parse_day(_cell(cells, "B", 1))
    for row in range(6, last + 1):
        name = _cell(cells, "A", row)
        if not name or name in {"날짜", "시간", "보스이름", "참여인원", "참여명단"}:
            continue
        _insert(conn, guild_id, "participation", day, name, None, sheet, f"A{row}", "")
        for col, boss in bosses:
            mark = _cell(cells, col, row).upper()
            if mark in {"TRUE", "1"}:
                _insert(conn, guild_id, "raid", day, name, None, sheet, f"{col}{row}", boss)


def _hunt_blocks(conn, guild_id, sheet, cells) -> None:
    last = max_row(cells)
    event = sheet
    for row in range(1, last + 1):
        left = _cell(cells, "A", row)
        item = _cell(cells, "C", row)
        looter = _cell(cells, "D", row)
        title = left and not item and not looter and left != "참여자"
        if title and ("보탐" in left or "새벽" in left or "일" in left):
            event = left
            _insert(conn, guild_id, "raid", "", event, None, sheet, f"A{row}", "")
            continue
        if not left or left == "참여자":
            continue
        if not item and not looter:
            continue
        _insert(conn, guild_id, "participation", "", left, None, sheet, f"A{row}", event)
        if item and item != "아이템 명":
            _insert(conn, guild_id, "loot", "", item, None, sheet, f"C{row}", left)


def _trade_log(conn, guild_id, sheet, cells) -> None:
    last = max_row(cells)
    for row in range(3, last + 1):
        item = _cell(cells, "B", row)
        if not item or item == "아이템명":
            continue
        buyer = _cell(cells, "D", row) or item
        amount = parse_minor(_cell(cells, "E", row))
        _insert(conn, guild_id, "payout", "", buyer, amount, sheet, f"E{row}", item)
        _insert(conn, guild_id, "loot", "", item, amount, sheet, f"B{row}", "미해결")


def _roster(conn, guild_id, sheet, cells) -> None:
    last = max_row(cells)
    for row in range(6, last + 1):
        for col in ("B", "E", "I", "L"):
            name = _cell(cells, col, row)
            if not name or name == "길드원":
                continue
            _insert(conn, guild_id, "participation", "", name, None, sheet, f"{col}{row}", "길드원")


LOADERS = {
    "payout_log": _payout_log,
    "bank_board": _bank_board,
    "loot_log": _loot_log,
    "raid_log": _raid_log,
    "attendance": _attendance,
    "wide_raid": _wide_raid,
    "hunt_blocks": _hunt_blocks,
    "trade_log": _trade_log,
    "roster": _roster,
}


def load_workbook(conn, path: Path, guild_id: str, game_key: str) -> dict:
    names = sheet_names(path)
    loaded = 0
    skipped = 0
    wanted = SOURCE_SHEETS.get(game_key, {})
    with conn:
        for name in names:
            if derived_sheet(name) or name not in wanted:
                skipped += 1
                continue
            cells = sheet_cells(path, name)
            kind = wanted[name]
            if kind == "payout_log":
                date_col = "H" if game_key == "zeus" else "F"
                _payout_log(conn, guild_id, name, cells, date_col)
            else:
                LOADERS[kind](conn, guild_id, name, cells)
            loaded += 1
    return {"file": path.name, "loaded": loaded, "skipped": skipped}


def load_local_workbooks(conn, files: tuple[Path, ...] | None = None) -> list[dict]:
    reports = []
    mapping = {name: (guild_id, game_key) for name, guild_id, game_key in FILE_GUILDS}
    for path in files or DEFAULT_FILES:
        if not path.is_file():
            continue
        bound = mapping.get(path.name)
        if not bound:
            continue
        guild_id, game_key = bound
        reports.append(load_workbook(conn, path, guild_id, game_key))
    return reports
