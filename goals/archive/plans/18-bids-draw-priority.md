# Plan 18 — Range bids, public draw, priority rules (parallel run)

**Status: done.** Implementer: Grok 4.6, **implementation only**. Structure, names, and rules below are fixed by the verifier; do not redesign them. Decisions: D54. Rules source: `wiki/sources/implementation/GuildOps_AX_Direction_v0.7.md` §05.2 (B1–B15) and §05.3 — read both fully before writing SQL.

## Parallel-run contract (read first)

This plan runs **at the same time** as plan 17 (screenshot read, main checkout) and plan 19 (sheet intake, another worktree). You work in your own git worktree on branch `feat/p18-bids`. The verifier merges. To keep merges clean:

- **Create only the new files listed in "Files you create".**
- **Shared files: only the exact one-line edits in "Allowed edits to shared files".** Nothing else in them — no reformatting, no reordering imports, no CSS in `globals.css`.
- **Do not edit any docs** (`STATUS.md`, `NEXT.md`, `CHANGELOG.md`, `wiki/*`, `wiki/sources/docs/*`, `goals/*` except setting this file's Status line). The verifier writes docs at merge.
- **Do not edit** `product/service/v07_apply.py`, `product/service/test_next_face.py`, `product/face/lib/data/fixture.js` body, `product/face/lib/data/postgres.js` body, `product/face/components/areas.js`, `product/face/app/globals.css`, `VERSION`.
- Never read `var/`, workbooks, screenshots, `.env*`, `product/db/supabase/.temp`, tokens. Never print connection strings. No remote SQL. No commit/push/deploy.

## Files you create

| File | Content |
| --- | --- |
| `product/db/v07/010_auctions.sql` | all SQL below, idempotent, `guildops_v07` only |
| `product/face/lib/data/bids-fixture.js` | `export function bidsFixtureMethods(state)` → object of store methods (fixture) |
| `product/face/lib/data/bids-postgres.js` | `export function bidsPostgresMethods(asUser)` → same methods via SQL functions |
| `product/face/lib/bids/rules.js` | pure JS mirror of `close_auction` decision (for fixture + tests): `decideAuction({startMinor, unit, qty, rule, ruleClasses, bids, powers, classes, links, balances, seedHex})` |
| `product/face/lib/bids/rules.test.mjs` | `node --test` cases B1–B15 + priority rules (vectors below) |
| `product/face/lib/bids/vectors.mjs` | shared test vectors used by both JS and live SQL tests |
| `product/face/components/BidArea.js` | member bid screen + operator auction controls |
| `product/face/components/BidArea.module.css` | styles using existing tokens (`var(--surface)`, `var(--r-card)` …); mobile fold under 760px |
| `product/face/app/g/[guild]/bids/route.js` | `POST` place/edit/withdraw bid (member/operator/approver who is eligible) |
| `product/face/app/g/[guild]/auctions/route.js` | `POST` open/close/extend/cancel (operator only) |
| `product/service/test_v07_auctions_remote.py` | live tests, skipped unless `GUILDOPS_V07_LIVE=1` |
| `product/service/test_face_bids.py` | face tests; subclass `product.service.test_next_face.NextFaceTest` (import it; do not edit it) |

## Allowed edits to shared files (exactly these)

1. `product/face/lib/data/fixture.js`: add `import { bidsFixtureMethods } from "./bids-fixture.js";` at the end of the import block, and inside `createFixtureStore` add one line `...bidsFixtureMethods(state),` as the **last** property of the `store` object literal.
2. `product/face/lib/data/postgres.js`: add `import { bidsPostgresMethods } from "./bids-postgres.js";` after the last import, and `...bidsPostgresMethods(asUser),` as the **last** property of the object returned by `createPostgresStore`. Add the error codes `bid_below_start`, `bid_min_over_max`, `auction_closed`, `bid_not_eligible` to the `for (const code of [...])` list in `asUser` (append at the end of the array).
3. `product/face/lib/query.js`: add one entry to `AREAS` after `power`: `bid: { label: "입찰", roles: ["member", "operator", "approver"] },`.
4. `product/face/components/GuildFace.js`: add `import { BidArea } from "./BidArea";` after the `./ChatLauncher` import, and one line in `WorkBody` before the final `return <HomeArea …/>`: `if (view.area === "bid") return <BidArea guild={guild} role={role} state={state} />;`.

If an edit does not apply cleanly because plan 17 changed the same spot in your worktree's base, stop and report — do not improvise.

## SQL — `product/db/v07/010_auctions.sql`

Extend existing tables (they exist from 001; use `add column if not exists`):

```sql
alter table guildops_v07.auctions
  add column if not exists loot_record_id bigint,
  add column if not exists qty int not null default 1 check (qty >= 1),
  add column if not exists unit_minor bigint not null default 100 check (unit_minor > 0),
  add column if not exists closes_at timestamptz,
  add column if not exists rule text not null default 'none'
    check (rule in ('none','combat_power','class','queue')),
  add column if not exists rule_classes text[] not null default '{}',
  add column if not exists seed_hash bytea,
  add column if not exists seed bytea,          -- hidden until closed (see policy/view)
  add column if not exists closed_at timestamptz,
  add column if not exists created_by uuid;
alter table guildops_v07.bids
  add column if not exists placed_at timestamptz not null default now(),
  add column if not exists withdrawn boolean not null default false;
create table if not exists guildops_v07.auction_results (
  id bigint generated always as identity primary key,
  guild_id uuid not null,
  auction_id uuid not null,
  character_id uuid,                       -- null = 미거래 (B5)
  price_minor bigint,
  rank int not null,                       -- 1..qty
  decided_by text not null check (decided_by in ('proxy','single','priority_power','priority_class','queue','draw','no_bids','fallback_balance')),
  cancelled boolean not null default false,
  cancel_reason text,
  created_at timestamptz not null default now(),
  foreign key (guild_id, auction_id) references guildops_v07.auctions(guild_id, id)
);
alter table guildops_v07.guild_policies
  add column if not exists bid_eligibility text not null default 'participants'
    check (bid_eligibility in ('participants','members'));
create table if not exists guildops_v07.item_category_rules (
  id bigint generated always as identity primary key,
  guild_id uuid not null references guildops_v07.guilds(id),
  category text not null,
  rule text not null check (rule in ('none','combat_power','class','queue')),
  rule_classes text[] not null default '{}',
  unique (guild_id, category)
);
```

Functions (`language plpgsql`, `security invoker`, `set search_path = guildops_v07, pg_temp`, `grant execute … to guildops_app`). **pgcrypto lives in schema `extensions` on this project** — always call `extensions.digest(...)` and `extensions.gen_random_bytes(...)` fully qualified; the search_path above will not find them otherwise.

| function | behavior |
| --- | --- |
| `open_auction(p_guild uuid, p_event uuid, p_loot bigint, p_item text, p_category text, p_qty int, p_start bigint, p_actor uuid) returns uuid` | operator only (check membership role). `unit_minor` and `closes_at` from `guild_policies`; `rule`/`rule_classes` from `item_category_rules` for `p_category`, default: category containing `스킬` → `combat_power`, else `none`. `seed = extensions.gen_random_bytes(32)`, `seed_hash = extensions.digest(seed,'sha256')`. Status `open` |
| `place_bid(p_auction uuid, p_character uuid, p_min bigint, p_max bigint, p_actor uuid)` | B2 `bid_min_over_max`; B4 `bid_below_start` if max < start, raise min to start; B8 eligibility (`participants` = character in `participations` of the auction's event with status `present`; `members` = membership in guild) else `bid_not_eligible`; B7 upsert until `closes_at`/closed else `auction_closed`; actor must own the character (or be operator acting for them) |
| `withdraw_bid(p_auction, p_character, p_actor)` | sets `withdrawn = true` before close |
| `close_auction(p_auction uuid, p_actor uuid) returns int` | operator only; idempotent (already closed → return existing result count). Steps below |
| `cancel_auction_result(p_result bigint, p_reason text, p_actor uuid)` | B14: mark result `cancelled`, insert a correction note; never delete |

`close_auction` steps (must match `product/face/lib/bids/rules.js` exactly):

1. Effective bids = not withdrawn, `max >= start`. B9: collapse linked characters (`character_links` main/alt) to one bidder — keep the bid with the highest `max` (tie → earliest `placed_at`).
2. No effective bids → one `auction_results` row `character_id null, decided_by 'no_bids'`; loot stays unsold (B5). Status `closed`.
3. Priority rule:
   - `combat_power`: among effective bidders, latest `combat_power_snapshots.value` at close; highest wins at **start price**, `decided_by 'priority_power'`. Bidders without a snapshot are excluded. Tie on power → step 6 draw among the tied. If nobody has a snapshot → fall through to proxy.
   - `class`: if any effective bidder's class (`characters.class_id` → `game_classes.name`) is in `rule_classes`, restrict the bidder set to them (`decided_by 'priority_class'` on the result); else no restriction.
   - `queue`: v1 = treat as `none` and add a `validation_issues` row "queue rule not configured".
4. Proxy (B1, B3, B10): sort by `max desc`, then `placed_at asc` only for display (ties go to draw). For `qty = k`: winners = top k by max. Price for each winner = `least(own max, greatest(own min, start, (k+1)-th max + unit))`; if fewer than k+1 bidders, the (k+1)-th max term is absent (B3: single bidder pays `greatest(own min, start)`).
5. B12 tie: if bidders tie on max at the k-boundary (or for the top slot), the tied set goes to draw; price for a tied winner = the tied max.
6. Draw (B13): order tied character ids as text ascending; index = `('x' || substr(encode(extensions.digest(seed || convert_to(auction_id::text,'UTF8'),'sha256'),'hex'),1,8))::bit(32)::bigint % n`; reveal: copy `seed` into `draws.seed_reveal`, `seed_commit = seed_hash`, `winner_character_id`, `drawn_at`. Re-running gives the same winner.
7. B11 balance: bank balance = sum of that character's `ledger_entries` (posted). If balance < price → skip that winner (`decided_by 'fallback_balance'` on the next one), next bidder in order at **their** B1 price. If nobody can pay → `no_bids`.
8. Write `auction_results` (rank 1..k), set `auctions.status='closed', closed_at=now()`. The sum of winning prices becomes the budget the operator passes to `create_split_draft` (plan 16) — do not call it automatically.

RLS for new/changed tables (`to guildops_app`): members of the guild select auctions/bids/results; **before close a member sees only their own bids** (others: count only, via a `security definer` function `auction_bid_count(p_auction)`); `seed` column must not be readable before `closed_at` — expose auctions through a view `auctions_public` that returns `case when closed_at is not null then seed end as seed` and revoke select on `auctions.seed` from `guildops_app` (column privilege) or keep the view as the only read path. Insert/update only through the functions (grant execute; no direct insert grant on `auction_results`).

## Test vectors (`product/face/lib/bids/vectors.mjs`, used by JS and SQL tests)

Write one vector per row, each `{name, startMinor, unit, qty, rule, ruleClasses, bids:[{c,min,max,at}], powers:{c:v}, classes:{c:name}, links:[[main,alt]], balances:{c:n}, expect:{winners:[{c,price,decidedBy}]}}`:

- B1 single top: A 2500–3200, B 2600–3000 → A at 3100 (3000+100), proxy.
- B1 floor: A 2900–3200, B 2000–2100 (start 2000) → A at 2900 (own min > 2100+100).
- B2 min>max rejected (place_bid error).
- B3 single bidder: A 2300–3000, start 2000 → A at 2300.
- B4 max below start rejected; min below start raised.
- B5 no bids → no_bids.
- B7 edit after close rejected.
- B8 non-participant rejected under `participants`.
- B9 alt collapse: main 2500–2800 and alt 2600–3000 → one bidder with 2600–3000.
- B10 qty 2: A 3000, B 2900, C 2500 (maxes) → A and B at 2600 each (2500+100), capped by own max.
- B11 A wins at 3100 but balance 1000 → B at B's price.
- B12/B13 **min's example**: A 2500–3000, B 2600–3000, C 2270–3000 → draw among A,B,C, price 3000, `decidedBy 'draw'`, winner reproducible from seed.
- B14 cancel keeps the original row (`cancelled=true`) and adds a correction.
- B15 winner is also a participant: result recorded; nothing about shares here (shares come from plan 16).
- Priority power: skill item, A power 50000 max 2500, B power 40000 max 9000 → A at start price, `priority_power`.
- Priority class: rule_classes ['힐러']; A(힐러) 2500, B(딜러) 9000 → A wins.

## Face

- `BidArea` (member/operator/approver, area `bid`): list of open auctions for the guild (item, grade badge, start price, countdown, bid count), a card per auction with two number inputs "이 값 아래로는 안 사요" / "여기까지 쓸게요", rule lines that change by `rule` (none: "최대값이 가장 높은 사람이 사요. 값은 2등보다 한 단위 위까지만 내요." / combat_power: "입찰한 사람 중 전투력이 가장 높은 사람이 시작가에 가져가요." / class: "<클래스> 입찰이 있으면 그 사람들끼리만 겨뤄요."), "같으면 공개 추첨해요. 기록은 모두 볼 수 있어요.", "마감 전에는 남의 입찰이 안 보여요." After close: all bids, winners, `decided_by` in Korean, draw block with `seed_hash` and revealed `seed`.
- Operator inside `BidArea`: open from a loot row (item, category, qty, start price), close, extend.
- Copy is 해요체. Mobile: inputs stack, no horizontal scroll at 375px.
- Fixture store: `bidsFixtureMethods` keeps auctions/bids/results in `state` and decides with `rules.js`; seed from `crypto.randomBytes`.

Store methods (both backends, same names): `listAuctions(guildId, userId)`, `openAuction({...})`, `placeBid({...})`, `withdrawBid({...})`, `closeAuction({auctionId, actorId})`, `auctionDetail(auctionId, userId)`.

## Tests that must FAIL the bad cases

- `node --test product/face/lib/bids/` — every vector above.
- `product/service/test_v07_auctions_remote.py` (`GUILDOPS_V07_LIVE=1`, each test in `begin … rollback`, **as `guildops_app`** via `set local role guildops_app` + `set_config('app.user_id', …)`): every vector produces the same winners/prices as JS; seed not selectable before close; member sees only own bid before close; bid after close → `auction_closed`; member cannot `open_auction`/`close_auction`.
- `product/service/test_face_bids.py`: member sees bid form, no operator controls; operator sees open/close; POST bid by non-eligible → refused; 375px fold class present in shipped CSS.

## Done when (run in your worktree)

```sh
cd face && npm install && node --test lib/ && cd ..
python3 -m unittest product.service.test_face_bids product.service.test_next_face
python3 check/check_v07_schema.py
```

pass. Final message: changed files, commands with results, and a line "LIVE tests need 009 applied by the verifier".
