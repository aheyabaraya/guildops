// QA 2026-11-30 (F2) on a real database: a reward written before its roster reaches a different approver.
//   recordAttendance (no one checked) -> setRoster (draft from the terms, SQL 040) -> confirmRoster ->
//   face_read staff.pending_runs for the approver -> approveAndPost (author refused, approver posts) ->
//   ledger -> the member's 내 현황 shows the share.
// Runs against the local scratch database only: skipped unless GUILDOPS_V07_LIVE=1 and GUILDOPS_V07_LOCAL_DSN is a
// localhost URL with product/db/v07 001-040 applied and the role guildops_app allowed to log in (local only).
// Synthetic seed (003) only: g-zeus operator ...0001, approver ...0002, member ...0003 (synthetic-zeus-alpha).
import assert from "node:assert/strict";
import { createHash, randomBytes } from "node:crypto";
import { after, test } from "node:test";

import postgres from "postgres";

const LOCAL = process.env.GUILDOPS_V07_LIVE === "1" ? process.env.GUILDOPS_V07_LOCAL_DSN || "" : "";
const SKIP = LOCAL && /^postgres:\/\/[^@]*@(127\.0\.0\.1|localhost)(:\d+)?\//.test(LOCAL) ? false : "needs GUILDOPS_V07_LIVE=1 and a localhost GUILDOPS_V07_LOCAL_DSN";
const APP_DSN = LOCAL.replace(/^postgres:\/\/[^@]*@/, "postgres://guildops_app@");
const GUILD = "g-zeus";
const OP = "cccccccc-0001-4000-8000-000000000001";
const AP = "cccccccc-0001-4000-8000-000000000002";
const MEM = "cccccccc-0001-4000-8000-000000000003";
const PEOPLE = [1, 2, 3].map((n) => `dddddddd-0001-4000-8000-00000000000${n}`);
const ALPHA = PEOPLE[0];

let admin = null;
let closeShared = null;
after(async () => {
  if (closeShared) await closeShared();
  if (admin) await admin.end({ timeout: 1 });
});

async function setup() {
  process.env.GUILDOPS_DATABASE_URL = APP_DSN;
  const { createPostgresStore, getSql } = await import("./postgres.js");
  const { postgresFaceRead } = await import("./read.js");
  closeShared = () => getSql().end?.({ timeout: 1 });
  admin = admin || postgres(LOCAL, { max: 1, onnotice: () => {} });
  return { store: createPostgresStore(), postgresFaceRead };
}

// A session per user, like an invite would make (the token itself is never stored).
async function sessionFor(userId) {
  const token = randomBytes(24).toString("base64url");
  const tokenHash = createHash("sha256").update(token, "utf8").digest();
  await admin`
    insert into guildops_v07.sessions (user_id, token_hash, provider, expires_at)
    values (${userId}::uuid, ${tokenHash}, 'invite', now() + interval '1 hour')
  `;
  return token;
}

const unique = (label) => `${label}-${randomBytes(3).toString("hex")}`;

test("a reward with no one checked waits for the roster, then reaches a different approver and the ledger", { skip: SKIP }, async () => {
  const { store, postgresFaceRead } = await setup();
  const boss = unique("합성 대기 보상");
  const out = await store.recordAttendance({
    guildId: GUILD,
    actorId: OP,
    boss,
    contentKind: "boss",
    participants: [],
    saleMinor: "90",
    splitMethod: "equal_split",
  });
  assert.equal(out.awaitsRoster, true);
  const eventId = out.eventId;
  const [event] = await admin`select reward_terms, roster_status from guildops_v07.events where id = ${eventId}::uuid`;
  assert.deepEqual(event.reward_terms, { method: "equal_split", budget_minor: 90 });
  assert.equal(event.roster_status, "draft");
  const none = await admin`select count(*)::int as n from guildops_v07.settlement_runs where event_id = ${eventId}::uuid`;
  assert.equal(none[0].n, 0, "no 0-person draft");

  // An empty roster with a sale price cannot be locked.
  await assert.rejects(store.confirmRoster({ guildId: GUILD, actorId: OP, eventId }), (err) => err.code === "reward_awaits_roster");

  const saved = await store.setRoster({ guildId: GUILD, actorId: OP, eventId, characterIds: PEOPLE });
  assert.equal(saved.fromTerms, true);
  assert.equal(saved.recalculated, 1);
  const runs = await admin`
    select id, status, method, budget_minor, remainder_minor, created_by from guildops_v07.settlement_runs
    where event_id = ${eventId}::uuid
  `;
  assert.equal(runs.length, 1);
  const run = runs[0];
  const runId = String(run.id);
  assert.equal(run.status, "draft");
  assert.equal(run.method, "equal_split");
  assert.equal(Number(run.budget_minor), 90);
  assert.equal(String(run.created_by), OP);
  const lines = await admin`
    select character_id, amount_minor from guildops_v07.settlement_lines where run_id = ${run.id} and kind = 'credit'
    order by character_id
  `;
  assert.deepEqual(
    lines.map((row) => [String(row.character_id), Number(row.amount_minor)]),
    PEOPLE.map((id) => [id, 30]),
  );

  const apToken = await sessionFor(AP);
  const opToken = await sessionFor(OP);
  const queue = async (token) =>
    (await postgresFaceRead({ cookieValue: token, guild: GUILD, area: "home", tab: null, period: "7d" })).staff.pending_runs;
  let item = (await queue(apToken)).find((row) => row.run_id === runId);
  assert.ok(item, "the draft is in the approver's 반영 대기");
  assert.equal(item.roster_status, "draft");
  assert.equal(item.created_by_me, false);
  assert.equal((await queue(opToken)).find((row) => row.run_id === runId).created_by_me, true);

  await store.confirmRoster({ guildId: GUILD, actorId: OP, eventId });
  item = (await queue(apToken)).find((row) => row.run_id === runId);
  assert.equal(item.roster_status, "confirmed");
  assert.equal(item.total_minor, 90);

  // The author cannot approve their own draft; the ledger does not move.
  const ledgerOf = async () =>
    (await admin`select count(*)::int as n from guildops_v07.ledger_entries where run_id = ${run.id}`)[0].n;
  await assert.rejects(
    store.approveAndPost({ guildId: GUILD, actorId: OP, runId, idemKey: runId }),
    (err) => err.code === "approver_must_differ",
  );
  assert.equal(await ledgerOf(), 0);

  const posted = await store.approveAndPost({ guildId: GUILD, actorId: AP, runId, idemKey: runId });
  assert.equal(posted.ok, true);
  assert.equal(await ledgerOf(), 3, "three credits; the remainder line is 0 and not posted");
  assert.equal((await queue(apToken)).some((row) => row.run_id === runId), false, "posted leaves 반영 대기");

  const memToken = await sessionFor(MEM);
  const home = await postgresFaceRead({ cookieValue: memToken, guild: GUILD, area: "home", tab: null, period: "7d" });
  const row = home.data.raids.find((r) => r.event_id === eventId);
  assert.ok(row, "the member sees the record");
  assert.equal(row.state, "posted");
  assert.equal(row.share_minor, 30);
  assert.equal(home.staff, null, "a member payload has no staff block");
  const [credit] = await admin`
    select amount_minor from guildops_v07.ledger_entries where run_id = ${run.id} and character_id = ${ALPHA}::uuid
  `;
  assert.equal(Number(credit.amount_minor), 30);
});

test("custom percent with no one checked keeps no terms and makes no draft", { skip: SKIP }, async () => {
  const { store } = await setup();
  const out = await store.recordAttendance({
    guildId: GUILD,
    actorId: OP,
    boss: unique("합성 비율 대기"),
    contentKind: "boss",
    participants: [],
    saleMinor: "90",
    splitMethod: "custom",
    splitPcts: "40,40,20",
  });
  assert.equal(out.noDraft, "needs_participants");
  const [event] = await admin`select reward_terms from guildops_v07.events where id = ${out.eventId}::uuid`;
  assert.equal(event.reward_terms, null);
  const runs = await admin`select count(*)::int as n from guildops_v07.settlement_runs where event_id = ${out.eventId}::uuid`;
  assert.equal(runs[0].n, 0);
});

test("reward terms take only the methods that follow from the roster", { skip: SKIP }, async () => {
  await setup();
  await assert.rejects(
    admin`
      insert into guildops_v07.events (guild_id, boss, content_kind, happened_at, reward_terms)
      values (guildops_v07.guild_uuid('g-zeus'), 'x', 'boss', now(), '{"method":"custom","budget_minor":9}'::jsonb)
    `,
    /events_reward_terms_check/,
  );
  await assert.rejects(
    admin`
      insert into guildops_v07.events (guild_id, boss, content_kind, happened_at, reward_terms)
      values (guildops_v07.guild_uuid('g-zeus'), 'x', 'boss', now(), '{"method":"equal_split","budget_minor":-1}'::jsonb)
    `,
    /events_reward_terms_check/,
  );
});
