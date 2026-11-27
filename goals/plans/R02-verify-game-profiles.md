# Research R02 — cross-check the three game profiles

**Status: open.** Researcher: Grok 4.6. Research only. Another Grok run is changing `product/face/`, `product/service/`, `schema/`, docs at the same time.

## Write only

`ax-agent/feature-context/features/screenshot-read/games/hit2.json`, `lordsnine.json`, `zeus.json`. No other file.

## Never

Read `var/`, workbooks, screenshots, `.env`, tokens. No real guild member names.

## Task

For every value in `item_grades`, `item_categories`, `classes`, `combat_power`, `guild_structure`, `bosses`:

1. Find a **second, independent** public source (official site/patch notes/official community first, then a game wiki or major game news). Open the page; do not rely on search snippets alone.
2. Add to that item `"check": {"status": "confirmed"|"conflict"|"single_source", "sources": ["s1","s7"], "note": "..."}` and add any new source to `sources`.
3. `item_grades`: confirm the **order** (rank) with a source that lists the ladder in order. If no source lists the order, set `"order_basis": "inferred"` on the profile and say so in `notes`.
4. Hit2: keep "모험가의 행적" only if a source shows it as a loot color tier; state which item kinds use which ladder in `notes`.
5. Lordsnine: confirm whether 신화 is the top equipment grade and whether anything above it exists.
6. Remove a value only when a source contradicts it; move it to `notes` with the source.

Keep `"status": "unverified"` (only min sets `verified`). Add `"checked_at": "2026-11-24"`.

## Done when

All three files parse with `python3 -c "import json,sys;[json.load(open(f)) for f in sys.argv[1:]]" ax-agent/feature-context/features/screenshot-read/games/*.json`, and the final message gives per game: counts of confirmed / conflict / single_source, the grade order basis, and pages you could not open.
