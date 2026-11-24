import postgres from "postgres";

import { fixtureModel } from "../model.js";
import { hash, newToken } from "./session.js";
import { emptyTotals, periodWindow, usageRowsFromRows, usageTotalsFromRows } from "./usage-query.js";

let client = null;

function getSql() {
  const url = process.env.GUILDOPS_DATABASE_URL;
  if (!url) throw new Error("database_url_missing");
  if (!client) {
    client = postgres(url, { max: 4, prepare: false });
  }
  return client;
}

async function asUser(userId, fn) {
  const sql = getSql();
  try {
    return await sql.begin(async (tx) => {
      await tx`set local role guildops_app`;
      await tx`select set_config('app.user_id', ${userId ?? ""}, true)`;
      return fn(tx);
    });
  } catch {
    throw new Error("v07_query_failed");
  }
}

function asGuild(row) {
  if (!row) return null;
  return {
    id: String(row.id),
    label: row.name,
    isDemo: Boolean(row.is_demo),
    gameId: row.game_id ? String(row.game_id) : "",
  };
}

function emptyModel(label) {
  const model = fixtureModel({ period: "7d", sort: "", area: "home", tab: "" });
  return {
    ...model,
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
    people: [],
    me: "아직 연결 전",
    gameLabel: label || "길드",
    emptyFrame: true,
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
  model.splits = lines.map((row) => ({
    event: "분배",
    date: "",
    status: "반영됨",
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

export function createPostgresStore() {
  return {
    name: "postgres",
    async listGuildsForUser(userId) {
      return asUser(userId, async (tx) => {
        const rows = await tx`
          select id, name, game_id, is_demo
          from guildops_v07.guilds
        `;
        return rows.map(asGuild);
      });
    },
    async getGuild(guildId, userId) {
      return asUser(userId || "", async (tx) => {
        const rows = await tx`
          select id, name, game_id, is_demo
          from guildops_v07.guilds
          where id = ${guildId}::uuid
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
            select id, name, game_id, is_demo
            from guildops_v07.guilds
            where id = ${guildId}::uuid
          `;
          const guild = asGuild(guildRows[0]);
          const characters = await tx`
            select id, name from guildops_v07.characters
            where guild_id = ${guildId}::uuid
          `;
          const events = await tx`
            select id, boss, happened_at from guildops_v07.events
            where guild_id = ${guildId}::uuid
            order by happened_at desc
          `;
          const lines = await tx`
            select amount_minor from guildops_v07.settlement_lines
            where guild_id = ${guildId}::uuid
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
    async recordAttendance() {
      return { ok: true };
    },
    async createInvite({ guildId, createdBy, role, characterId, expiresAt }) {
      const token = newToken();
      const codeHash = hash(token);
      const exp = expiresAt || new Date(Date.now() + 7 * 864e5);
      await asUser(createdBy, async (tx) => {
        await tx`
          select guildops_v07.insert_invite(
            ${guildId}::uuid,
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
    async redeemInvite(token) {
      const codeHash = hash(token);
      return asUser("", async (tx) => {
        const rows = await tx`
          select ok, reason, user_id, guild_id, role
          from guildops_v07.redeem_invite(${codeHash})
        `;
        const row = rows[0];
        if (!row || !row.ok) {
          return { ok: false, reason: row?.reason || "invalid" };
        }
        return {
          ok: true,
          userId: String(row.user_id),
          guildId: String(row.guild_id),
          role: row.role,
        };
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
    async insertSession({ userId, tokenHash, provider, expiresAt }) {
      return asUser(userId, async (tx) => {
        const rows = await tx`
          select id
          from guildops_v07.insert_session(
            ${userId}::uuid,
            ${tokenHash},
            ${provider || "invite"},
            ${expiresAt}
          )
        `;
        return { id: String(rows[0].id) };
      });
    },
    async revokeSession(id) {
      return asUser("", async (tx) => {
        await tx`select guildops_v07.revoke_session(${id}::uuid)`;
      });
    },
    async membership(userId, guildId) {
      return asUser(userId, async (tx) => {
        const rows = await tx`
          select m.role, c.id as character_id
          from guildops_v07.memberships m
          left join guildops_v07.characters c
            on c.owner_user_id = m.user_id and c.guild_id = m.guild_id
          where m.user_id = ${userId}::uuid and m.guild_id = ${guildId}::uuid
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
            select is_admin from guildops_v07.users where id = ${userId}::uuid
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
  };
}

let singleton = null;

export function getPostgresStore() {
  if (!singleton) singleton = createPostgresStore();
  return singleton;
}
