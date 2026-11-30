// The Postgres path of the sheet calc (B1b), run against the local scratch database only.
// Skipped unless GUILDOPS_V07_LIVE=1 and GUILDOPS_V07_LOCAL_DSN is a localhost URL (the same switch the python SQL tests use).
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { existsSync, mkdtempSync, rmSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import { after, test } from "node:test";

import postgres from "postgres";

const LOCAL = process.env.GUILDOPS_V07_LIVE === "1" ? process.env.GUILDOPS_V07_LOCAL_DSN || "" : "";
const SKIP = LOCAL && /^postgres:\/\/[^@]*@(127\.0\.0\.1|localhost)(:\d+)?\//.test(LOCAL) ? false : "needs GUILDOPS_V07_LIVE=1 and a localhost GUILDOPS_V07_LOCAL_DSN";
const ROOT = path.resolve(process.cwd(), "../..");
const OPERATOR = "cccccccc-0001-4000-8000-000000000001";
const APP_DSN = LOCAL.replace(/^postgres:\/\/[^@]*@/, "postgres://guildops_app@");
// The store keeps one shared client; it is closed once, after the last test.
let closeShared = null;
after(async () => {
  if (closeShared) await closeShared();
});

function pipelineWithDemo(names) {
  const dir = mkdtempSync(path.join(os.tmpdir(), "guildops-pg-b1b-"));
  const made = spawnSync(
    "python3",
    ["-m", "product.service.record_calc", "make-demo", "--pipeline", dir, "--folder", "g-zeus", "--names", JSON.stringify(names)],
    { cwd: ROOT, encoding: "utf8" },
  );
  assert.equal(made.status, 0, made.stderr);
  return dir;
}

test("a calc draft from the Postgres path has the present members as lines and nobody else", { skip: SKIP }, async () => {
  process.env.GUILDOPS_DATABASE_URL = APP_DSN;
  process.env.GUILDOPS_FACE_SHEET_CALC = "1";
  const { createPostgresStore, getSql } = await import("./postgres.js");
  closeShared = () => getSql().end?.({ timeout: 1 });
  const store = createPostgresStore();
  const roster = await store.listRoster("g-zeus", OPERATOR);
  assert.ok(roster.length >= 2, "the synthetic seed has members");
  process.env.GUILDOPS_PIPELINE_DIR = pipelineWithDemo(roster.map((row) => row.name));
  const present = roster.slice(0, 2).map((row) => row.id);
  const out = await store.recordAttendance({ guildId: "g-zeus", actorId: OPERATOR, boss: "합성 보스", contentKind: "boss", participants: present, saleMinor: "240" });
  assert.equal(out.ok, true);
  assert.ok(out.runId, "a calc draft is made");
  const db = postgres(LOCAL, { max: 1 });
  try {
    const lines = await db`select character_id::text as id, amount_minor::int as amount, kind from guildops_v07.settlement_lines where run_id = ${out.runId}::uuid order by kind, amount_minor`;
    const credit = lines.filter((line) => line.kind === "credit");
    assert.deepEqual(credit.map((line) => line.amount), [120, 120]);
    assert.deepEqual(credit.map((line) => line.id).sort(), present.slice().sort());
  } finally {
    await db.end({ timeout: 1 });
  }
});

test("a roster change the engine cannot take is refused; the Postgres draft and its lines stay as they were", { skip: SKIP }, async () => {
  process.env.GUILDOPS_DATABASE_URL = APP_DSN;
  process.env.GUILDOPS_FACE_SHEET_CALC = "1";
  const { createPostgresStore, getSql } = await import("./postgres.js");
  closeShared = () => getSql().end?.({ timeout: 1 });
  const store = createPostgresStore();
  const roster = await store.listRoster("g-zeus", OPERATOR);
  const dir = pipelineWithDemo(roster.map((row) => row.name));
  process.env.GUILDOPS_PIPELINE_DIR = dir;
  const first = await store.recordAttendance({ guildId: "g-zeus", actorId: OPERATOR, boss: "합성 보스", contentKind: "boss", participants: roster.slice(0, 2).map((row) => row.id), saleMinor: "240" });
  assert.equal(first.ok, true);
  const db = postgres(LOCAL, { max: 1 });
  const snapshot = async () =>
    db`select r.id::text as run, r.status, coalesce(json_agg(l.amount_minor order by l.amount_minor) filter (where l.kind = 'credit'), '[]') as credit
       from guildops_v07.settlement_runs r left join guildops_v07.settlement_lines l on l.run_id = r.id
       where r.event_id = ${first.eventId}::uuid group by r.id, r.status`;
  try {
    const before = await snapshot();
    // The sheet store goes away: the engine cannot take the change.
    rmSync(path.join(dir, "g-zeus", "calc.sqlite"));
    await assert.rejects(
      () => store.setRoster({ guildId: "g-zeus", actorId: OPERATOR, eventId: first.eventId, characterIds: roster.slice(0, 3).map((row) => row.id) }),
      { code: "calc_unresolved" },
    );
    const after = await snapshot();
    assert.deepEqual(after, before, "the draft, its status and its amounts are unchanged");
    const members = await db`select count(*)::int as n from guildops_v07.participations where event_id = ${first.eventId}::uuid`;
    assert.equal(members[0].n, 2, "the roster is unchanged");
  } finally {
    await db.end({ timeout: 1 });
    if (existsSync(dir)) rmSync(dir, { recursive: true, force: true });
  }
});

test("the Postgres reject follows the rules: approver only, a reason, and a draft only", { skip: SKIP }, async () => {
  process.env.GUILDOPS_DATABASE_URL = APP_DSN;
  delete process.env.GUILDOPS_FACE_SHEET_CALC;
  const { createPostgresStore, getSql } = await import("./postgres.js");
  const store = createPostgresStore();
  const roster = await store.listRoster("g-zeus", OPERATOR);
  const out = await store.recordAttendance({ guildId: "g-zeus", actorId: OPERATOR, boss: "합성 보스", contentKind: "boss", participants: roster.slice(0, 2).map((row) => row.id), saleMinor: "240" });
  const APPROVER = "cccccccc-0001-4000-8000-000000000002";
  const db = postgres(LOCAL, { max: 1 });
  try {
    // The split path does not return its run id; read the draft of this event.
    const rows = await db`select id::text as id from guildops_v07.settlement_runs where event_id = ${out.eventId}::uuid and status = 'draft'`;
    assert.equal(rows.length, 1, "one split draft for the event");
    const runId = rows[0].id;
    await assert.rejects(() => store.rejectDraft({ guildId: "g-zeus", actorId: OPERATOR, runId, reason: "x" }), { code: "not_approver" });
    await assert.rejects(() => store.rejectDraft({ guildId: "g-zeus", actorId: APPROVER, runId, reason: "  " }), { code: "reason_required" });
    const done = await store.rejectDraft({ guildId: "g-zeus", actorId: APPROVER, runId, reason: "합성 반려 이유" });
    assert.deepEqual(done, { ok: true, restored: false });
    await assert.rejects(() => store.rejectDraft({ guildId: "g-zeus", actorId: APPROVER, runId, reason: "두 번째" }), { code: "settlement_not_draft" });
  } finally {
    await db.end({ timeout: 1 });
  }
});

test("the Postgres reject of a calc draft runs the calc undo: the restore goes out, and a failed undo rolls the reject back", { skip: SKIP }, async () => {
  process.env.GUILDOPS_DATABASE_URL = APP_DSN;
  const { createPostgresStore, getSql } = await import("./postgres.js");
  closeShared = () => getSql().end?.({ timeout: 1 });
  const store = createPostgresStore();
  const APPROVER = "cccccccc-0001-4000-8000-000000000002";
  const TOKEN = [{ tab: "분배 계산", cell: "F2", kind: "number", num: 0, txt: null }];
  const db = postgres(LOCAL, { max: 1 });
  const realFetch = globalThis.fetch;
  const saved = { url: process.env.GUILDOPS_JOB_URL, token: process.env.GUILDOPS_JOB_TOKEN };
  const restores = [];
  let engineUp = false;
  try {
    // an event with two present members and a calc draft (the record and restore token stored as its params), made by the operator
    const [{ id: eventId }] = await db`insert into guildops_v07.events (guild_id, boss, content_kind, happened_at) values (guildops_v07.guild_uuid('g-zeus'), '합성 반려 되돌리기', 'boss', now()) returning id::text as id`;
    await db`insert into guildops_v07.participations (guild_id, event_id, character_id, status)
             select guildops_v07.guild_uuid('g-zeus'), ${eventId}::uuid, c.id, 'present'
             from (select id from guildops_v07.characters where guild_id = guildops_v07.guild_uuid('g-zeus') order by name limit 2) c`;
    await db`update guildops_v07.events set roster_status = 'confirmed', roster_confirmed_by = ${OPERATOR}::uuid, roster_confirmed_at = now() where id = ${eventId}::uuid`;
    const runId = await db.begin(async (tx) => {
      await tx`set local role guildops_app`;
      await tx`select set_config('app.user_id', ${OPERATOR}, true)`;
      const lines = await tx`select jsonb_agg(jsonb_build_object('character_id', character_id, 'amount', 120)) as v from guildops_v07.participations where event_id = ${eventId}::uuid`;
      const made = await tx`select guildops_v07.create_calc_draft(${eventId}::uuid, 240, ${OPERATOR}::uuid, ${tx.json(lines[0].v)}, ${tx.json({ record: { budget: "240" }, restore: TOKEN })}) as id`;
      return String(made[0].id);
    });
    const statusOf = async () => (await db`select status from guildops_v07.settlement_runs where id = ${runId}::uuid`)[0].status;

    process.env.GUILDOPS_JOB_URL = "http://engine.test";
    process.env.GUILDOPS_JOB_TOKEN = "t";
    globalThis.fetch = async (url, init = {}) => {
      if (!String(url).endsWith("/records/restore")) return realFetch(url, init);
      if (!engineUp) return new Response("{}", { status: 500 });
      restores.push(JSON.parse(init.body));
      return new Response(JSON.stringify({ ok: true, restored: 1 }), { status: 200 });
    };

    // the undo fails: the reject is refused and the draft stays a draft
    await assert.rejects(() => store.rejectDraft({ guildId: "g-zeus", actorId: APPROVER, runId, reason: "합성 반려" }), { code: "calc_unresolved" });
    assert.equal(await statusOf(), "draft", "a failed undo leaves the draft as it was");
    assert.equal(restores.length, 0);

    // the undo works: the token the draft stored goes back to the engine, and the run is rejected
    engineUp = true;
    const done = await store.rejectDraft({ guildId: "g-zeus", actorId: APPROVER, runId, reason: "합성 반려" });
    assert.deepEqual(done, { ok: true, restored: true });
    assert.equal(restores.length, 1);
    assert.deepEqual(restores[0].restore, TOKEN);
    assert.equal(await statusOf(), "rejected");
  } finally {
    globalThis.fetch = realFetch;
    for (const [key, value] of [["GUILDOPS_JOB_URL", saved.url], ["GUILDOPS_JOB_TOKEN", saved.token]]) {
      if (value === undefined) delete process.env[key];
      else process.env[key] = value;
    }
    await db.end({ timeout: 1 });
  }
});
