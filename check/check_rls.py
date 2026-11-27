#!/usr/bin/env python3
"""Fail-closed check for ax-guildops row security SQL.

Requires ENABLE ROW LEVEL SECURITY on every apply.sql table and a revoke
of anon rights. Does not mark gaps G1–G4 closed. Does not print secrets.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APPLY_SQL = ROOT / "examples" / "db" / "review" / "apply.sql"
RLS_SQL = ROOT / "examples" / "db" / "review" / "rls.sql"
CREATE_TABLE = re.compile(r"CREATE TABLE\s+([A-Za-z_][A-Za-z0-9_]*)", re.IGNORECASE)
ALLOWED_PROJECT = "ax-guildops"


def table_names(sql: str) -> list[str]:
    return CREATE_TABLE.findall(sql)


def evaluate(apply_sql: str, rls_sql: str) -> list[str]:
    reasons: list[str] = []
    if ALLOWED_PROJECT not in rls_sql:
        reasons.append("allowed_project_unspecified")
    if "aheyabaraya_prod" not in rls_sql:
        reasons.append("forbidden_project_unspecified")
    if "REVOKE ALL" not in rls_sql.upper() or "anon" not in rls_sql:
        reasons.append("anon_not_revoked")
    names = table_names(apply_sql)
    if not names:
        reasons.append("apply_tables_missing")
    for name in names:
        needle = f"ALTER TABLE {name} ENABLE ROW LEVEL SECURITY"
        if needle.lower() not in rls_sql.lower():
            reasons.append("rls_table_missing")
            break
    if "FORCE ROW LEVEL SECURITY" in rls_sql.upper():
        reasons.append("rls_forced_on_owner")
    return list(dict.fromkeys(reasons))


def render(reasons: list[str]) -> str:
    decision = "ACCEPT" if not reasons else "REJECT"
    lines = [
        "guildops-rls-check",
        f"project: {ALLOWED_PROJECT}",
        f"decision: {decision}",
        "anon: revoked",
        "reasons: " + (",".join(reasons) if reasons else "none"),
        "suite: PASS" if decision == "ACCEPT" else "suite: FAIL",
    ]
    return "\n".join(lines) + "\n"


def main() -> int:
    try:
        apply_sql = APPLY_SQL.read_text(encoding="utf-8")
        rls_sql = RLS_SQL.read_text(encoding="utf-8")
    except OSError:
        sys.stdout.write("guildops-rls-check\nsuite: FAIL\nreasons: packet_unreadable\n")
        return 1
    reasons = evaluate(apply_sql, rls_sql)
    sys.stdout.write(render(reasons))
    return 0 if not reasons else 1


if __name__ == "__main__":
    sys.exit(main())
