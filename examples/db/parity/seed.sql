-- Synthetic seed for the face parity comparison (fixture vs Postgres), see
-- goals/streams/face-parity-fixture-postgres-2026-11-28.md. Local scratch database only.
-- Needs product/db/v07 applied (001..037; 003/004 give guild g-zeus with synthetic alpha/bravo/charlie).
-- Everything here is synthetic. It mirrors what the fixture store seeds (product/face/lib/data/*-fixture.js):
--   ratio v1 approved (50/50, sheet origin), one confirmed raid event with an equal-split draft (100, two members),
--   one open auction, one sealed-style auction (open, a different event, no bid yet), one closed auction with its result,
--   and one starting-balance (opening) request waiting for a different approver.
-- Run as the database owner (the seed writes tables directly, like the other SQL seeds).

\set ON_ERROR_STOP on

-- ids of the three synthetic members and their characters
create temp table _p as
select
  (select id from guildops_v07.guilds where slug = 'g-zeus') as guild,
  'cccccccc-0001-4000-8000-000000000001'::uuid as op,
  'cccccccc-0001-4000-8000-000000000002'::uuid as ap,
  (select id from guildops_v07.characters where name = 'synthetic-zeus-alpha') as alpha,
  (select id from guildops_v07.characters where name = 'synthetic-zeus-bravo') as bravo,
  (select id from guildops_v07.characters where name = 'synthetic-zeus-charlie') as charlie;

-- ratio v1: approved, sheet origin
insert into guildops_v07.distribution_policy_versions
  (guild_id, version, method, origin, params, ratios, text_conflicts, unresolved, status, note, created_by, approved_by, approved_at)
select guild, 1, 'sheet_formula', 'sheet', '{"w_power": 0.5, "w_participation": 0.5}'::jsonb,
  $R$[
    {"key":"w1","role":"power","label":"합성 전투력 비율","value":0.5,"pct":50,"adjustable":true,"source":{"kind":"input_cell","tab_index":1,"cell":"B2"}},
    {"key":"w2","role":"participation","label":"합성 참여 비율","value":0.5,"pct":50,"adjustable":true,"source":{"kind":"input_cell","tab_index":1,"cell":"B3"}},
    {"key":"c1","role":"other","label":"","value":null,"pct":null,"adjustable":false,"source":{"kind":"formula_literal","tab_index":1,"cell":"G7"}},
    {"key":"r1","role":"other","label":"뗄 비율","value":0.2,"pct":20,"adjustable":false,"group":"cut","source":{"kind":"derived","tab_index":1,"cell":"F3"}}
  ]$R$::jsonb,
  '[{"text_cell":{"tab_index":1,"cell":"A4"},"text_pct":[60,40],"adopted":"input_cell"}]'::jsonb, '[]'::jsonb,
  'approved', '', op, ap, now()
from _p;

-- one raid event with a confirmed roster (two members present) and an equal-split draft of 100 (made by the operator)
insert into guildops_v07.events (id, guild_id, boss, happened_at, content_kind)
select 'eeeeeeee-0099-4000-8000-000000000001', guild, '침공', now(), 'boss' from _p;
insert into guildops_v07.participations (guild_id, event_id, character_id, status)
select guild, 'eeeeeeee-0099-4000-8000-000000000001', c, 'present' from _p, lateral (values (bravo), (charlie)) v(c);
insert into guildops_v07.settlement_runs (id, guild_id, event_id, status, method, budget_minor, remainder_minor, created_by)
select 'ffffffff-0099-4000-8000-000000000001', guild, 'eeeeeeee-0099-4000-8000-000000000001', 'draft', 'equal_split', 100, 0, op from _p;
insert into guildops_v07.settlement_lines (guild_id, run_id, character_id, amount_minor, kind)
select guild, 'ffffffff-0099-4000-8000-000000000001', c, 50, 'credit' from _p, lateral (values (bravo), (charlie)) v(c);

-- events for the auctions
insert into guildops_v07.events (id, guild_id, boss, happened_at, content_kind)
select e, guild, b, now(), 'boss'
from _p, (values ('eeeeeeee-0099-4000-8000-000000000011'::uuid, 'synthetic-open-boss'),
                 ('eeeeeeee-0099-4000-8000-000000000012'::uuid, 'synthetic-sealed-boss')) v(e, b);
insert into guildops_v07.participations (guild_id, event_id, character_id, status)
select guild, 'eeeeeeee-0099-4000-8000-000000000011', c, 'present' from _p, lateral (values (alpha), (bravo), (charlie)) v(c);
insert into guildops_v07.participations (guild_id, event_id, character_id, status)
select guild, 'eeeeeeee-0099-4000-8000-000000000012', bravo, 'present' from _p;

-- the rosters are final: a confirmed roster is locked against more participation rows
update guildops_v07.events e set roster_status = 'confirmed', roster_confirmed_by = p.op, roster_confirmed_at = now()
from _p p where e.guild_id = p.guild;

-- item rows the auction cards read grade and category from
insert into guildops_v07.loot_records (guild_id, event_id, item_name, grade, status, category, quantity)
select guild, e, n, g, 'recorded', c, 1
from _p, (values ('eeeeeeee-0099-4000-8000-000000000011'::uuid, 'synthetic-open-item', '희귀', '장신구'),
                 ('eeeeeeee-0099-4000-8000-000000000012'::uuid, 'synthetic-sealed-item', '영웅', '무기'),
                 ('eeeeeeee-0099-4000-8000-000000000011'::uuid, 'synthetic-closed-item', '희귀', '장신구')) v(e, n, g, c);

-- open auction (alpha, bravo and charlie may bid), a day left
insert into guildops_v07.auctions (id, guild_id, event_id, item_name, start_minor, status, loot_record_id, qty, unit_minor, closes_at, rule, seed, seed_hash, created_by)
select 'aaaaaaaa-0099-4000-8000-000000000001', guild, 'eeeeeeee-0099-4000-8000-000000000011', 'synthetic-open-item', 2000, 'open',
       (select id from guildops_v07.loot_records where item_name = 'synthetic-open-item'), 1, 100,
       now() + interval '1 day', 'none', s, extensions.digest(s, 'sha256'), op
from _p, (select extensions.gen_random_bytes(32) as s) x;

-- sealed auction: open, only bravo took part in its event, no bid yet (the fixture's a-sealed is the same);
-- its seed and hash are not shown anywhere until the close
insert into guildops_v07.auctions (id, guild_id, event_id, item_name, start_minor, status, loot_record_id, qty, unit_minor, closes_at, rule, seed, seed_hash, created_by)
select 'aaaaaaaa-0099-4000-8000-000000000002', guild, 'eeeeeeee-0099-4000-8000-000000000012', 'synthetic-sealed-item', 2000, 'open',
       (select id from guildops_v07.loot_records where item_name = 'synthetic-sealed-item'), 1, 100,
       now() + interval '1 day', 'none', s, extensions.digest(s, 'sha256'), op
from _p, (select extensions.gen_random_bytes(32) as s) x;

-- closed auction: two bids, alpha won at 3100 by proxy bidding; the seed is public after the close
insert into guildops_v07.auctions (id, guild_id, event_id, item_name, start_minor, status, loot_record_id, qty, unit_minor, closes_at, closed_at, rule, seed, seed_hash, created_by)
select 'aaaaaaaa-0099-4000-8000-000000000003', guild, 'eeeeeeee-0099-4000-8000-000000000011', 'synthetic-closed-item', 2000, 'closed',
       (select id from guildops_v07.loot_records where item_name = 'synthetic-closed-item'), 1, 100,
       now() - interval '1 hour', now(), 'none', s, extensions.digest(s, 'sha256'), op
from _p, (select extensions.gen_random_bytes(32) as s) x;
insert into guildops_v07.bids (guild_id, auction_id, character_id, min_minor, max_minor, withdrawn)
select guild, 'aaaaaaaa-0099-4000-8000-000000000003', c, mn, mx, false
from _p, lateral (values (alpha, 2500, 3200), (bravo, 2600, 3000)) v(c, mn, mx);
insert into guildops_v07.auction_results (guild_id, auction_id, character_id, price_minor, rank, decided_by)
select guild, 'aaaaaaaa-0099-4000-8000-000000000003', alpha, 3100, 1, 'proxy' from _p;

-- starting-balance request from a sheet, waiting for a different approver than its maker
insert into guildops_v07.opening_balance_batches (status, guild_id, source, created_by)
select 'draft', guild, 'sheet', op from _p;
insert into guildops_v07.opening_balance_lines (guild_id, batch_id, character_id, amount_minor)
select guild, (select max(id) from guildops_v07.opening_balance_batches), charlie, 150 from _p;
