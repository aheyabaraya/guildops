#!/usr/bin/env python3
"""Make single-use test invites for the synthetic guild g-zeus on the linked ax-guildops project.

Each invite is tied to a synthetic character, so joining logs in as that character's owner:
operator = synthetic-zeus-bravo, approver = synthetic-zeus-charlie, member = synthetic-zeus-alpha.
Operator and approver invites normally need a service admin; this writes the invite rows directly
as the database owner (synthetic guild only), so no admin account is created.

The invite URLs are appended to var/qa/haiku-invites.txt (mode 600, git-ignored) and never printed.

    python3 .claude/skills/guildops-walkthrough-qa/scripts/qa-invites.py --run r7 --port 3466
    python3 .../qa-invites.py --run r7 --operators 3 --approvers 2 --members 2
"""
from __future__ import annotations

import argparse
import hashlib
import os
import secrets
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
GUILD = "bbbbbbbb-0001-4000-8000-000000000001"          # synthetic-zeus-guild (003_seed_synthetic.sql), slug g-zeus
CREATED_BY = "cccccccc-0001-4000-8000-000000000001"     # synthetic-zeus-operator
CHARACTER = {
    "operator": "dddddddd-0001-4000-8000-000000000002",  # synthetic-zeus-bravo
    "approver": "dddddddd-0001-4000-8000-000000000003",  # synthetic-zeus-charlie
    "member": "dddddddd-0001-4000-8000-000000000001",    # synthetic-zeus-alpha
}
OUT = ROOT / "var" / "qa" / "haiku-invites.txt"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True, help="tag for this run, e.g. r7")
    ap.add_argument("--port", type=int, default=3466)
    ap.add_argument("--operators", type=int, default=3)
    ap.add_argument("--approvers", type=int, default=2)
    ap.add_argument("--members", type=int, default=2)
    ap.add_argument("--days", type=int, default=3)
    args = ap.parse_args()

    sql = ["begin;"]
    lines = ["", f"# {args.run} — single use, expire in {args.days} days, g-zeus only"]
    for role, count in (("operator", args.operators), ("approver", args.approvers), ("member", args.members)):
        for n in range(count):
            token = secrets.token_urlsafe(24)
            digest = hashlib.sha256(token.encode()).hexdigest()
            sql.append(
                "insert into guildops_v07.invites (guild_id, created_by, code_hash, role, expires_at, character_id) "
                f"values ('{GUILD}', '{CREATED_BY}', decode('{digest}','hex'), '{role}', "
                f"now() + interval '{args.days} days', '{CHARACTER[role]}');"
            )
            lines.append(f"{role}-{args.run}{chr(ord('a') + n)} http://localhost:{args.port}/invite/{token}")
    sql.append("commit;")

    with tempfile.NamedTemporaryFile("w", suffix=".sql", delete=False) as f:
        f.write("\n".join(sql) + "\n")
        sql_path = f.name
    try:
        os.chmod(sql_path, 0o600)
        res = subprocess.run(
            ["supabase", "db", "query", "--linked", "--agent=yes", "--workdir", str(ROOT / "product" / "db"), "--file", sql_path],
            capture_output=True, text=True,
        )
    finally:
        os.unlink(sql_path)
    if res.returncode != 0 or "error" in (res.stdout + res.stderr).lower():
        print("invite insert failed (nothing written to the invite file)", file=sys.stderr)
        return 1

    OUT.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(OUT.parent, 0o700)
    fd = os.open(OUT, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    with os.fdopen(fd, "a") as f:
        f.write("\n".join(lines) + "\n")
    os.chmod(OUT, 0o600)
    names = [line.split()[0] for line in lines[2:]]
    print(f"{len(names)} invites written to var/qa/haiku-invites.txt: {', '.join(names)} (URLs not shown)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
