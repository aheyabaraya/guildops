# Plan 12 — Postgres equal split

> Closed 2026-11-24. Superseded by `goals/v0.7-direction.md`. Folded into plan 16 (sheet-formula split, D52).

**Status: open. Do not write code before plan 11 is done.** Work unit `sql_split`. Target is `ax-guildops`. Refuse `aheyabaraya_prod`.

## Constraints for this session

- Amount math is deterministic. Next and the model do not divide.
- Move three rules into functions: `equal_split` (integer shares), guild `remainder` (not dumped on one member), `approver_must_differ`.
- Do not post to the ledger before approve. The same post creates rows once.
- Tests call the shipped entry point. Do not reimplement expected shares in the test.
- SQLite / DualConn CLI may remain local. Product read/write truth is Postgres.
- This is not a Phase 0 schema lock. Empty 26 tables already exist. Adding functions is not min approval.
- Do not apply remote DDL without a human packet.

## Work

1. Postgres function: integer equal split and remainder. Budget 100, three people → 33, 33, 33, remainder 1.
2. Same-person approve is rejected with `approver_must_differ`.
3. Post writes share `credit` rows and a guild `remainder` row. Same idempotency key does not add rows.
4. `dashboard_view` reads that ledger. Member Recap is posted lines only.
5. `python3 -m unittest` calls the shipped entry point and fails the bad cases.

## Done

Split, remainder, and same-person approve go through Postgres functions; member large numbers change only after post. Then drop `service/web.py` HTML from the product face. Not a public deploy.
