"""Import gate, equal-split settlement, and guild-scoped read model.

Mapping proposals pass through the shipped contract checker. Amounts are posted
only by this module after a different person approves a draft run.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sqlite3
import uuid
from pathlib import Path

from examples.adapters import EXTRACTORS
from examples.adapters.common import load_contract

ROOT = Path(__file__).resolve().parents[2]
CHECK_PATH = ROOT / "check" / "check_mapping_proposal.py"


class ServiceError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _checker():
    spec = importlib.util.spec_from_file_location("guildops_check_mapping_proposal", CHECK_PATH)
    if spec is None or spec.loader is None:
        raise ServiceError("checker_unavailable")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def new_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:12]}"


def file_hash(payload: bytes) -> str:
    return "sha256:" + hashlib.sha256(payload).hexdigest()


def split_even(budget_minor: int, participant_ids: list[str]) -> tuple[list[tuple[str, int]], int]:
    minor = _minor(budget_minor)
    if not participant_ids:
        raise ServiceError("participants_required")
    if len(participant_ids) != len(set(participant_ids)):
        raise ServiceError("duplicate_participant")
    count = len(participant_ids)
    base = minor // count
    remainder = minor - (base * count)
    return [(participant_id, base) for participant_id in participant_ids], remainder


def _minor(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ServiceError("amount_not_integer")
    if value < 0:
        raise ServiceError("amount_negative")
    return value


def _role(conn: sqlite3.Connection, guild_id: str, user_id: str) -> str | None:
    return conn.execute(
        "SELECT role FROM memberships WHERE guild_id = ? AND user_id = ?",
        (guild_id, user_id),
    ).fetchone()


def require_role(conn: sqlite3.Connection, guild_id: str, user_id: str, roles: set[str]) -> str:
    row = _role(conn, guild_id, user_id)
    if row is None or row["role"] not in roles:
        raise ServiceError("forbidden")
    return row["role"]


def _audit(conn, guild_id: str, actor_id: str, action: str, target_id: str, detail: str) -> None:
    conn.execute(
        "INSERT INTO audit_events (audit_id, guild_id, actor_id, action, target_id, detail) VALUES (?, ?, ?, ?, ?, ?)",
        (new_id("audit"), guild_id, actor_id, action, target_id, detail),
    )


def _issue(conn, guild_id: str, batch_id: str | None, code: str, detail: str) -> None:
    conn.execute(
        "INSERT INTO validation_issues (issue_id, batch_id, guild_id, code, detail, status) VALUES (?, ?, ?, ?, ?, 'open')",
        (new_id("issue"), batch_id, guild_id, code, detail),
    )


def _spec_rows(payload: dict) -> list[dict]:
    rows = []
    for key in ("specs", "points", "bank_candidates"):
        rows.extend(payload.get(key) or [])
    return [row for row in rows if row.get("kind") in {"combat_power", "points", "bank"}]


def persist_extracted_specs(conn, guild_id: str, sheet: str, payload: dict, batch_id: str | None = None) -> int:
    written = 0
    for spec in _spec_rows(payload):
        matches = conn.execute(
            "SELECT character_id FROM characters WHERE guild_id = ? AND display_name = ?",
            (guild_id, spec["display_name"]),
        ).fetchall()
        character_id = matches[0]["character_id"] if len(matches) == 1 else None
        written_value = spec.get("written_value") or ""
        status = spec.get("status") or ("recorded" if written_value else "unconnected")
        conn.execute(
            """INSERT INTO character_specs
               (spec_id, guild_id, batch_id, display_name, character_id, kind, written_value,
                merge_destination, source_sheet, source_cell, status, amount_effect)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'none')""",
            (
                new_id("spec"),
                guild_id,
                batch_id,
                spec["display_name"],
                character_id,
                spec["kind"],
                written_value,
                spec["merge_destination"],
                sheet,
                spec.get("cell") or "",
                status,
            ),
        )
        written += 1
    return written


def stage_sheet(conn, *, guild_id: str, game_key: str, sheet: str, cells: dict, actor_id: str, file_bytes: bytes) -> dict:
    require_role(conn, guild_id, actor_id, {"operator"})
    guild = conn.execute("SELECT game_key FROM guilds WHERE guild_id = ?", (guild_id,)).fetchone()
    if guild is None:
        raise ServiceError("guild_missing")
    if guild["game_key"] != game_key:
        raise ServiceError("guild_game_mismatch")
    if game_key not in EXTRACTORS:
        raise ServiceError("game_key_not_allowed")
    digest = file_hash(file_bytes)
    existing = conn.execute(
        "SELECT batch_id, status FROM import_batches WHERE guild_id = ? AND file_hash = ? AND sheet = ?",
        (guild_id, digest, sheet),
    ).fetchone()
    if existing is not None:
        return {"batch_id": existing["batch_id"], "status": existing["status"], "idempotent": True}
    contract = load_contract()
    extracted = EXTRACTORS[game_key](contract, sheet, cells, digest)
    reasons = _checker().evaluate_proposal(extracted["proposal"], contract)
    status = "review_required" if not reasons else "rejected"
    batch_id = new_id("batch")
    with conn:
        conn.execute(
            """INSERT INTO import_batches
               (batch_id, guild_id, game_key, file_hash, sheet, status, proposal_json, payload_json, checker_reasons, created_by)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                batch_id,
                guild_id,
                game_key,
                digest,
                sheet,
                status,
                json.dumps(extracted["proposal"], ensure_ascii=False, sort_keys=True),
                json.dumps(extracted["payload"], ensure_ascii=False, sort_keys=True),
                json.dumps(reasons),
                actor_id,
            ),
        )
        for ref, raw in sorted(cells.items()):
            conn.execute(
                "INSERT INTO source_refs (source_ref_id, batch_id, sheet, cell, raw_value) VALUES (?, ?, ?, ?, ?)",
                (new_id("ref"), batch_id, sheet, ref, str(raw)),
            )
        for issue in extracted["issues"]:
            _issue(conn, guild_id, batch_id, issue["code"], issue["detail"])
        for reason in reasons:
            _issue(conn, guild_id, batch_id, reason, "mapping proposal rejected by the contract check")
        _audit(conn, guild_id, actor_id, "stage_import", batch_id, status)
    return {"batch_id": batch_id, "status": status, "idempotent": False, "reasons": reasons}


def approve_mapping(conn, batch_id: str, actor_id: str) -> dict:
    batch = conn.execute("SELECT * FROM import_batches WHERE batch_id = ?", (batch_id,)).fetchone()
    if batch is None:
        raise ServiceError("batch_missing")
    require_role(conn, batch["guild_id"], actor_id, {"approver"})
    if actor_id == batch["created_by"]:
        raise ServiceError("approver_must_differ")
    if batch["status"] == "mapping_approved":
        return {"batch_id": batch_id, "status": batch["status"], "idempotent": True}
    if batch["status"] != "review_required":
        raise ServiceError("mapping_not_pending")
    payload = json.loads(batch["payload_json"])
    written = {"events": 0, "participations": 0, "trades": 0, "specs": 0}
    with conn:
        event_ids = {}
        for event in payload["events"]:
            event_id = new_id("event")
            event_ids[event["event_key"]] = event_id
            conn.execute(
                """INSERT INTO events (event_id, guild_id, name, occurred_on, boss_name, source_batch_id, origin)
                   VALUES (?, ?, ?, ?, ?, ?, 'import')""",
                (event_id, batch["guild_id"], event["name"], event.get("occurred_on", ""), event.get("boss_name", ""), batch_id),
            )
            written["events"] += 1
        for row in payload["participations"]:
            matches = conn.execute(
                "SELECT character_id FROM characters WHERE guild_id = ? AND display_name = ?",
                (batch["guild_id"], row["display_name"]),
            ).fetchall()
            if len(matches) != 1:
                code = "ambiguous_name" if len(matches) > 1 else "unresolved_character"
                _issue(conn, batch["guild_id"], batch_id, code, row["display_name"])
                continue
            conn.execute(
                """INSERT INTO participations (participation_id, event_id, character_id, status)
                   VALUES (?, ?, ?, ?)""",
                (new_id("part"), event_ids[row["event_key"]], matches[0]["character_id"], row["status"]),
            )
            written["participations"] += 1
        policy = payload.get("policy")
        if policy:
            conn.execute(
                """INSERT INTO policy_versions
                   (policy_version_id, guild_id, policy_type, params_json, status, note)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (
                    new_id("policy"),
                    batch["guild_id"],
                    policy["policy_type"],
                    json.dumps(policy["params"], ensure_ascii=False, sort_keys=True),
                    policy["status"],
                    policy["note"],
                ),
            )
        for trade in payload["trades"]:
            conn.execute(
                """INSERT INTO trades
                   (trade_id, guild_id, batch_id, item_label, written_amount_text, formula_text, status)
                   VALUES (?, ?, ?, ?, ?, ?, 'unresolved')""",
                (new_id("trade"), batch["guild_id"], batch_id, trade["item_label"], trade["written_amount_text"], trade["formula_text"]),
            )
            written["trades"] += 1
        for spec in _spec_rows(payload):
            matches = conn.execute(
                "SELECT character_id FROM characters WHERE guild_id = ? AND display_name = ?",
                (batch["guild_id"], spec["display_name"]),
            ).fetchall()
            if len(matches) != 1:
                code = "ambiguous_name" if len(matches) > 1 else "unresolved_character"
                _issue(conn, batch["guild_id"], batch_id, code, spec["display_name"])
        written["specs"] += persist_extracted_specs(conn, batch["guild_id"], batch["sheet"], payload, batch_id)
        conn.execute("UPDATE import_batches SET status = 'mapping_approved' WHERE batch_id = ?", (batch_id,))
        _audit(conn, batch["guild_id"], actor_id, "approve_mapping", batch_id, json.dumps(written))
    return {"batch_id": batch_id, "status": "mapping_approved", "idempotent": False, "written": written}


def create_equal_split(
    conn,
    *,
    guild_id: str,
    event_name: str,
    participant_ids: list[str],
    budget_minor: int,
    currency: str,
    actor_id: str,
    event_id: str | None = None,
) -> dict:
    require_role(conn, guild_id, actor_id, {"operator"})
    if not isinstance(currency, str) or not currency.strip():
        raise ServiceError("currency_required")
    if event_id is None and (not isinstance(event_name, str) or not event_name.strip()):
        raise ServiceError("event_name_required")
    if event_id is not None and (not isinstance(event_id, str) or not event_id.strip()):
        raise ServiceError("event_outside_guild")
    lines, remainder = split_even(budget_minor, participant_ids)
    if sum(amount for _, amount in lines) + remainder != budget_minor:
        raise ServiceError("invariant_broken")
    policy = conn.execute(
        """SELECT policy_version_id FROM policy_versions
           WHERE guild_id = ? AND policy_type = 'equal_split' AND status = 'active_for_new_events'""",
        (guild_id,),
    ).fetchone()
    if policy is None:
        raise ServiceError("equal_split_policy_missing")
    for character_id, _amount in lines:
        row = conn.execute(
            "SELECT guild_id FROM characters WHERE character_id = ?",
            (character_id,),
        ).fetchone()
        if row is None or row["guild_id"] != guild_id:
            raise ServiceError("participant_outside_guild")
    run_id = new_id("run")
    with conn:
        if event_id is None:
            event_id = new_id("event")
            conn.execute(
                """INSERT INTO events (event_id, guild_id, name, occurred_on, boss_name, source_batch_id, origin)
                   VALUES (?, ?, ?, '', '', NULL, 'operator_entry')""",
                (event_id, guild_id, event_name.strip()),
            )
        else:
            event = conn.execute("SELECT guild_id FROM events WHERE event_id = ?", (event_id,)).fetchone()
            if event is None or event["guild_id"] != guild_id:
                raise ServiceError("event_outside_guild")
        conn.execute(
            """INSERT INTO settlement_runs
               (run_id, guild_id, event_id, policy_version_id, budget_minor, remainder_minor, currency, status, created_by)
               VALUES (?, ?, ?, ?, ?, ?, ?, 'draft', ?)""",
            (run_id, guild_id, event_id, policy["policy_version_id"], budget_minor, remainder, currency.strip(), actor_id),
        )
        for character_id, amount in lines:
            conn.execute(
                "INSERT INTO settlement_lines (line_id, run_id, character_id, amount_minor) VALUES (?, ?, ?, ?)",
                (new_id("line"), run_id, character_id, amount),
            )
            if conn.execute(
                "SELECT participation_id FROM participations WHERE event_id = ? AND character_id = ?",
                (event_id, character_id),
            ).fetchone() is None:
                conn.execute(
                    "INSERT INTO participations (participation_id, event_id, character_id, status) VALUES (?, ?, ?, 'present')",
                    (new_id("part"), event_id, character_id),
                )
        _audit(conn, guild_id, actor_id, "create_settlement", run_id, f"remainder_minor:{remainder}")
    return {"run_id": run_id, "event_id": event_id, "remainder_minor": remainder, "line_count": len(lines), "status": "draft"}


def create_tonight_split(
    conn,
    *,
    guild_id: str,
    actor_id: str,
    participant_ids: list[str],
    boss_name: str,
    sale_minor: int,
    occurred_on: str,
) -> dict:
    require_role(conn, guild_id, actor_id, {"operator"})
    name = (boss_name or "").strip() or "오늘 보탐"
    created = create_equal_split(
        conn,
        guild_id=guild_id,
        event_name=name,
        participant_ids=participant_ids,
        budget_minor=sale_minor,
        currency="sale",
        actor_id=actor_id,
    )
    with conn:
        conn.execute(
            "UPDATE events SET occurred_on = ?, boss_name = ? WHERE event_id = ?",
            ((occurred_on or "").strip(), name, created["event_id"]),
        )
    created["boss_name"] = name
    created["occurred_on"] = (occurred_on or "").strip()
    return created


def approve_settlement(conn, run_id: str, actor_id: str) -> dict:
    run = conn.execute("SELECT * FROM settlement_runs WHERE run_id = ?", (run_id,)).fetchone()
    if run is None:
        raise ServiceError("run_missing")
    if actor_id == run["created_by"]:
        raise ServiceError("approver_must_differ")
    require_role(conn, run["guild_id"], actor_id, {"approver"})
    if run["status"] == "approved":
        return {"run_id": run_id, "status": "approved", "idempotent": True}
    if run["status"] != "draft":
        raise ServiceError("settlement_not_draft")
    with conn:
        conn.execute(
            "UPDATE settlement_runs SET status = 'approved', approved_by = ? WHERE run_id = ?",
            (actor_id, run_id),
        )
        _audit(conn, run["guild_id"], actor_id, "approve_settlement", run_id, "approved")
    return {"run_id": run_id, "status": "approved", "idempotent": False}


def post_settlement(conn, run_id: str, actor_id: str, idempotency_key: str) -> dict:
    if not isinstance(idempotency_key, str) or not idempotency_key.strip():
        raise ServiceError("idempotency_key_required")
    run = conn.execute("SELECT * FROM settlement_runs WHERE run_id = ?", (run_id,)).fetchone()
    if run is None:
        raise ServiceError("run_missing")
    require_role(conn, run["guild_id"], actor_id, {"operator", "approver"})
    existing = conn.execute(
        "SELECT entry_id FROM ledger_entries WHERE run_id = ?",
        (run_id,),
    ).fetchall()
    if existing:
        return {"run_id": run_id, "status": "posted", "entry_count": len(existing), "idempotent": True}
    if run["status"] != "approved":
        raise ServiceError("settlement_not_approved")
    lines = conn.execute(
        "SELECT character_id, amount_minor FROM settlement_lines WHERE run_id = ? ORDER BY character_id",
        (run_id,),
    ).fetchall()
    total = sum(row["amount_minor"] for row in lines) + run["remainder_minor"]
    if total != run["budget_minor"]:
        raise ServiceError("invariant_broken")
    key = idempotency_key.strip()
    with conn:
        for row in lines:
            conn.execute(
                """INSERT INTO ledger_entries
                   (entry_id, run_id, guild_id, character_id, amount_minor, kind, idempotency_key)
                   VALUES (?, ?, ?, ?, ?, 'credit', ?)""",
                (new_id("ledger"), run_id, run["guild_id"], row["character_id"], row["amount_minor"], key),
            )
        if run["remainder_minor"]:
            conn.execute(
                """INSERT INTO ledger_entries
                   (entry_id, run_id, guild_id, character_id, amount_minor, kind, idempotency_key)
                   VALUES (?, ?, ?, NULL, ?, 'remainder', ?)""",
                (new_id("ledger"), run_id, run["guild_id"], run["remainder_minor"], key),
            )
        conn.execute(
            "UPDATE settlement_runs SET status = 'posted', idempotency_key = ? WHERE run_id = ?",
            (key, run_id),
        )
        _audit(conn, run["guild_id"], actor_id, "post_settlement", run_id, key)
    count = conn.execute("SELECT COUNT(*) FROM ledger_entries WHERE run_id = ?", (run_id,)).fetchone()[0]
    return {"run_id": run_id, "status": "posted", "entry_count": count, "idempotent": False}


def correct_posted(conn, run_id: str, actor_id: str, reason: str) -> dict:
    if not isinstance(reason, str) or not reason.strip():
        raise ServiceError("correction_reason_required")
    run = conn.execute("SELECT * FROM settlement_runs WHERE run_id = ?", (run_id,)).fetchone()
    if run is None:
        raise ServiceError("run_missing")
    require_role(conn, run["guild_id"], actor_id, {"approver"})
    if run["status"] != "posted":
        raise ServiceError("settlement_not_posted")
    originals = conn.execute(
        "SELECT entry_id, character_id, amount_minor, kind FROM ledger_entries WHERE run_id = ? AND kind != 'adjustment' ORDER BY entry_id",
        (run_id,),
    ).fetchall()
    before = {row["entry_id"]: row["amount_minor"] for row in originals}
    key = f"correction:{run_id}"
    already = conn.execute(
        "SELECT COUNT(*) FROM ledger_entries WHERE run_id = ? AND kind = 'adjustment'",
        (run_id,),
    ).fetchone()[0]
    if already:
        return {"run_id": run_id, "adjustment_count": already, "idempotent": True, "unchanged": before}
    with conn:
        for row in originals:
            conn.execute(
                """INSERT INTO ledger_entries
                   (entry_id, run_id, guild_id, character_id, amount_minor, kind, idempotency_key)
                   VALUES (?, ?, ?, ?, ?, 'adjustment', ?)""",
                (new_id("ledger"), run_id, run["guild_id"], row["character_id"], -row["amount_minor"], key),
            )
        _audit(conn, run["guild_id"], actor_id, "correct_settlement", run_id, reason.strip())
    after = {
        row["entry_id"]: row["amount_minor"]
        for row in conn.execute(
            "SELECT entry_id, amount_minor FROM ledger_entries WHERE kind != 'adjustment' AND run_id = ?",
            (run_id,),
        )
    }
    if after != before:
        raise ServiceError("correction_overwrote_original")
    return {"run_id": run_id, "adjustment_count": len(originals), "idempotent": False, "unchanged": before}


_EVENT_KINDS = frozenset({"boss", "siege", "fortress", "invasion", "other"})
_PARTICIPATION = frozenset({"present", "unmarked"})
_GRADE_STATUS = frozenset({"review_required", "kept"})


def scenario_week(occurred_on: str) -> int | None:
    if not isinstance(occurred_on, str) or len(occurred_on) < 10 or not occurred_on.startswith("2026-11-"):
        return None
    day_text = occurred_on[8:10]
    if not day_text.isdigit():
        return None
    day = int(day_text)
    if day < 2 or day > 27:
        return None
    return ((day - 2) // 7) + 1


def add_boss_time(
    conn,
    *,
    guild_id: str,
    actor_id: str,
    name: str,
    occurred_on: str,
    starts_at: str,
    event_kind: str,
    boss_name: str = "",
) -> dict:
    require_role(conn, guild_id, actor_id, {"operator"})
    if event_kind not in _EVENT_KINDS:
        raise ServiceError("event_kind_invalid")
    if not isinstance(name, str) or not name.strip():
        raise ServiceError("schedule_required")
    if not isinstance(occurred_on, str) or not occurred_on.strip():
        raise ServiceError("schedule_required")
    if not isinstance(starts_at, str) or not starts_at.strip():
        raise ServiceError("schedule_required")
    event_id = new_id("event")
    with conn:
        conn.execute(
            """INSERT INTO events
               (event_id, guild_id, name, occurred_on, boss_name, source_batch_id, origin, event_kind, starts_at)
               VALUES (?, ?, ?, ?, ?, NULL, 'operator_entry', ?, ?)""",
            (event_id, guild_id, name.strip(), occurred_on.strip(), (boss_name or "").strip(), event_kind, starts_at.strip()),
        )
        _audit(conn, guild_id, actor_id, "add_boss_time", event_id, starts_at.strip())
    return {"event_id": event_id, "status": "recorded"}


def record_participation(conn, *, guild_id: str, actor_id: str, event_id: str, character_id: str, status: str) -> dict:
    require_role(conn, guild_id, actor_id, {"operator"})
    if status not in _PARTICIPATION:
        raise ServiceError("participation_status_invalid")
    event = conn.execute("SELECT guild_id FROM events WHERE event_id = ?", (event_id,)).fetchone()
    character = conn.execute("SELECT guild_id FROM characters WHERE character_id = ?", (character_id,)).fetchone()
    if event is None or event["guild_id"] != guild_id or character is None or character["guild_id"] != guild_id:
        raise ServiceError("participant_outside_guild")
    with conn:
        existing = conn.execute(
            "SELECT participation_id FROM participations WHERE event_id = ? AND character_id = ?",
            (event_id, character_id),
        ).fetchone()
        if existing is None:
            conn.execute(
                "INSERT INTO participations (participation_id, event_id, character_id, status) VALUES (?, ?, ?, ?)",
                (new_id("part"), event_id, character_id, status),
            )
        else:
            conn.execute(
                "UPDATE participations SET status = ? WHERE participation_id = ?",
                (status, existing["participation_id"]),
            )
        _audit(conn, guild_id, actor_id, "record_participation", event_id, status)
    return {"event_id": event_id, "character_id": character_id, "status": status}


def set_item_grade_status(conn, *, guild_id: str, actor_id: str, item_id: str, grade_status: str) -> dict:
    require_role(conn, guild_id, actor_id, {"operator"})
    if grade_status not in _GRADE_STATUS:
        raise ServiceError("grade_status_invalid")
    item = conn.execute("SELECT guild_id, grade FROM items WHERE item_id = ?", (item_id,)).fetchone()
    if item is None or item["guild_id"] != guild_id:
        raise ServiceError("item_outside_guild")
    with conn:
        conn.execute("UPDATE items SET grade_status = ? WHERE item_id = ?", (grade_status, item_id))
        _audit(conn, guild_id, actor_id, "set_item_grade_status", item_id, grade_status)
    return {"item_id": item_id, "grade": item["grade"], "grade_status": grade_status}


def refuse_pool_character_payout(conn, payout_id: str, actor_id: str, character_id: str | None, amount_minor: int | None) -> dict:
    row = conn.execute("SELECT * FROM payouts WHERE payout_id = ?", (payout_id,)).fetchone()
    if row is None:
        raise ServiceError("payout_missing")
    require_role(conn, row["guild_id"], actor_id, {"operator"})
    has_character = isinstance(character_id, str) and bool(character_id.strip())
    has_amount = amount_minor is not None
    if row["kind"] in {"tax", "siege_pool"} and (has_character or has_amount):
        raise ServiceError("pool_not_character_payout")
    raise ServiceError("pool_stays_unresolved")


def _week_rows(rows, number: int, field: str = "occurred_on"):
    return [row for row in rows if scenario_week(row[field]) == number]


def operating_index(conn) -> dict:
    """Games, roles, and the loaded month. This is the local index, not a member session."""
    games = []
    for guild in conn.execute("SELECT guild_id, game_key, display_name FROM guilds ORDER BY game_key"):
        roles = conn.execute(
            """SELECT memberships.role AS role, memberships.user_id AS user_id, users.display_name AS display_name
               FROM memberships JOIN users ON users.user_id = memberships.user_id
               WHERE memberships.guild_id = ?""",
            (guild["guild_id"],),
        ).fetchall()
        unresolved = []
        for pool in conn.execute(
            "SELECT kind, character_id, amount_minor, status FROM payouts WHERE guild_id = ? ORDER BY kind",
            (guild["guild_id"],),
        ):
            unresolved.append({
                "kind": pool["kind"],
                "status": pool["status"],
                "amount_minor": pool["amount_minor"],
                "character_id": pool["character_id"],
            })
        for trade in conn.execute("SELECT status, formula_text FROM trades WHERE guild_id = ?", (guild["guild_id"],)):
            unresolved.append({
                "kind": "formula",
                "status": trade["status"],
                "formula_text": trade["formula_text"],
                "amount_minor": None,
            })
        for opening in conn.execute(
            "SELECT amount_minor, status FROM opening_balances WHERE guild_id = ?",
            (guild["guild_id"],),
        ):
            unresolved.append({"kind": "opening_balance", "status": opening["status"], "amount_minor": opening["amount_minor"]})
        for policy in conn.execute(
            "SELECT policy_type, status FROM policy_versions WHERE guild_id = ? AND status = 'review_required'",
            (guild["guild_id"],),
        ):
            unresolved.append({"kind": policy["policy_type"], "status": policy["status"], "amount_minor": None})
        games.append({
            "game_key": guild["game_key"],
            "guild_id": guild["guild_id"],
            "guild_name": guild["display_name"],
            "roles": [
                {"role": row["role"], "user_id": row["user_id"], "display_name": row["display_name"]}
                for row in sorted(roles, key=lambda row: {"operator": 0, "approver": 1, "member": 2}[row["role"]])
            ],
            "unresolved": unresolved,
        })
    events = conn.execute(
        """SELECT events.event_id, events.guild_id, events.name, events.occurred_on, events.event_kind,
                  events.starts_at, events.origin, events.source_batch_id, guilds.game_key
           FROM events JOIN guilds ON guilds.guild_id = events.guild_id
           ORDER BY events.occurred_on, events.event_id"""
    ).fetchall()
    posted = conn.execute(
        """SELECT settlement_runs.budget_minor, settlement_runs.remainder_minor, events.occurred_on,
                  events.guild_id, events.name
           FROM settlement_runs JOIN events ON events.event_id = settlement_runs.event_id
           WHERE settlement_runs.status = 'posted'"""
    ).fetchall()
    unmarked = conn.execute(
        """SELECT events.occurred_on, events.guild_id
           FROM participations JOIN events ON events.event_id = participations.event_id
           WHERE participations.status = 'unmarked'"""
    ).fetchall()
    weeks = []
    for number in range(1, 5):
        week_events = _week_rows(events, number)
        week_posted = _week_rows(posted, number)
        guild_ids = {row["guild_id"] for row in week_events}
        unsettled = False
        formula = False
        opening = False
        pools = []
        for guild_id in sorted(guild_ids):
            has_posted = any(row["guild_id"] == guild_id for row in week_posted)
            policies = conn.execute(
                "SELECT policy_type, status FROM policy_versions WHERE guild_id = ?",
                (guild_id,),
            ).fetchall()
            if any(row["policy_type"] == "boss_points" and row["status"] == "review_required" for row in policies) and not has_posted:
                unsettled = True
            linked = any(row["guild_id"] == guild_id and row["source_batch_id"] for row in week_events)
            if linked and conn.execute(
                "SELECT 1 FROM trades WHERE guild_id = ? AND status = 'unresolved'",
                (guild_id,),
            ).fetchone():
                formula = True
            if linked and conn.execute(
                """SELECT 1 FROM opening_balances
                   WHERE guild_id = ? AND status = 'unresolved' AND amount_minor IS NULL""",
                (guild_id,),
            ).fetchone():
                opening = True
            kinds = {row["event_kind"] for row in week_events if row["guild_id"] == guild_id}
            if kinds & {"siege", "fortress"}:
                for pool in conn.execute(
                    """SELECT kind, amount_minor, status FROM payouts
                       WHERE guild_id = ? AND kind IN ('tax', 'siege_pool') AND status = 'unresolved'
                       ORDER BY kind""",
                    (guild_id,),
                ):
                    pools.append({"kind": pool["kind"], "amount_minor": pool["amount_minor"], "status": pool["status"], "guild_id": guild_id})
        weeks.append({
            "week": number,
            "events": [
                {
                    "name": row["name"],
                    "game_key": row["game_key"],
                    "guild_id": row["guild_id"],
                    "occurred_on": row["occurred_on"],
                    "starts_at": row["starts_at"],
                    "event_kind": row["event_kind"],
                    "origin": row["origin"],
                }
                for row in week_events
            ],
            "posted": [
                {
                    "name": row["name"],
                    "guild_id": row["guild_id"],
                    "budget_minor": row["budget_minor"],
                    "remainder_minor": row["remainder_minor"],
                }
                for row in week_posted
            ],
            "unmarked": len(_week_rows(unmarked, number)),
            "unsettled": unsettled,
            "formula_unapplied": formula,
            "opening_unresolved": opening,
            "pools": pools,
        })
    return {"games": games, "weeks": weeks}


def _guild_operations(conn, guild_id: str) -> dict:
    guild = conn.execute("SELECT game_key, display_name FROM guilds WHERE guild_id = ?", (guild_id,)).fetchone()
    members = conn.execute(
        """SELECT memberships.role AS role, memberships.user_id AS user_id, users.display_name AS display_name
           FROM memberships JOIN users ON users.user_id = memberships.user_id
           WHERE memberships.guild_id = ?""",
        (guild_id,),
    ).fetchall()
    characters = conn.execute(
        "SELECT character_id, display_name FROM characters WHERE guild_id = ? ORDER BY display_name",
        (guild_id,),
    ).fetchall()
    events = conn.execute(
        """SELECT event_id, name, occurred_on, boss_name, origin, event_kind, starts_at, source_batch_id
           FROM events WHERE guild_id = ? ORDER BY occurred_on, event_id""",
        (guild_id,),
    ).fetchall()
    participation_rows = conn.execute(
        """SELECT participations.event_id, participations.status, characters.character_id, characters.display_name
           FROM participations
           JOIN characters ON characters.character_id = participations.character_id
           JOIN events ON events.event_id = participations.event_id
           WHERE events.guild_id = ?
           ORDER BY characters.display_name""",
        (guild_id,),
    ).fetchall()
    by_event: dict[str, list] = {}
    for row in participation_rows:
        by_event.setdefault(row["event_id"], []).append({
            "character_id": row["character_id"],
            "display_name": row["display_name"],
            "status": row["status"],
        })
    items = conn.execute(
        "SELECT item_id, item_name, grade, grade_status FROM items WHERE guild_id = ? ORDER BY item_name",
        (guild_id,),
    ).fetchall()
    pools = conn.execute(
        "SELECT payout_id, kind, character_id, amount_minor, status FROM payouts WHERE guild_id = ? ORDER BY kind",
        (guild_id,),
    ).fetchall()
    trades = conn.execute(
        "SELECT trade_id, item_label, formula_text, status FROM trades WHERE guild_id = ? ORDER BY trade_id",
        (guild_id,),
    ).fetchall()
    opening = conn.execute(
        "SELECT opening_id, amount_minor, currency, status FROM opening_balances WHERE guild_id = ?",
        (guild_id,),
    ).fetchall()
    policies = conn.execute(
        "SELECT policy_type, status, note FROM policy_versions WHERE guild_id = ? ORDER BY policy_type",
        (guild_id,),
    ).fetchall()
    evidence = conn.execute(
        "SELECT note FROM evidence WHERE guild_id = ? ORDER BY evidence_id",
        (guild_id,),
    ).fetchall()
    return {
        "game_key": guild["game_key"],
        "guild_name": guild["display_name"],
        "members": [
            {"role": row["role"], "user_id": row["user_id"], "display_name": row["display_name"]}
            for row in sorted(members, key=lambda row: {"operator": 0, "approver": 1, "member": 2}[row["role"]])
        ],
        "characters": [{"character_id": row["character_id"], "display_name": row["display_name"]} for row in characters],
        "schedule": [
            {
                "event_id": row["event_id"],
                "name": row["name"],
                "occurred_on": row["occurred_on"],
                "boss_name": row["boss_name"],
                "origin": row["origin"],
                "event_kind": row["event_kind"],
                "starts_at": row["starts_at"],
                "week": scenario_week(row["occurred_on"]),
                "participations": by_event.get(row["event_id"], []),
            }
            for row in events
        ],
        "items": [
            {"item_id": row["item_id"], "item_name": row["item_name"], "grade": row["grade"], "grade_status": row["grade_status"]}
            for row in items
        ],
        "pools": [
            {
                "payout_id": row["payout_id"],
                "kind": row["kind"],
                "character_id": row["character_id"],
                "amount_minor": row["amount_minor"],
                "status": row["status"],
            }
            for row in pools
        ],
        "trades": [
            {"trade_id": row["trade_id"], "item_label": row["item_label"], "formula_text": row["formula_text"], "status": row["status"]}
            for row in trades
        ],
        "opening_balances": [
            {"opening_id": row["opening_id"], "amount_minor": row["amount_minor"], "currency": row["currency"], "status": row["status"]}
            for row in opening
        ],
        "policies": [{"policy_type": row["policy_type"], "status": row["status"], "note": row["note"]} for row in policies],
        "evidence": [row["note"] for row in evidence],
    }


def read_guild(conn, actor_id: str, guild_id: str) -> dict:
    row = _role(conn, guild_id, actor_id)
    if row is None:
        return {"allowed": False, "guild_id": guild_id}
    settlements = []
    runs = conn.execute(
        """SELECT run_id, budget_minor, remainder_minor, currency, status, event_id
           FROM settlement_runs WHERE guild_id = ? AND status = 'posted' ORDER BY run_id""",
        (guild_id,),
    ).fetchall()
    for run in runs:
        event = conn.execute(
            "SELECT name, origin, source_batch_id, occurred_on, event_kind FROM events WHERE event_id = ?",
            (run["event_id"],),
        ).fetchone()
        policy = conn.execute(
            """SELECT policy_type FROM policy_versions
               WHERE policy_version_id = (SELECT policy_version_id FROM settlement_runs WHERE run_id = ?)""",
            (run["run_id"],),
        ).fetchone()
        lines = conn.execute(
            """SELECT characters.display_name, settlement_lines.amount_minor
               FROM settlement_lines JOIN characters ON characters.character_id = settlement_lines.character_id
               WHERE settlement_lines.run_id = ? ORDER BY characters.display_name""",
            (run["run_id"],),
        ).fetchall()
        ledger = conn.execute(
            """SELECT characters.display_name AS display_name, ledger_entries.amount_minor, ledger_entries.kind
               FROM ledger_entries
               LEFT JOIN characters ON characters.character_id = ledger_entries.character_id
               WHERE ledger_entries.run_id = ? AND ledger_entries.kind != 'adjustment'
               ORDER BY ledger_entries.kind, characters.display_name""",
            (run["run_id"],),
        ).fetchall()
        source_cells = []
        if event["source_batch_id"]:
            source_cells = [
                {"sheet": ref["sheet"], "cell": ref["cell"], "raw_value": ref["raw_value"]}
                for ref in conn.execute(
                    "SELECT sheet, cell, raw_value FROM source_refs WHERE batch_id = ? ORDER BY cell",
                    (event["source_batch_id"],),
                )
            ]
        settlements.append({
            "run_id": run["run_id"],
            "event_name": event["name"],
            "origin": event["origin"],
            "policy_type": policy["policy_type"],
            "budget_minor": run["budget_minor"],
            "remainder_minor": run["remainder_minor"],
            "currency": run["currency"],
            "lines": [{"display_name": line["display_name"], "amount_minor": line["amount_minor"]} for line in lines],
            "source_cells": source_cells,
            "occurred_on": event["occurred_on"],
            "event_kind": event["event_kind"],
            "week": scenario_week(event["occurred_on"]),
            "ledger": [
                {
                    "display_name": entry["display_name"],
                    "amount_minor": entry["amount_minor"],
                    "kind": entry["kind"],
                }
                for entry in ledger
            ],
        })
    issues = [
        {"code": issue["code"], "detail": issue["detail"]}
        for issue in conn.execute(
            "SELECT code, detail FROM validation_issues WHERE guild_id = ? AND status = 'open' ORDER BY code, detail",
            (guild_id,),
        )
    ]
    imports = [
        {"batch_id": batch["batch_id"], "sheet": batch["sheet"], "status": batch["status"]}
        for batch in conn.execute(
            "SELECT batch_id, sheet, status FROM import_batches WHERE guild_id = ? ORDER BY sheet",
            (guild_id,),
        )
    ]
    drafts = []
    if row["role"] in {"operator", "approver"}:
        drafts = [
            {"run_id": draft["run_id"], "status": draft["status"], "budget_minor": draft["budget_minor"], "remainder_minor": draft["remainder_minor"]}
            for draft in conn.execute(
                """SELECT run_id, status, budget_minor, remainder_minor FROM settlement_runs
                   WHERE guild_id = ? AND status != 'posted' ORDER BY run_id""",
                (guild_id,),
            )
        ]
    view = {
        "allowed": True,
        "guild_id": guild_id,
        "role": row["role"],
        "settlements": settlements,
        "drafts": drafts,
        "issues": issues,
        "imports": imports,
    }
    view.update(_guild_operations(conn, guild_id))
    return view


_DASHBOARD_PERIOD = "2026-11-02–2026-11-27"
_DASHBOARD_TODAY = "2026-11-22"
_WEEK_START = "2026-11-16"
_WEEK_END = "2026-11-22"
_PARTICIPATION_LABEL = {"present": "참석", "unmarked": "미체크"}
_RUN_STATE_RANK = {"posted": 3, "approved": 2, "draft": 1}
_REVIEW_REASON_CODES = frozenset(
    {
        "policy_parameter_mismatch",
        "tax_unresolved",
        "siege_unresolved",
        "points_unsettled",
        "source_total_mismatch",
        "formula_unapplied",
        "opening_unresolved",
        "unmarked",
    }
)


def dashboard_view(conn, actor_id, guild_id) -> dict:
    """Guild home tables: kept-character posted lines, the month, and amount-less review rows."""
    membership = _role(conn, guild_id, actor_id)
    if membership is None:
        return {"allowed": False, "guild_id": guild_id}
    guild = conn.execute(
        "SELECT game_key, display_name FROM guilds WHERE guild_id = ?",
        (guild_id,),
    ).fetchone()
    role = membership["role"]
    kept_ids = _kept_character_ids(conn, actor_id, guild_id)
    return {
        "allowed": True,
        "guild_id": guild_id,
        "game_key": guild["game_key"],
        "guild_name": guild["display_name"],
        "role": role,
        "period": _DASHBOARD_PERIOD,
        "mine": _dashboard_mine(conn, actor_id, guild_id),
        "guild_remainder": _dashboard_remainder(conn, guild_id),
        "month": _dashboard_month(conn, guild_id, role),
        "review": _dashboard_review(conn, guild_id),
        "counts": _dashboard_counts(conn, guild_id),
        "payouts": _dashboard_payouts(conn, guild_id),
        "bank": _dashboard_bank(conn, guild_id),
        "raids": _dashboard_raids(conn, guild_id),
        "personal_payouts": _dashboard_personal_payouts(conn, guild_id, kept_ids),
        "personal_bank": _dashboard_personal_bank(conn, guild_id, kept_ids),
        "personal_raids": _dashboard_personal_raids(conn, guild_id, kept_ids),
        "work_runs": _dashboard_work_runs(conn, guild_id),
        "characters": _dashboard_characters(conn, guild_id),
        "inventory": _dashboard_inventory(conn, guild_id),
        "week_start": _WEEK_START,
        "week_end": _WEEK_END,
        "week_label": f"{_WEEK_START}–{_WEEK_END}",
        "recap": _dashboard_recap(conn, guild_id, list(kept_ids), role),
        "combat": _dashboard_combat(conn, guild_id, list(kept_ids)),
        "week_raids": _dashboard_week_raids(conn, guild_id, list(kept_ids)),
        "roster": _dashboard_roster(conn, guild_id),
        "contribution": _dashboard_contribution(conn, guild_id),
        "bank_tab": _dashboard_bank_tab(conn, guild_id, list(kept_ids)),
        "sheet_connected": _sheet_connected(conn, guild_id),
        "connection": _connection(conn, guild_id),
    }


def _source_cells(conn, batch_id) -> list[dict]:
    if not batch_id:
        return []
    return [
        {"sheet": row["sheet"], "cell": row["cell"]}
        for row in conn.execute(
            "SELECT sheet, cell FROM source_refs WHERE batch_id = ? ORDER BY sheet, cell",
            (batch_id,),
        )
    ]


def _dashboard_mine(conn, actor_id: str, guild_id: str) -> list[dict]:
    rows = conn.execute(
        """SELECT events.occurred_on AS occurred_on,
                  events.event_id AS event_id,
                  events.name AS event_name,
                  events.source_batch_id AS source_batch_id,
                  settlement_lines.amount_minor AS amount_minor,
                  participations.status AS participation_status
           FROM character_links
           JOIN settlement_lines ON settlement_lines.character_id = character_links.character_id
           JOIN settlement_runs ON settlement_runs.run_id = settlement_lines.run_id
           JOIN ledger_entries
             ON ledger_entries.run_id = settlement_lines.run_id
            AND ledger_entries.character_id = settlement_lines.character_id
            AND ledger_entries.kind = 'credit'
           JOIN events ON events.event_id = settlement_runs.event_id
           LEFT JOIN participations
             ON participations.event_id = events.event_id
            AND participations.character_id = settlement_lines.character_id
           WHERE character_links.user_id = ?
             AND character_links.status = 'kept'
             AND settlement_runs.status = 'posted'
             AND settlement_runs.guild_id = ?
           ORDER BY events.occurred_on, events.event_id""",
        (actor_id, guild_id),
    ).fetchall()
    evidence_by_batch: dict = {}
    mine = []
    for row in rows:
        batch_id = row["source_batch_id"]
        if batch_id not in evidence_by_batch:
            evidence_by_batch[batch_id] = _source_cells(conn, batch_id)
        mine.append(
            {
                "occurred_on": row["occurred_on"],
                "event_id": row["event_id"],
                "event_name": row["event_name"],
                "status_label": _PARTICIPATION_LABEL.get(row["participation_status"], "—"),
                "amount_minor": row["amount_minor"],
                "evidence": list(evidence_by_batch[batch_id]),
            }
        )
    return mine


def _dashboard_remainder(conn, guild_id: str) -> list[dict]:
    rows = conn.execute(
        """SELECT events.event_id AS event_id, ledger_entries.amount_minor AS amount_minor
           FROM ledger_entries
           JOIN settlement_runs ON settlement_runs.run_id = ledger_entries.run_id
           JOIN events ON events.event_id = settlement_runs.event_id
           WHERE ledger_entries.guild_id = ?
             AND ledger_entries.kind = 'remainder'
             AND settlement_runs.status = 'posted'
           ORDER BY events.occurred_on, events.event_id""",
        (guild_id,),
    ).fetchall()
    return [{"event_id": row["event_id"], "amount_minor": row["amount_minor"]} for row in rows]


def _dashboard_month(conn, guild_id: str, role: str) -> list[dict]:
    events = conn.execute(
        """SELECT event_id, occurred_on, name, event_kind, origin
           FROM events WHERE guild_id = ? ORDER BY occurred_on, event_id""",
        (guild_id,),
    ).fetchall()
    chosen: dict = {}
    for run in conn.execute(
        """SELECT event_id, status, budget_minor, remainder_minor
           FROM settlement_runs WHERE guild_id = ?""",
        (guild_id,),
    ):
        previous = chosen.get(run["event_id"])
        if previous is None or _RUN_STATE_RANK.get(run["status"], 0) > _RUN_STATE_RANK.get(previous["status"], 0):
            chosen[run["event_id"]] = run
    counts: dict = {}
    for row in conn.execute(
        """SELECT participations.event_id AS event_id, participations.status AS status, COUNT(*) AS n
           FROM participations
           JOIN events ON events.event_id = participations.event_id
           WHERE events.guild_id = ?
           GROUP BY participations.event_id, participations.status""",
        (guild_id,),
    ):
        slot = counts.setdefault(row["event_id"], {"present": 0, "unmarked": 0})
        if row["status"] in slot:
            slot[row["status"]] = row["n"]
    hide_drafts = role == "member"
    month = []
    for event in events:
        run = chosen.get(event["event_id"])
        if run is None:
            state = "open"
            budget = None
            remainder = None
        else:
            state = run["status"]
            if state == "posted":
                budget = run["budget_minor"]
                remainder = run["remainder_minor"]
            else:
                budget = None
                remainder = None
        if hide_drafts and state in {"draft", "approved"}:
            continue
        present = counts.get(event["event_id"], {}).get("present", 0)
        unmarked = counts.get(event["event_id"], {}).get("unmarked", 0)
        month.append(
            {
                "event_id": event["event_id"],
                "occurred_on": event["occurred_on"],
                "name": event["name"],
                "event_kind": event["event_kind"],
                "origin": event["origin"],
                "present_count": present,
                "unmarked_count": unmarked,
                "budget_minor": budget,
                "remainder_minor": remainder,
                "state": state,
            }
        )
    return month


def _review_item(*, kind: str, reason_code: str, event_id: str = "", sheet: str = "", cell: str = "", formula_text: str | None = None) -> dict:
    item = {
        "kind": kind,
        "reason_code": reason_code,
        "event_id": event_id or "",
        "sheet": sheet or "",
        "cell": cell or "",
    }
    if formula_text is not None:
        item["formula_text"] = formula_text
    return item


def _dashboard_review(conn, guild_id: str) -> list[dict]:
    items: list[dict] = []
    seen: set[tuple] = set()

    def add(item: dict) -> None:
        key = (item["kind"], item["reason_code"], item["event_id"])
        if key in seen:
            return
        seen.add(key)
        items.append(item)

    for pool in conn.execute(
        "SELECT kind FROM payouts WHERE guild_id = ? AND status = 'unresolved' ORDER BY kind",
        (guild_id,),
    ):
        if pool["kind"] == "tax":
            add(_review_item(kind="tax", reason_code="tax_unresolved"))
        elif pool["kind"] == "siege_pool":
            add(_review_item(kind="siege", reason_code="siege_unresolved"))
        else:
            add(_review_item(kind=pool["kind"], reason_code="unresolved"))

    for trade in conn.execute(
        """SELECT formula_text, batch_id FROM trades
           WHERE guild_id = ? AND status = 'unresolved' ORDER BY trade_id""",
        (guild_id,),
    ):
        cells = _source_cells(conn, trade["batch_id"])
        sheet = cells[0]["sheet"] if cells else ""
        cell = cells[0]["cell"] if cells else ""
        add(
            _review_item(
                kind="formula",
                reason_code="formula_unapplied",
                sheet=sheet,
                cell=cell,
                formula_text=trade["formula_text"],
            )
        )

    for _opening in conn.execute(
        "SELECT opening_id FROM opening_balances WHERE guild_id = ? AND status = 'unresolved' ORDER BY opening_id",
        (guild_id,),
    ):
        add(_review_item(kind="opening_balance", reason_code="opening_unresolved"))

    for policy in conn.execute(
        """SELECT policy_type FROM policy_versions
           WHERE guild_id = ? AND status = 'review_required' ORDER BY policy_type""",
        (guild_id,),
    ):
        if policy["policy_type"] == "boss_points":
            add(_review_item(kind="points", reason_code="points_unsettled"))
        elif policy["policy_type"] == "siege_tax":
            add(_review_item(kind="tax", reason_code="tax_unresolved"))
        elif policy["policy_type"] == "trade_formula":
            add(_review_item(kind="formula", reason_code="formula_unapplied"))

    preferred_cells = {
        "policy_parameter_mismatch": "A7",
        "source_total_mismatch": "C2",
        "formula_unapplied": "G2",
    }
    for issue in conn.execute(
        """SELECT code, batch_id FROM validation_issues
           WHERE guild_id = ? AND status = 'open' ORDER BY code""",
        (guild_id,),
    ):
        if issue["code"] not in _REVIEW_REASON_CODES:
            continue
        cells = _source_cells(conn, issue["batch_id"])
        wanted = preferred_cells.get(issue["code"])
        chosen = next((item for item in cells if wanted and item["cell"] == wanted), None)
        if chosen is None and cells:
            chosen = cells[0]
        sheet = chosen["sheet"] if chosen else ""
        cell = chosen["cell"] if chosen else ""
        kind = {
            "policy_parameter_mismatch": "policy",
            "tax_unresolved": "tax",
            "siege_unresolved": "siege",
            "points_unsettled": "points",
            "source_total_mismatch": "points",
            "formula_unapplied": "formula",
            "opening_unresolved": "opening_balance",
            "unmarked": "unmarked",
        }[issue["code"]]
        add(_review_item(kind=kind, reason_code=issue["code"], sheet=sheet, cell=cell))

    for event in conn.execute(
        """SELECT events.event_id AS event_id
           FROM events
           JOIN participations ON participations.event_id = events.event_id
           WHERE events.guild_id = ? AND participations.status = 'unmarked'
           GROUP BY events.event_id
           ORDER BY events.occurred_on, events.event_id""",
        (guild_id,),
    ):
        add(_review_item(kind="unmarked", reason_code="unmarked", event_id=event["event_id"]))

    return items


def _dashboard_characters(conn, guild_id: str) -> list[dict]:
    rows = conn.execute(
        """SELECT character_id, display_name
           FROM characters WHERE guild_id = ? ORDER BY display_name""",
        (guild_id,),
    ).fetchall()
    return [
        {"character_id": row["character_id"], "display_name": row["display_name"]}
        for row in rows
    ]


def _dashboard_inventory(conn, guild_id: str) -> list[dict]:
    rows = conn.execute(
        """SELECT item_id, item_name, grade, grade_status
           FROM items WHERE guild_id = ? ORDER BY item_name""",
        (guild_id,),
    ).fetchall()
    return [
        {
            "item_id": row["item_id"],
            "item_name": row["item_name"],
            "grade": row["grade"],
            "grade_status": row["grade_status"],
        }
        for row in rows
    ]


def _in_week(occurred_on: str) -> bool:
    day = (occurred_on or "")[:10]
    return _WEEK_START <= day <= _WEEK_END


def _dashboard_recap(conn, guild_id: str, kept_ids: list[str], role: str) -> dict:
    share_week = 0
    latest = None
    latest_day = ""
    if kept_ids:
        placeholders = ",".join("?" for _ in kept_ids)
        rows = conn.execute(
            f"""SELECT settlement_lines.amount_minor AS amount_minor,
                       events.occurred_on AS occurred_on
                FROM settlement_lines
                JOIN settlement_runs ON settlement_runs.run_id = settlement_lines.run_id
                JOIN events ON events.event_id = settlement_runs.event_id
                WHERE settlement_runs.guild_id = ?
                  AND settlement_runs.status = 'posted'
                  AND settlement_lines.character_id IN ({placeholders})
                ORDER BY events.occurred_on, events.event_id""",
            (guild_id, *kept_ids),
        ).fetchall()
        for row in rows:
            if _in_week(row["occurred_on"]):
                share_week += row["amount_minor"]
            if row["occurred_on"] >= latest_day:
                latest_day = row["occurred_on"]
                latest = row["amount_minor"]
    bank_total = 0
    if kept_ids:
        placeholders = ",".join("?" for _ in kept_ids)
        bank_total = conn.execute(
            f"""SELECT COALESCE(SUM(ledger_entries.amount_minor), 0)
                FROM ledger_entries
                JOIN settlement_runs ON settlement_runs.run_id = ledger_entries.run_id
                WHERE ledger_entries.guild_id = ?
                  AND ledger_entries.kind = 'credit'
                  AND settlement_runs.status = 'posted'
                  AND ledger_entries.character_id IN ({placeholders})""",
            (guild_id, *kept_ids),
        ).fetchone()[0]
    attendance = 0
    if kept_ids:
        placeholders = ",".join("?" for _ in kept_ids)
        attendance = conn.execute(
            f"""SELECT COUNT(*)
                FROM participations
                JOIN events ON events.event_id = participations.event_id
                WHERE events.guild_id = ?
                  AND participations.status = 'present'
                  AND participations.character_id IN ({placeholders})
                  AND events.occurred_on >= ?
                  AND events.occurred_on <= ?""",
            (guild_id, *kept_ids, _WEEK_START, _WEEK_END),
        ).fetchone()[0]
    share = share_week if share_week else latest
    return {
        "share": share,
        "bank": bank_total,
        "attendance": attendance,
        "role": role,
    }


def _dashboard_combat(conn, guild_id: str, kept_ids: list[str]) -> dict:
    empty = {"status": "unconnected", "written_value": "", "label": "아직 연결 전"}
    if not kept_ids:
        return empty
    placeholders = ",".join("?" for _ in kept_ids)
    row = conn.execute(
        f"""SELECT written_value, status FROM character_specs
            WHERE guild_id = ?
              AND kind = 'combat_power'
              AND character_id IN ({placeholders})
            ORDER BY CASE status WHEN 'recorded' THEN 0 ELSE 1 END
            LIMIT 1""",
        (guild_id, *kept_ids),
    ).fetchone()
    if row is None or row["status"] != "recorded" or not row["written_value"]:
        return empty
    return {"status": "recorded", "written_value": row["written_value"], "label": row["written_value"]}


def _dashboard_week_raids(conn, guild_id: str, kept_ids: list[str]) -> list[dict]:
    rows = []
    present = set()
    if kept_ids:
        placeholders = ",".join("?" for _ in kept_ids)
        present = {
            row["event_id"]
            for row in conn.execute(
                f"""SELECT event_id FROM participations
                    WHERE status = 'present' AND character_id IN ({placeholders})""",
                tuple(kept_ids),
            )
        }
    for row in conn.execute(
        """SELECT event_id, name, occurred_on, boss_name, origin
           FROM events
           WHERE guild_id = ? AND occurred_on >= ? AND occurred_on <= ?
           ORDER BY occurred_on, event_id""",
        (guild_id, _WEEK_START, _WEEK_END),
    ):
        rows.append(
            {
                "event_id": row["event_id"],
                "name": row["name"],
                "occurred_on": row["occurred_on"],
                "boss_name": row["boss_name"],
                "origin": row["origin"],
                "attended": row["event_id"] in present,
            }
        )
    return rows


def _dashboard_roster(conn, guild_id: str) -> list[dict]:
    power = {}
    for row in conn.execute(
        """SELECT character_id, display_name, written_value, status
           FROM character_specs
           WHERE guild_id = ? AND kind = 'combat_power'
           ORDER BY spec_id""",
        (guild_id,),
    ):
        key = row["character_id"] or row["display_name"]
        power[key] = row
    rows = []
    seen = set()
    for row in conn.execute(
        "SELECT character_id, display_name FROM characters WHERE guild_id = ? ORDER BY display_name",
        (guild_id,),
    ):
        spec = power.get(row["character_id"]) or power.get(row["display_name"])
        seen.add(row["character_id"])
        seen.add(row["display_name"])
        rows.append(
            {
                "display_name": row["display_name"],
                "combat_label": spec["written_value"] if spec and spec["status"] == "recorded" and spec["written_value"] else "아직 연결 전",
            }
        )
    for spec in power.values():
        key = spec["character_id"] or spec["display_name"]
        if key in seen:
            continue
        seen.add(key)
        rows.append(
            {
                "display_name": spec["display_name"],
                "combat_label": spec["written_value"] if spec["status"] == "recorded" and spec["written_value"] else "아직 연결 전",
            }
        )
    return rows


def _dashboard_contribution(conn, guild_id: str) -> list[dict]:
    return [
        {
            "display_name": row["display_name"],
            "written_value": row["written_value"],
            "source_sheet": row["source_sheet"],
        }
        for row in conn.execute(
            """SELECT display_name, written_value, source_sheet
               FROM character_specs
               WHERE guild_id = ? AND kind = 'points'
               ORDER BY spec_id""",
            (guild_id,),
        )
    ]


def _dashboard_bank_tab(conn, guild_id: str, kept_ids: list[str]) -> list[dict]:
    rows = [
        {
            "label": row["display_name"],
            "written_value": row["written_value"],
            "source_sheet": row["source_sheet"],
        }
        for row in conn.execute(
            """SELECT display_name, written_value, source_sheet
               FROM character_specs
               WHERE guild_id = ? AND kind = 'bank'
               ORDER BY spec_id""",
            (guild_id,),
        )
    ]
    return rows


def _connection(conn, guild_id: str) -> dict:
    row = conn.execute(
        "SELECT path, sheet_id, last_sync_at FROM source_workbooks WHERE guild_id = ?",
        (guild_id,),
    ).fetchone()
    if row is None:
        return {"connected": False, "path_name": "", "last_sync_at": ""}
    path_name = Path(row["path"]).name if row["path"] else (row["sheet_id"] or "")
    return {
        "connected": True,
        "path_name": path_name,
        "last_sync_at": row["last_sync_at"] or "",
    }


def _sheet_connected(conn, guild_id: str) -> bool:
    return _connection(conn, guild_id)["connected"]


def _dashboard_work_runs(conn, guild_id: str) -> list[dict]:
    rows = conn.execute(
        """SELECT settlement_runs.run_id AS run_id,
                  settlement_runs.status AS status,
                  settlement_runs.budget_minor AS budget_minor,
                  settlement_runs.remainder_minor AS remainder_minor,
                  settlement_runs.created_by AS created_by,
                  events.event_id AS event_id,
                  events.name AS event_name,
                  events.occurred_on AS occurred_on
           FROM settlement_runs
           JOIN events ON events.event_id = settlement_runs.event_id
           WHERE settlement_runs.guild_id = ?
             AND settlement_runs.status IN ('draft', 'approved')
           ORDER BY events.occurred_on, settlement_runs.run_id""",
        (guild_id,),
    ).fetchall()
    return [
        {
            "run_id": row["run_id"],
            "status": row["status"],
            "budget_minor": row["budget_minor"],
            "remainder_minor": row["remainder_minor"],
            "created_by": row["created_by"],
            "event_id": row["event_id"],
            "event_name": row["event_name"],
            "occurred_on": row["occurred_on"],
        }
        for row in rows
    ]


def login_identities(conn) -> list[dict]:
    rows = conn.execute(
        """SELECT guilds.guild_id AS guild_id,
                  guilds.game_key AS game_key,
                  guilds.display_name AS guild_name,
                  memberships.user_id AS user_id,
                  memberships.role AS role
           FROM memberships
           JOIN guilds ON guilds.guild_id = memberships.guild_id
           ORDER BY guilds.game_key, memberships.role"""
    ).fetchall()
    return [
        {
            "guild_id": row["guild_id"],
            "game_key": row["game_key"],
            "guild_name": row["guild_name"],
            "user_id": row["user_id"],
            "role": row["role"],
        }
        for row in rows
    ]


def actor_for_login(conn, guild_id: str, role: str) -> str | None:
    row = conn.execute(
        """SELECT user_id FROM memberships
           WHERE guild_id = ? AND role = ?""",
        (guild_id, role),
    ).fetchone()
    if row is None:
        return None
    return row["user_id"]


def _kept_character_ids(conn, actor_id: str, guild_id: str) -> set[str]:
    rows = conn.execute(
        """SELECT character_links.character_id AS character_id
           FROM character_links
           JOIN characters ON characters.character_id = character_links.character_id
           WHERE character_links.user_id = ?
             AND character_links.status = 'kept'
             AND characters.guild_id = ?""",
        (actor_id, guild_id),
    )
    return {row["character_id"] for row in rows}


def _dashboard_counts(conn, guild_id: str) -> dict:
    characters = conn.execute(
        "SELECT COUNT(*) FROM characters WHERE guild_id = ?",
        (guild_id,),
    ).fetchone()[0]
    items = conn.execute(
        "SELECT COUNT(*) FROM items WHERE guild_id = ?",
        (guild_id,),
    ).fetchone()[0]
    payouts = conn.execute(
        """SELECT
             (SELECT COUNT(*) FROM settlement_lines
              JOIN settlement_runs ON settlement_runs.run_id = settlement_lines.run_id
              WHERE settlement_runs.guild_id = ? AND settlement_runs.status = 'posted')
           + (SELECT COUNT(*) FROM sheet_records
              WHERE guild_id = ? AND kind = 'payout')""",
        (guild_id, guild_id),
    ).fetchone()[0]
    raids = conn.execute(
        """SELECT
             (SELECT COUNT(*) FROM events WHERE guild_id = ?)
           + (SELECT COUNT(*) FROM sheet_records WHERE guild_id = ? AND kind = 'raid')""",
        (guild_id, guild_id),
    ).fetchone()[0]
    return {
        "characters": characters,
        "items": items,
        "payouts": payouts,
        "raids": raids,
    }


def _dashboard_payouts(conn, guild_id: str) -> list[dict]:
    rows = conn.execute(
        """SELECT events.occurred_on AS occurred_on,
                  events.event_id AS event_id,
                  events.name AS event_name,
                  settlement_lines.character_id AS character_id,
                  characters.display_name AS display_name,
                  settlement_lines.amount_minor AS amount_minor
           FROM settlement_lines
           JOIN settlement_runs ON settlement_runs.run_id = settlement_lines.run_id
           JOIN events ON events.event_id = settlement_runs.event_id
           JOIN characters ON characters.character_id = settlement_lines.character_id
           WHERE settlement_runs.guild_id = ?
             AND settlement_runs.status = 'posted'
           ORDER BY events.occurred_on, events.event_id, characters.display_name""",
        (guild_id,),
    ).fetchall()
    posted = [
        {
            "occurred_on": row["occurred_on"],
            "event_id": row["event_id"],
            "event_name": row["event_name"],
            "character_id": row["character_id"],
            "display_name": row["display_name"],
            "amount_minor": row["amount_minor"],
            "sheet": "",
            "cell": "",
        }
        for row in rows
    ]
    sheets = conn.execute(
        """SELECT occurred_on, label, amount_minor, sheet, cell, note
           FROM sheet_records
           WHERE guild_id = ? AND kind = 'payout'
           ORDER BY occurred_on, record_id""",
        (guild_id,),
    ).fetchall()
    posted.extend(
        {
            "occurred_on": row["occurred_on"],
            "event_id": "",
            "event_name": row["note"] or row["sheet"],
            "character_id": "",
            "display_name": row["label"],
            "amount_minor": row["amount_minor"],
            "sheet": row["sheet"],
            "cell": row["cell"],
        }
        for row in sheets
    )
    return posted


def _dashboard_bank(conn, guild_id: str) -> list[dict]:
    items = []
    for row in conn.execute(
        """SELECT ledger_entries.amount_minor AS amount_minor,
                  events.event_id AS event_id,
                  events.name AS event_name
           FROM ledger_entries
           JOIN settlement_runs ON settlement_runs.run_id = ledger_entries.run_id
           JOIN events ON events.event_id = settlement_runs.event_id
           WHERE ledger_entries.guild_id = ?
             AND ledger_entries.kind = 'remainder'
             AND settlement_runs.status = 'posted'
           ORDER BY events.occurred_on, events.event_id""",
        (guild_id,),
    ):
        items.append(
            {
                "kind": "remainder",
                "label": "길드 잔여",
                "event_id": row["event_id"],
                "event_name": row["event_name"],
                "amount_minor": row["amount_minor"],
                "status_label": "게시",
            }
        )
    for row in conn.execute(
        """SELECT opening_id, amount_minor, status
           FROM opening_balances
           WHERE guild_id = ?
           ORDER BY opening_id""",
        (guild_id,),
    ):
        items.append(
            {
                "kind": "opening",
                "label": "기초잔액",
                "event_id": "",
                "event_name": "",
                "amount_minor": row["amount_minor"],
                "status_label": "미해결" if row["status"] == "unresolved" else "기록",
            }
        )
    for row in conn.execute(
        """SELECT label, amount_minor, sheet, cell
           FROM sheet_records
           WHERE guild_id = ? AND kind = 'bank'
           ORDER BY record_id""",
        (guild_id,),
    ):
        items.append(
            {
                "kind": "bank",
                "label": row["label"],
                "event_id": "",
                "event_name": f"{row['sheet']} {row['cell']}",
                "amount_minor": row["amount_minor"],
                "status_label": "시트",
            }
        )
    return items


def _dashboard_raids(conn, guild_id: str) -> list[dict]:
    events = conn.execute(
        """SELECT event_id, occurred_on, name, boss_name, event_kind, origin
           FROM events WHERE guild_id = ? ORDER BY occurred_on, event_id""",
        (guild_id,),
    ).fetchall()
    present = {
        row["event_id"]: row["n"]
        for row in conn.execute(
            """SELECT participations.event_id AS event_id, COUNT(*) AS n
               FROM participations
               JOIN events ON events.event_id = participations.event_id
               WHERE events.guild_id = ? AND participations.status = 'present'
               GROUP BY participations.event_id""",
            (guild_id,),
        )
    }
    loot = {
        row["event_id"]: row["n"]
        for row in conn.execute(
            """SELECT event_id, COUNT(*) AS n FROM loot_records
               WHERE guild_id = ? GROUP BY event_id""",
            (guild_id,),
        )
    }
    rows = [
        {
            "event_id": event["event_id"],
            "occurred_on": event["occurred_on"],
            "name": event["name"],
            "boss_name": event["boss_name"],
            "event_kind": event["event_kind"],
            "origin": event["origin"],
            "present_count": present.get(event["event_id"], 0),
            "loot_count": loot.get(event["event_id"], 0),
        }
        for event in events
    ]
    for row in conn.execute(
        """SELECT occurred_on, label, sheet, cell, note
           FROM sheet_records
           WHERE guild_id = ? AND kind = 'raid'
           ORDER BY occurred_on, record_id""",
        (guild_id,),
    ):
        rows.append(
            {
                "event_id": "",
                "occurred_on": row["occurred_on"],
                "name": row["note"] or row["label"],
                "boss_name": row["label"],
                "event_kind": "boss",
                "origin": "import",
                "present_count": 0,
                "loot_count": 0,
                "sheet": row["sheet"],
                "cell": row["cell"],
            }
        )
    return rows


def _dashboard_personal_payouts(conn, guild_id: str, kept_ids: set[str]) -> list[dict]:
    if not kept_ids:
        return []
    names = {
        row["display_name"]
        for row in conn.execute(
            f"""SELECT display_name FROM characters
                WHERE character_id IN ({",".join("?" for _ in kept_ids)})""",
            tuple(sorted(kept_ids)),
        )
    }
    return [
        row
        for row in _dashboard_payouts(conn, guild_id)
        if row["character_id"] in kept_ids or row["display_name"] in names
    ]


def _dashboard_personal_bank(conn, guild_id: str, kept_ids: set[str]) -> list[dict]:
    if not kept_ids:
        return []
    placeholders = ",".join("?" for _ in kept_ids)
    ids = tuple(sorted(kept_ids))
    rows = conn.execute(
        f"""SELECT events.occurred_on AS occurred_on,
                   events.event_id AS event_id,
                   events.name AS event_name,
                   ledger_entries.character_id AS character_id,
                   characters.display_name AS display_name,
                   ledger_entries.amount_minor AS amount_minor
            FROM ledger_entries
            JOIN settlement_runs ON settlement_runs.run_id = ledger_entries.run_id
            JOIN events ON events.event_id = settlement_runs.event_id
            JOIN characters ON characters.character_id = ledger_entries.character_id
            WHERE ledger_entries.guild_id = ?
              AND settlement_runs.status = 'posted'
              AND ledger_entries.kind = 'credit'
              AND ledger_entries.character_id IN ({placeholders})
            ORDER BY events.occurred_on, events.event_id""",
        (guild_id, *ids),
    ).fetchall()
    return [
        {
            "occurred_on": row["occurred_on"],
            "event_id": row["event_id"],
            "event_name": row["event_name"],
            "character_id": row["character_id"],
            "display_name": row["display_name"],
            "amount_minor": row["amount_minor"],
        }
        for row in rows
    ]


def _dashboard_personal_raids(conn, guild_id: str, kept_ids: set[str]) -> list[dict]:
    if not kept_ids:
        return []
    placeholders = ",".join("?" for _ in kept_ids)
    ids = tuple(sorted(kept_ids))
    present_events = {
        row["event_id"]
        for row in conn.execute(
            f"""SELECT DISTINCT event_id FROM participations
                WHERE character_id IN ({placeholders}) AND status = 'present'""",
            ids,
        )
    }
    return [row for row in _dashboard_raids(conn, guild_id) if row["event_id"] in present_events]


def event_view(conn, actor_id, guild_id, event_id) -> dict:
    """One guild event: summary, participation, items, and posted ledger only."""
    membership = _role(conn, guild_id, actor_id)
    if membership is None:
        return {"allowed": False, "guild_id": guild_id}
    role = membership["role"]
    characters = []
    form_items = []
    equal_split = False
    if role == "operator":
        characters = [
            {"character_id": row["character_id"], "display_name": row["display_name"]}
            for row in conn.execute(
                "SELECT character_id, display_name FROM characters WHERE guild_id = ? ORDER BY display_name",
                (guild_id,),
            )
        ]
        form_items = [
            {"item_id": row["item_id"], "item_name": row["item_name"]}
            for row in conn.execute(
                "SELECT item_id, item_name FROM items WHERE guild_id = ? ORDER BY item_name",
                (guild_id,),
            )
        ]
        equal_split = (
            conn.execute(
                """SELECT 1 FROM policy_versions
                   WHERE guild_id = ? AND policy_type = 'equal_split' AND status = 'active_for_new_events'""",
                (guild_id,),
            ).fetchone()
            is not None
        )
    event_row = conn.execute(
        """SELECT event_id, name, occurred_on, starts_at, boss_name, event_kind, origin
           FROM events WHERE guild_id = ? AND event_id = ?""",
        (guild_id, event_id),
    ).fetchone()
    empty = {
        "allowed": True,
        "guild_id": guild_id,
        "role": role,
        "event": None,
        "participations": [],
        "items": [],
        "ledger": [],
        "settlement": None,
        "characters": characters,
        "form_items": form_items,
        "equal_split": equal_split,
    }
    if event_row is None:
        return empty
    participations = [
        {
            "character_id": row["character_id"],
            "display_name": row["display_name"],
            "status": row["status"],
        }
        for row in conn.execute(
            """SELECT characters.character_id AS character_id,
                      characters.display_name AS display_name,
                      participations.status AS status
               FROM participations
               JOIN characters ON characters.character_id = participations.character_id
               WHERE participations.event_id = ?
               ORDER BY characters.display_name""",
            (event_id,),
        )
    ]
    items = [
        {
            "item_id": row["item_id"],
            "item_name": row["item_name"],
            "grade": row["grade"],
            "grade_status": row["grade_status"],
        }
        for row in conn.execute(
            """SELECT items.item_id AS item_id,
                      items.item_name AS item_name,
                      items.grade AS grade,
                      items.grade_status AS grade_status
               FROM loot_records
               JOIN items ON items.item_id = loot_records.item_id
               WHERE loot_records.event_id = ? AND loot_records.guild_id = ?
               ORDER BY items.item_name""",
            (event_id, guild_id),
        )
    ]
    chosen = None
    for run in conn.execute(
        """SELECT run_id, status, created_by FROM settlement_runs
           WHERE event_id = ? AND guild_id = ?""",
        (event_id, guild_id),
    ):
        if chosen is None or _RUN_STATE_RANK.get(run["status"], 0) > _RUN_STATE_RANK.get(chosen["status"], 0):
            chosen = run
    settlement = None
    if chosen is not None and role in {"operator", "approver"}:
        settlement = {
            "run_id": chosen["run_id"],
            "status": chosen["status"],
            "created_by": chosen["created_by"],
        }
    ledger = []
    posted = conn.execute(
        """SELECT run_id FROM settlement_runs
           WHERE event_id = ? AND guild_id = ? AND status = 'posted'
           ORDER BY run_id""",
        (event_id, guild_id),
    ).fetchone()
    if posted is not None:
        for row in conn.execute(
            """SELECT characters.display_name AS display_name,
                      ledger_entries.amount_minor AS amount_minor,
                      ledger_entries.kind AS kind
               FROM ledger_entries
               LEFT JOIN characters ON characters.character_id = ledger_entries.character_id
               WHERE ledger_entries.run_id = ? AND ledger_entries.kind != 'adjustment'
               ORDER BY CASE ledger_entries.kind WHEN 'credit' THEN 0 ELSE 1 END,
                        characters.display_name""",
            (posted["run_id"],),
        ):
            ledger.append(
                {
                    "display_name": row["display_name"],
                    "amount_minor": row["amount_minor"],
                    "kind": row["kind"],
                }
            )
    empty["event"] = {
        "event_id": event_row["event_id"],
        "name": event_row["name"],
        "occurred_on": event_row["occurred_on"],
        "starts_at": event_row["starts_at"],
        "boss_name": event_row["boss_name"],
        "event_kind": event_row["event_kind"],
        "origin": event_row["origin"],
    }
    empty["participations"] = participations
    empty["items"] = items
    empty["ledger"] = ledger
    empty["settlement"] = settlement
    return empty
