"""Synthetic guilds for the local slice. One shared database, three game rows."""

from __future__ import annotations

import json
import sqlite3

from product.service.pipeline import new_id

GAMES = ("zeus", "lordsnine", "hit2")
NAMES = ("synthetic-alpha", "synthetic-bravo", "synthetic-charlie")


def _user(conn, user_id: str, display_name: str) -> None:
    conn.execute("INSERT INTO users (user_id, display_name) VALUES (?, ?)", (user_id, display_name))


def seed(conn: sqlite3.Connection) -> dict:
    roster = {"guilds": {}, "users": {"outsider": "user-outsider"}, "characters": {}}
    with conn:
        for game_key in GAMES:
            conn.execute("INSERT INTO games (game_key) VALUES (?)", (game_key,))
            guild_id = f"guild-{game_key}"
            conn.execute(
                "INSERT INTO guilds (guild_id, game_key, display_name) VALUES (?, ?, ?)",
                (guild_id, game_key, f"demo-{game_key}"),
            )
            roster["guilds"][game_key] = guild_id
            roster["characters"][game_key] = {}
            for role in ("operator", "approver", "member"):
                user_id = f"user-{game_key}-{role}"
                _user(conn, user_id, f"{game_key} {role}")
                conn.execute(
                    "INSERT INTO memberships (membership_id, guild_id, user_id, role) VALUES (?, ?, ?, ?)",
                    (new_id("mem"), guild_id, user_id, role),
                )
                roster["users"][f"{game_key}-{role}"] = user_id
            for name in NAMES:
                character_id = f"char-{game_key}-{name.removeprefix('synthetic-')}"
                conn.execute(
                    "INSERT INTO characters (character_id, guild_id, display_name) VALUES (?, ?, ?)",
                    (character_id, guild_id, name),
                )
                roster["characters"][game_key][name] = character_id
            conn.execute(
                """INSERT INTO policy_versions
                   (policy_version_id, guild_id, policy_type, params_json, status, note)
                   VALUES (?, ?, 'equal_split', ?, 'active_for_new_events', ?)""",
                (
                    f"policy-equal-{game_key}",
                    guild_id,
                    json.dumps({"split": "confirmed_participants"}, sort_keys=True),
                    "Draft policy for new events. Historical game rules stay in review.",
                ),
            )
        _user(conn, "user-outsider", "outsider")
    return roster
