import { randomUUID } from "node:crypto";

import { ACTOR, MEMBER, ZEUS } from "../fixture.js";
import { fixtureModel } from "../model.js";
import { hash, newToken } from "./session.js";
import { parsePcts, splitByPower, splitCustomPct, splitEqual, splitSheetFormula, splitWeightedPools } from "./splits.js";
import { usageRowsFromRows, usageTotalsFromRows } from "./usage-query.js";
import USAGE_FIXTURE from "./usage-fixture.json" with { type: "json" };
import { intakeFixtureMethods } from "./intake-fixture.js";
import { bidsFixtureMethods } from "./bids-fixture.js";
import { bankFixtureMethods } from "./bank-fixture.js";
import { onceFixtureMethods } from "./once-fixture.js";
import { imagesFixtureMethods } from "./images-fixture.js";
import { callRecordCalc, callRecordRestore, engineBase, readRecordLayout } from "../record/engine-client.js";
import { floorLines, wholeBudget } from "../record/whole-shares.js";
import { buildEngineRecord } from "../record/engine-record.js";

// The sheet formula is computed by the work server's record engine (same rule as postgres.js): on when configured.
function engineOn() {
  return Boolean(engineBase() && process.env.GUILDOPS_JOB_TOKEN);
}
import { SYNTH_PHOTO_BASE64 } from "./synthetic-photo.js";
const SYNTH_PHOTO_ID = "00000000-0000-4000-8000-0000000000a1";
import { ratioFixtureMethods } from "./ratio-fixture.js";
import { syntheticBinding } from "../binding/synthetic.js";
import { contentKindError, isRosterOnly, parseContentKind } from "../content-kind.js";
import { rewardWithoutRoster } from "../reward-terms.js";
import { RATIO_METHOD, approvedWeights } from "../ratio/reward.js";

export const DEMO = "g-demo";
// 067 (D107): the public showcase guild and its three fixed users (synthetic only).
export const SHOWCASE_GUILD = "g-showcase";
export const SHOWCASE_USERS = { operator: "u-show-op", approver: "u-show-ap", member: "u-show-mem" };
export const ADMIN_USER = "u-admin";
export { USAGE_FIXTURE };

const ROLE_USERS = {
  "g-zeus": {
    member: ACTOR.member,
    operator: ACTOR.operator,
    approver: ACTOR.approver,
  },
  "g-lords": {
    member: "u-lords-mem",
    operator: "u-lords-op",
    approver: "u-lords-ap",
  },
  "g-hit": {
    member: "u-hit-mem",
    operator: "u-hit-op",
    approver: "u-hit-ap",
  },
};

function clone(value) {
  return JSON.parse(JSON.stringify(value));
}

function nextLootId(state) {
  if (!state.lootSeq) {
    const ids = [...(state.loot || []), ...(state.lootRecords || [])]
      .map((row) => Number(row.id))
      .filter((n) => Number.isFinite(n));
    state.lootSeq = (ids.length ? Math.max(...ids) : 0) + 1;
  }
  return state.lootSeq++;
}

function sameHash(left, right) {
  if (!left || !right) return false;
  const a = Buffer.isBuffer(left) ? left : Buffer.from(left);
  const b = Buffer.isBuffer(right) ? right : Buffer.from(right);
  if (a.length !== b.length) return false;
  return Buffer.compare(a, b) === 0;
}

function modelFor(guildId, period) {
  if (guildId !== ZEUS && guildId !== DEMO && guildId !== SHOWCASE_GUILD) return null;
  return fixtureModel({ period: period || "7d", sort: "", area: "home", tab: "" });
}

function seedState() {
  const users = [
    { id: ACTOR.member, displayName: MEMBER.name, isAdmin: false },
    { id: ACTOR.operator, displayName: "synthetic-operator", isAdmin: false },
    { id: ACTOR.approver, displayName: "synthetic-approver", isAdmin: false },
    { id: "u-lords-mem", displayName: "synthetic-lords-member", isAdmin: false },
    { id: "u-lords-op", displayName: "synthetic-lords-operator", isAdmin: false },
    { id: "u-lords-ap", displayName: "synthetic-lords-approver", isAdmin: false },
    { id: "u-hit-mem", displayName: "synthetic-hit-member", isAdmin: false },
    { id: "u-hit-op", displayName: "synthetic-hit-operator", isAdmin: false },
    { id: "u-hit-ap", displayName: "synthetic-hit-approver", isAdmin: false },
    { id: ADMIN_USER, displayName: "synthetic-admin", isAdmin: true },
    { id: SHOWCASE_USERS.operator, displayName: "showcase-operator", isAdmin: false },
    { id: SHOWCASE_USERS.approver, displayName: "showcase-approver", isAdmin: false },
    { id: SHOWCASE_USERS.member, displayName: "showcase-member", isAdmin: false },
  ];
  const guilds = [
    { id: "g-zeus", label: "제우스", isDemo: false, game: "zeus" },
    { id: "g-lords", label: "로드나인", isDemo: false, game: "lordsnine" },
    { id: "g-hit", label: "히트2", isDemo: false, game: "hit2" },
    { id: DEMO, label: "데모", isDemo: true, game: "zeus" },
    { id: SHOWCASE_GUILD, label: "샘플 길드 (합성)", isDemo: false, isShowcase: true, game: "zeus" },
  ];
  const memberships = [
    { userId: SHOWCASE_USERS.member, guildId: SHOWCASE_GUILD, role: "member", characterId: "c-show-alpha" },
    { userId: SHOWCASE_USERS.operator, guildId: SHOWCASE_GUILD, role: "operator", characterId: null },
    { userId: SHOWCASE_USERS.approver, guildId: SHOWCASE_GUILD, role: "approver", characterId: null },
    { userId: ACTOR.member, guildId: "g-zeus", role: "member", characterId: "c-alpha" },
    { userId: ACTOR.operator, guildId: "g-zeus", role: "operator", characterId: "c-bravo" },
    { userId: ACTOR.approver, guildId: "g-zeus", role: "approver", characterId: "c-charlie" },
    { userId: "u-lords-mem", guildId: "g-lords", role: "member", characterId: "c-lords-alpha" },
    { userId: "u-lords-op", guildId: "g-lords", role: "operator", characterId: "c-lords-bravo" },
    { userId: "u-lords-ap", guildId: "g-lords", role: "approver", characterId: "c-lords-charlie" },
    { userId: "u-hit-mem", guildId: "g-hit", role: "member", characterId: "c-hit-alpha" },
    { userId: "u-hit-op", guildId: "g-hit", role: "operator", characterId: "c-hit-bravo" },
    { userId: "u-hit-ap", guildId: "g-hit", role: "approver", characterId: "c-hit-charlie" },
  ];
  return {
    users,
    guilds,
    memberships,
    sessions: [],
    invites: [],
    attendance: [],
    lootRecords: [],
    powerSnapshots: [],
    characters: [
      { id: "c-alpha", guildId: "g-zeus", name: "synthetic-alpha" },
      { id: "c-bravo", guildId: "g-zeus", name: "synthetic-bravo" },
      { id: "c-charlie", guildId: "g-zeus", name: "synthetic-charlie" },
      { id: "c-lords-alpha", guildId: "g-lords", name: "synthetic-lords-alpha" },
      { id: "c-lords-bravo", guildId: "g-lords", name: "synthetic-lords-bravo" },
      { id: "c-lords-charlie", guildId: "g-lords", name: "synthetic-lords-charlie" },
      { id: "c-hit-alpha", guildId: "g-hit", name: "synthetic-hit-alpha" },
      { id: "c-hit-bravo", guildId: "g-hit", name: "synthetic-hit-bravo" },
      { id: "c-hit-charlie", guildId: "g-hit", name: "synthetic-hit-charlie" },
      { id: "c-show-alpha", guildId: SHOWCASE_GUILD, name: "synthetic-show-alpha" },
      { id: "c-show-bravo", guildId: SHOWCASE_GUILD, name: "synthetic-show-bravo" },
    ],
    usageLogs: USAGE_FIXTURE.map((row, index) => ({ id: index + 1, ...clone(row) })),
    policies: {
      "g-zeus": { splitMethod: "equal_split", params: { w_participation: 0.5, w_power: 0.5 } },
      "g-lords": { splitMethod: "equal_split", params: {} },
      "g-hit": { splitMethod: "equal_split", params: {} },
      [DEMO]: { splitMethod: "equal_split", params: { w_participation: 0.5, w_power: 0.5 } },
      [SHOWCASE_GUILD]: { splitMethod: "equal_split", params: {} },
    },
    powers: {
      "c-alpha": 100,
      "c-bravo": 200,
      "c-charlie": 300,
    },
    version: 1,
    runs: [
      {
        id: "run-seed-draft",
        guildId: "g-zeus",
        event: "침공",
        status: "draft",
        method: "equal_split",
        budget: 100,
        remainder: 0,
        createdBy: ACTOR.operator,
        author_name: "synthetic-bravo",
        approvedBy: null,
        postedIdemKey: null,
        ledgerCount: 0,
        lines: [
          { characterId: "c-bravo", amount: 50, kind: "credit" },
          { characterId: "c-charlie", amount: 50, kind: "credit" },
          { characterId: null, amount: 0, kind: "remainder" },
        ],
      },
    ],
    ledger: [],
  };
}

function fixtureError(code) {
  const err = new Error(code);
  err.code = code;
  return err;
}

// The same split functions the draft path has always used; roster edits reuse them.
function computeSplit(state, guildId, method, budget, ids, splitPcts) {
  if (method === "combat_power") {
    return splitByPower(
      budget,
      ids.map((id) => state.powers[id]),
    );
  }
  if (method === "custom") return splitCustomPct(budget, parsePcts(splitPcts));
  if (method === "sheet_formula") {
    const params = state.policies[guildId]?.params || { w_participation: 0.5, w_power: 0.5 };
    return splitSheetFormula(
      budget,
      params,
      ids.map((id) => ({
        character_id: id,
        participation: 1,
        power: state.powers[id] ?? 0,
      })),
    );
  }
  return splitEqual(budget, ids.length);
}

function calcResult(budget, ids, calcLines) {
  const shares = ids.map((id) => BigInt(calcLines.find((row) => row.characterId === id)?.amount || 0));
  const given = shares.reduce((sum, value) => sum + value, 0n);
  return { shares, remainder: budget - given };
}

// Recalculates a calc draft for a new roster (the same member marks as recordAttendance). Order: put the first
// record back, write the new one. If the new one cannot be written, the first one is written again and the
// roster change is refused, so the sheet and the draft still agree.
async function recalcCalcDraft(state, guildId, old, ids, actorId) {
  if (!engineOn()) throw Object.assign(fixtureError("calc_unresolved"), { unresolved: ["calc_off"] });
  const roster = state.characters.filter((row) => row.guildId === guildId).map((row) => ({ id: row.id, name: row.name }));
  const layout = await readRecordLayout(guildId);
  if (layout.status !== "ok") throw Object.assign(fixtureError("calc_unresolved"), { unresolved: [layout.status] });
  const built = buildEngineRecord({ layout, groupId: old.calcRecord?.group || null, members: roster, presentIds: ids, saleMinor: old.budget });
  if (!built.ok) throw Object.assign(fixtureError("calc_unresolved"), { unresolved: built.unresolved });
  const back = await callRecordRestore({ guild: guildId, restore: old.calcRestore, actor: actorId });
  if (!back.ok) throw Object.assign(fixtureError("calc_unresolved"), { unresolved: [back.reason || "restore_failed"] });
  const out = await callRecordCalc({ guild: guildId, record: built.record, roster, actor: actorId });
  if (out.status !== "ok") {
    if (old.calcRecord) await callRecordCalc({ guild: guildId, record: old.calcRecord, roster, actor: actorId });
    throw Object.assign(fixtureError("calc_unresolved"), { unresolved: out.unresolved || [out.status] });
  }
  const lines = out.lines
    .map((line) => ({ characterId: roster.find((row) => row.name === line.name)?.id, amount: Number(line.amount) }))
    .filter((row) => row.characterId);
  return { lines: floorLines(lines), restore: out.restore, record: built.record };
}

function draftRun(state, { guildId, eventId, boss, kind, method, budget, ids, actorId, splitPcts, calcLines, fixed }) {
  // calcLines (B1b): the amounts the sheet calc gave for these members; the split rules are not used.
  // What the calc does not hand out is the guild's remainder (the budget minus the shares).
  // fixed (043): shares already computed (the 참여·전투력 비율 split).
  const result = fixed
    ? fixed
    : calcLines
      ? calcResult(budget, ids, calcLines)
      : computeSplit(state, guildId, method, budget, ids, splitPcts);
  return {
    id: randomUUID(),
    guildId,
    eventId,
    event: boss || "침공",
    contentKind: kind,
    status: "draft",
    method,
    budget: Number(budget),
    remainder: Number(result.remainder),
    createdBy: actorId,
    approvedBy: null,
    postedIdemKey: null,
    ledgerCount: 0,
    lines: [
      ...ids.map((id, index) => ({
        characterId: id,
        amount: Number(result.shares[index]),
        kind: "credit",
      })),
      { characterId: null, amount: Number(result.remainder), kind: "remainder" },
    ],
  };
}

// 043 mirror (create_ratio_draft): a 참여·전투력 비율 draft from the approved template weights, recording the version.
// A present member without combat power makes no draft (never 0): the terms wait on the event, the answer names who.
function fixtureWeights(state, guildId) {
  const approved = (state.ratioVersions || []).find((row) => row.guildId === guildId && row.status === "approved") || null;
  return approvedWeights({ approved });
}

function ratioDraft(state, { guildId, eventId, boss, kind, budget, ids, actorId }) {
  const weights = fixtureWeights(state, guildId);
  if (!weights) throw fixtureError("not_template_weights");
  const powers = ids.map((id) => state.powers[id]);
  const missing = weights.power > 0 ? ids.filter((id, index) => !(Number(powers[index]) > 0)) : [];
  if (missing.length) {
    const event = state.attendance.find((row) => row.id === eventId);
    if (event) event.rewardTerms = { method: RATIO_METHOD, budget_minor: Number(budget) };
    return {
      status: "unresolved",
      reason: "missing_power",
      ratioVersion: weights.version,
      missing: missing.map((id) => state.characters.find((row) => row.id === id)?.name || "이름 없는 캐릭터"),
    };
  }
  const result = splitWeightedPools(budget, weights.participation, weights.power, powers);
  const run = draftRun(state, { guildId, eventId, boss, kind, method: "sheet_formula", budget, ids, actorId, calcLines: null, fixed: result });
  run.params = {
    source: "ratio",
    ratio_version: weights.version,
    w_participation_pct: weights.participation,
    w_power_pct: weights.power,
  };
  return { status: "ok", run, ratioVersion: weights.version };
}

function fixtureBasis(run) {
  const params = run.params || {};
  return {
    run_id: String(run.id),
    method: run.method,
    source: params.source || (run.calcRecord ? "calc" : null),
    ratio_version: params.ratio_version ?? null,
    w_participation_pct: params.w_participation_pct ?? null,
    w_power_pct: params.w_power_pct ?? null,
  };
}

// Runs without an event (the legacy seed draft) predate roster states and stay approvable.
function runRosterStatus(state, run) {
  if (!run?.eventId) return "confirmed";
  const event = (state.attendance || []).find((row) => row.id === run.eventId);
  return event?.rosterStatus || "confirmed";
}

export function createFixtureStore() {
  const state = seedState();
  // GUILDOPS_FACE_SYNTH_JOB=2 (screens of the six small UI items): the sheet's 장비 점수 as the power, with the full
  // timestamp the real SQL returns. Synthetic values only.
  if (process.env.GUILDOPS_FACE_SYNTH_JOB === "2") {
    ["c-alpha", "c-bravo", "c-charlie"].forEach((characterId, index) => {
      state.powerSnapshots.push({
        id: index + 1, guildId: "g-zeus", characterId, value: (index + 1) * 1000, source: "sheet", confirmedBy: null,
        measuredAt: "2026-11-30T09:45:26.666563+00:00", sheetTab: "길드원", sheetCell: `C${index + 2}`, sheetColumn: "장비 점수",
      });
      state.powers[characterId] = (index + 1) * 1000;
    });
  }
  let inviteSeq = 1;
  function bump() {
    state.version = (Number(state.version) || 1) + 1;
  }
  // 059: a character's owner is the membership that carries it (the fixture's owner_user_id).
  function ownerOf(guildId, characterId) {
    return state.memberships.find((row) => row.guildId === guildId && row.characterId === characterId)?.userId || null;
  }
  function audit(guildId, actorId, action, target, detail) {
    state.auditEvents = state.auditEvents || [];
    state.auditEvents.push({ guildId, actorId, action, target, detail, createdAt: new Date().toISOString() });
  }

  const store = {
    name: "fixture",
    state,
    async listGuildsForUser(userId) {
      const mine = new Set(
        state.memberships.filter((row) => row.userId === userId).map((row) => row.guildId),
      );
      return state.guilds.filter((guild) => guild.isDemo || mine.has(guild.id)).map((guild) => ({ ...guild }));
    },
    async getGuild(guildId) {
      const guild = state.guilds.find((row) => row.id === guildId);
      return guild ? { ...guild } : null;
    },
    async getHome(guildId, _characterId, period) {
      return modelFor(guildId, period);
    },
    async getGuildArea(guildId, _tab, period) {
      return modelFor(guildId, period);
    },
    async getBankArea(guildId, _tab, period) {
      return modelFor(guildId, period);
    },
    async getMemoArea(guildId) {
      return modelFor(guildId, "7d");
    },
    async listRoster(guildId) {
      return state.characters
        .filter((row) => row.guildId === guildId)
        .map((row) => ({ id: row.id, name: row.name }));
    },
    async listCombatPowerSnapshots(guildId, characterId) {
      return state.powerSnapshots
        .filter((row) => row.guildId === guildId && (!characterId || row.characterId === characterId))
        .map((row) => ({ ...row }));
    },
    // 050 shape: the newest confirmed sheet's power-column status. The fixture has no upload job; a test (or a local
    // screenshot run with GUILDOPS_FACE_SYNTH_POWER=none, fixture backend only) sets it.
    async sheetPowerStatus({ guildId, userId }) {
      if (!userId || !state.memberships.some((row) => row.guildId === guildId && row.userId === userId)) return null;
      const forced = process.env.GUILDOPS_FACE_SYNTH_POWER;
      const status = state.sheetPower?.[guildId] ?? (["none", "ambiguous", "empty", "found"].includes(forced) ? forced : null);
      return status ? { status, confirmed_at: null } : null;
    },
    setSheetPowerStatus(guildId, status) {
      state.sheetPower = { ...(state.sheetPower || {}), [guildId]: status };
    },
    // 046 shape: the newest snapshot per character (fixture seeds without one keep the value and no source).
    async rosterPower({ guildId }) {
      const characters = state.characters
        .filter((row) => row.guildId === guildId)
        .map((row) => {
          const snap = state.powerSnapshots.filter((s) => s.guildId === guildId && s.characterId === row.id).at(-1);
          return {
            character_id: row.id,
            value: snap ? Number(snap.value) : state.powers[row.id] ?? null,
            source: snap?.source || null,
            measured_at: snap?.measuredAt || null,
            sheet_tab: snap?.sheetTab || null,
            sheet_cell: snap?.sheetCell || null,
            sheet_column: snap?.sheetColumn || null,
            job_id: null,
            gap: null,
          };
        });
      return { characters, unmatched: [] };
    },
    async insertCombatPowerSnapshot({ guildId, characterId, value, source, confirmedBy, measuredAt }) {
      const character = state.characters.find((row) => row.id === characterId && row.guildId === guildId);
      if (!character) return { ok: false, reason: "unknown_character" };
      const row = {
        id: state.powerSnapshots.length + 1,
        guildId,
        characterId,
        value: Number(value),
        source: source || "screenshot_read",
        confirmedBy,
        measuredAt: measuredAt || new Date().toISOString(),
      };
      state.powerSnapshots.push(row);
      state.powers[characterId] = Number(value);
      bump();
      return { ok: true, ...row };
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
      const ids = Array.isArray(participants) ? participants.slice() : [];
      // 043: 참여·전투력 비율 exists only while approved weights exist; refused before anything is written.
      const rosterOnlyEarly = !(groupId && !rosterOnly) && isRosterOnly({ rosterOnly, loot, saleMinor });
      if (splitMethod === RATIO_METHOD && !rosterOnlyEarly && !fixtureWeights(state, guildId)) throw fixtureError("not_template_weights");
      const eventId = randomUUID();
      state.attendance.push({
        id: eventId,
        guildId,
        actorId,
        boss: boss || "",
        contentKind: kind,
        participants: ids,
        saleMinor: saleMinor || "",
        rosterStatus: "draft",
        at: new Date().toISOString(),
      });
      const recordedLoot = [];
      for (const item of loot || []) {
        const recorded = {
          id: nextLootId(state),
          guildId,
          eventId,
          itemName: item.itemName || "",
          grade: item.grade || null,
          category: item.category || null,
          quantity: item.quantity == null ? 1 : item.quantity,
          saleMinor: item.saleMinor || "",
          characterId: item.characterId || null,
          status: item.status || (item.grade ? "recorded" : "unresolved"),
          source: "screenshot_read",
        };
        state.lootRecords.push(recorded);
        state.loot = state.loot || [];
        state.loot.push({
          id: recorded.id,
          guildId,
          eventId,
          itemName: recorded.itemName,
          grade: recorded.grade,
          category: recorded.category,
          quantity: recorded.quantity,
          saleMinor: recorded.saleMinor,
          status: recorded.status,
        });
        recordedLoot.push(recorded);
      }
      const onlyRoster = !(groupId && !rosterOnly) && isRosterOnly({ rosterOnly, loot, saleMinor });
      if (!ids.length) {
        // 040: no one checked. A roster-only record says so; a reward's terms wait on the event (equal/power) and
        // the first roster save makes the draft; custom/sheet formula make nothing (lib/reward-terms.js).
        const pending = rewardWithoutRoster({
          participants: ids,
          onlyRoster,
          splitMethod: splitMethod || state.policies[guildId]?.splitMethod,
          saleMinor,
        });
        const event = state.attendance.find((row) => row.id === eventId);
        if (pending.terms) event.rewardTerms = pending.terms;
        bump();
        return { ok: true, eventId, loot: recordedLoot, rosterOnly: onlyRoster, ...pending.result };
      }
      if (onlyRoster) {
        bump();
        return { ok: true, eventId, loot: recordedLoot, rosterOnly: true };
      }
      const method = splitMethod || state.policies[guildId]?.splitMethod || "equal_split";
      const budget = BigInt(String(saleMinor || "0") || "0");
      if (method === RATIO_METHOD) {
        const made = ratioDraft(state, { guildId, eventId, boss, kind, budget, ids, actorId });
        bump();
        if (made.status !== "ok") return { ok: true, eventId, loot: recordedLoot, ratioUnresolved: made };
        state.runs.push(made.run);
        return { ok: true, runId: made.run.id, eventId, loot: recordedLoot, ratioVersion: made.ratioVersion };
      }
      // The sheet formula goes through the record engine (work server). Without it there is no draft.
      let calcLines = null;
      let calcRestore = null;
      let calcRecordSaved = null;
      let calcBudget = null;
      if (method === "sheet_formula") {
        if (!engineOn()) {
          bump();
          return { ok: true, eventId, loot: recordedLoot, calcUnresolved: ["engine_off"] };
        }
        const roster = state.characters.filter((row) => row.guildId === guildId).map((row) => ({ id: row.id, name: row.name }));
        const layout = await readRecordLayout(guildId);
        if (layout.status !== "ok") {
          bump();
          return { ok: true, eventId, loot: recordedLoot, calcUnresolved: [layout.status] };
        }
        const built = buildEngineRecord({ layout, groupId, members: roster, presentIds: ids, saleMinor, values });
        if (!built.ok) {
          bump();
          return { ok: true, eventId, loot: recordedLoot, calcUnresolved: built.unresolved };
        }
        const out = await callRecordCalc({ guild: guildId, record: built.record, roster, actor: actorId });
        if (out.status !== "ok") {
          bump();
          return { ok: true, eventId, loot: recordedLoot, calcUnresolved: out.unresolved || [out.status] };
        }
        calcRestore = out.restore;
        calcRecordSaved = built.record;
        // A derived group's budget is the sale total; a fixed row group has none, so its budget is what the lines give.
        const rawLines = out.lines
          .map((line) => ({ characterId: roster.find((row) => row.name === line.name)?.id, amount: Number(line.amount) }))
          .filter((row) => row.characterId);
        const rawBudget = built.group.acceptsTotal
          ? Number(built.record.total)
          : built.group.shape === "rate_rows"
            ? rawLines.reduce((sum, row) => sum + row.amount, 0)
            : Number(budget);
        // D105 (same as the Postgres path): a budget that is not whole is refused; each line is floored to a whole
        // unit of game currency and the rest is the guild remainder (draftRun: budget − lines).
        const whole = wholeBudget(rawBudget);
        if (whole === null) {
          bump();
          return { ok: true, eventId, loot: recordedLoot, calcUnresolved: ["amount_not_whole"] };
        }
        if (built.group.acceptsTotal || built.group.shape === "rate_rows") calcBudget = BigInt(whole);
        calcLines = floorLines(rawLines);
      }
      const run = draftRun(state, {
        guildId,
        eventId,
        boss,
        kind,
        method: calcLines ? "sheet_formula" : method,
        budget: calcBudget ?? budget,
        ids,
        actorId,
        splitPcts,
        calcLines,
      });
      if (calcRestore) {
        run.calcRestore = calcRestore;
        run.calcRecord = calcRecordSaved;
      }
      state.runs.push(run);
      bump();
      return { ok: true, runId: run.id, eventId, loot: recordedLoot };
    },
    async getFaceState({ guildId, userId, role }) {
      const policy = state.policies[guildId] || { splitMethod: "equal_split", params: {} };
      const pending = state.runs.filter((row) => row.guildId === guildId && row.status !== "posted" && row.status !== "rejected");
      const latest = [...state.runs].reverse().find((row) => row.guildId === guildId && row.status !== "posted" && row.status !== "rejected");
      const staff = role === "operator" || role === "approver";
      const guild = state.guilds.find((row) => row.id === guildId);
      return {
        splitMethod: policy.splitMethod,
        splitPreview:
          staff && latest
            ? {
                runId: latest.id,
                status: latest.status,
                method: latest.method,
                remainder: latest.remainder,
                lines: latest.lines,
                basis: fixtureBasis(latest),
                label: "계산됨 · 승인 전",
              }
            : null,
        pendingRuns: staff ? pending : [],
        userId: userId || "",
        game: guild?.game || "zeus",
        roster: state.characters
          .filter((row) => row.guildId === guildId)
          .map((row) => ({ id: row.id, name: row.name })),
        powerSnapshots: state.powerSnapshots
          .filter((row) => row.guildId === guildId)
          .map((row) => ({ ...row })),
        powers: { ...state.powers },
      };
    },
    // 043: which method and ratio version made each run (members: posted runs only, like the SQL).
    async runBases({ guildId, userId, runIds }) {
      const role = state.memberships.find((row) => row.guildId === guildId && row.userId === userId)?.role;
      if (!role) return [];
      const staff = role === "operator" || role === "approver";
      const wanted = new Set((runIds || []).map(String));
      return state.runs
        .filter((row) => row.guildId === guildId && wanted.has(String(row.id)) && (staff || row.status === "posted"))
        .map(fixtureBasis);
    },
    async runLinesRead({ guildId, userId, runIds }) {
      const role = state.memberships.find((row) => row.guildId === guildId && row.userId === userId)?.role;
      if (role !== "operator" && role !== "approver") return [];
      const wanted = new Set((runIds || []).map(String));
      return state.runs
        .filter((row) => row.guildId === guildId && wanted.has(String(row.id)) && (row.status === "draft" || row.status === "approved"))
        .map((row) => ({
          runId: row.id,
          lines: (row.lines || []).map((line) => ({
            characterId: line.characterId ?? null,
            amount: line.amount,
            kind: line.kind,
          })),
        }));
    },
    async rejectDraft({ guildId, actorId, runId, reason }) {
      const run = state.runs.find((row) => row.id === runId && row.guildId === guildId);
      if (!run || run.status !== "draft") throw fixtureError("run_missing");
      if (run.createdBy === actorId) throw fixtureError("same_person");
      if (!String(reason || "").trim()) throw fixtureError("reason_required");
      // Same as the SQL (032): a calc draft's record is put back first; if that cannot happen, nothing is rejected.
      let restored = false;
      if (run.calcRestore) {
        if (!engineOn()) throw Object.assign(fixtureError("calc_unresolved"), { unresolved: ["calc_off"] });
        const back = await callRecordRestore({ guild: guildId, restore: run.calcRestore, actor: actorId });
        if (!back.ok) throw Object.assign(fixtureError("calc_unresolved"), { unresolved: [back.reason || "restore_failed"] });
        restored = true;
        run.calcRestore = null;
      }
      run.status = "rejected";
      run.rejectedBy = actorId;
      run.rejectReason = String(reason).trim().slice(0, 200);
      bump();
      return { ok: true, restored };
    },
    async approveAndPost({ guildId, actorId, runId, idemKey }) {
      const run =
        state.runs.find((row) => row.id === runId) ||
        [...state.runs]
          .reverse()
          .find(
            (row) =>
              row.guildId === guildId && row.status === "draft" && runRosterStatus(state, row) === "confirmed",
          ) ||
        [...state.runs].reverse().find((row) => row.guildId === guildId && row.status === "draft");
      if (!run) {
        const err = new Error("run_missing");
        err.code = "run_missing";
        throw err;
      }
      if (run.status !== "posted" && runRosterStatus(state, run) !== "confirmed") {
        throw fixtureError("roster_not_confirmed");
      }
      if (run.createdBy === actorId) {
        const err = new Error("approver_must_differ");
        err.code = "approver_must_differ";
        throw err;
      }
      if (run.status === "draft") {
        run.status = "approved";
        run.approvedBy = actorId;
      }
      if (run.status === "posted") {
        return { ok: true, count: run.ledgerCount };
      }
      if (run.status !== "approved") {
        const err = new Error("settlement_not_approved");
        err.code = "settlement_not_approved";
        throw err;
      }
      const posted = run.lines.filter((line) => line.kind === "credit" || Number(line.amount) > 0);
      run.status = "posted";
      run.postedIdemKey = idemKey || run.id;
      run.ledgerCount = posted.length;
      for (const line of posted) {
        state.ledger.push({
          runId: run.id,
          guildId: run.guildId,
          characterId: line.characterId,
          amount: line.amount,
          kind: line.kind,
        });
      }
      bump();
      return { ok: true, count: run.ledgerCount };
    },
    async setRoster({ guildId, actorId, eventId, characterIds }) {
      const event = state.attendance.find((row) => row.id === eventId && row.guildId === guildId);
      if (!event) throw fixtureError("event_missing");
      if (event.rosterStatus === "confirmed") throw fixtureError("roster_confirmed");
      const ids = [...new Set((characterIds || []).map(String).filter(Boolean))];
      if (!ids.length) throw fixtureError("participants_required");
      const known = new Set(state.characters.filter((row) => row.guildId === guildId).map((row) => row.id));
      if (ids.some((id) => !known.has(id))) throw fixtureError("unknown_character");
      const runs = state.runs.filter((row) => row.eventId === eventId);
      if (runs.some((row) => row.status !== "draft")) throw fixtureError("settlement_not_draft");
      // A calc draft is recalculated first (B1b). If the engine cannot take the new roster, nothing is changed.
      const calcOld = runs.find((row) => row.calcRecord);
      const calc = calcOld ? await recalcCalcDraft(state, guildId, calcOld, ids, actorId) : null;
      event.participants = ids;
      state.runs = state.runs.filter((row) => !(row.eventId === eventId && row.status === "draft"));
      let droppedCustom = false;
      let ratioUnresolved = null;
      let ratioMade = 0;
      const remakeRatio = (budget) => {
        const made = ratioDraft(state, { guildId, eventId, boss: event.boss, kind: event.contentKind, budget: BigInt(budget || 0), ids, actorId });
        if (made.status === "ok") {
          state.runs.push(made.run);
          ratioMade += 1;
        } else {
          ratioUnresolved = made;
        }
      };
      // 040: a reward written before its roster (terms, no run yet) becomes its first draft now.
      const fromTerms = !runs.length && event.rewardTerms ? event.rewardTerms : null;
      if (fromTerms && fromTerms.method === RATIO_METHOD) {
        remakeRatio(fromTerms.budget_minor);
      } else if (fromTerms) {
        state.runs.push(
          draftRun(state, {
            guildId,
            eventId,
            boss: event.boss,
            kind: event.contentKind,
            method: fromTerms.method,
            budget: BigInt(fromTerms.budget_minor || 0),
            ids,
            actorId,
          }),
        );
      }
      for (const old of runs) {
        if (old.method === "custom") {
          droppedCustom = true;
          continue;
        }
        if (old.params?.source === "ratio") {
          remakeRatio(old.budget);
          continue;
        }
        if (calc && old === calcOld) {
          const run = draftRun(state, {
            guildId,
            eventId,
            boss: event.boss,
            kind: event.contentKind,
            method: "sheet_formula",
            budget: BigInt(old.budget || 0),
            ids,
            actorId,
            calcLines: calc.lines,
          });
          run.calcRestore = calc.restore;
          run.calcRecord = calc.record;
          state.runs.push(run);
          continue;
        }
        state.runs.push(
          draftRun(state, {
            guildId,
            eventId,
            boss: event.boss,
            kind: event.contentKind,
            method: old.method,
            budget: BigInt(old.budget || 0),
            ids,
            actorId,
          }),
        );
      }
      bump();
      const ratioRuns = runs.filter((row) => row.params?.source === "ratio").length + (fromTerms?.method === RATIO_METHOD ? 1 : 0);
      return {
        ok: true,
        recalculated: runs.length - (droppedCustom ? 1 : 0) + (fromTerms ? 1 : 0) - ratioRuns + ratioMade,
        droppedCustom,
        recalcCalc: Boolean(calc),
        fromTerms: Boolean(fromTerms) && !ratioUnresolved,
        ratioUnresolved,
      };
    },
    async confirmRoster({ guildId, actorId, eventId }) {
      const event = state.attendance.find((row) => row.id === eventId && row.guildId === guildId);
      if (!event || event.rosterStatus !== "draft") throw fixtureError("roster_not_draft");
      // 040: a reward still waiting for its roster (terms, no draft) cannot be locked empty.
      if (event.rewardTerms && !state.runs.some((row) => row.eventId === eventId)) throw fixtureError("reward_awaits_roster");
      event.rosterStatus = "confirmed";
      event.rosterConfirmedBy = actorId;
      event.rosterConfirmedAt = new Date().toISOString();
      bump();
      return { ok: true };
    },
    async proposeCandidate({ guildId, actorId, name, source, eventId }) {
      const clean = String(name || "").trim();
      if (clean.length < 1 || clean.length > 40) throw fixtureError("candidate_name_invalid");
      if (state.characters.some((row) => row.guildId === guildId && row.name === clean)) {
        throw fixtureError("candidate_already_member");
      }
      state.rosterCandidates = state.rosterCandidates || [];
      const pending = state.rosterCandidates.find(
        (row) => row.guildId === guildId && row.name === clean && row.status === "pending",
      );
      if (pending) return { ok: true, id: pending.id };
      const row = {
        id: state.rosterCandidates.length + 1,
        guildId,
        name: clean,
        source: source === "screenshot" ? "screenshot" : "manual",
        eventId: eventId || null,
        status: "pending",
        proposedBy: actorId,
        proposedAt: new Date().toISOString(),
      };
      state.rosterCandidates.push(row);
      bump();
      return { ok: true, id: row.id };
    },
    // 048 (fixture): pending candidates read from a sheet. The fixture has no sheet upload, so this is empty unless a
    // test puts rows with source "sheet" into state.rosterCandidates.
    async sheetCandidates({ guildId }) {
      return (state.rosterCandidates || [])
        .filter((row) => row.guildId === guildId && row.status === "pending" && row.source === "sheet")
        .map((row) => ({ candidate_id: Number(row.id), name: row.name, source: "sheet", sheet_tab: row.sheetTab || "", sheet_cell: row.sheetCell || "" }));
    },
    // 053 (fixture): excluded sheet names, one per name, not a character or pending again; newest first.
    async excludedSheetNames({ guildId }) {
      const rows = state.rosterCandidates || [];
      const open = (name) =>
        state.characters.some((item) => item.guildId === guildId && item.name === name) ||
        rows.some((item) => item.guildId === guildId && item.name === name && item.status === "pending");
      const seen = new Set();
      return rows
        .filter((row) => row.guildId === guildId && row.source === "sheet" && row.status === "rejected")
        .sort((a, b) => Number(b.id) - Number(a.id))
        .filter((row) => !seen.has(row.name) && seen.add(row.name) && !open(row.name))
        .map((row) => ({ candidate_id: Number(row.id), name: row.name, source: "sheet", sheet_tab: row.sheetTab || "", sheet_cell: row.sheetCell || "" }));
    },
    async restoreCandidate({ guildId, candidateId }) {
      const row = (state.rosterCandidates || []).find((item) => item.guildId === guildId && Number(item.id) === Number(candidateId));
      if (!row || row.source !== "sheet" || row.status !== "rejected") throw fixtureError("candidate_not_excluded");
      if (state.characters.some((item) => item.guildId === guildId && item.name === row.name)) throw fixtureError("candidate_already_member");
      if (state.rosterCandidates.some((item) => item.guildId === guildId && item.name === row.name && item.status === "pending")) {
        throw fixtureError("candidate_already_pending");
      }
      Object.assign(row, { status: "pending", decidedBy: null, decidedAt: null });
      bump();
      return { ok: true };
    },
    async approveSheetCandidates({ guildId, actorId }) {
      let approved = 0;
      let skippedMember = 0;
      for (const row of (state.rosterCandidates || []).filter((item) => item.guildId === guildId && item.status === "pending" && item.source === "sheet")) {
        if (state.characters.some((item) => item.guildId === guildId && item.name === row.name)) {
          skippedMember += 1;
          continue;
        }
        const characterId = randomUUID();
        state.characters.push({ id: characterId, guildId, name: row.name });
        Object.assign(row, { status: "approved", characterId, decidedBy: actorId, decidedAt: new Date().toISOString() });
        approved += 1;
      }
      bump();
      return { ok: true, approved, skippedMember, powerAttached: 0 };
    },
    async decideCandidate({ guildId, actorId, candidateId, approve }) {
      const row = (state.rosterCandidates || []).find(
        (item) => item.guildId === guildId && Number(item.id) === Number(candidateId),
      );
      if (!row || row.status !== "pending") throw fixtureError("candidate_not_pending");
      row.decidedBy = actorId;
      row.decidedAt = new Date().toISOString();
      if (!approve) {
        row.status = "rejected";
        bump();
        return { ok: true, characterId: null };
      }
      if (state.characters.some((item) => item.guildId === guildId && item.name === row.name)) {
        throw fixtureError("candidate_already_member");
      }
      const characterId = randomUUID();
      state.characters.push({ id: characterId, guildId, name: row.name });
      row.status = "approved";
      row.characterId = characterId;
      const event = row.eventId ? state.attendance.find((item) => item.id === row.eventId) : null;
      let added = false;
      if (event && event.rosterStatus === "draft") {
        await store.setRoster({
          guildId,
          actorId,
          eventId: event.id,
          characterIds: [...(event.participants || []), characterId],
        });
        added = true;
      }
      bump();
      return { ok: true, characterId, addedToEvent: added };
    },
    async createInvite({ guildId, createdBy, role, characterId, expiresAt }) {
      // 059: the invite's character is this guild's and has no owner yet.
      if (characterId) {
        if (!state.characters.some((item) => item.guildId === guildId && item.id === characterId)) {
          throw fixtureError("invite_character_missing");
        }
        if (ownerOf(guildId, characterId)) throw fixtureError("invite_character_taken");
      }
      const token = newToken();
      const row = {
        id: inviteSeq++,
        guildId,
        createdBy,
        codeHash: hash(token),
        role,
        characterId: characterId || null,
        expiresAt: expiresAt || new Date(Date.now() + 7 * 864e5),
        usedAt: null,
        usedBy: null,
      };
      state.invites.push(row);
      bump();
      return { token, path: `/invite/${token}`, id: row.id };
    },
    async redeemInvite(token) {
      const codeHash = hash(token);
      const invite = state.invites.find((row) => sameHash(row.codeHash, codeHash));
      if (!invite) return { ok: false, reason: "invalid" };
      if (invite.usedAt) return { ok: false, reason: "used" };
      const expires = invite.expiresAt instanceof Date ? invite.expiresAt : new Date(invite.expiresAt);
      if (expires.getTime() <= Date.now()) return { ok: false, reason: "expired" };
      const userId = randomUUID();
      state.users.push({ id: userId, displayName: "synthetic-invitee", isAdmin: false });
      state.memberships.push({
        userId,
        guildId: invite.guildId,
        role: invite.role,
        characterId: invite.characterId || null,
      });
      invite.usedAt = new Date();
      invite.usedBy = userId;
      bump();
      return { ok: true, userId, guildId: invite.guildId, role: invite.role };
    },
    async redeemInviteCreateSession({ inviteHash, sessionHash, expiresAt, ipHash }) {
      const invite = state.invites.find((row) => sameHash(row.codeHash, inviteHash));
      if (!invite) return { ok: false, reason: "invalid" };
      if (invite.usedAt) return { ok: false, reason: "used" };
      const expires = invite.expiresAt instanceof Date ? invite.expiresAt : new Date(invite.expiresAt);
      if (expires.getTime() <= Date.now()) return { ok: false, reason: "expired" };
      // 059: someone was linked to this character after the invite was made. Never take it over.
      if (invite.characterId && ownerOf(invite.guildId, invite.characterId)) return { ok: false, reason: "character_taken" };
      const userId = randomUUID();
      state.users.push({ id: userId, displayName: "synthetic-invitee", isAdmin: false });
      state.memberships.push({
        userId,
        guildId: invite.guildId,
        role: invite.role,
        characterId: invite.characterId || null,
      });
      invite.usedAt = new Date();
      invite.usedBy = userId;
      state.sessions.push({
        id: randomUUID(),
        userId,
        tokenHash: sessionHash,
        provider: "invite",
        createdAt: new Date(),
        expiresAt,
        revokedAt: null,
        ipHash: ipHash || null,
      });
      bump();
      return { ok: true, userId, guildId: invite.guildId, role: invite.role, guild_slug: invite.guildId };
    },
    // 059: the operator's lists for the invite form and 명단 › 구성원 연결 (same shape as the postgres store).
    async memberLinkRead({ guildId }) {
      const members = state.memberships.filter((row) => row.guildId === guildId);
      const nameOf = (id) => state.characters.find((item) => item.id === id)?.name || "";
      return {
        unowned: state.characters
          .filter((item) => item.guildId === guildId && !ownerOf(guildId, item.id))
          .map((item) => ({ characterId: item.id, name: item.name, power: state.powers[item.id] ?? null }))
          .sort((a, b) => a.name.localeCompare(b.name)),
        unlinked: members
          .filter((row) => !row.characterId)
          .map((row) => {
            const used = state.invites.find((item) => item.guildId === guildId && item.usedBy === row.userId);
            return { userId: row.userId, role: row.role, joinedAt: used?.usedAt ? new Date(used.usedAt).toISOString() : null };
          }),
        linked: members
          .filter((row) => row.characterId)
          .map((row) => ({ characterId: row.characterId, name: nameOf(row.characterId), userId: row.userId, role: row.role }))
          .sort((a, b) => a.name.localeCompare(b.name)),
      };
    },
    async linkMemberCharacter({ guildId, actorId, memberId, characterId }) {
      const member = state.memberships.find((row) => row.guildId === guildId && row.userId === memberId);
      if (!member) throw fixtureError("link_not_member");
      if (member.characterId) throw fixtureError("link_member_has_character");
      if (!state.characters.some((item) => item.guildId === guildId && item.id === characterId)) throw fixtureError("link_character_missing");
      if (ownerOf(guildId, characterId)) throw fixtureError("link_character_taken");
      member.characterId = characterId;
      audit(guildId, actorId, "character_linked", characterId, `member ${memberId}`);
      bump();
      return { ok: true };
    },
    async unlinkMemberCharacter({ guildId, actorId, characterId }) {
      if (!state.characters.some((item) => item.guildId === guildId && item.id === characterId)) throw fixtureError("link_character_missing");
      const member = state.memberships.find((row) => row.guildId === guildId && row.characterId === characterId);
      if (!member) throw fixtureError("link_character_unowned");
      member.characterId = null;
      audit(guildId, actorId, "character_unlinked", characterId, `member ${member.userId}`);
      bump();
      return { ok: true };
    },
    // 067 (D107): same rules as showcase_create_session — per-IP and per-day caps, at most two hours.
    async createShowcaseSession({ role, sessionHash, expiresAt, ipHash, ipDayLimit, dayLimit }) {
      const userId = SHOWCASE_USERS[role];
      if (!userId) return { ok: false, reason: "showcase_role" };
      const dayAgo = Date.now() - 864e5;
      state.showcaseAttempts = (state.showcaseAttempts || []).filter((row) => row.at > dayAgo);
      const ipCap = Math.min(Math.max(Number.isInteger(ipDayLimit) ? ipDayLimit : 20, 0), 200);
      const dayCap = Math.min(Math.max(Number.isInteger(dayLimit) ? dayLimit : 500, 0), 5000);
      if (state.showcaseAttempts.filter((row) => sameHash(row.ipHash, ipHash)).length >= ipCap) return { ok: false, reason: "rate_limited" };
      if (state.showcaseAttempts.length >= dayCap) return { ok: false, reason: "showcase_full" };
      const cap = new Date(Date.now() + 2 * 3600 * 1000);
      const expires = expiresAt instanceof Date && expiresAt < cap ? expiresAt : cap;
      state.sessions.push({ id: randomUUID(), userId, tokenHash: sessionHash, provider: "showcase", createdAt: new Date(), expiresAt: expires, revokedAt: null });
      state.showcaseAttempts.push({ ipHash, at: Date.now() });
      return { ok: true, guildId: SHOWCASE_GUILD, userId, expiresAt: expires };
    },
    async showcaseQuotaTake({ guildId, userId, kind, limit }) {
      const guild = state.guilds.find((row) => row.id === guildId);
      if (!guild?.isShowcase) return { ok: true, showcase: false };
      if (!["sheet", "chat", "screenshot"].includes(kind)) throw fixtureError("showcase_kind");
      if (!state.memberships.some((row) => row.userId === userId && row.guildId === guildId)) throw fixtureError("not_member");
      const key = `${guildId}|${new Date().toISOString().slice(0, 10)}|${kind}`;
      state.showcaseUsage = state.showcaseUsage || {};
      const used = state.showcaseUsage[key] || 0;
      const cap = Math.min(Math.max(Number(limit) || 0, 0), 1000);
      if (used >= cap) return { ok: false, showcase: true, limit: cap };
      state.showcaseUsage[key] = used + 1;
      return { ok: true, showcase: true, used: used + 1, limit: cap };
    },
    async findSession(tokenHash) {
      const row = state.sessions.find((item) => sameHash(item.tokenHash, tokenHash));
      return row ? { ...row, tokenHash: row.tokenHash } : null;
    },
    async insertSession({ userId, tokenHash, provider, expiresAt }) {
      const row = {
        id: randomUUID(),
        userId,
        tokenHash,
        provider: provider || "invite",
        createdAt: new Date(),
        expiresAt,
        revokedAt: null,
      };
      state.sessions.push(row);
      return { id: row.id };
    },
    async revokeSession(id) {
      const row = state.sessions.find((item) => item.id === id);
      if (row) row.revokedAt = new Date();
    },
    async revokeAllSessions(userId) {
      const now = new Date();
      for (const row of state.sessions) {
        if (row.userId === userId && !row.revokedAt) row.revokedAt = now;
      }
    },
    async membership(userId, guildId) {
      const row = state.memberships.find((item) => item.userId === userId && item.guildId === guildId);
      return row ? { ...row } : null;
    },
    async sessionForRole(guildId, role) {
      const map = ROLE_USERS[guildId];
      const userId = map?.[role];
      if (!userId) return null;
      return {
        id: `dev-${guildId}-${role}`,
        userId,
        provider: "invite",
        expiresAt: new Date(Date.now() + 864e5),
        revokedAt: null,
        dev: true,
      };
    },
    async sessionForAdmin() {
      return {
        id: "dev-admin",
        userId: ADMIN_USER,
        provider: "invite",
        expiresAt: new Date(Date.now() + 864e5),
        revokedAt: null,
        dev: true,
      };
    },
    async isAdmin(userId) {
      const user = state.users.find((row) => row.id === userId);
      return Boolean(user?.isAdmin);
    },
    async usageTotals({ period, groupBy } = {}) {
      return usageTotalsFromRows(state.usageLogs, { period, groupBy });
    },
    async usageRows({ period, limit } = {}) {
      return usageRowsFromRows(state.usageLogs, { period, limit }).map((row) => ({ ...row }));
    },
    async insertUsageLog(row) {
      const stored = {
        id: state.usageLogs.length + 1,
        createdAt: row.createdAt || new Date().toISOString(),
        feature: row.feature,
        backend: row.backend,
        model: row.model,
        guildId: row.guildId ?? null,
        userId: row.userId ?? null,
        inputTokens: Number(row.inputTokens) || 0,
        outputTokens: Number(row.outputTokens) || 0,
        cacheReadTokens: Number(row.cacheReadTokens) || 0,
        cacheWriteTokens: Number(row.cacheWriteTokens) || 0,
        costUsd: row.costUsd ?? null,
        latencyMs: row.latencyMs ?? null,
        ok: Boolean(row.ok),
        errorKind: row.errorKind ?? null,
      };
      state.usageLogs.push(stored);
      return { ...stored };
    },
    dump() {
      return {
        users: clone(state.users),
        guilds: clone(state.guilds),
        memberships: clone(state.memberships),
        sessions: state.sessions.map((row) => ({
          id: row.id,
          userId: row.userId,
          tokenHash: Buffer.from(row.tokenHash),
          provider: row.provider,
          expiresAt: row.expiresAt,
          revokedAt: row.revokedAt,
        })),
        invites: state.invites.map((row) => ({
          id: row.id,
          guildId: row.guildId,
          createdBy: row.createdBy,
          codeHash: Buffer.from(row.codeHash),
          role: row.role,
          characterId: row.characterId,
          expiresAt: row.expiresAt,
          usedAt: row.usedAt,
          usedBy: row.usedBy,
        })),
        attendance: clone(state.attendance),
        lootRecords: clone(state.lootRecords),
        powerSnapshots: clone(state.powerSnapshots),
        characters: clone(state.characters),
        powers: clone(state.powers),
        usageLogs: clone(state.usageLogs),
        runs: clone(state.runs),
        ledger: clone(state.ledger),
      };
    },
    ...intakeFixtureMethods(state),
    ...bidsFixtureMethods(state),
    ...bankFixtureMethods(state, bump),
    ...imagesFixtureMethods(state),
    ...ratioFixtureMethods(state, bump),
    ...onceFixtureMethods(state),
  };
  // Dev and capture only: one synthetic read photo the operator can attach to an open auction (a-open).
  // Screens after a confirmed upload (QA 2026-12-01): a synthetic binding for 원본 보기 and the result tables.
  if (process.env.GUILDOPS_FACE_SYNTH_BINDING === "1") {
    store.bindingScreens = async ({ guildId, userId }) => {
      const role = state.memberships.find((row) => row.guildId === guildId && row.userId === userId)?.role;
      return role ? syntheticBinding(role) : null;
    };
  }
  if (process.env.GUILDOPS_FACE_SYNTH_PHOTO === "1") {
    const now = Date.now();
    state.tempImages.push({
      id: SYNTH_PHOTO_ID,
      guildId: "g-zeus",
      uploadedBy: ACTOR.operator,
      purpose: "raid_evidence",
      mime: "image/png",
      bytes: Buffer.from(SYNTH_PHOTO_BASE64, "base64"),
      createdAt: new Date(now).toISOString(),
      expiresAt: new Date(now + 24 * 3600e3).toISOString(),
      auctionId: null,
    });
  }
  return store;
}

let singleton = null;

export function getFixtureStore() {
  if (!singleton) singleton = createFixtureStore();
  return singleton;
}

export function resetFixtureStore() {
  singleton = createFixtureStore();
  return singleton;
}
