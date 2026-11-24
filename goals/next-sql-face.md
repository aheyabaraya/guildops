# Goal — local Next face and SQL settlement

**Status: open.** This file does not write code. Purpose: `sources/vision/PURPOSE.md`. Slot lock: `sources/docs/DASHBOARD_SPEC.md`. Stack split: `sources/implementation/GuildOps_AX_Service_Face_Next_and_SQL_v0.6.md`.

Plans 01–09 live in `goals/archive/plans/`. That slice’s screen is `service/web.py`. This goal removes that HTML from the product face.

Write this goal and its plans in English. On-screen copy stays Korean 해요체.

## Aim

Locally, Next paints the 7-day slots, JSON is the current `dashboard_view`, money rules move to Postgres functions, then `web.py` HTML is retired from the product face. Layout is D45. Color and type follow D46 (tune the existing layout; do not paste another product’s UI).

## Order

Do not start the next plan’s code before the current plan is done.

| Step | File | One line |
| --- | --- | --- |
| 10 | `goals/plans/10-next-face.md` | Local Next. CSS modules or plain CSS. Slots unchanged. Layout D45. Color polish D46 |
| 11 | `goals/plans/11-json-api.md` | Next reads `dashboard_view` JSON |
| 12 | `goals/plans/12-sql-split.md` | `equal_split`, remainder, `approver_must_differ` as Postgres functions |

After 12 still keeps the slots, drop `service/web.py` HTML from the product face. SQLite / DualConn CLI may remain local. Source of truth is `ax-guildops`.

## Out of scope

- Agent picking a new visual system or cloning Linear / Vercel / Attio
- Creating a Vercel project, public deploy
- Discord OAuth, bot, OCR, official game API
- Copying Toss assets or SDK
- Nicknames, xlsx, tokens in the repo
- Overwriting v0.4 or v0.5 bodies
- Inventing measured metrics
- Killing the running `serve` process

## Done

A member on local Next sees 7-day window, combat, and large numbers; has no tonight form; bank and raids are tabs; JSON matches `dashboard_view`; tests that call shipped entry points fail equal-split, remainder, and same-person approve. Public URL is not a done condition.
