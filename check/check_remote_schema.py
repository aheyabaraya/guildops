#!/usr/bin/env python3
"""Fail-closed check for the ax-guildops review packet.

Aligns table names across SQLite, Prisma, and the apply SQL. Refuses the
wrong project, apply without a human packet, token files in the repo, and
INSERT in the apply file. This process does not execute SQL remotely.
Python standard library only.
"""

from __future__ import annotations

import re
import sqlite3
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SQLITE_SCHEMA = ROOT / "examples" / "db" / "draft" / "schema.sql"
PRISMA_SCHEMA = ROOT / "product" / "db" / "prisma" / "schema.prisma"
APPLY_SQL = ROOT / "examples" / "db" / "review" / "apply.sql"
PACKET = ROOT / "examples" / "db" / "review" / "PACKET.md"
GAPS = ROOT / "wiki" / "sources" / "docs" / "SERVICE_GAPS.md"
HUMAN_APPROVED = ROOT / "examples" / "db" / "review" / "HUMAN_APPROVED"

ALLOWED_PROJECT = "ax-guildops"
FORBIDDEN_PROJECTS = frozenset({"aheyabaraya_prod"})
REQUIRED_TABLES = ("source_workbooks", "character_specs", "ledger_entries", "games", "guilds")
OPEN_GAPS = ("G1", "G2", "G3", "G4")
TOKEN_NAMES = frozenset(
    {
        "supabase.token",
        "credentials.json",
        "mcp_credentials.json",
        ".env",
    }
)
SKIP_DIRS = frozenset({".git", "__pycache__", "var", "node_modules", ".grok"})

CREATE_TABLE = re.compile(r"CREATE TABLE\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(", re.IGNORECASE)
PRISMA_MAP = re.compile(r'@@map\("([A-Za-z_][A-Za-z0-9_]*)"\)')
INSERT_STMT = re.compile(r"\bINSERT\s+INTO\b", re.IGNORECASE)
GAP_ROW = re.compile(r"^\| (G\d+) \|.*\| (열림|닫힘)", re.MULTILINE)


def table_names(sql: str) -> list[str]:
    return CREATE_TABLE.findall(sql)


def prisma_tables(text: str) -> list[str]:
    return PRISMA_MAP.findall(text)


def _unique(items: list[str]) -> list[str]:
    seen: list[str] = []
    for item in items:
        if item not in seen:
            seen.append(item)
    return seen


def apply_reasons(project: str, human_approved: bool) -> list[str]:
    reasons: list[str] = []
    if project in FORBIDDEN_PROJECTS:
        reasons.append("forbidden_project")
    if project != ALLOWED_PROJECT:
        reasons.append("project_not_allowed")
    if not human_approved:
        reasons.append("human_packet_required")
    return reasons


def apply_remote(project: str, human_approved: bool) -> dict:
    reasons = apply_reasons(project, human_approved)
    if reasons:
        return {"applied": False, "allowed": False, "reasons": reasons}
    return {
        "applied": False,
        "allowed": True,
        "reasons": ["apply_is_human_action"],
        "project": ALLOWED_PROJECT,
    }


def alignment_reasons(
    sqlite_sql: str,
    prisma_text: str,
    apply_sql: str,
    packet_text: str,
) -> list[str]:
    reasons: list[str] = []
    sqlite_names = table_names(sqlite_sql)
    apply_names = table_names(apply_sql)
    prisma_names = prisma_tables(prisma_text)
    if not sqlite_names:
        reasons.append("sqlite_tables_missing")
    if sqlite_names != apply_names:
        reasons.append("table_names_disagree")
    if set(sqlite_names) != set(prisma_names):
        reasons.append("prisma_tables_disagree")
    for name in REQUIRED_TABLES:
        if name not in sqlite_names or name not in apply_names or name not in prisma_names:
            reasons.append("required_table_missing")
            break
    if INSERT_STMT.search(apply_sql):
        reasons.append("apply_contains_insert")
    if ALLOWED_PROJECT not in apply_sql or ALLOWED_PROJECT not in packet_text:
        reasons.append("allowed_project_unspecified")
    if "aheyabaraya_prod" not in apply_sql or "aheyabaraya_prod" not in packet_text:
        reasons.append("forbidden_project_unspecified")
    if "Phase 0" not in packet_text:
        reasons.append("packet_claims_lock")
    for heading in ("이 패킷이 묻는 결정", "적용하면 생기는 것", "표"):
        if heading not in packet_text:
            reasons.append("packet_too_thin")
            break
    return _unique(reasons)


def gap_reasons(gaps_text: str) -> list[str]:
    found = {match.group(1): match.group(2) for match in GAP_ROW.finditer(gaps_text)}
    reasons: list[str] = []
    for gap_id in OPEN_GAPS:
        if found.get(gap_id) != "열림":
            reasons.append("security_gap_closed")
            break
    return reasons


def _iter_repo_files(root: Path):
    git_dir = root / ".git"
    if git_dir.exists():
        result = subprocess.run(
            ["git", "ls-files", "-z"],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode == 0:
            for relative in result.stdout.split("\0"):
                if relative:
                    yield root / relative
            return
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        try:
            relative_parts = path.relative_to(root).parts
        except ValueError:
            continue
        if any(part in SKIP_DIRS for part in relative_parts):
            continue
        yield path


def token_file_reasons(root: Path = ROOT) -> list[str]:
    for path in _iter_repo_files(root):
        name = path.name
        if name == ".env.example":
            continue
        if name in TOKEN_NAMES or name.endswith(".pem") or name.endswith(".key"):
            return ["secret_file_in_repo"]
        lowered = name.lower()
        if "service_role" in lowered or lowered.endswith(".token"):
            return ["secret_file_in_repo"]
    return []


def human_approval_file_reasons(root: Path = ROOT) -> list[str]:
    marker = root / "examples" / "db" / "review" / "HUMAN_APPROVED"
    if marker.is_file():
        return ["human_approved_marker_present"]
    return []


def sqlite_opens_draft(schema_path: Path = SQLITE_SCHEMA) -> list[str]:
    conn = sqlite3.connect(":memory:")
    try:
        conn.executescript(schema_path.read_text(encoding="utf-8"))
        names = {
            row[0]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
            if row[0] != "sqlite_sequence"
        }
    except sqlite3.Error:
        return ["sqlite_schema_unreadable"]
    finally:
        conn.close()
    expected = set(table_names(schema_path.read_text(encoding="utf-8")))
    if names != expected:
        return ["sqlite_tables_disagree"]
    return []


def evaluate(root: Path = ROOT) -> list[str]:
    reasons: list[str] = []
    try:
        sqlite_sql = (root / "examples" / "db" / "draft" / "schema.sql").read_text(encoding="utf-8")
        prisma_text = (root / "product" / "db" / "prisma" / "schema.prisma").read_text(encoding="utf-8")
        apply_sql = (root / "examples" / "db" / "review" / "apply.sql").read_text(encoding="utf-8")
        packet_text = (root / "examples" / "db" / "review" / "PACKET.md").read_text(encoding="utf-8")
        gaps_text = (root / "wiki" / "sources" / "docs" / "SERVICE_GAPS.md").read_text(encoding="utf-8")
    except OSError:
        return ["packet_unreadable"]
    reasons.extend(alignment_reasons(sqlite_sql, prisma_text, apply_sql, packet_text))
    reasons.extend(gap_reasons(gaps_text))
    reasons.extend(token_file_reasons(root))
    reasons.extend(human_approval_file_reasons(root))
    reasons.extend(sqlite_opens_draft(root / "examples" / "db" / "draft" / "schema.sql"))
    gate = apply_remote(ALLOWED_PROJECT, False)
    if gate["applied"] or "human_packet_required" not in gate["reasons"]:
        reasons.append("default_apply_not_refused")
    forbidden = apply_remote("aheyabaraya_prod", True)
    if forbidden["applied"] or "forbidden_project" not in forbidden["reasons"]:
        reasons.append("forbidden_project_not_refused")
    return _unique(reasons)


def render(reasons: list[str]) -> str:
    decision = "ACCEPT" if not reasons else "REJECT"
    lines = [
        "guildops-remote-schema-check",
        f"project: {ALLOWED_PROJECT}",
        f"decision: {decision}",
        "applied: no",
        "source_of_truth: sqlite",
        "reasons: " + (",".join(reasons) if reasons else "none"),
        "suite: PASS" if decision == "ACCEPT" else "suite: FAIL",
    ]
    return "\n".join(lines) + "\n"


def main() -> int:
    reasons = evaluate(ROOT)
    text = render(reasons)
    sys.stdout.write(text)
    return 0 if not reasons else 1


if __name__ == "__main__":
    sys.exit(main())
