# Plan 11 — dashboard_view JSON

**Status: open. Do not write code before plan 10 is done.** Work unit `dashboard_json`. Values Next reads are the same dict `dashboard_view` already builds.

## Constraints for this session

- JSON is `service/pipeline.py` `dashboard_view`. Do not invent amounts.
- No membership → `allowed: false` and no amount tables. Other guilds the same.
- Member JSON with draft amounts or tonight-form fields = fail. `work_runs` is operator and approver only.
- GET does not open the sheet. Connection metadata only.
- Discord login is not this plan. Test role `actor` for now.
- Tests call the shipped entry point. Do not rebuild the JSON inside the test.

## Work

1. Add a JSON entry point Next calls. Body is `dashboard_view` output.
2. Same view per role; strip or empty draft keys for members, matching what HTML hides today.
3. Align Recap, combat, week_raids, roster, contribution, bank_tab, review, sheet_connected with slot names.
4. Chatbot POST receives slot summary only. Refuse approve, ledger, merge. Keep `service/chat.py` boundary.
5. Checks: other guild 403, no member drafts, Recap is posted share only.

## Done

Local Next fills 7-day slots from JSON, member responses have no drafts, fields match `dashboard_view`. Postgres functions are plan 12.
