# Goal plans

This folder holds **open** plans only. It does not override `AGENTS.md`, contracts, or schema.

Purpose lives in `sources/vision/PURPOSE.md`. Current numbers live in `STATUS.md`. Next work lives in `NEXT.md`. Destination architecture is `sources/implementation/` v0.4. Face lock is v0.5. Stack split is the v0.6 addendum.

Write new plans in **English**. Product UI copy (해요체) stays Korean in `DASHBOARD_SPEC.md`.

## Archive rule

After a plan is written and its development finishes, move it to `goals/archive/`. Plans 01–09, the local engine, the commander dashboard, and graph context drafts are already there (historical Korean).

Do not start the next plan’s code before the current plan is done.

## Open now

Goal: `goals/next-sql-face.md` — local Next face, `dashboard_view` JSON, Postgres equal split. Then drop `web.py` HTML from the product face.

| Step | File | One line |
| --- | --- | --- |
| 10 | `goals/plans/10-next-face.md` | Local Next. Slot spec. Layout D45. Color D46. **no app yet** |
| 11 | `goals/plans/11-json-api.md` | `dashboard_view` as JSON |
| 12 | `goals/plans/12-sql-split.md` | Postgres `equal_split`, remainder, approver split |

Next hand: plan 10. Discord login and membership RLS open as a new file after human approval.
