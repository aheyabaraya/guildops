import { AsyncLocalStorage } from "node:async_hooks";

import postgres from "postgres";

import { hash, newToken } from "./session.js";
import { lit } from "./sql-literal.js";
import { emptyTotals, periodWindow, usageRowsFromRows, usageTotalsFromRows } from "./usage-query.js";
import { intakePostgresMethods } from "./intake-postgres.js";
import { ingestPostgresMethods } from "./ingest-postgres.js";
import { bidsPostgresMethods } from "./bids-postgres.js";
import { bankPostgresMethods } from "./bank-postgres.js";
import { oncePostgresMethods } from "./once-postgres.js";
import { imagesPostgresMethods } from "./images-postgres.js";
import { bindingPostgresMethods } from "./binding-postgres.js";
import { ratioPostgresMethods } from "./ratio-postgres.js";
import { bumpSqlStatements } from "./timing.js";
import { contentKindError, isRosterOnly, parseContentKind } from "../content-kind.js";
import { rewardWithoutRoster } from "../reward-terms.js";
import { RATIO_METHOD, approvedWeights } from "../ratio/reward.js";
import { callRecordCalc, callRecordRestore, engineBase, readRecordLayout } from "../record/engine-client.js";
import { buildEngineRecord } from "../record/engine-record.js";
import { floorLines, wholeBudget } from "../record/whole-shares.js";

// 036+: the sheet formula is computed by the work server's record engine. The engine is on when the work server
// is configured (GUILDOPS_JOB_URL and GUILDOPS_JOB_TOKEN); no flag.
function engineOn() {
  return Boolean(engineBase() && process.env.GUILDOPS_JOB_TOKEN);
}

export const sqlCalls = new AsyncLocalStorage();

let client = null;
let sqlForTest = null;

export function wrapSql(sql) {
  const tagged = (...args) => {
    const store = sqlCalls.getStore();
    if (store) store.n += 1;
    bumpSqlStatements(1);
    return sql(...args);
  };
  return new Proxy(tagged, {
    get(_target, prop) {
      if (prop === "begin") {
        return (fn) => sql.begin((tx) => fn(wrapSql(tx)));
      }
      const value = sql[prop];
      return typeof value === "function" ? value.bind(sql) : value;
    },
    apply(_target, _this, args) {
      const store = sqlCalls.getStore();
      if (store) store.n += 1;
      bumpSqlStatements(1);
      return sql(...args);
    },
  });
}

export function setSqlForTest(sql) {
  sqlForTest = sql;
}

export function getSql() {
  if (sqlForTest) return sqlForTest;
  const url = process.env.GUILDOPS_DATABASE_URL;
  if (!url) throw new Error("database_url_missing");
  if (!client) {
    client = wrapSql(postgres(url, { max: 4, prepare: false }));
  }
  return client;
}

// Start a statement now (postgres.js sends a query only when it is awaited or executed). Statements started in one
// transaction go out back to back on its connection (pipelined) and run in that order.
function send(query) {
  if (typeof query?.execute === "function") query.execute();
  return query;
}

// Run the transaction body after setup statements that were started first; the setup's failure is the one reported.
async function afterSetup(setup, fn, tx) {
  setup.catch(() => {}); // awaited below; no unhandled rejection while fn runs
  let out;
  let failed = null;
  try {
    out = await fn(tx);
    if (Array.isArray(out)) out = await Promise.all(out); // postgres.js runs an array of queries as a pipeline
  } catch (err) {
    failed = err || new Error("query_failed");
  }
  await setup;
  if (failed) throw failed;
  return out;
}

// Speed (2026-12-01): postgres.js (prepare:false, for the pooler) sends a statement with parameters as Parse+Describe,
// waits, then Bind+Execute, and nothing goes out behind it. The setup is written without parameters (the user id is a
// checked literal, lib/data/sql-literal.js), so both setup statements leave together with the body's first statement:
// begin, then one round trip where there were three before the body's own work. They still run first, in this order.
async function asUser(userId, fn) {
  const sql = getSql();
  try {
    return await sql.begin(async (tx) => {
      let user = null;
      try {
        user = typeof tx.unsafe === "function" ? lit.userText(userId ?? "") : null;
      } catch {
        user = null; // not a uuid: the parameterized statement below
      }
      const setup = Promise.all([
        send(tx`set local role guildops_app`),
        user !== null
          ? send(tx.unsafe(`select set_config('app.user_id', ${user}, true)`))
          : send(tx`select set_config('app.user_id', ${userId ?? ""}, true)`),
      ]);
      return afterSetup(setup, fn, tx);
    });
  } catch (err) {
    throw wrapQueryError(err);
  }
}

// One statement batch in one round trip (simple protocol, no parameters, one implicit transaction): the 052 upload
// steps (lib/data/ingest-postgres.js). Values are literals from lib/data/sql-literal.js only.
async function runBatch(text) {
  const sql = getSql();
  const store = sqlCalls.getStore();
  if (store) store.n += 1;
  bumpSqlStatements(1);
  try {
    const out = await sql.unsafe(text);
    return Array.isArray(out?.[0]) || out?.length === 0 ? out : [out];
  } catch (err) {
    throw wrapQueryError(err);
  }
}

function wrapQueryError(err) {
  {
    const text = String(err?.message || "");
    const wrapped = new Error("v07_query_failed");
    wrapped.cause = err;
    for (const code of [
      "approver_must_differ",
      "settlement_not_approved",
      "roster_not_confirmed",
      "roster_confirmed",
      "roster_not_draft",
      "settlement_not_draft",
      "unknown_character",
      "event_missing",
      "not_operator",
      "not_staff",
      "candidate_name_invalid",
      "candidate_already_member",
      "candidate_not_pending",
      "candidate_already_pending",
      "candidate_not_excluded",
      "not_own_character",
      "receive_not_linked",
      "amount_invalid",
      "insufficient_balance",
      "withdrawal_not_open",
      "withdrawal_not_processed",
      "reason_required",
      "not_approver",
      "task_not_ready",
      "delivery_not_open",
      "opening_already_posted",
      "opening_lines_required",
      "opening_not_draft",
      "not_member",
      "missing_power",
      "pct_not_100",
      "formula_unresolved",
      "participants_required",
      "intake_unplaced_tabs",
      "intake_not_operator",
      "bid_below_start",
      "bid_min_over_max",
      "auction_closed",
      "bid_not_eligible",
      "calc_unresolved",
      "ratio_needs_calc",
      "same_person",
      "run_missing",
      "reward_awaits_roster",
      "not_template_weights",
      // redeem_invite_create_session's refusals (019). The invite flow turns them into a normal page, not a 500.
      "invite_used",
      "invite_expired",
      "invite_invalid",
      "rate_limited",
      // 059: an invite's character and the operator's link/unlink. Last so a longer code wins over not_member.
      "invite_character_missing",
      "invite_character_taken",
      "link_not_member",
      "link_member_has_character",
      "link_character_missing",
      "link_character_taken",
      "link_character_unowned",
    ]) {
      if (text.includes(code)) wrapped.code = code;
    }
    return wrapped;
  }
}

// Replace a draft roster, then recreate unapproved drafts with the same method and
// budget through create_split_draft (the split stays in SQL). Custom-percent drafts
// are dropped because their percentages are not stored.
// Replaces a draft roster. A calc draft (B1b) is recalculated by the engine first and comes back as a calc
// draft; if the engine cannot take the roster, the roster and the draft stay as they were (nothing is written).
async function setRosterTx(tx, { guildId, actorId, eventId, characterIds }) {
  const ids = [...new Set((characterIds || []).map(String).filter(Boolean))];
  const calcRows = await tx`
    select budget_minor, params from guildops_v07.settlement_runs
    where event_id = ${eventId}::uuid and status = 'draft' and params->>'source' = 'calc'
    limit 1
  `;
  const calc = calcRows[0] ? await recalcCalcTx(tx, { guildId, actorId, budget: calcRows[0].budget_minor, ids, params: calcRows[0].params || {} }) : null;
  // 043: a 참여·전투력 비율 draft is remade by create_ratio_draft (the version approved now, recorded on the draft).
  const ratioRows = await tx`
    select 1 from guildops_v07.settlement_runs
    where event_id = ${eventId}::uuid and status = 'draft' and params->>'source' = 'ratio'
    limit 1
  `;
  const ratioDraft = ratioRows.length > 0;
  try {
    const rows = await tx`
      select guildops_v07.set_roster(${guildId}, ${actorId}::uuid, ${eventId}::uuid, ${ids}::uuid[]) as drafts
    `;
    const raw = rows[0]?.drafts;
    const drafts = typeof raw === "string" ? JSON.parse(raw) : raw || [];
    let droppedCustom = false;
    let recalculated = 0;
    let ratioUnresolved = null;
    // 040: a reward written before its roster comes back once as its terms (from_terms); it becomes the first draft.
    const fromTerms = drafts.some((draft) => draft.from_terms);
    for (const draft of drafts) {
      if (draft.method === "custom") {
        droppedCustom = true;
        continue;
      }
      if (draft.method === RATIO_METHOD || (draft.method === "sheet_formula" && ratioDraft && !calc)) {
        const made = await createRatioDraftTx(tx, { eventId, budget: draft.budget_minor, actorId });
        if (made.status === "ok") recalculated += 1;
        else ratioUnresolved = made;
        continue;
      }
      if (draft.method === "sheet_formula" && !calc) {
        // 036: SQL cannot write a sheet-formula draft; the old draft is dropped with the roster change.
        droppedCustom = true;
        continue;
      }
      if (calc && draft.method === "sheet_formula") {
        await tx`
          select guildops_v07.create_calc_draft(
            ${eventId}::uuid, ${Number(draft.budget_minor) || 0}::bigint, ${actorId}::uuid, ${tx.json(calc.lines)}::jsonb,
            ${tx.json({ record: calc.record, restore: calc.restore })}::jsonb
          )
        `;
      } else {
        await tx`
          select guildops_v07.create_split_draft(
            ${eventId}::uuid, ${draft.method}, ${Number(draft.budget_minor) || 0}::bigint, ${actorId}::uuid, '{}'::jsonb
          )
        `;
      }
      recalculated += 1;
    }
    return { ok: true, recalculated, droppedCustom, recalcCalc: Boolean(calc), fromTerms: fromTerms && !ratioUnresolved, ratioUnresolved };
  } catch (err) {
    // The SQL rolls back, the engine does not: put the calc back to the draft's own record.
    if (calc) {
      await callRecordRestore({ guild: guildId, restore: calc.restore, actor: actorId });
      await callRecordCalc({ guild: guildId, record: calc.oldRecord, roster: calc.members, actor: actorId });
    }
    throw err;
  }
}

// 043: a reward draft split by the approved 참여·전투력 ratio. A present member without combat power makes no draft
// (never counted as 0): the answer says who, and the reward's terms wait on the event for the next roster save.
async function createRatioDraftTx(tx, { eventId, budget, actorId }) {
  const rows = await tx`
    select guildops_v07.create_ratio_draft(${eventId}::uuid, ${Number(budget) || 0}::bigint, ${actorId}::uuid) as r
  `;
  const raw = rows[0]?.r;
  const out = (typeof raw === "string" ? JSON.parse(raw) : raw) || {};
  if (out.status === "ok") return { status: "ok", runId: String(out.run_id), ratioVersion: Number(out.ratio_version) };
  return {
    status: "unresolved",
    reason: out.reason || "missing_power",
    ratioVersion: out.ratio_version == null ? null : Number(out.ratio_version),
    missing: (out.missing || []).map((row) => row.name || "이름 없는 캐릭터"),
  };
}

async function approvedWeightsTx(tx, { guildId, actorId }) {
  const rows = await tx`select guildops_v07.distribution_policy_read(${guildId}, ${actorId}::uuid) as r`;
  const raw = rows[0]?.r;
  return approvedWeights(typeof raw === "string" ? JSON.parse(raw) : raw);
}

function notTemplateWeights() {
  const err = new Error("not_template_weights");
  err.code = "not_template_weights";
  return err;
}

// 036: a sheet-formula split is computed by the calc engine only. Without an engine result there is no draft.
function ratioNeedsCalc() {
  const err = new Error("ratio_needs_calc");
  err.code = "ratio_needs_calc";
  return err;
}

function basisOfRun(run) {
  const params = (typeof run.params === "string" ? JSON.parse(run.params) : run.params) || {};
  return {
    run_id: String(run.id),
    method: run.method,
    source: params.source || null,
    ratio_version: params.ratio_version ?? null,
    w_participation_pct: params.w_participation_pct ?? null,
    w_power_pct: params.w_power_pct ?? null,
  };
}

function calcUnresolved(unresolved) {
  const err = new Error("calc_unresolved");
  err.code = "calc_unresolved";
  err.unresolved = unresolved;
  return err;
}

// The engine part of a roster change: the first record is put back, the new one written. If the new one
// cannot be written, the old one is written again and the change is refused.
async function recalcCalcTx(tx, { guildId, actorId, budget, ids, params }) {
  if (!engineOn()) throw calcUnresolved(["calc_off"]);
  const roster = await tx`
    select id, name from guildops_v07.characters
    where guild_id = guildops_v07.guild_uuid(${guildId}) order by name
  `;
  const members = roster.map((row) => ({ id: String(row.id), name: row.name }));
  const layout = await readRecordLayout(guildId);
  if (layout.status !== "ok") throw calcUnresolved([layout.status]);
  const built = buildEngineRecord({ layout, groupId: params.record?.group || null, members, presentIds: ids, saleMinor: budget });
  if (!built.ok) throw calcUnresolved(built.unresolved);
  const record = built.record;
  const back = await callRecordRestore({ guild: guildId, restore: params.restore, actor: actorId });
  if (!back.ok) throw calcUnresolved([back.reason || "restore_failed"]);
  const out = await callRecordCalc({ guild: guildId, record, roster: members, actor: actorId });
  if (out.status !== "ok") {
    if (params.record) await callRecordCalc({ guild: guildId, record: params.record, roster: members, actor: actorId });
    throw calcUnresolved(out.unresolved || [out.status]);
  }
  const lines = out.lines
    .map((line) => ({ character_id: members.find((member) => member.name === line.name)?.id, amount: Number(line.amount) }))
    .filter((line) => line.character_id && ids.includes(line.character_id));
  // D105: whole units, the floored rest to the guild remainder (the draft keeps its budget).
  return { lines: floorLines(lines), record, restore: out.restore, oldRecord: params.record, members };
}

// The sale price is whole minor units or nothing (a blank or a bad value stays empty, never 0).
function saleOrNull(value) {
  if (value == null || value === "") return null;
  const n = Number(value);
  return Number.isInteger(n) && n >= 0 ? n : null;
}

function asGuild(row) {
  if (!row) return null;
  return {
    id: String(row.id),
    label: row.name,
    isDemo: Boolean(row.is_demo),
    // 067 (D107): the public showcase guild. Read through to_jsonb so a database without 067 still answers.
    isShowcase: Boolean(row.is_showcase),
    gameId: row.game_id ? String(row.game_id) : "",
    game: row.game_slug || row.slug || "",
  };
}

function emptyModel(label) {
  return {
    chips: { share: "아직 없어요", bank: "아직 없어요", attendance: "0회", bids: "0건" },
    raids: [],
    items: [],
    bankLines: [],
    roster: [],
    contribution: [],
    sources: [],
    memos: [],
    splits: [],
    checks: [],
    support: [],
    warehouse: [],
    ledger: [],
    combat: "아직 연결 전",
    gaps: [],
    emptyFrame: true,
    people: [],
    me: "아직 연결 전",
    gameLabel: label || "길드",
  };
}

function mapHome(txRows, guild) {
  const model = emptyModel(guild?.label);
  const characters = txRows.characters || [];
  const events = txRows.events || [];
  const lines = txRows.lines || [];
  model.roster = characters.map((row) => ({
    id: String(row.id),
    name: row.name,
    attend: "—",
    klass: "—",
    combat: "아직 연결 전",
    rate: "—",
  }));
  model.people = model.roster;
  model.contribution = model.roster.map((row) => ({ name: row.name, points: "—" }));
  model.me = model.roster[0]?.name || "아직 연결 전";
  model.raids = events.map((row) => ({
    event: row.boss,
    date: String(row.happened_at || "").slice(0, 10),
    share: "—",
    attend: "참석",
    status: "반영됨",
    posted: false,
  }));
  const statusLabel = {
    draft: "계산됨",
    approved: "승인 대기",
    posted: "반영됨",
  };
  model.splits = lines.map((row) => ({
    event: "분배",
    date: "",
    status: statusLabel[row.status] || "반영됨",
    amount: String(row.amount_minor ?? "—"),
  }));
  model.emptyFrame = model.roster.length === 0;
  return model;
}

function asSession(row) {
  if (!row) return null;
  return {
    id: String(row.id),
    userId: String(row.user_id),
    tokenHash: row.token_hash,
    provider: row.provider,
    createdAt: row.created_at,
    expiresAt: row.expires_at,
    revokedAt: row.revoked_at,
  };
}

function asUsage(row) {
  if (!row) return null;
  return {
    id: Number(row.id),
    createdAt: row.created_at instanceof Date ? row.created_at.toISOString() : String(row.created_at),
    feature: row.feature,
    backend: row.backend,
    model: row.model,
    guildId: row.guild_id ? String(row.guild_id) : null,
    userId: row.user_id ? String(row.user_id) : null,
    inputTokens: Number(row.input_tokens) || 0,
    outputTokens: Number(row.output_tokens) || 0,
    cacheReadTokens: Number(row.cache_read_tokens) || 0,
    cacheWriteTokens: Number(row.cache_write_tokens) || 0,
    costUsd: row.cost_usd == null ? 0 : Number(row.cost_usd),
    latencyMs: row.latency_ms == null ? null : Number(row.latency_ms),
    ok: Boolean(row.ok),
    errorKind: row.error_kind || null,
  };
}

async function loadUsageRows(tx, period) {
  const spec = periodWindow(period);
  const rows = await tx`
    select
      id, created_at, feature, backend, model, guild_id, user_id,
      input_tokens, output_tokens, cache_read_tokens, cache_write_tokens,
      cost_usd, latency_ms, ok, error_kind
    from guildops_v07.model_usage_logs
    where created_at::date >= ${spec.start}::date
      and created_at::date <= ${spec.end}::date
    order by created_at desc
  `;
  return rows.map(asUsage);
}

// redeem_invite_create_session raises these (019); the store answers them as { ok: false, reason }.
const INVITE_REFUSALS = {
  invite_used: "used",
  invite_expired: "expired",
  invite_invalid: "invalid",
  rate_limited: "rate_limited",
  invite_character_taken: "character_taken",
};

// 059 member_link_read -> the shape both stores answer (lib/member-link.js draws it).
function memberLinkView(raw) {
  const out = raw || {};
  return {
    unowned: (out.unowned || []).map((row) => ({
      characterId: String(row.character_id),
      name: String(row.name || ""),
      power: row.power === null || row.power === undefined ? null : Number(row.power),
    })),
    unlinked: (out.unlinked || []).map((row) => ({
      userId: String(row.user_id),
      role: String(row.role || "member"),
      joinedAt: row.joined_at || null,
    })),
    linked: (out.linked || []).map((row) => ({
      characterId: String(row.character_id),
      name: String(row.name || ""),
      userId: String(row.user_id),
      role: String(row.role || "member"),
    })),
  };
}

export function createPostgresStore() {
  return {
    name: "postgres",
    async listGuildsForUser(userId) {
      return asUser(userId, async (tx) => {
        const rows = await tx`
          select g.id, g.name, g.game_id, g.is_demo, coalesce((to_jsonb(g) ->> 'is_showcase')::boolean, false) as is_showcase, gm.slug as game_slug
          from guildops_v07.guilds g
          join guildops_v07.games gm on gm.id = g.game_id
        `;
        return rows.map(asGuild);
      });
    },
    async getGuild(guildId, userId) {
      return asUser(userId || "", async (tx) => {
        const rows = await tx`
          select g.id, g.name, g.game_id, g.is_demo, coalesce((to_jsonb(g) ->> 'is_showcase')::boolean, false) as is_showcase, gm.slug as game_slug
          from guildops_v07.guilds g
          join guildops_v07.games gm on gm.id = g.game_id
          where g.id = guildops_v07.guild_uuid(${guildId})
        `;
        return asGuild(rows[0]);
      });
    },
    async getHome(guildId, characterId, period, userId) {
      try {
        return await asUser(userId || "", async (tx) => {
          void characterId;
          void period;
          const guildRows = await tx`
            select g.id, g.name, g.game_id, g.is_demo, coalesce((to_jsonb(g) ->> 'is_showcase')::boolean, false) as is_showcase, gm.slug as game_slug
            from guildops_v07.guilds g
            join guildops_v07.games gm on gm.id = g.game_id
            where g.id = guildops_v07.guild_uuid(${guildId})
          `;
          const guild = asGuild(guildRows[0]);
          const characters = await tx`
            select id, name from guildops_v07.characters
            where guild_id = guildops_v07.guild_uuid(${guildId})
          `;
          const events = await tx`
            select id, boss, happened_at from guildops_v07.events
            where guild_id = guildops_v07.guild_uuid(${guildId})
            order by happened_at desc
          `;
          const lines = await tx`
            select sl.amount_minor, sr.status
            from guildops_v07.settlement_lines sl
            join guildops_v07.settlement_runs sr on sr.id = sl.run_id
            where sl.guild_id = guildops_v07.guild_uuid(${guildId})
              and sl.kind = 'credit'
          `;
          return mapHome({ characters, events, lines }, guild);
        });
      } catch {
        return emptyModel();
      }
    },
    async getGuildArea(guildId, tab, period, userId) {
      void tab;
      return this.getHome(guildId, null, period, userId);
    },
    async getBankArea(guildId, tab, period, userId) {
      void tab;
      return this.getHome(guildId, null, period, userId);
    },
    async getMemoArea(guildId, userId) {
      return this.getHome(guildId, null, "7d", userId);
    },
    async listRoster(guildId, userId) {
      return asUser(userId || "", async (tx) => {
        const rows = await tx`
          select id, name from guildops_v07.characters
          where guild_id = guildops_v07.guild_uuid(${guildId})
          order by name
        `;
        return rows.map((row) => ({ id: String(row.id), name: row.name }));
      });
    },
    async listCombatPowerSnapshots(guildId, characterId, userId) {
      return asUser(userId || "", async (tx) => {
        const rows = characterId
          ? await tx`
              select id, character_id, value, measured_at, source, confirmed_by
              from guildops_v07.combat_power_snapshots
              where guild_id = guildops_v07.guild_uuid(${guildId}) and character_id = ${characterId}::uuid
              order by measured_at, id
            `
          : await tx`
              select id, character_id, value, measured_at, source, confirmed_by
              from guildops_v07.combat_power_snapshots
              where guild_id = guildops_v07.guild_uuid(${guildId})
              order by measured_at, id
            `;
        return rows.map((row) => ({
          id: Number(row.id),
          characterId: String(row.character_id),
          value: Number(row.value),
          measuredAt: row.measured_at,
          source: row.source,
          confirmedBy: String(row.confirmed_by),
        }));
      });
    },
    async insertCombatPowerSnapshot({ guildId, characterId, value, source, confirmedBy, measuredAt }) {
      return asUser(confirmedBy, async (tx) => {
        const known = await tx`
          select id from guildops_v07.characters
          where guild_id = guildops_v07.guild_uuid(${guildId}) and id = ${characterId}::uuid
        `;
        if (!known[0]) return { ok: false, reason: "unknown_character" };
        const rows = await tx`
          insert into guildops_v07.combat_power_snapshots (
            guild_id, character_id, value, measured_at, source, confirmed_by
          ) values (
            guildops_v07.guild_uuid(${guildId}),
            ${characterId}::uuid,
            ${Number(value)}::bigint,
            ${measuredAt || new Date().toISOString()}::timestamptz,
            ${source || "screenshot_read"},
            ${confirmedBy}::uuid
          )
          returning id
        `;
        return { ok: true, id: Number(rows[0].id), characterId, value: Number(value) };
      });
    },
    // The latest draft (or approved, not posted) run of the guild with its lines, for staff. Same order as face_read.
    async splitPreviewRead({ guildId, userId }) {
      return asUser(userId, async (tx) => {
        const runs = await tx`
          select sr.id, sr.status, sr.method, sr.remainder_minor, sr.params
          from guildops_v07.settlement_runs sr
          join guildops_v07.events e on e.id = sr.event_id
          where sr.guild_id = guildops_v07.guild_uuid(${guildId}) and sr.status in ('draft', 'approved')
          order by e.happened_at desc, sr.id
          limit 1
        `;
        const run = runs[0];
        if (!run) return null;
        const lines = await tx`
          select character_id, amount_minor, kind from guildops_v07.settlement_lines
          where run_id = ${run.id}::uuid order by kind, amount_minor
        `;
        return {
          runId: String(run.id),
          status: run.status,
          method: run.method,
          // 043: which method and ratio version made this draft (lib/ratio/reward.js runBasisLabel).
          basis: basisOfRun(run),
          remainder: Number(run.remainder_minor) || 0,
          lines: lines.map((row) => ({
            characterId: row.character_id ? String(row.character_id) : null,
            amount: Number(row.amount_minor),
            kind: row.kind,
          })),
          label: "계산됨 · 승인 전",
        };
      });
    },
    async runLinesRead({ guildId, userId, runIds }) {
      const ids = (runIds || []).map(String).filter(Boolean);
      if (!userId || !ids.length) return [];
      return asUser(userId, async (tx) => {
        const rows = await tx`
          select sl.run_id, sl.character_id, sl.amount_minor, sl.kind
          from guildops_v07.settlement_lines sl
          join guildops_v07.settlement_runs sr on sr.id = sl.run_id
          where sr.guild_id = guildops_v07.guild_uuid(${guildId})
            and sr.status in ('draft', 'approved')
            and sl.run_id = any(${ids}::uuid[])
          order by sl.run_id, sl.kind, sl.amount_minor
        `;
        const by = new Map();
        for (const row of rows) {
          const id = String(row.run_id);
          if (!by.has(id)) by.set(id, { runId: id, lines: [] });
          by.get(id).lines.push({
            characterId: row.character_id ? String(row.character_id) : null,
            amount: Number(row.amount_minor),
            kind: row.kind,
          });
        }
        return [...by.values()];
      });
    },
    // 050: the newest confirmed sheet's power-column status word (found | none | ambiguous), for any member. Without
    // 050 the staff read the job row themselves (027 RLS: staff only), and a member gets null.
    async sheetPowerStatus({ guildId, userId }) {
      if (!userId) return null;
      try {
        return await asUser(userId, async (tx) => {
          const rows = await tx`select guildops_v07.sheet_power_status(${guildId}, ${userId}::uuid) as r`;
          const raw = rows[0]?.r;
          return (typeof raw === "string" ? JSON.parse(raw) : raw) || null;
        });
      } catch (err) {
        if (err?.cause?.code !== "42883") throw err;
      }
      return asUser(userId, async (tx) => {
        const rows = await tx`
          select summary -> 'power' ->> 'status' as status, updated_at as confirmed_at
          from guildops_v07.ingest_jobs
          where guild_id = guildops_v07.guild_uuid(${guildId}) and status = 'confirmed'
          order by created_at desc, id desc
          limit 1
        `;
        return rows[0] ? { status: rows[0].status || null, confirmed_at: rows[0].confirmed_at } : null;
      });
    },
    // 046: each character's current power and where it came from (sheet tab/cell, screenshot), and what the newest
    // sheet left open. Names the sheet had that match no character come back to staff only.
    async rosterPower({ guildId, userId }) {
      if (!userId) return null;
      try {
        return await asUser(userId, async (tx) => {
          const rows = await tx`select guildops_v07.combat_power_roster(${guildId}, ${userId}::uuid) as r`;
          const raw = rows[0]?.r;
          return (typeof raw === "string" ? JSON.parse(raw) : raw) || null;
        });
      } catch (err) {
        // A database without 046 yet: the roster shows the power without its source, as before.
        if (err?.cause?.code === "42883") return null;
        throw err;
      }
    },
    // 043: which method and ratio version made each run (members: posted runs only).
    async runBases({ guildId, userId, runIds }) {
      const ids = (runIds || []).map(String).filter(Boolean);
      if (!userId || !ids.length) return [];
      try {
        return await asUser(userId, async (tx) => {
          const rows = await tx`select guildops_v07.settlement_run_basis(${guildId}, ${userId}::uuid, ${ids}::uuid[]) as r`;
          const raw = rows[0]?.r;
          return (typeof raw === "string" ? JSON.parse(raw) : raw) || [];
        });
      } catch (err) {
        // A database without 043 yet: the screens fall back to the method names (엔빵, 시트 공식…), never a raw id.
        if (err?.cause?.code === "42883") return [];
        throw err;
      }
    },
    async rejectDraft({ guildId, actorId, runId, reason }) {
      return asUser(actorId, async (tx) => {
        const rows = await tx`select guildops_v07.reject_settlement_draft(${runId}::uuid, ${actorId}::uuid, ${String(reason || "")}) as r`;
        const raw = rows[0]?.r;
        const info = (typeof raw === "string" ? JSON.parse(raw) : raw) || {};
        const params = info.params || {};
        let restored = false;
        if (params.source === "calc" && params.restore) {
          if (!engineOn()) throw calcUnresolved(["calc_off"]);
          const back = await callRecordRestore({ guild: guildId, restore: params.restore, actor: actorId });
          if (!back.ok) throw calcUnresolved([back.reason || "restore_failed"]);
          restored = true;
        }
        return { ok: true, restored };
      });
    },
    async recordAttendance({
      guildId,
      actorId,
      boss,
      contentKind,
      participants,
      saleMinor,
      splitMethod,
      splitPcts,
      loot,
      rosterOnly,
      groupId,
      values,
    }) {
      const kind = parseContentKind(contentKind);
      if (!kind) throw contentKindError();
      // A chosen layout group means a draft was asked for: a missing sale total is then refused with its reason, not taken as roster-only.
      const onlyRoster = groupId && !rosterOnly ? false : isRosterOnly({ rosterOnly, loot, saleMinor });
      // 040: a reward with no one checked yet keeps its terms on the event; the first roster save makes the draft.
      const pending = rewardWithoutRoster({ participants, onlyRoster, splitMethod, saleMinor });
      return asUser(actorId, async (tx) => {
        // 043: 참여·전투력 비율 exists only while approved weights exist; checked before anything is written.
        if (splitMethod === RATIO_METHOD && !onlyRoster && !(await approvedWeightsTx(tx, { guildId, actorId }))) throw notTemplateWeights();
        // reward_terms (040) is written only when a reward waits, so every other record also works on a database
        // that does not have 040 yet.
        const eventRows = pending.terms
          ? await tx`
              insert into guildops_v07.events (guild_id, boss, content_kind, happened_at, reward_terms)
              values (guildops_v07.guild_uuid(${guildId}), ${boss || "침공"}, ${kind}, now(), ${tx.json(pending.terms)}::jsonb)
              returning id
            `
          : await tx`
              insert into guildops_v07.events (guild_id, boss, content_kind, happened_at)
              values (guildops_v07.guild_uuid(${guildId}), ${boss || "침공"}, ${kind}, now())
              returning id
            `;
        const eventId = eventRows[0].id;
        const ids = Array.isArray(participants) ? participants : [];
        for (const characterId of ids) {
          await tx`
            insert into guildops_v07.participations (guild_id, event_id, character_id, status)
            values (guildops_v07.guild_uuid(${guildId}), ${eventId}::uuid, ${characterId}::uuid, 'present')
          `;
        }
        const recordedLoot = [];
        for (const item of loot || []) {
          const rows = await tx`
            insert into guildops_v07.loot_records (
              guild_id, event_id, character_id, item_name, grade, status, sale_minor, category, quantity
            ) values (
              guildops_v07.guild_uuid(${guildId}),
              ${eventId}::uuid,
              ${item.characterId || null}::uuid,
              ${item.itemName || ""},
              ${item.grade || null},
              ${item.status || (item.grade ? "recorded" : "unresolved")},
              ${saleOrNull(item.saleMinor)}::bigint,
              ${item.category || null},
              ${Math.max(1, Number(item.quantity) || 1)}::integer
            )
            returning id, item_name, grade, status
          `;
          recordedLoot.push({
            id: Number(rows[0].id),
            eventId: String(eventId),
            itemName: rows[0].item_name,
            grade: rows[0].grade,
            status: rows[0].status,
            category: item.category || null,
            quantity: item.quantity == null ? 1 : item.quantity,
            saleMinor: item.saleMinor ?? "",
            characterId: item.characterId || null,
          });
        }
        if (ids.length && !onlyRoster && engineOn() && (splitMethod || "equal_split") === "sheet_formula") {
          // B1b on the platform: the record goes into the guild's sheet calc, and the draft takes the calc's amounts
          // through create_calc_draft. An unresolved record makes no draft (no split in its place) and says why.
          const roster = await tx`
            select id, name from guildops_v07.characters
            where guild_id = guildops_v07.guild_uuid(${guildId}) order by name
          `;
          const members = roster.map((row) => ({ id: String(row.id), name: row.name }));
          const layout = await readRecordLayout(guildId);
          if (layout.status !== "ok") {
            // No layout from the work server (off, unreachable, no endpoint, none published): no draft, attendance kept.
            return { ok: true, eventId: String(eventId), loot: recordedLoot, calcUnresolved: [layout.status] };
          }
          const built = buildEngineRecord({ layout, groupId, members, presentIds: ids, saleMinor, values });
          if (!built.ok) {
            return { ok: true, eventId: String(eventId), loot: recordedLoot, calcUnresolved: built.unresolved };
          }
          const record = built.record;
          const out = await callRecordCalc({ guild: guildId, record, roster: members, actor: actorId });
          if (out.status !== "ok") {
            // No engine answer (unreachable, no endpoint, or unresolved): no draft, attendance kept.
            return { ok: true, eventId: String(eventId), loot: recordedLoot, calcUnresolved: out.unresolved || [out.status] };
          }
          // Only the present members are lines. The engine also gives the absent members a share (their attendance
          // counts); those amounts are not drafted and stay in the guild remainder. The rule is min's to confirm.
          const lines = out.lines
            .map((line) => ({ character_id: members.find((member) => member.name === line.name)?.id, amount: Number(line.amount) }))
            .filter((line) => line.character_id && ids.includes(line.character_id));
          // A row-based group has no budget cell: the draft's budget is the amount the engine gave.
          const draftBudget = wholeBudget(
            built.group.acceptsTotal
              ? Number(built.record.total)
              : built.group.shape === "rate_rows"
                ? lines.reduce((sum, line) => sum + line.amount, 0)
                : Number(saleMinor) || 0,
          );
          // D105: amounts are in-game currency in whole units. A budget that is not whole is refused; a member's
          // fraction is floored and what that leaves goes to the guild remainder line (create_calc_draft writes
          // remainder = budget − lines), so lines + remainder equal the budget.
          if (draftBudget === null) {
            return { ok: true, eventId: String(eventId), loot: recordedLoot, calcUnresolved: ["amount_not_whole"] };
          }
          const wholeLines = floorLines(lines);
          const made = await tx`
            select guildops_v07.create_calc_draft(
              ${eventId}::uuid, ${draftBudget}::bigint, ${actorId || null}::uuid, ${tx.json(wholeLines)}::jsonb,
              ${tx.json({ record, restore: out.restore })}::jsonb
            ) as id
          `;
          return { ok: true, eventId: String(eventId), loot: recordedLoot, runId: String(made[0].id) };
        }
        if (ids.length && !onlyRoster && splitMethod === RATIO_METHOD) {
          const made = await createRatioDraftTx(tx, { eventId, budget: saleMinor, actorId });
          if (made.status !== "ok") return { ok: true, eventId: String(eventId), loot: recordedLoot, ratioUnresolved: made };
          return { ok: true, eventId: String(eventId), loot: recordedLoot, runId: made.runId, ratioVersion: made.ratioVersion };
        }
        if (ids.length && !onlyRoster) {
          const method = splitMethod || "equal_split";
          if (method === "sheet_formula") throw ratioNeedsCalc();
          const extra =
            method === "custom"
              ? {
                  pcts: String(splitPcts || "")
                    .split(",")
                    .map((part) => part.trim())
                    .filter(Boolean)
                    .map((part) => Number(part)),
                }
              : {};
          await tx`
            select guildops_v07.create_split_draft(
              ${eventId}::uuid,
              ${method},
              ${Number(saleMinor) || 0}::bigint,
              ${actorId || null}::uuid,
              ${tx.json(extra)}::jsonb
            )
          `;
        }
        return { ok: true, eventId: String(eventId), loot: recordedLoot, rosterOnly: onlyRoster, ...pending.result };
      });
    },
    async setRoster({ guildId, actorId, eventId, characterIds }) {
      return asUser(actorId, async (tx) => setRosterTx(tx, { guildId, actorId, eventId, characterIds }));
    },
    async confirmRoster({ guildId, actorId, eventId }) {
      return asUser(actorId, async (tx) => {
        await tx`select guildops_v07.confirm_roster(${guildId}, ${actorId}::uuid, ${eventId}::uuid)`;
        return { ok: true };
      });
    },
    async proposeCandidate({ guildId, actorId, name, source, eventId }) {
      return asUser(actorId, async (tx) => {
        const rows = await tx`
          select guildops_v07.propose_roster_candidate(
            ${guildId}, ${actorId}::uuid, ${name || ""}, ${source === "screenshot" ? "screenshot" : "manual"},
            ${eventId || null}::uuid
          ) as id
        `;
        return { ok: true, id: Number(rows[0].id) };
      });
    },
    // 048: names read from a confirmed sheet wait here until the operator adds them (D93: the AI never creates a
    // character). Staff only (the 024 RLS policy); a member gets nothing. Pending sheet candidates, oldest first.
    async sheetCandidates({ guildId, userId }) {
      if (!userId) return null;
      try {
        return await asUser(userId, async (tx) => {
          const rows = await tx`
            select rc.id, rc.name, rc.sheet_tab, rc.sheet_cell
            from guildops_v07.roster_candidates rc
            where rc.guild_id = guildops_v07.guild_uuid(${guildId})
              and rc.status = 'pending' and rc.source = 'sheet'
            order by rc.id
            limit 500
          `;
          return rows.map((row) => ({
            candidate_id: Number(row.id),
            name: row.name,
            source: "sheet",
            sheet_tab: row.sheet_tab || "",
            sheet_cell: row.sheet_cell || "",
          }));
        });
      } catch (err) {
        // A database without 048 yet (no sheet_tab column): no sheet candidates, as before.
        if (err?.cause?.code === "42703") return null;
        throw err;
      }
    },
    // 053 (D97): sheet names the operator excluded; later uploads leave them out until 다시 후보로. Operator only (the
    // SQL refuses anyone else). A database without 053 yet: no list, as before.
    async excludedSheetNames({ guildId, userId }) {
      if (!userId) return null;
      try {
        return await asUser(userId, async (tx) => {
          const rows = await tx`select guildops_v07.excluded_sheet_names(${guildId}, ${userId}::uuid) as r`;
          const raw = rows[0]?.r;
          const list = (typeof raw === "string" ? JSON.parse(raw) : raw) || [];
          return list.map((row) => ({
            candidate_id: Number(row.candidate_id),
            name: row.name,
            source: "sheet",
            sheet_tab: row.sheet_tab || "",
            sheet_cell: row.sheet_cell || "",
          }));
        });
      } catch (err) {
        if (err?.cause?.code === "42883") return null;
        throw err;
      }
    },
    // 053 다시 후보로: one excluded sheet name becomes a pending candidate again (operator only, audited). No character.
    async restoreCandidate({ guildId, actorId, candidateId }) {
      return asUser(actorId, async (tx) => {
        await tx`select guildops_v07.restore_roster_candidate(${guildId}, ${actorId}::uuid, ${Number(candidateId)}::bigint)`;
        return { ok: true };
      });
    },
    // 048 모두 추가: every pending sheet candidate becomes a character (operator only, audited), with its sheet power.
    async approveSheetCandidates({ guildId, actorId }) {
      return asUser(actorId, async (tx) => {
        const rows = await tx`select guildops_v07.approve_sheet_candidates(${guildId}, ${actorId}::uuid) as r`;
        const raw = rows[0]?.r;
        const out = (typeof raw === "string" ? JSON.parse(raw) : raw) || {};
        return { ok: true, approved: Number(out.approved) || 0, skippedMember: Number(out.skipped_member) || 0, powerAttached: Number(out.power_attached) || 0 };
      });
    },
    async decideCandidate({ guildId, actorId, candidateId, approve }) {
      return asUser(actorId, async (tx) => {
        const rows = await tx`
          select guildops_v07.decide_roster_candidate(
            ${guildId}, ${actorId}::uuid, ${Number(candidateId)}::bigint, ${Boolean(approve)}
          ) as character_id
        `;
        const characterId = rows[0]?.character_id ? String(rows[0].character_id) : null;
        if (!approve || !characterId) return { ok: true, characterId: null };
        const events = await tx`
          select e.id
          from guildops_v07.roster_candidates rc
          join guildops_v07.events e on e.id = rc.event_id
          where rc.id = ${Number(candidateId)}::bigint and e.roster_status = 'draft'
        `;
        if (!events.length) return { ok: true, characterId, addedToEvent: false };
        const eventId = String(events[0].id);
        const present = await tx`
          select character_id from guildops_v07.participations
          where event_id = ${eventId}::uuid and status = 'present'
        `;
        await setRosterTx(tx, {
          guildId,
          actorId,
          eventId,
          characterIds: [...present.map((row) => String(row.character_id)), characterId],
        });
        return { ok: true, characterId, addedToEvent: true };
      });
    },
    async getFaceState({ guildId, userId, role }) {
      try {
        return await asUser(userId || "", async (tx) => {
          const policies = await tx`
            select split_method, params
            from guildops_v07.guild_policies
            where guild_id = guildops_v07.guild_uuid(${guildId})
            limit 1
          `;
          const runs = await tx`
            select id, status, method, remainder_minor, created_by
            from guildops_v07.settlement_runs
            where guild_id = guildops_v07.guild_uuid(${guildId})
            order by id
          `;
          const pending = runs.filter((row) => row.status !== "posted");
          const latest = [...pending].at(-1);
          let lines = [];
          if (latest) {
            lines = await tx`
              select character_id, amount_minor, kind
              from guildops_v07.settlement_lines
              where run_id = ${latest.id}::uuid
            `;
          }
          const staff = role === "operator" || role === "approver";
          const guildRows = await tx`
            select gm.slug as game_slug
            from guildops_v07.guilds g
            join guildops_v07.games gm on gm.id = g.game_id
            where g.id = guildops_v07.guild_uuid(${guildId})
          `;
          const rosterRows = await tx`
            select id, name from guildops_v07.characters
            where guild_id = guildops_v07.guild_uuid(${guildId})
            order by name
          `;
          const snapRows = await tx`
            select id, character_id, value, measured_at, source, confirmed_by
            from guildops_v07.combat_power_snapshots
            where guild_id = guildops_v07.guild_uuid(${guildId})
            order by measured_at, id
          `;
          return {
            splitMethod: policies[0]?.split_method || "equal_split",
            splitPreview:
              staff && latest
                ? {
                    runId: String(latest.id),
                    status: latest.status,
                    method: latest.method,
                    remainder: Number(latest.remainder_minor),
                    lines: lines.map((row) => ({
                      characterId: row.character_id ? String(row.character_id) : null,
                      amount: Number(row.amount_minor),
                      kind: row.kind,
                    })),
                    label: "계산됨 · 승인 전",
                  }
                : null,
            pendingRuns: staff
              ? pending.map((row) => ({
                  id: String(row.id),
                  status: row.status,
                  method: row.method,
                  createdBy: String(row.created_by),
                }))
              : [],
            userId: userId || "",
            game: guildRows[0]?.game_slug || "zeus",
            roster: rosterRows.map((row) => ({ id: String(row.id), name: row.name })),
            powerSnapshots: snapRows.map((row) => ({
              id: Number(row.id),
              characterId: String(row.character_id),
              value: Number(row.value),
              measuredAt: row.measured_at,
              source: row.source,
              confirmedBy: String(row.confirmed_by),
            })),
            powers: Object.fromEntries(snapRows.map((row) => [String(row.character_id), Number(row.value)])),
          };
        });
      } catch {
        return {
          splitMethod: "equal_split",
          splitPreview: null,
          pendingRuns: [],
          userId: userId || "",
          game: "zeus",
          roster: [],
          powerSnapshots: [],
          powers: {},
        };
      }
    },
    async approveAndPost({ guildId, actorId, runId, idemKey }) {
      return asUser(actorId, async (tx) => {
        let id = runId;
        if (!id) {
          const rows = await tx`
            select id from guildops_v07.settlement_runs
            where guild_id = guildops_v07.guild_uuid(${guildId}) and status = 'draft'
            order by id desc
            limit 1
          `;
          id = rows[0]?.id ? String(rows[0].id) : "";
        }
        if (!id) {
          const err = new Error("run_missing");
          err.code = "run_missing";
          throw err;
        }
        await tx`select guildops_v07.approve_settlement(${id}::uuid, ${actorId || null}::uuid)`;
        const posted = await tx`
          select guildops_v07.post_settlement(${id}::uuid, ${idemKey || id}) as n
        `;
        return { ok: true, count: Number(posted[0]?.n || 0) };
      });
    },
    async createInvite({ guildId, createdBy, role, characterId, expiresAt }) {
      const token = newToken();
      const codeHash = hash(token);
      const exp = expiresAt || new Date(Date.now() + 7 * 864e5);
      await asUser(createdBy, async (tx) => {
        await tx`
          select guildops_v07.insert_invite(
            guildops_v07.guild_uuid(${guildId}),
            ${createdBy}::uuid,
            ${codeHash},
            ${role},
            ${exp},
            ${characterId || null}::uuid
          )
        `;
      });
      return { token, path: `/invite/${token}` };
    },
    async redeemInviteCreateSession({ inviteHash, sessionHash, expiresAt, ipHash }) {
      try {
        return await asUser("", async (tx) => {
          // The function returns a table (guild_slug, user_id). `select fn(...)` would hand back the row as text
          // "(slug,uuid)", which is not JSON; select its columns instead.
          const rows = await tx`
            select guild_slug, user_id from guildops_v07.redeem_invite_create_session(
              ${inviteHash},
              ${sessionHash},
              ${expiresAt},
              ${ipHash}
            )
          `;
          const parsed = rows[0];
          if (!parsed || parsed.ok === false) {
            return { ok: false, reason: parsed?.reason || "invalid" };
          }
          const guildId = parsed.guild_slug || parsed.guild_id;
          const userId = parsed.user_id;
          if (!guildId || !userId) return { ok: false, reason: parsed?.reason || "invalid" };
          return {
            ok: true,
            userId: String(userId),
            guildId: String(guildId),
            guild_slug: String(guildId),
            role: parsed.role || "member",
          };
        });
      } catch (err) {
        // A used, expired or unknown invite is an answer, not a failure (QA 2026-12-01: pressing twice was a 500).
        const reason = INVITE_REFUSALS[err?.code];
        if (reason) return { ok: false, reason };
        throw err;
      }
    },
    // 059: the operator's lists for the invite form and 명단 › 구성원 연결. Characters without an owner, members
    // without a character, members with one. null when 059 is not applied yet (the form then has no character select).
    async memberLinkRead({ guildId, userId }) {
      if (!userId) return null;
      try {
        return await asUser(userId, async (tx) => {
          const rows = await tx`select guildops_v07.member_link_read(${guildId}, ${userId}::uuid) as r`;
          const raw = rows[0]?.r;
          return memberLinkView(typeof raw === "string" ? JSON.parse(raw) : raw);
        });
      } catch (err) {
        if (err?.cause?.code === "42883" || err?.code === "not_operator") return null;
        throw err;
      }
    },
    // 059 연결: a member with no character gets one character with no owner (operator only, audited).
    async linkMemberCharacter({ guildId, actorId, memberId, characterId }) {
      return asUser(actorId, async (tx) => {
        await tx`
          select guildops_v07.link_member_character(${guildId}, ${actorId}::uuid, ${memberId}::uuid, ${characterId}::uuid)
        `;
        return { ok: true };
      });
    },
    // 059 연결 끊기: the character has no owner again (operator only, audited).
    async unlinkMemberCharacter({ guildId, actorId, characterId }) {
      return asUser(actorId, async (tx) => {
        await tx`select guildops_v07.unlink_member_character(${guildId}, ${actorId}::uuid, ${characterId}::uuid)`;
        return { ok: true };
      });
    },
    // 067 (D107): a visitor's session for the fixed showcase user of one role (per-IP and per-day caps in SQL).
    async createShowcaseSession({ role, sessionHash, expiresAt, ipHash, ipDayLimit, dayLimit }) {
      try {
        return await asUser("", async (tx) => {
          const rows = await tx`
            select guild_slug, user_id, expires_at
            from guildops_v07.showcase_create_session(
              ${role}, ${sessionHash}, ${expiresAt}, ${ipHash}, ${ipDayLimit}::int, ${dayLimit}::int
            )
          `;
          const row = rows[0];
          if (!row?.user_id) return { ok: false, reason: "showcase_off" };
          return { ok: true, guildId: String(row.guild_slug), userId: String(row.user_id), expiresAt: row.expires_at };
        });
      } catch (err) {
        const code = String(err?.code || err?.cause?.message || err?.message || "");
        for (const reason of ["rate_limited", "showcase_full", "showcase_role", "showcase_off"]) {
          if (code.includes(reason)) return { ok: false, reason };
        }
        if (err?.cause?.code === "42883" || code.includes("42883")) return { ok: false, reason: "showcase_off" };
        throw err;
      }
    },
    // 067: one model call in the showcase guild (other guilds: ok, nothing counted).
    async showcaseQuotaTake({ guildId, userId, kind, limit }) {
      return asUser(userId || "", async (tx) => {
        const rows = await tx`select guildops_v07.showcase_quota_take(${guildId}, ${kind}, ${limit}::int) as r`;
        const raw = rows[0]?.r;
        const out = typeof raw === "string" ? JSON.parse(raw) : raw || {};
        return { ok: Boolean(out.ok), showcase: Boolean(out.showcase), used: out.used ?? null, limit: out.limit ?? limit };
      });
    },
    async findSession(tokenHash) {
      return asUser("", async (tx) => {
        const rows = await tx`
          select id, user_id, token_hash, provider, created_at, expires_at, revoked_at
          from guildops_v07.find_session(${tokenHash})
        `;
        return asSession(rows[0]);
      });
    },
    async revokeSession(id) {
      return asUser("", async (tx) => {
        await tx`select guildops_v07.revoke_session(${id}::uuid)`;
      });
    },
    async revokeAllSessions(userId) {
      return asUser(userId || "", async (tx) => {
        await tx`select guildops_v07.revoke_all_sessions()`;
      });
    },
    async membership(userId, guildId) {
      return asUser(userId, async (tx) => {
        const rows = await tx`
          select m.role, c.id as character_id
          from guildops_v07.memberships m
          left join guildops_v07.characters c
            on c.owner_user_id = m.user_id and c.guild_id = m.guild_id
          where m.user_id = ${userId || null}::uuid and m.guild_id = guildops_v07.guild_uuid(${guildId})
          limit 1
        `;
        const row = rows[0];
        if (!row) return null;
        return {
          userId,
          guildId,
          role: row.role,
          characterId: row.character_id ? String(row.character_id) : null,
        };
      });
    },
    async sessionForRole() {
      return null;
    },
    async sessionForAdmin() {
      return null;
    },
    async isAdmin(userId) {
      if (!userId) return false;
      try {
        return await asUser(userId, async (tx) => {
          const rows = await tx`
            select is_admin from guildops_v07.users where id = ${userId || null}::uuid
          `;
          return Boolean(rows[0]?.is_admin);
        });
      } catch {
        return false;
      }
    },
    async usageTotals({ period, groupBy, userId } = {}) {
      return asUser(userId || "", async (tx) => {
        const rows = await loadUsageRows(tx, period);
        return usageTotalsFromRows(rows, { period, groupBy });
      }).catch(() => ({ totals: emptyTotals(), groups: [] }));
    },
    async usageRows({ period, limit, userId } = {}) {
      return asUser(userId || "", async (tx) => {
        const rows = await loadUsageRows(tx, period);
        return usageRowsFromRows(rows, { period, limit });
      }).catch(() => []);
    },
    async insertUsageLog(row) {
      return asUser(row.userId || "", async (tx) => {
        await tx`
          insert into guildops_v07.model_usage_logs (
            feature, backend, model, guild_id, user_id,
            input_tokens, output_tokens, cache_read_tokens, cache_write_tokens,
            cost_usd, latency_ms, ok, error_kind
          ) values (
            ${row.feature},
            ${row.backend},
            ${row.model},
            ${row.guildId || null}::uuid,
            ${row.userId || null}::uuid,
            ${row.inputTokens || 0},
            ${row.outputTokens || 0},
            ${row.cacheReadTokens || 0},
            ${row.cacheWriteTokens || 0},
            ${row.costUsd},
            ${row.latencyMs},
            ${Boolean(row.ok)},
            ${row.errorKind || null}
          )
        `;
      });
    },
    ...intakePostgresMethods(asUser),
    ...ingestPostgresMethods(asUser, runBatch),
    ...bidsPostgresMethods(asUser),
    ...bankPostgresMethods(asUser),
    ...imagesPostgresMethods(asUser),
    ...bindingPostgresMethods(asUser),
    ...ratioPostgresMethods(asUser),
    ...oncePostgresMethods(asUser),
  };
}

let singleton = null;

export function getPostgresStore() {
  if (!singleton) singleton = createPostgresStore();
  return singleton;
}
