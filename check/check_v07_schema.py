#!/usr/bin/env python3
"""Fail-closed static check for schema/v07 SQL. No network.

Rejects wrong key types, missing guild tenancy FKs, content columns,
statements outside guildops_v07, and guild-scoped tables without RLS.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TENANCY_SQL = ROOT / "product" / "db" / "v07" / "001_tenancy.sql"
RLS_SQL = ROOT / "product" / "db" / "v07" / "002_rls.sql"
SEED_SQL = ROOT / "product" / "db" / "v07" / "003_seed_synthetic.sql"
EXTRA_SQL = ROOT / "product" / "db" / "v07" / "004_demo_and_invites.sql"
APP_ROLE_SQL = ROOT / "product" / "db" / "v07" / "005_app_role.sql"
PROFILES_SQL = ROOT / "product" / "db" / "v07" / "007_profiles_and_splits.sql"
SEED_PROFILES_SQL = ROOT / "product" / "db" / "v07" / "008_seed_profiles.sql"
SCREENSHOT_SQL = ROOT / "product" / "db" / "v07" / "009_screenshot_writes.sql"
ALLOWED_SCHEMA = "guildops_v07"
ALLOWED_PROJECT = "ax-guildops"
SPLIT_FUNS = frozenset(
    {
        "split_equal",
        "split_by_power",
        "split_custom_pct",
        "split_sheet_formula",
        "create_split_draft",
        "approve_settlement",
        "post_settlement",
    }
)

CONTAINER_TABLES = frozenset(
    {
        "games",
        "guilds",
        "users",
        "characters",
        "events",
        "settlement_runs",
        "auctions",
        "sessions",
    }
)
CHILD_TABLES = frozenset(
    {
        "memberships",
        "character_links",
        "combat_power_snapshots",
        "participations",
        "loot_records",
        "bids",
        "draws",
        "settlement_lines",
        "ledger_entries",
        "guild_policies",
        "game_grades",
        "game_item_categories",
        "game_classes",
        "invites",
        "validation_issues",
        "audit_events",
        "model_usage_logs",
    }
)
GUILD_SCOPED_TABLES = frozenset(
    {
        "guilds",
        "characters",
        "events",
        "settlement_runs",
        "auctions",
        "memberships",
        "character_links",
        "combat_power_snapshots",
        "participations",
        "loot_records",
        "bids",
        "draws",
        "settlement_lines",
        "ledger_entries",
        "guild_policies",
        "invites",
        "validation_issues",
        "audit_events",
        "model_usage_logs",
    }
)
COMPOSITE_FKS = {
    "characters": {("game_id", "guild_id", "guilds", ("game_id", "id"))},
    "character_links": {
        ("guild_id", "main_id", "characters", ("guild_id", "id")),
        ("guild_id", "alt_id", "characters", ("guild_id", "id")),
    },
    "combat_power_snapshots": {("guild_id", "character_id", "characters", ("guild_id", "id"))},
    "participations": {
        ("guild_id", "event_id", "events", ("guild_id", "id")),
        ("guild_id", "character_id", "characters", ("guild_id", "id")),
    },
    "loot_records": {("guild_id", "event_id", "events", ("guild_id", "id"))},
    "bids": {("guild_id", "auction_id", "auctions", ("guild_id", "id"))},
    "draws": {("guild_id", "auction_id", "auctions", ("guild_id", "id"))},
    "settlement_lines": {("guild_id", "run_id", "settlement_runs", ("guild_id", "id"))},
    "ledger_entries": {("guild_id", "run_id", "settlement_runs", ("guild_id", "id"))},
    "settlement_runs": {("guild_id", "event_id", "events", ("guild_id", "id"))},
    "auctions": {("guild_id", "event_id", "events", ("guild_id", "id"))},
}
PERIOD_INDEXES = (
    ("events", ("guild_id", "happened_at")),
    ("combat_power_snapshots", ("guild_id", "character_id", "measured_at")),
    ("ledger_entries", ("guild_id", "character_id", "created_at")),
    ("model_usage_logs", ("created_at",)),
    ("model_usage_logs", ("guild_id", "created_at")),
)
FORBIDDEN_COL_RE = re.compile(r"^(image|prompt|screenshot|raw_text)(_.*)?$", re.IGNORECASE)
TOKEN_COL_RE = re.compile(r"^token(?!_hash$).*$", re.IGNORECASE)
CONSTRAINT_START = re.compile(
    r"^(constraint|unique|check|foreign|primary|exclude)\b", re.IGNORECASE
)
CREATE_SCHEMA_RE = re.compile(
    r"\bcreate\s+schema\s+(?:if\s+not\s+exists\s+)?([A-Za-z_][A-Za-z0-9_]*)",
    re.IGNORECASE,
)
DROP_SCHEMA_RE = re.compile(
    r"\bdrop\s+schema\s+(?:if\s+exists\s+)?([A-Za-z_][A-Za-z0-9_]*)",
    re.IGNORECASE,
)
TABLE_QUAL_RE = re.compile(
    r"\b(?:"
    r"create\s+table(?:\s+if\s+not\s+exists)?|"
    r"alter\s+table|"
    r"drop\s+table|"
    r"insert\s+into|"
    r"references|"
    r"from|"
    r"join|"
    r"update|"
    r"create\s+(?:or\s+replace\s+)?function|"
    r"alter\s+function|"
    r"drop\s+policy(?:\s+if\s+exists)?\s+[A-Za-z_][A-Za-z0-9_]*\s+on|"
    r"create\s+policy\s+[A-Za-z_][A-Za-z0-9_]*\s+on|"
    r"create\s+index(?:\s+if\s+not\s+exists)?\s+[A-Za-z_][A-Za-z0-9_]*\s+on"
    r")\s+(?:only\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*\.\s*([A-Za-z_][A-Za-z0-9_]*)",
    re.IGNORECASE,
)
IN_ON_SCHEMA_RE = re.compile(
    r"\b(?:in|on)\s+schema\s+([A-Za-z_][A-Za-z0-9_]*)",
    re.IGNORECASE,
)
ENABLE_RLS_RE = re.compile(
    r"alter\s+table\s+(?:([A-Za-z_][A-Za-z0-9_]*)\.)?([A-Za-z_][A-Za-z0-9_]*)\s+"
    r"enable\s+row\s+level\s+security",
    re.IGNORECASE,
)
FK_RE = re.compile(
    r"foreign\s+key\s*\(\s*([^)]+)\)\s*references\s+"
    r"(?:([A-Za-z_][A-Za-z0-9_]*)\.)?([A-Za-z_][A-Za-z0-9_]*)\s*\(\s*([^)]+)\)",
    re.IGNORECASE,
)
INDEX_RE = re.compile(
    r"create\s+index\s+(?:if\s+not\s+exists\s+)?[A-Za-z_][A-Za-z0-9_]*\s+on\s+"
    r"(?:([A-Za-z_][A-Za-z0-9_]*)\.)?([A-Za-z_][A-Za-z0-9_]*)\s*\(\s*([^)]+)\)",
    re.IGNORECASE,
)


def _unique(items: list[str]) -> list[str]:
    seen: list[str] = []
    for item in items:
        if item not in seen:
            seen.append(item)
    return seen


def strip_sql_comments(sql: str) -> str:
    out: list[str] = []
    i = 0
    n = len(sql)
    while i < n:
        pair = sql[i : i + 2]
        if pair == "--":
            while i < n and sql[i] != "\n":
                i += 1
            continue
        if pair == "/*":
            end = sql.find("*/", i + 2)
            i = n if end < 0 else end + 2
            continue
        ch = sql[i]
        if ch == "'":
            out.append(ch)
            i += 1
            while i < n:
                out.append(sql[i])
                if sql[i] == "'":
                    if i + 1 < n and sql[i + 1] == "'":
                        out.append(sql[i + 1])
                        i += 2
                        continue
                    i += 1
                    break
                i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def wipe_strings(sql: str) -> str:
    return re.sub(r"'(?:''|[^'])*'", "''", sql)


def _split_top_level(body: str, sep: str = ",") -> list[str]:
    parts: list[str] = []
    buf: list[str] = []
    depth = 0
    for ch in body:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(0, depth - 1)
        if ch == sep and depth == 0:
            parts.append("".join(buf).strip())
            buf = []
            continue
        buf.append(ch)
    tail = "".join(buf).strip()
    if tail:
        parts.append(tail)
    return parts


def parse_tables(sql: str) -> dict[str, dict]:
    text = strip_sql_comments(sql)
    tables: dict[str, dict] = {}
    needle = re.compile(r"create\s+table\s+(?:if\s+not\s+exists\s+)?", re.IGNORECASE)
    for match in needle.finditer(text):
        i = match.end()
        while i < len(text) and text[i].isspace():
            i += 1
        schema = ""
        name_match = re.match(r"([A-Za-z_][A-Za-z0-9_]*)", text[i:])
        if not name_match:
            continue
        first = name_match.group(1)
        i += len(first)
        while i < len(text) and text[i].isspace():
            i += 1
        if i < len(text) and text[i] == ".":
            schema = first
            i += 1
            while i < len(text) and text[i].isspace():
                i += 1
            name_match = re.match(r"([A-Za-z_][A-Za-z0-9_]*)", text[i:])
            if not name_match:
                continue
            name = name_match.group(1)
            i += len(name)
        else:
            name = first
        while i < len(text) and text[i].isspace():
            i += 1
        if i >= len(text) or text[i] != "(":
            continue
        depth = 0
        start = i + 1
        j = i
        while j < len(text):
            if text[j] == "(":
                depth += 1
            elif text[j] == ")":
                depth -= 1
                if depth == 0:
                    break
            j += 1
        body = text[start:j]
        tables[name.lower()] = {
            "schema": schema.lower(),
            "name": name.lower(),
            "body": body,
            "columns": _column_names(body),
            "pk": _pk_kind(body),
            "fks": _foreign_keys(body),
        }
    return tables


def _column_names(body: str) -> list[str]:
    names: list[str] = []
    for piece in _split_top_level(body):
        if not piece or CONSTRAINT_START.match(piece):
            continue
        ident = re.match(r"([A-Za-z_][A-Za-z0-9_]*)", piece)
        if ident:
            names.append(ident.group(1).lower())
    return names


def _pk_kind(body: str) -> str:
    compact = re.sub(r"\s+", " ", body)
    if re.search(
        r"\bid\s+bigint\b[^,]*generated\s+always\s+as\s+identity[^,]*primary\s+key",
        compact,
        re.IGNORECASE,
    ):
        return "bigint"
    if re.search(r"\bid\s+uuid\b[^,]*primary\s+key", compact, re.IGNORECASE):
        return "uuid"
    if re.search(r"\bid\s+uuid\b", compact, re.IGNORECASE) and re.search(
        r"primary\s+key\s*\(\s*id\s*\)", compact, re.IGNORECASE
    ):
        return "uuid"
    if re.search(r"\bid\s+text\b[^,]*primary\s+key", compact, re.IGNORECASE):
        return "text"
    if re.search(r"primary\s+key\s*\(\s*id\s*\)", compact, re.IGNORECASE):
        if re.search(r"\bid\s+bigint\b", compact, re.IGNORECASE):
            return "bigint"
        if re.search(r"\bid\s+uuid\b", compact, re.IGNORECASE):
            return "uuid"
        return "other"
    return "missing"


def _ident_list(raw: str) -> tuple[str, ...]:
    return tuple(part.strip().lower() for part in raw.split(",") if part.strip())


def _foreign_keys(body: str) -> set[tuple]:
    found: set[tuple] = set()
    for match in FK_RE.finditer(body):
        local = _ident_list(match.group(1))
        schema = (match.group(2) or "").lower()
        parent = match.group(3).lower()
        remote = _ident_list(match.group(4))
        found.add((local, schema, parent, remote))
    return found


def schema_scope_reasons(sql: str) -> list[str]:
    reasons: list[str] = []
    stripped = wipe_strings(strip_sql_comments(sql))
    for match in CREATE_SCHEMA_RE.finditer(stripped):
        if match.group(1).lower() != ALLOWED_SCHEMA:
            reasons.append("schema_not_allowed")
    if DROP_SCHEMA_RE.search(stripped):
        reasons.append("schema_not_allowed")
    if re.search(r"\bpublic\s*\.", stripped, re.IGNORECASE):
        reasons.append("schema_not_allowed")
    for match in TABLE_QUAL_RE.finditer(stripped):
        if match.group(1).lower() != ALLOWED_SCHEMA:
            reasons.append("schema_not_allowed")
            break
    for match in IN_ON_SCHEMA_RE.finditer(stripped):
        if match.group(1).lower() != ALLOWED_SCHEMA:
            reasons.append("schema_not_allowed")
    return _unique(reasons)


def key_reasons(tenancy_sql: str) -> list[str]:
    reasons: list[str] = []
    tables = parse_tables(tenancy_sql)
    for name, table in tables.items():
        kind = table["pk"]
        if name in CONTAINER_TABLES and kind != "uuid":
            reasons.append("container_pk_not_uuid")
        if name in CHILD_TABLES and kind != "bigint":
            reasons.append("child_pk_not_bigint")
        if name in CHILD_TABLES and kind == "uuid":
            reasons.append("child_pk_not_bigint")
    return _unique(reasons)


def tenancy_fk_reasons(tenancy_sql: str) -> list[str]:
    reasons: list[str] = []
    tables = parse_tables(tenancy_sql)
    for name, table in tables.items():
        columns = set(table["columns"])
        if name in GUILD_SCOPED_TABLES and name != "guilds" and "guild_id" not in columns:
            reasons.append("guild_id_missing")
        expected = COMPOSITE_FKS.get(name)
        if not expected:
            continue
        have = set()
        for local, _schema, parent, remote in table["fks"]:
            if len(local) < 2:
                continue
            have.add((local[0], local[1], parent, remote))
        if not expected.issubset(have):
            reasons.append("composite_fk_missing")
    return _unique(reasons)


def forbidden_column_reasons(sql: str) -> list[str]:
    reasons: list[str] = []
    tables = parse_tables(sql)
    for table in tables.values():
        for column in table["columns"]:
            if FORBIDDEN_COL_RE.match(column) or TOKEN_COL_RE.match(column):
                reasons.append("forbidden_column")
                return reasons
    return reasons


def rls_reasons(tenancy_sql: str, rls_sql: str) -> list[str]:
    reasons: list[str] = []
    enabled = {match.group(2).lower() for match in ENABLE_RLS_RE.finditer(strip_sql_comments(rls_sql))}
    tables = parse_tables(tenancy_sql)
    scoped = [name for name in tables if name in GUILD_SCOPED_TABLES]
    if not scoped:
        scoped = [name for name in GUILD_SCOPED_TABLES]
    for name in scoped:
        if name in tables and name not in enabled:
            reasons.append("rls_table_missing")
            break
    return reasons


def completeness_reasons(tenancy_sql: str) -> list[str]:
    reasons: list[str] = []
    tables = parse_tables(tenancy_sql)
    names = set(tables)
    for name in CONTAINER_TABLES | CHILD_TABLES:
        if name not in names:
            reasons.append("required_table_missing")
            break
    for table in tables.values():
        if table["schema"] and table["schema"] != ALLOWED_SCHEMA:
            reasons.append("schema_not_allowed")
    lowered = wipe_strings(strip_sql_comments(tenancy_sql)).lower()
    for table_name, cols in PERIOD_INDEXES:
        needle = ", ".join(cols)
        if table_name not in lowered or needle not in lowered:
            reasons.append("period_index_missing")
            break
    return _unique(reasons)


def seed_reasons(seed_sql: str) -> list[str]:
    reasons = schema_scope_reasons(seed_sql)
    reasons += forbidden_column_reasons(seed_sql)
    if "synthetic-" not in seed_sql:
        reasons.append("seed_not_synthetic")
    return _unique(reasons)


CREATE_FN_RE = re.compile(
    r"create\s+(?:or\s+replace\s+)?function\b",
    re.IGNORECASE,
)
DEFINER_FUNS = ("find_session", "insert_session", "revoke_session", "redeem_invite")


def _policy_statements(sql: str) -> list[str]:
    text = wipe_strings(strip_sql_comments(sql))
    out: list[str] = []
    for match in re.finditer(r"create\s+policy\b", text, re.IGNORECASE):
        i = match.start()
        depth = 0
        j = i
        while j < len(text):
            ch = text[j]
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth = max(0, depth - 1)
            elif ch == ";" and depth == 0:
                out.append(text[i:j])
                break
            j += 1
    return out


def _function_headers(sql: str) -> list[str]:
    text = wipe_strings(strip_sql_comments(sql))
    out: list[str] = []
    for match in CREATE_FN_RE.finditer(text):
        rest = text[match.start() :]
        as_match = re.search(r"\bas\s+\$\$", rest, re.IGNORECASE)
        if not as_match:
            continue
        out.append(rest[: as_match.start()])
    return out


def app_role_reasons(sql: str) -> list[str]:
    reasons: list[str] = []
    lowered = wipe_strings(strip_sql_comments(sql)).lower()
    if "guildops_app" not in lowered or "nologin" not in lowered:
        reasons.append("app_role_missing")
    for stmt in _policy_statements(sql):
        if not re.search(r"\bto\s+guildops_app\b", stmt, re.IGNORECASE):
            reasons.append("policy_role_missing")
            break
    for header in _function_headers(sql):
        if not re.search(r"security\s+definer", header, re.IGNORECASE):
            continue
        if not re.search(r"set\s+search_path", header, re.IGNORECASE):
            reasons.append("definer_search_path_missing")
            break
        if "pg_temp" not in header.lower() or ALLOWED_SCHEMA not in header.lower():
            reasons.append("definer_search_path_missing")
            break
    for name in DEFINER_FUNS:
        if name not in lowered:
            reasons.append("definer_function_missing")
            break
    return _unique(reasons)


def extra_reasons(sql: str) -> list[str]:
    reasons: list[str] = []
    if ALLOWED_PROJECT not in sql:
        reasons.append("allowed_project_unspecified")
    if "aheyabaraya_prod" not in sql:
        reasons.append("forbidden_project_unspecified")
    reasons += schema_scope_reasons(sql)
    reasons += forbidden_column_reasons(sql)
    return _unique(reasons)


SKIP_PRIV_ON_RE = re.compile(
    r"\bon\s+(?:function|procedure|routine|schema|database|language)\b",
    re.IGNORECASE,
)
SKIP_PRIV_ON_ALL_RE = re.compile(
    r"\bon\s+(?:all\s+)?(?:tables|sequences|functions|routines)\b",
    re.IGNORECASE,
)
GRANT_REVOKE_PARSE_RE = re.compile(
    r"(grant|revoke)\s+(.+?)\s+on\s+(?:table\s+)?(.+?)\s+(to|from)\s+(.+)$",
    re.IGNORECASE,
)
PRIV_PIECE_RE = re.compile(
    r"(select|insert|update|delete|truncate|references|trigger|all)\b(?:\s*\((.*)\))?",
    re.IGNORECASE | re.DOTALL,
)
INSERT_INTO_RE = re.compile(
    r"insert\s+into\s+(?:[A-Za-z_][A-Za-z0-9_]*\s*\.\s*)?([A-Za-z_][A-Za-z0-9_]*)",
    re.IGNORECASE,
)
ON_CONFLICT_RE = re.compile(r"\bon\s+conflict\b", re.IGNORECASE)


def _grant_revoke_statements(sql: str) -> list[str]:
    text = wipe_strings(strip_sql_comments(sql))
    out: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        match = re.search(r"\b(?:grant|revoke)\b", text[i:], re.IGNORECASE)
        if not match:
            break
        start = i + match.start()
        depth = 0
        j = start
        ended = False
        while j < n:
            ch = text[j]
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth = max(0, depth - 1)
            elif ch == ";" and depth == 0:
                out.append(text[start:j])
                i = j + 1
                ended = True
                break
            j += 1
        if not ended:
            break
    return out


def _sql_ident(raw: str) -> str:
    item = raw.strip()
    if item.lower().startswith("only "):
        item = item[5:].strip()
    if "." in item:
        item = item.split(".")[-1]
    return item.strip().strip('"').lower()


def privilege_reasons(sql: str) -> list[str]:
    table_select: dict[tuple[str, str], bool] = {}
    column_revokes: set[tuple[str, str]] = set()
    for stmt in _grant_revoke_statements(sql):
        compact = re.sub(r"\s+", " ", stmt).strip()
        if SKIP_PRIV_ON_RE.search(compact) or SKIP_PRIV_ON_ALL_RE.search(compact):
            continue
        parsed = GRANT_REVOKE_PARSE_RE.match(compact)
        if not parsed:
            continue
        action = parsed.group(1).lower()
        table_select_change = None
        column_select_revoke = False
        for piece in _split_top_level(parsed.group(2).strip()):
            priv_match = PRIV_PIECE_RE.match(piece.strip())
            if not priv_match:
                continue
            kind = priv_match.group(1).lower()
            cols = priv_match.group(2)
            if kind not in ("select", "all"):
                continue
            if cols is not None:
                if action == "revoke":
                    column_select_revoke = True
            else:
                table_select_change = action == "grant"
        if table_select_change is None and not column_select_revoke:
            continue
        tables = [_sql_ident(item) for item in _split_top_level(parsed.group(3))]
        roles = [
            _sql_ident(re.sub(r"\s+(cascade|restrict)\s*$", "", item, flags=re.I))
            for item in _split_top_level(parsed.group(5))
        ]
        for table in tables:
            if not table:
                continue
            for role in roles:
                if not role:
                    continue
                key = (table, role)
                if table_select_change is not None:
                    table_select[key] = table_select_change
                if column_select_revoke:
                    column_revokes.add(key)
    for key in column_revokes:
        if table_select.get(key):
            return ["column_revoke_under_table_grant"]
    return []


def _function_blocks(sql: str) -> list[tuple[str, str, str]]:
    text = wipe_strings(strip_sql_comments(sql))
    out: list[tuple[str, str, str]] = []
    for match in CREATE_FN_RE.finditer(text):
        rest = text[match.start() :]
        name_match = CREATE_FN_NAME_RE.search(rest)
        if not name_match:
            continue
        name = name_match.group(2).lower()
        as_match = re.search(r"\bas\s+\$\$", rest, re.IGNORECASE)
        if not as_match:
            continue
        header = rest[: as_match.start()]
        body_start = as_match.end()
        end = rest.find("$$", body_start)
        if end < 0:
            continue
        body = rest[body_start:end]
        security = (
            "definer"
            if re.search(r"security\s+definer", header, re.IGNORECASE)
            else "invoker"
        )
        out.append((name, security, body))
    return out


def invoker_on_conflict_reasons(sql: str) -> list[str]:
    rls_tables = set(GUILD_SCOPED_TABLES)
    stripped = wipe_strings(strip_sql_comments(sql))
    for match in ENABLE_RLS_RE.finditer(stripped):
        rls_tables.add(match.group(2).lower())
    latest: dict[str, tuple[str, str]] = {}
    for name, security, body in _function_blocks(sql):
        latest[name] = (security, body)
    for security, body in latest.values():
        if security != "invoker":
            continue
        for conflict in ON_CONFLICT_RE.finditer(body):
            insert = None
            for ins in INSERT_INTO_RE.finditer(body[: conflict.start()]):
                insert = ins
            if insert and insert.group(1).lower() in rls_tables:
                return ["invoker_on_conflict_rls"]
    return []


INSERT_SESSION_GRANT_RE = re.compile(
    r"^(grant|revoke)\s+(?:all|execute)\b.*\bon\s+function\s+"
    r"(?:[A-Za-z_][A-Za-z0-9_]*\s*\.\s*)?insert_session\b",
    re.IGNORECASE,
)
P_ACTOR_FIRST_RE = re.compile(
    r"^if\s+nullif\s*\(\s*current_setting\s*\(\s*'app\.user_id'",
    re.IGNORECASE,
)


def hardening_reasons(sql: str) -> list[str]:
    """Require p_actor definers to bind app.user_id; insert_session not executable by app."""
    reasons: list[str] = []
    latest: dict[str, tuple[str, str, str]] = {}
    text = strip_sql_comments(sql)
    for match in CREATE_FN_RE.finditer(text):
        rest = text[match.start() :]
        name_match = CREATE_FN_NAME_RE.search(rest)
        if not name_match:
            continue
        name = name_match.group(2).lower()
        as_match = re.search(r"\bas\s+\$\$", rest, re.IGNORECASE)
        if not as_match:
            continue
        header = rest[: as_match.start()]
        body_start = as_match.end()
        end = rest.find("$$", body_start)
        if end < 0:
            continue
        body = rest[body_start:end]
        security = (
            "definer"
            if re.search(r"security\s+definer", header, re.IGNORECASE)
            else "invoker"
        )
        latest[name] = (header, security, body)
    for header, security, body in latest.values():
        if security != "definer":
            continue
        if not re.search(r"\bp_actor\b", header, re.IGNORECASE):
            continue
        begin_match = re.search(r"\bbegin\b", body, re.IGNORECASE)
        if not begin_match:
            reasons.append("p_actor_not_bound")
            break
        after = re.sub(r"\s+", " ", body[begin_match.end() :]).strip()
        if not P_ACTOR_FIRST_RE.match(after):
            reasons.append("p_actor_not_bound")
            break
        if "actor_mismatch" not in after.lower() or "p_actor" not in after.lower():
            reasons.append("p_actor_not_bound")
            break
    granted = False
    for stmt in _grant_revoke_statements(sql):
        compact = re.sub(r"\s+", " ", stmt).strip()
        if not INSERT_SESSION_GRANT_RE.match(compact):
            continue
        if not re.search(r"\bguildops_app\b", compact, re.IGNORECASE):
            continue
        granted = compact.lower().startswith("grant")
    if granted:
        reasons.append("insert_session_granted_to_app")
    return _unique(reasons)


def load_v07_sql_files() -> dict[str, str] | None:
    folder = ROOT / "product" / "db" / "v07"
    try:
        return {
            path.name: path.read_text(encoding="utf-8")
            for path in sorted(folder.glob("*.sql"))
        }
    except OSError:
        return None


REQUIRED_V07_SQL = (
    "001_tenancy.sql",
    "002_rls.sql",
    "003_seed_synthetic.sql",
    "004_demo_and_invites.sql",
    "005_app_role.sql",
    "006_usage_admin_only.sql",
    "007_profiles_and_splits.sql",
    "008_seed_profiles.sql",
    "009_screenshot_writes.sql",
    "010_auctions.sql",
    "011_sheet_tabs.sql",
    "012_app_crypto_grants.sql",
    "013_auction_fixes.sql",
    "014_sheet_tab_calc_role.sql",
    "015_guild_slugs.sql",
    "016_read_models.sql",
    "017_face_read.sql",
    "018_login_role_default.sql",
    "019_hardening.sql",
    "022_sheet_calc.sql",
    "023_content_kind.sql",
    "024_roster_states.sql",
    "025_personal_bank.sql",
    "026_calc_rules.sql",
    "027_ingest_jobs.sql",
    "028_binding_and_export.sql",
    "029_images_loot_memo.sql",
    "029b_distribution_policy.sql",
    "029c_auction_photos.sql",
    "030_ingest_files_and_worker.sql",
    "031_calc_draft.sql",
    "032_reject_draft.sql",
)

RM_TABLES = frozenset(
    {
        "rm_guild_version",
        "rm_character_day",
        "rm_guild_day",
        "rm_character_power",
        "rm_character_bank",
    }
)

POLICY_ON_RE = re.compile(
    r"create\s+policy\s+[A-Za-z_][A-Za-z0-9_]*\s+on\s+"
    r"(?:([A-Za-z_][A-Za-z0-9_]*)\s*\.\s*)?([A-Za-z_][A-Za-z0-9_]*)",
    re.IGNORECASE,
)


def repo_reasons(files: dict[str, str] | None = None) -> list[str]:
    if files is None:
        files = load_v07_sql_files()
    if not files:
        return ["packet_unreadable"]
    for name in REQUIRED_V07_SQL:
        if name not in files:
            return ["packet_unreadable"]
    tenancy_sql = files["001_tenancy.sql"]
    rls_sql = files["002_rls.sql"]
    seed_sql = files["003_seed_synthetic.sql"]
    extra_sql = files["004_demo_and_invites.sql"]
    app_sql = files["005_app_role.sql"]
    profiles_sql = files["007_profiles_and_splits.sql"]
    seed_profiles_sql = files["008_seed_profiles.sql"]
    screenshot_sql = files["009_screenshot_writes.sql"]
    auction_fixes_sql = files["013_auction_fixes.sql"]
    read_models_sql = files["016_read_models.sql"]
    face_read_sql = files["017_face_read.sql"]
    login_role_sql = files["018_login_role_default.sql"]
    hardening_sql = files["019_hardening.sql"]
    sheet_calc_sql = files["022_sheet_calc.sql"]
    content_kind_sql = files["023_content_kind.sql"]
    roster_sql = files["024_roster_states.sql"]
    bank_sql = files["025_personal_bank.sql"]
    reasons = evaluate(tenancy_sql, rls_sql, complete=True)
    reasons += seed_reasons(seed_sql)
    reasons += extra_reasons(extra_sql)
    reasons += extra_reasons(app_sql)
    reasons += app_role_reasons(app_sql)
    reasons += extra_reasons(profiles_sql)
    reasons += extra_reasons(seed_profiles_sql)
    reasons += extra_reasons(screenshot_sql)
    reasons += extra_reasons(auction_fixes_sql)
    reasons += extra_reasons(read_models_sql)
    reasons += extra_reasons(face_read_sql)
    reasons += extra_reasons(login_role_sql)
    reasons += extra_reasons(hardening_sql)
    reasons += extra_reasons(sheet_calc_sql)
    reasons += extra_reasons(content_kind_sql)
    reasons += content_kind_reasons(content_kind_sql)
    reasons += extra_reasons(roster_sql)
    reasons += roster_state_reasons(roster_sql)
    reasons += extra_reasons(bank_sql)
    reasons += personal_bank_reasons(bank_sql)
    reasons += split_function_reasons(profiles_sql)
    reasons += read_model_reasons(
        read_models_sql
        + "\n"
        + face_read_sql
        + "\n"
        + login_role_sql
        + "\n"
        + hardening_sql
        + "\n"
        + content_kind_sql
        + "\n"
        + roster_sql
        + "\n"
        + bank_sql
    )
    combined = "\n".join(files[name] for name in sorted(files))
    reasons += privilege_reasons(combined)
    reasons += invoker_on_conflict_reasons(combined)
    reasons += hardening_reasons(combined)
    return _unique(reasons)


CONTENT_KIND_COLUMN_RE = re.compile(
    r"alter\s+table\s+guildops_v07\.events\s+add\s+column\s+if\s+not\s+exists\s+"
    r"content_kind\s+text\s+not\s+null\s+default\s+'boss'",
    re.IGNORECASE,
)
CONTENT_KIND_CHECK_RE = re.compile(
    r"check\s*\(\s*content_kind\s+in\s*\(\s*'boss'\s*,\s*'siege'\s*\)\s*\)",
    re.IGNORECASE,
)
SIEGE_ONLY_RULE_RE = re.compile(r"siege_source|siege_split_method|sheet_calc_pending", re.IGNORECASE)


def content_kind_reasons(sql: str) -> list[str]:
    """023: boss and siege share one flow (D84); no siege-only split rule."""
    reasons: list[str] = []
    body = strip_sql_comments(sql)
    if not CONTENT_KIND_COLUMN_RE.search(body):
        reasons.append("content_kind_column_missing")
    if not CONTENT_KIND_CHECK_RE.search(body):
        reasons.append("content_kind_check_missing")
    if SIEGE_ONLY_RULE_RE.search(body):
        reasons.append("siege_only_rule_present")
    blocks = [block for block in _function_blocks(sql) if block[0].lower() == "face_read"]
    if not blocks:
        reasons.append("content_kind_face_read_missing")
    else:
        text = blocks[-1][2]
        if len(re.findall(r"\be\.content_kind\b", text)) < 3:
            reasons.append("content_kind_face_read_fields_missing")
        # 명단 기록 roster names are staff-only; members get null.
        if not re.search(
            r"'roster'\s*,\s*case\s+when\s+v_role\s+in\s*\(\s*'operator'\s*,\s*'approver'\s*\)\s+then"
            r"[\s\S]{0,400}?c\.name[\s\S]{0,600}?else\s+null\s+end",
            body,
            re.IGNORECASE,
        ):
            reasons.append("participation_roster_not_staff_only")
    if not re.search(
        r"grant\s+execute\s+on\s+function\s+guildops_v07\.face_read\s*\([^)]*\)\s+to\s+guildops_app",
        body,
        re.IGNORECASE,
    ):
        reasons.append("content_kind_face_read_grant_missing")
    return reasons


def roster_state_reasons(sql: str) -> list[str]:
    """024: roster draft/confirmed, approval only after confirm, operator-approved new members."""
    reasons: list[str] = []
    body = strip_sql_comments(sql)
    if not re.search(r"check\s*\(\s*roster_status\s+in\s*\(\s*'draft'\s*,\s*'confirmed'\s*\)\s*\)", body, re.IGNORECASE):
        reasons.append("roster_status_check_missing")
    if not re.search(r"alter\s+column\s+roster_status\s+set\s+default\s+'draft'", body, re.IGNORECASE):
        reasons.append("roster_default_not_draft")
    if not re.search(
        r"create\s+trigger\s+participations_roster_lock\s+after\s+insert\s+or\s+update\s+or\s+delete\s+on\s+guildops_v07\.participations",
        body,
        re.IGNORECASE,
    ) or "raise exception 'roster_confirmed'" not in body:
        reasons.append("roster_lock_trigger_missing")
    if not re.search(
        r"create\s+trigger\s+settlement_roster_confirmed\s+before\s+update\s+on\s+guildops_v07\.settlement_runs",
        body,
        re.IGNORECASE,
    ) or "raise exception 'roster_not_confirmed'" not in body:
        reasons.append("settlement_roster_guard_missing")
    for name in ("set_roster", "confirm_roster", "decide_roster_candidate"):
        match = re.search(
            r"function\s+guildops_v07\." + name + r"\s*\([\s\S]*?\$\$([\s\S]*?)\$\$",
            body,
            re.IGNORECASE,
        )
        if not match or not re.search(r"v_role\s+is\s+distinct\s+from\s+'operator'", match.group(1)):
            reasons.append(f"{name}_not_operator_only")
    if "raise exception 'candidate_already_member'" not in body:
        reasons.append("candidate_exact_name_guard_missing")
    if not re.search(r"alter\s+table\s+guildops_v07\.roster_candidates\s+enable\s+row\s+level\s+security", body, re.IGNORECASE):
        reasons.append("roster_candidates_rls_missing")
    if not re.search(
        r"'candidates'\s*,\s*case\s+when\s+v_role\s+in\s*\(\s*'operator'\s*,\s*'approver'\s*\)\s+then[\s\S]{0,900}?else\s+null\s+end",
        body,
        re.IGNORECASE,
    ):
        reasons.append("roster_candidates_not_staff_only")
    return reasons


BANK_WRITE_FUNS = (
    "request_withdrawal",
    "cancel_withdrawal",
    "process_withdrawal",
    "reject_withdrawal",
    "confirm_withdrawal",
    "mark_item_delivered",
    "undo_item_delivered",
    "confirm_item_delivery",
    "propose_opening_balances",
    "decide_opening_balances",
)


def _fn_body(body: str, name: str) -> str:
    match = re.search(
        r"function\s+guildops_v07\." + name + r"\s*\([\s\S]*?\$\$([\s\S]*?)\$\$",
        body,
        re.IGNORECASE,
    )
    return match.group(1) if match else ""


def personal_bank_reasons(sql: str) -> list[str]:
    """025: withdrawals are negative ledger rows after in-game payment (D76), confirmed by another approver."""
    reasons: list[str] = []
    body = strip_sql_comments(sql)
    if not re.search(
        r"check\s*\(\s*kind\s+in\s*\(\s*'credit'\s*,\s*'remainder'\s*,\s*'adjustment'\s*,\s*'withdrawal'\s*,\s*'opening'\s*\)\s*\)",
        body,
        re.IGNORECASE,
    ):
        reasons.append("ledger_kind_check_missing")
    if not re.search(r"kind\s*=\s*'withdrawal'[^)]*amount_minor\s*<\s*0", body, re.IGNORECASE):
        reasons.append("withdrawal_not_negative")
    for table in ("withdrawal_requests", "item_deliveries", "opening_balance_batches", "opening_balance_lines"):
        if not re.search(
            r"alter\s+table\s+guildops_v07\." + table + r"\s+enable\s+row\s+level\s+security",
            body,
            re.IGNORECASE,
        ):
            reasons.append(f"{table}_rls_missing")
    for name in BANK_WRITE_FUNS:
        fn = _fn_body(body, name)
        if not fn:
            reasons.append(f"{name}_missing")
            continue
        if "insert into audit_events" not in fn:
            reasons.append(f"{name}_not_audited")
    for name in ("process_withdrawal", "reject_withdrawal", "mark_item_delivered", "undo_item_delivered", "propose_opening_balances"):
        if "is distinct from 'operator'" not in _fn_body(body, name):
            reasons.append(f"{name}_not_operator_only")
    for name in ("confirm_withdrawal", "confirm_item_delivery", "decide_opening_balances"):
        fn = _fn_body(body, name)
        if "is distinct from 'approver'" not in fn or "raise exception 'approver_must_differ'" not in fn:
            reasons.append(f"{name}_same_person_allowed")
    request = _fn_body(body, "request_withdrawal")
    if "raise exception 'not_own_character'" not in request or "raise exception 'insufficient_balance'" not in request:
        reasons.append("withdrawal_request_unchecked")
    if "raise exception 'insufficient_balance'" not in _fn_body(body, "process_withdrawal"):
        reasons.append("withdrawal_process_unchecked")
    read = _fn_body(body, "bank_personal_read")
    if not re.search(r"'members'\s*,\s*case\s+when\s+v_role\s+in\s*\(\s*'operator'\s*,\s*'approver'\s*\)", read):
        reasons.append("bank_members_not_staff_only")
    return reasons


CREATE_FN_NAME_RE = re.compile(
    r"create\s+(?:or\s+replace\s+)?function\s+"
    r"(?:([A-Za-z_][A-Za-z0-9_]*)\s*\.\s*)?([A-Za-z_][A-Za-z0-9_]*)\s*\(",
    re.IGNORECASE,
)


def read_model_reasons(sql: str) -> list[str]:
    reasons: list[str] = []
    tables = parse_tables(sql)
    enabled = {
        match.group(2).lower()
        for match in ENABLE_RLS_RE.finditer(strip_sql_comments(sql))
    }
    for name in RM_TABLES:
        if name not in tables:
            reasons.append("rm_table_missing")
            break
    for name in RM_TABLES:
        if name in tables and name not in enabled:
            reasons.append("rls_table_missing")
            break
    covered: set[str] = set()
    for stmt in _policy_statements(sql):
        match = POLICY_ON_RE.search(stmt)
        if not match:
            continue
        table = match.group(2).lower()
        if not table.startswith("rm_"):
            continue
        if not re.search(r"\bto\s+guildops_app\b", stmt, re.IGNORECASE):
            reasons.append("policy_role_missing")
            break
        covered.add(table)
    if "policy_role_missing" not in reasons:
        for name in RM_TABLES:
            if name in tables and name not in covered:
                reasons.append("policy_role_missing")
                break
    for header in _function_headers(sql):
        if not re.search(r"returns\s+trigger\b", header, re.IGNORECASE):
            continue
        if not re.search(r"set\s+search_path", header, re.IGNORECASE):
            reasons.append("trigger_search_path_missing")
            break
        if "pg_temp" not in header.lower() or ALLOWED_SCHEMA not in header.lower():
            reasons.append("trigger_search_path_missing")
            break
    latest_face = None
    for header in _function_headers(sql):
        match = CREATE_FN_NAME_RE.search(header)
        if match and match.group(2).lower() == "face_read":
            latest_face = header
    if latest_face is None:
        reasons.append("face_read_missing")
    elif not re.search(r"security\s+invoker", latest_face, re.IGNORECASE):
        reasons.append("face_read_not_invoker")
    return _unique(reasons)


def split_function_reasons(sql: str) -> list[str]:
    reasons: list[str] = []
    found: set[str] = set()
    for header in _function_headers(sql):
        match = CREATE_FN_NAME_RE.search(header)
        if not match:
            continue
        schema = (match.group(1) or "").lower()
        name = match.group(2).lower()
        if schema != ALLOWED_SCHEMA:
            reasons.append("function_schema_not_allowed")
        if name in SPLIT_FUNS:
            found.add(name)
            if re.search(r"security\s+definer", header, re.IGNORECASE):
                reasons.append("split_function_not_invoker")
            if not re.search(r"security\s+invoker", header, re.IGNORECASE):
                reasons.append("split_function_not_invoker")
    if found != SPLIT_FUNS:
        reasons.append("split_function_missing")
    return _unique(reasons)


def evaluate(tenancy_sql: str, rls_sql: str, *, complete: bool = False) -> list[str]:
    reasons: list[str] = []
    if ALLOWED_PROJECT not in tenancy_sql or ALLOWED_PROJECT not in rls_sql:
        reasons.append("allowed_project_unspecified")
    if "aheyabaraya_prod" not in tenancy_sql or "aheyabaraya_prod" not in rls_sql:
        reasons.append("forbidden_project_unspecified")
    reasons += schema_scope_reasons(tenancy_sql)
    reasons += schema_scope_reasons(rls_sql)
    reasons += key_reasons(tenancy_sql)
    reasons += tenancy_fk_reasons(tenancy_sql)
    reasons += forbidden_column_reasons(tenancy_sql)
    reasons += forbidden_column_reasons(rls_sql)
    reasons += rls_reasons(tenancy_sql, rls_sql)
    if complete:
        reasons += completeness_reasons(tenancy_sql)
        if "revoke all" not in rls_sql.lower() or "anon" not in rls_sql.lower():
            reasons.append("anon_not_revoked")
        if "current_setting('app.user_id'" not in rls_sql.replace(" ", ""):
            reasons.append("session_setting_missing")
    return _unique(reasons)


def render(reasons: list[str]) -> str:
    decision = "ACCEPT" if not reasons else "REJECT"
    lines = [
        "guildops-v07-schema-check",
        f"project: {ALLOWED_PROJECT}",
        f"schema: {ALLOWED_SCHEMA}",
        f"decision: {decision}",
        "reasons: " + (",".join(reasons) if reasons else "none"),
        "suite: PASS" if decision == "ACCEPT" else "suite: FAIL",
    ]
    return "\n".join(lines) + "\n"


def main() -> int:
    files = load_v07_sql_files()
    if files is None:
        sys.stdout.write("guildops-v07-schema-check\nsuite: FAIL\nreasons: packet_unreadable\n")
        return 1
    reasons = repo_reasons(files)
    if reasons == ["packet_unreadable"]:
        sys.stdout.write("guildops-v07-schema-check\nsuite: FAIL\nreasons: packet_unreadable\n")
        return 1
    sys.stdout.write(render(reasons))
    return 0 if not reasons else 1


if __name__ == "__main__":
    raise SystemExit(main())
