import postgres from "postgres";

import { fixtureModel } from "../model.js";
import { hash, newToken } from "./session.js";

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
    async getGuild(guildId) {
      const sql = getSql();
      try {
        const rows = await sql`
          select id, name, game_id, is_demo
          from guildops_v07.guilds
          where id = ${guildId}::uuid
        `;
        return asGuild(rows[0]);
      } catch {
        throw new Error("v07_query_failed");
      }
    },
    async getHome(guildId, characterId, period, userId) {
      const guild = await this.getGuild(guildId);
      try {
        return await asUser(userId || "", async (tx) => {
          void characterId;
          void period;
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
        return emptyModel(guild?.label);
      }
    },
    async getGuildArea(guildId, tab, period) {
      return this.getHome(guildId, null, period);
    },
    async getBankArea(guildId, tab, period) {
      return this.getHome(guildId, null, period);
    },
    async getMemoArea(guildId) {
      return this.getHome(guildId, null, "7d");
    },
    async recordAttendance() {
      return { ok: true };
    },
    async createInvite({ guildId, createdBy, role, characterId, expiresAt }) {
      const token = newToken();
      const codeHash = hash(token);
      const exp = expiresAt || new Date(Date.now() + 7 * 864e5);
      await asUser(createdBy, async (tx) => {
        if (characterId) {
          await tx`
            insert into guildops_v07.invites
              (guild_id, created_by, code_hash, role, expires_at, character_id)
            values
              (${guildId}::uuid, ${createdBy}::uuid, ${codeHash}, ${role}, ${exp}, ${characterId}::uuid)
          `;
        } else {
          await tx`
            insert into guildops_v07.invites
              (guild_id, created_by, code_hash, role, expires_at)
            values
              (${guildId}::uuid, ${createdBy}::uuid, ${codeHash}, ${role}, ${exp})
          `;
        }
      });
      return { token, path: `/invite/${token}` };
    },
    async redeemInvite(token) {
      const sql = getSql();
      const codeHash = hash(token);
      try {
        return await sql.begin(async (tx) => {
          const rows = await tx`
            select id, guild_id, role, expires_at, used_at, character_id
            from guildops_v07.invites
            where code_hash = ${codeHash}
            for update
          `;
          const invite = rows[0];
          if (!invite) return { ok: false, reason: "invalid" };
          if (invite.used_at) return { ok: false, reason: "used" };
          if (new Date(invite.expires_at).getTime() <= Date.now()) {
            return { ok: false, reason: "expired" };
          }
          const [user] = await tx`
            insert into guildops_v07.users (display_name)
            values ('synthetic-invitee')
            returning id
          `;
          await tx`
            insert into guildops_v07.memberships (user_id, guild_id, role)
            values (${user.id}::uuid, ${invite.guild_id}::uuid, ${invite.role})
            on conflict (user_id, guild_id) do nothing
          `;
          await tx`
            update guildops_v07.invites
            set used_at = now(), used_by = ${user.id}::uuid
            where id = ${invite.id}
          `;
          return {
            ok: true,
            userId: String(user.id),
            guildId: String(invite.guild_id),
            role: invite.role,
          };
        });
      } catch {
        throw new Error("v07_query_failed");
      }
    },
    async findSession(tokenHash) {
      const sql = getSql();
      try {
        const rows = await sql`
          select id, user_id, token_hash, provider, created_at, expires_at, revoked_at
          from guildops_v07.sessions
          where token_hash = ${tokenHash}
        `;
        const row = rows[0];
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
      } catch {
        throw new Error("v07_query_failed");
      }
    },
    async insertSession({ userId, tokenHash, provider, expiresAt }) {
      const sql = getSql();
      try {
        const rows = await sql`
          insert into guildops_v07.sessions (user_id, token_hash, provider, expires_at)
          values (${userId}::uuid, ${tokenHash}, ${provider || "invite"}, ${expiresAt})
          returning id
        `;
        return { id: String(rows[0].id) };
      } catch {
        throw new Error("v07_query_failed");
      }
    },
    async revokeSession(id) {
      const sql = getSql();
      try {
        await sql`
          update guildops_v07.sessions
          set revoked_at = now()
          where id = ${id}::uuid
        `;
      } catch {
        throw new Error("v07_query_failed");
      }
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
  };
}

let singleton = null;

export function getPostgresStore() {
  if (!singleton) singleton = createPostgresStore();
  return singleton;
}
