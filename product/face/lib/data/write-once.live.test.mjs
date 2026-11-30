// G2 (QA 2026-11-30 run 4) on a real database: two presses that arrive together must make one auction, one
// withdrawal request, one reward claim. Runs the shipped Postgres store against SQL 045 (open_auction_once,
// request_withdrawal_once, claim_reward_record), both calls at once so the advisory lock is what decides.
// Runs against the local scratch database only: skipped unless GUILDOPS_V07_LIVE=1 and GUILDOPS_V07_LOCAL_DSN is a
// localhost URL with product/db/v07 001-041 and 045 applied and the role guildops_app allowed to log in (local only).
// Synthetic seed (003) only: g-zeus operator ...0001, member ...0003 (synthetic-zeus-alpha).
import assert from "node:assert/strict";
import { randomBytes, randomUUID } from "node:crypto";
import { after, test } from "node:test";

import postgres from "postgres";

const LOCAL = process.env.GUILDOPS_V07_LIVE === "1" ? process.env.GUILDOPS_V07_LOCAL_DSN || "" : "";
const SKIP = LOCAL && /^postgres:\/\/[^@]*@(127\.0\.0\.1|localhost)(:\d+)?\//.test(LOCAL) ? false : "needs GUILDOPS_V07_LIVE=1 and a localhost GUILDOPS_V07_LOCAL_DSN";
const APP_DSN = LOCAL.replace(/^postgres:\/\/[^@]*@/, "postgres://guildops_app@");
const GUILD = "g-zeus";
const OP = "cccccccc-0001-4000-8000-000000000001";
const AP = "cccccccc-0001-4000-8000-000000000002";
const MEM = "cccccccc-0001-4000-8000-000000000003";
const ALPHA = "dddddddd-0001-4000-8000-000000000001";

let admin = null;
let closeShared = null;
after(async () => {
  if (closeShared) await closeShared();
  if (admin) await admin.end({ timeout: 1 });
});

async function setup() {
  process.env.GUILDOPS_DATABASE_URL = APP_DSN;
  const { createPostgresStore, getSql } = await import("./postgres.js");
  closeShared = () => getSql().end?.({ timeout: 1 });
  admin = admin || postgres(LOCAL, { max: 1, onnotice: () => {} });
  return createPostgresStore();
}

const unique = (label) => `${label}-${randomBytes(3).toString("hex")}`;

async function countAuctions(item) {
  const rows = await admin`
    select count(*)::int as n from guildops_v07.auctions a
    join guildops_v07.guilds g on g.id = a.guild_id
    where g.slug = ${GUILD} and a.item_name = ${item}
  `;
  return rows[0].n;
}

test("two presses at once open one auction, and a new item opens a second", { skip: SKIP }, async () => {
  const store = await setup();
  const item = unique("합성 아이템 R5");
  const open = (name) =>
    store.openAuction({ guildId: GUILD, eventId: "", lootId: "", item: name, category: "스킬류", qty: "1", startMinor: "2000", actorId: OP });
  const [first, second] = await Promise.all([open(item), open(item)]);
  assert.equal(await countAuctions(item), 1, "a double POST must not open two auctions");
  assert.equal(first.id, second.id);
  assert.deepEqual([first.duplicate, second.duplicate].sort(), [false, true]);
  const other = await open(unique("합성 아이템 R5b"));
  assert.notEqual(other.id, first.id);
  assert.equal(other.duplicate, false);
});

test("two withdrawal presses at once make one request; after cancelling, a new one", { skip: SKIP }, async () => {
  const store = await setup();
  // Give alpha a balance to ask from: one approved opening batch (synthetic, local database only).
  await admin`
    with g as (select id from guildops_v07.guilds where slug = ${GUILD}),
    b as (
      insert into guildops_v07.opening_balance_batches (guild_id, status, source, created_by, approved_by, approved_at)
      select g.id, 'posted', 'manual', ${OP}::uuid, ${AP}::uuid, now() from g
      returning id, guild_id
    )
    insert into guildops_v07.ledger_entries (guild_id, character_id, amount_minor, kind, opening_batch_id, created_by)
    select b.guild_id, ${ALPHA}::uuid, 500, 'opening', b.id, ${OP}::uuid from b
  `;
  const before = await admin`select count(*)::int as n from guildops_v07.withdrawal_requests where character_id = ${ALPHA}::uuid`;
  const ask = () => store.requestWithdrawal({ guildId: GUILD, actorId: MEM, characterId: ALPHA, receiveCharacterId: ALPHA, amountMinor: "7" });
  const [first, second] = await Promise.all([ask(), ask()]);
  const afterTwo = await admin`select count(*)::int as n from guildops_v07.withdrawal_requests where character_id = ${ALPHA}::uuid`;
  assert.equal(afterTwo[0].n, before[0].n + 1, "a double POST must not make two withdrawal requests");
  assert.equal(first.id, second.id);
  await store.cancelWithdrawal({ guildId: GUILD, actorId: MEM, id: first.id });
  const third = await ask();
  assert.notEqual(third.id, first.id);
  assert.equal(third.duplicate, false);
  await store.cancelWithdrawal({ guildId: GUILD, actorId: MEM, id: third.id });
});

test("a reward form key claims once, even when both presses arrive together", { skip: SKIP }, async () => {
  const store = await setup();
  const terms = { once: randomUUID() };
  const results = await Promise.all([
    store.claimRewardRecord({ guildId: GUILD, actorId: OP, terms }),
    store.claimRewardRecord({ guildId: GUILD, actorId: OP, terms }),
  ]);
  assert.deepEqual(results.sort(), [false, true]);
  await store.releaseRewardRecord({ guildId: GUILD, actorId: OP, terms });
  assert.equal(await store.claimRewardRecord({ guildId: GUILD, actorId: OP, terms }), true);
  // A member cannot claim (the reward write is the operator's).
  await assert.rejects(store.claimRewardRecord({ guildId: GUILD, actorId: MEM, terms: { once: randomUUID() } }), (err) =>
    /not_operator/.test(String(err?.cause?.message || err?.message)),
  );
});
