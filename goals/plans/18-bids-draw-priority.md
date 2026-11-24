# Plan 18 — Range bids, public draw, priority rules

**Status: open.** Implementer: Grok 4.6. Decisions: D54. Rules: `sources/implementation/GuildOps_AX_Direction_v0.7.md` §05.2 (B1–B15) and §05.3. Read them fully.

## Goal

Auctions open from confirmed loot rows (start price = 내판가). Members submit sealed [min, max] bids. At close, a Postgres function decides winners by the priority rule for the item category, then the proxy-auction rules, then a public committed-seed draw for ties. The winning price becomes the split budget (plan 16 functions).

## SQL — `schema/v07/007_auctions.sql`

- `open_auction(guild, event, item, qty, start_price, increment, closes_at, rule, rule_classes text[])` → stores `seed_hash = sha256(seed)`; `seed` kept in a column readable only after close (RLS/view hides it before `closed_at`).
- `place_bid(auction, character, min, max)`: reject max < start_price (B4), min > max (B2); raise min to start_price; allow edit/withdraw until close (B7); linked alts collapse to one bidder (B9); eligibility per `guild_policies.bid_eligibility` (`participants` default | `members`) (B8).
- `close_auction(auction)` implements, in order: priority rule (§05.3: `combat_power` → highest snapshot at close among bidders with max ≥ start, pays start price; `class` → only listed classes compete if any bid; `queue` → order from policy) → proxy rules B1/B3/B10/B12 → draw B13 using `seed` over sorted tied character ids → writes `draws` (participants, seed_hash, revealed seed, picked) → `loot_records.sold_price`. No bids → 미거래 (B5). Insufficient bank → next bidder at their price (B11). Re-close → no-op.
- `cancel_auction_result(auction, reason)` → correction entry, original kept (B14).

## Face

- Member 입찰 screen (S6 in `SCREEN_DESIGN.md`): item card, grade badge, start price, countdown, two inputs, rule lines that change with the priority rule badge, sealed state (bid count only). After close: all bids, winner, rule used, draw record with seed hash → seed.
- Operator: open/close/extend from 보탐 기록 results.
- Mobile responsive (D63).

## Tests that must FAIL the bad cases (live SQL, `GUILDOPS_V07_LIVE=1`, `begin … rollback`)

One test per B row B1–B15 with synthetic bids, including the min's example: A 2500–3000, B 2600–3000, C 2270–3000 → draw among three, price 3000, draw row present and reproducible from the revealed seed. Plus: seed readable before close → fail; bid after close → fail; combat-power rule picks a lower-power bidder → fail; class rule lets a non-listed class win while a listed class bid exists → fail.

## Never

Same as 15a. Verifier applies `007` with `./bin/guildops-v07-apply`.

## Docs

FUNCTIONAL_SPEC, REQUIREMENTS (V8, V17 → R rows), SERVICE_GAPS (G43, G44), STATUS, NEXT (→ 19), CHANGELOG, wiki/status.
