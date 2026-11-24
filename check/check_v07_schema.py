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
TENANCY_SQL = ROOT / "schema" / "v07" / "001_tenancy.sql"
RLS_SQL = ROOT / "schema" / "v07" / "002_rls.sql"
SEED_SQL = ROOT / "schema" / "v07" / "003_seed_synthetic.sql"
EXTRA_SQL = ROOT / "schema" / "v07" / "004_demo_and_invites.sql"
APP_ROLE_SQL = ROOT / "schema" / "v07" / "005_app_role.sql"
PROFILES_SQL = ROOT / "schema" / "v07" / "007_profiles_and_splits.sql"
SEED_PROFILES_SQL = ROOT / "schema" / "v07" / "008_seed_profiles.sql"
SCREENSHOT_SQL = ROOT / "schema" / "v07" / "009_screenshot_writes.sql"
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


CREATE_FN_NAME_RE = re.compile(
    r"create\s+(?:or\s+replace\s+)?function\s+"
    r"(?:([A-Za-z_][A-Za-z0-9_]*)\s*\.\s*)?([A-Za-z_][A-Za-z0-9_]*)\s*\(",
    re.IGNORECASE,
)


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
    try:
        tenancy_sql = TENANCY_SQL.read_text(encoding="utf-8")
        rls_sql = RLS_SQL.read_text(encoding="utf-8")
        seed_sql = SEED_SQL.read_text(encoding="utf-8")
        extra_sql = EXTRA_SQL.read_text(encoding="utf-8")
        app_sql = APP_ROLE_SQL.read_text(encoding="utf-8")
        profiles_sql = PROFILES_SQL.read_text(encoding="utf-8")
        seed_profiles_sql = SEED_PROFILES_SQL.read_text(encoding="utf-8")
        screenshot_sql = SCREENSHOT_SQL.read_text(encoding="utf-8")
    except OSError:
        sys.stdout.write("guildops-v07-schema-check\nsuite: FAIL\nreasons: packet_unreadable\n")
        return 1
    reasons = evaluate(tenancy_sql, rls_sql, complete=True)
    reasons += seed_reasons(seed_sql)
    reasons += extra_reasons(extra_sql)
    reasons += extra_reasons(app_sql)
    reasons += app_role_reasons(app_sql)
    reasons += extra_reasons(profiles_sql)
    reasons += extra_reasons(seed_profiles_sql)
    reasons += extra_reasons(screenshot_sql)
    reasons += split_function_reasons(profiles_sql)
    reasons = _unique(reasons)
    sys.stdout.write(render(reasons))
    return 0 if not reasons else 1


if __name__ == "__main__":
    raise SystemExit(main())
