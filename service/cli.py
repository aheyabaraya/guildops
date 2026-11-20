"""Shipped local walk. Prints the demo decisions and does not publish a service URL."""

from __future__ import annotations

from service.pipeline import (
    approve_mapping,
    approve_settlement,
    correct_posted,
    create_equal_split,
    post_settlement,
    read_guild,
    stage_sheet,
)
from service.samples import HIT2_TRADES, LORDSNINE_MATRIX, LORDSNINE_POINTS, ZEUS_CELLS, sheet_bytes
from service.seed import seed
from service.store import connect


def build(check_same_thread: bool = True):
    conn = connect(check_same_thread=check_same_thread)
    roster = seed(conn)
    sheets = (
        ("zeus", "distribution_rows", ZEUS_CELLS),
        ("lordsnine", "participation_matrix", LORDSNINE_MATRIX),
        ("lordsnine", "point_rows", LORDSNINE_POINTS),
        ("hit2", "trade_rows", HIT2_TRADES),
    )
    for game_key, sheet, cells in sheets:
        staged = stage_sheet(
            conn,
            guild_id=roster["guilds"][game_key],
            game_key=game_key,
            sheet=sheet,
            cells=cells,
            actor_id=roster["users"][f"{game_key}-operator"],
            file_bytes=sheet_bytes(cells),
        )
        approve_mapping(conn, staged["batch_id"], roster["users"][f"{game_key}-approver"])
    return conn, roster


def walk() -> str:
    conn, roster = build()
    guild_id = roster["guilds"]["zeus"]
    created = create_equal_split(
        conn,
        guild_id=guild_id,
        event_name="sample new event",
        participant_ids=list(roster["characters"]["zeus"].values()),
        budget_minor=100,
        currency="SAMPLE",
        actor_id=roster["users"]["zeus-operator"],
    )
    approve_settlement(conn, created["run_id"], roster["users"]["zeus-approver"])
    posted = post_settlement(conn, created["run_id"], roster["users"]["zeus-operator"], "demo-post-1")
    reposted = post_settlement(conn, created["run_id"], roster["users"]["zeus-operator"], "demo-post-1")
    member = read_guild(conn, roster["users"]["zeus-member"], guild_id)
    outsider = read_guild(conn, roster["users"]["outsider"], guild_id)
    other = read_guild(conn, roster["users"]["lordsnine-member"], guild_id)
    issue_codes = set()
    for game_key in ("zeus", "lordsnine", "hit2"):
        view = read_guild(conn, roster["users"][f"{game_key}-member"], roster["guilds"][game_key])
        issue_codes.update(issue["code"] for issue in view["issues"])
    issue_codes = sorted(issue_codes)
    original = conn.execute(
        "SELECT COALESCE(SUM(amount_minor), 0) FROM ledger_entries WHERE run_id = ? AND kind = 'credit'",
        (created["run_id"],),
    ).fetchone()[0]
    correct_posted(conn, created["run_id"], roster["users"]["zeus-approver"], "sample correction")
    kept = conn.execute(
        "SELECT COALESCE(SUM(amount_minor), 0) FROM ledger_entries WHERE run_id = ? AND kind = 'credit'",
        (created["run_id"],),
    ).fetchone()[0]
    lines = [
        "guildops-demo-walk",
        "foundation_status: unapproved_draft_slice",
        f"issues: {','.join(issue_codes)}",
        "budget_minor: 100",
        f"line_count: {created['line_count']}",
        f"remainder_minor: {created['remainder_minor']}",
        f"post_count: {posted['entry_count']}",
        f"repost_count: {reposted['entry_count']}",
        f"member_settlements: {len(member['settlements'])}",
        f"outsider: {'denied' if not outsider['allowed'] else 'allowed'}",
        f"other_guild: {'denied' if not other['allowed'] else 'allowed'}",
        f"correction: {'original_kept' if kept == original else 'original_changed'}",
    ]
    return "\n".join(lines) + "\n"


def main() -> None:
    print(walk(), end="")


if __name__ == "__main__":
    main()
