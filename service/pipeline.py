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

from adapters import EXTRACTORS
from adapters.common import load_contract

ROOT = Path(__file__).resolve().parents[1]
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
    written = {"events": 0, "participations": 0, "trades": 0}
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
        conn.execute("UPDATE import_batches SET status = 'mapping_approved' WHERE batch_id = ?", (batch_id,))
        _audit(conn, batch["guild_id"], actor_id, "approve_mapping", batch_id, json.dumps(written))
    return {"batch_id": batch_id, "status": "mapping_approved", "idempotent": False, "written": written}


def create_equal_split(conn, *, guild_id: str, event_name: str, participant_ids: list[str], budget_minor: int, currency: str, actor_id: str) -> dict:
    require_role(conn, guild_id, actor_id, {"operator"})
    if not isinstance(currency, str) or not currency.strip():
        raise ServiceError("currency_required")
    if not isinstance(event_name, str) or not event_name.strip():
        raise ServiceError("event_name_required")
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
    event_id = new_id("event")
    run_id = new_id("run")
    with conn:
        conn.execute(
            """INSERT INTO events (event_id, guild_id, name, occurred_on, boss_name, source_batch_id, origin)
               VALUES (?, ?, ?, '', '', NULL, 'operator_entry')""",
            (event_id, guild_id, event_name.strip()),
        )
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
            conn.execute(
                "INSERT INTO participations (participation_id, event_id, character_id, status) VALUES (?, ?, ?, 'present')",
                (new_id("part"), event_id, character_id),
            )
        _audit(conn, guild_id, actor_id, "create_settlement", run_id, f"remainder_minor:{remainder}")
    return {"run_id": run_id, "event_id": event_id, "remainder_minor": remainder, "line_count": len(lines), "status": "draft"}


def approve_settlement(conn, run_id: str, actor_id: str) -> dict:
    run = conn.execute("SELECT * FROM settlement_runs WHERE run_id = ?", (run_id,)).fetchone()
    if run is None:
        raise ServiceError("run_missing")
    require_role(conn, run["guild_id"], actor_id, {"approver"})
    if actor_id == run["created_by"]:
        raise ServiceError("approver_must_differ")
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
        event = conn.execute("SELECT name, origin, source_batch_id FROM events WHERE event_id = ?", (run["event_id"],)).fetchone()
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
    return {
        "allowed": True,
        "guild_id": guild_id,
        "role": row["role"],
        "settlements": settlements,
        "drafts": drafts,
        "issues": issues,
        "imports": imports,
    }
