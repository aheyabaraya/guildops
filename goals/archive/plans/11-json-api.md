# Plan 11 — first screen from local rows

> Closed 2026-11-24. Superseded by `goals/v0.7-direction.md`. Classify entry and live frame JSON landed; the human name check moves to plan 14.

**Status: local entry points are in.** Plan 10 is done (`face/`). Detail is the implementation memo in `goals/next-sql-face.md`. `python3 ax-agent/classify_frame.py` classifies. `python3 -m service.frame_view` is the JSON the live face reads. Postgres `equal_split` stays plan 12. A person still checks real names on this machine.

## Constraints for this session

- Posted share and bank come from the deterministic ledger. Do not invent amounts. Checks, support, combat, and points stay `amount_effect` none.
- Current `dashboard_view` does not already contain 자기 현황 and 중앙. Add those fields from gitignored `var/` sheet records. Week rows must not stay the synthetic scenario once a guild is converted.
- Real character names and figures are visible only from that local file. Committed tests and fixtures stay synthetic. Do not print names into the repo.
- No membership → `allowed: false` and no amount tables. Other guilds the same.
- Member JSON with draft amounts or tonight-form fields = fail. `work_runs` is operator and approver only.
- GET does not open the sheet. Connection metadata only. The sheet reader is a separate entrance, not the first screen.
- No sheet uses the same empty frame. Empty slots say so per game.
- Discord login is not this plan. Test role `actor` for now.
- Tests call the shipped entry point. Do not rebuild the JSON inside the test.
- 게시 does not change the bank number. Plan 12 owns `equal_split`.

## Work

1. Expand convert so classified sheets land in `var/` as records. Derived settlement and point sheets land as checks, not as a second participation copy and not as ledger rows. Stdout stays counts.
2. Add a JSON entry point Next calls. Body includes 자기 현황, 중앙, 명단, 메모, and a secondary sheet-reader flag, plus posted share and bank.
3. Same view per role; strip or empty draft keys for members.
4. `ax-agent` execution classifies a sheet-name list into `remainder_clusters`, or returns the empty frame when there is no sheet. Nine nodes stay. Output status `proposed`.
5. Chatbot POST receives slot summary only. Refuse approve, ledger, merge. Keep `service/chat.py` boundary.
6. Checks: other guild 403, no member drafts, posted share only, check rows do not post the bank, synthetic fixtures contain no real names.

## Done

On this machine, each guild’s Next face shows real names and figures in the first-screen frame, empty slots are spoken per game, and no-sheet opens the same frame. CI stays on synthetic fixtures. Postgres functions are plan 12.
