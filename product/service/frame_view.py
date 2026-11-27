"""First-screen frame for one guild. Reads the gitignored convert database.

The shipped entry is `python3 -m product.service.frame_view <guild_id>`.
Stdout is one JSON object. Posted amounts come from the ledger only.
Check, support, combat, and memo rows stay amount_effect none.
"""

from __future__ import annotations

import json
import sqlite3
import sys

from product.service.convert_local import convert_db_path, open_convert_db

GUILDS = {
    "g-zeus": ("zeus", "제우스"),
    "g-lords": ("lordsnine", "로드나인"),
    "g-hit": ("hit2", "히트2"),
}
LIMIT = 24


def _empty(guild_id: str, game: str, label: str) -> dict:
    return {
        "ok": True,
        "reason": "empty",
        "guild": guild_id,
        "game": game,
        "game_label": label,
        "records": 0,
        "empty_frame": True,
        "amount_effect": "none",
        "sheet_reader": "secondary",
        "posted_share": None,
        "posted_bank": None,
        "combat": "아직 연결 전",
        "gaps": _gaps(game, []),
        "self_status": [],
        "bank": [],
        "support": [],
        "checks": [],
        "warehouse": [],
        "roster": [],
        "memo": [],
        "sheets": [],
    }


def _gaps(game: str, sheets: list[str]) -> list[str]:
    notes = []
    if game == "hit2":
        notes.append("전투력 열이 없어요. 아직 연결 전이에요.")
        if not any("지원" in name for name in sheets):
            notes.append("지원이라는 시트 이름이 없어요.")
    if game == "lordsnine" and not any("내판" in name for name in sheets):
        notes.append("내판 순번이라는 시트 이름이 없어요.")
    return notes


def _line(row: sqlite3.Row) -> dict:
    amount = row["amount_minor"]
    return {
        "day": row["occurred_on"] or "",
        "label": row["label"],
        "amount": amount,
        "sheet": row["sheet"],
        "note": row["note"] or "",
    }


def _take(rows: list[dict]) -> list[dict]:
    return rows[:LIMIT]


def build_frame(guild_id: str, db_path=None) -> dict:
    bound = GUILDS.get(guild_id)
    if bound is None:
        payload = _empty(guild_id, "", "")
        payload["ok"] = False
        payload["reason"] = "unknown"
        return payload
    game, label = bound
    path = convert_db_path(db_path)
    if not path.is_file():
        return _empty(guild_id, game, label)
    conn = open_convert_db(path)
    try:
        count = conn.execute(
            "SELECT COUNT(*) FROM sheet_records WHERE guild_id = ?",
            (guild_id,),
        ).fetchone()[0]
        if count == 0:
            return _empty(guild_id, game, label)
        sheets = [
            row["label"]
            for row in conn.execute(
                """SELECT label FROM sheet_records
                   WHERE guild_id = ? AND note = 'frame:sheet'
                   ORDER BY label""",
                (guild_id,),
            )
        ]
        content = conn.execute(
            """SELECT occurred_on, label, amount_minor, sheet, note, kind
               FROM sheet_records
               WHERE guild_id = ? AND note != 'frame:sheet'
               ORDER BY occurred_on DESC, record_id DESC""",
            (guild_id,),
        ).fetchall()
        self_status = []
        bank = []
        support = []
        checks = []
        warehouse = []
        roster = []
        memo = []
        for row in content:
            note = row["note"] or ""
            line = _line(row)
            if note == "frame:check":
                checks.append(line)
            elif note == "frame:support":
                support.append(line)
            elif note == "frame:warehouse":
                warehouse.append(line)
            elif note == "frame:memo":
                memo.append(line)
            elif note == "frame:roster":
                roster.append({"label": row["label"], "combat": "아직 연결 전"})
            elif note in {"frame:item", "frame:attend"} or row["kind"] in {"participation", "raid", "loot"}:
                if note.startswith("frame:") and note not in {"frame:item", "frame:attend"}:
                    continue
                self_status.append(line)
            elif row["kind"] == "bank":
                bank.append(line)
            elif row["kind"] == "payout":
                line["note"] = "입출금"
                bank.append(line)
        specs = conn.execute(
            """SELECT display_name, written_value FROM character_specs
               WHERE guild_id = ? AND kind = 'combat_power' AND amount_effect = 'none'
               ORDER BY display_name""",
            (guild_id,),
        ).fetchall()
        if specs:
            seen = set()
            merged = []
            for row in specs:
                seen.add(row["display_name"])
                merged.append(
                    {
                        "label": row["display_name"],
                        "combat": row["written_value"] or "아직 연결 전",
                    }
                )
            for item in roster:
                if item["label"] not in seen:
                    merged.append(item)
            roster = merged
        combat = "아직 연결 전"
        if any(item["combat"] not in {"", "아직 연결 전"} for item in roster):
            combat = "명단에 있어요"
        posted_share = conn.execute(
            """SELECT SUM(amount_minor) FROM ledger_entries
               WHERE guild_id = ? AND kind = 'member'""",
            (guild_id,),
        ).fetchone()[0]
        posted_bank = conn.execute(
            """SELECT SUM(amount_minor) FROM ledger_entries
               WHERE guild_id = ? AND kind = 'remainder'""",
            (guild_id,),
        ).fetchone()[0]
        return {
            "ok": True,
            "reason": "loaded",
            "guild": guild_id,
            "game": game,
            "game_label": label,
            "records": count,
            "empty_frame": False,
            "amount_effect": "none",
            "sheet_reader": "secondary",
            "posted_share": posted_share,
            "posted_bank": posted_bank,
            "combat": combat,
            "gaps": _gaps(game, sheets),
            "self_status": _take(self_status),
            "bank": _take(bank),
            "support": _take(support),
            "checks": _take(checks),
            "warehouse": _take(warehouse),
            "roster": roster[:LIMIT],
            "memo": _take(memo),
            "sheets": sheets[:80],
        }
    finally:
        conn.close()


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    guild_id = args[0] if args else ""
    try:
        payload = build_frame(guild_id)
    except Exception:
        payload = _empty(guild_id, "", "")
        payload["ok"] = False
        payload["reason"] = "failed"
    sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
    return 0 if payload.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
