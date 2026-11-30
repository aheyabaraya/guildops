# Research R01 — prettier design references, and game profiles for screenshot reading

**Status: open.** Researcher: Grok 4.6 (`./product/bin/grok-implement goals/archive/plans/R01-research-design-and-games.md`). Verifier: the planning session, then min. This is research only: **no code changes.** Another Grok run is changing `schema/`, `product/service/`, `check/`, `product/bin/` and the status docs at the same time — do not touch those.

## Write only these files

1. `wiki/sources/references/UX_REFERENCES_v0.8_candidates.md`
2. `ax-agent/feature-context/features/screenshot-read/games/hit2.json`
3. `ax-agent/feature-context/features/screenshot-read/games/lordsnine.json`
4. `ax-agent/feature-context/features/screenshot-read/games/zeus.json` (game: 오만의 신)

Do not edit any other file, including `CHANGELOG.md`, `STATUS.md`, `NEXT.md`, wiki, `AGENTS.md`.

## Never

Read `var/`, workbooks, screenshots on disk, `.env`, tokens, `~/Downloads`. Do not use real guild member names. Use public web sources only. Do not download files to the repo; link to pages and public image URLs.

## Part A — design references (for min to judge "prettier")

Context: the current face (`product/face/`, tokens in `product/face/app/globals.css`, screens in `wiki/sources/docs/SCREEN_DESIGN.md`, mock `wiki/sources/references/screen-design-v0.7.html`) is compact, rounded, low-saturation. min says it became compact but wants it **prettier**, cannot say how yet, and wants references to decide. It must work on **mobile (375px) and desktop**. It is a data product: lists, tables, small numbers, status badges, a ledger, a bid card, upload-and-confirm rows.

Find **12–16 candidates**, grouped into 3–4 distinct visual directions (for example: "soft pastel cards", "editorial with strong type", "warm neutral with one accent", "game-flavored but clean"). Prefer real shipped products and public design galleries. For each candidate give:

| field | content |
| --- | --- |
| name, URL | page you actually opened; mark "미확인" if not opened |
| image | a public screenshot/image URL if the page exposes one |
| direction | which of your 3–4 directions |
| what is pretty | concrete: type scale, color pairing (hex if visible), radius, density, iconography, empty states, motion |
| fits which GuildOps screen | 내 현황 / 길드관리 / 은행관리 / 기타메모 / 보탐 기록 / 입찰 / 관리자 사용량 |
| mobile | how it behaves on a phone (if shown) |

End with: a one-paragraph summary per direction, and 3 concrete token proposals (font family + sizes, 6–8 color hex values with light/dark, radius, shadow) that min can choose between. Korean prose. Do not copy logos or brand assets; references are for judgment only.

## Part B — game profiles

Fill the three JSON files exactly in the format of `ax-agent/feature-context/features/screenshot-read/games/PROFILE_FORMAT.md`. Read that file first.

Priorities, in order:
1. `item_grades` — the full grade ladder with rank order and color hints. **Hit2 has many grades; get the complete list.** Include grades for gear and for other item kinds if they differ (use `notes` to say which ladder applies to what).
2. `item_categories` — boss-drop relevant categories (무기, 방어구, 장신구, 스킬북, 재료, 탈것/컬렉 등). Set `priority_rule_default` to `combat_power` for skill-type items, else `none`.
3. `classes` with role (`tank`, `healer`, `dealer`, `support`).
4. `combat_power` name and unit as the game shows it.
5. `guild_structure` (ranks, alliance/연합 support).
6. `bosses` that guilds commonly hunt together (field/world/guild bosses).
7. `screens` — where names, items, grades, and combat power appear on the in-game UI (party/raid window, chat, loot log, character info, guild member list).

Rules: every list item has a `source` id that points to an entry in `sources` with URL, title, accessed date. If sources disagree, pick the official one and write the disagreement in `notes`. Anything you cannot source goes to `notes`, not into the lists. Set `"status": "unverified"`. Validate each file is valid JSON.

## Done when

The four files exist, the three JSON files parse (`python3 -c "import json,sys;[json.load(open(f)) for f in sys.argv[1:]]" ax-agent/feature-context/features/screenshot-read/games/*.json`), and the final message lists: number of candidates per direction, number of grades per game, and any source you could not open.
