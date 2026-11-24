import { randomUUID } from "node:crypto";

import { ACTOR, MEMBER, ZEUS } from "../fixture.js";
import { fixtureModel } from "../model.js";
import { hash, newToken } from "./session.js";

export const DEMO = "g-demo";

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

function sameHash(left, right) {
  if (!left || !right) return false;
  const a = Buffer.isBuffer(left) ? left : Buffer.from(left);
  const b = Buffer.isBuffer(right) ? right : Buffer.from(right);
  if (a.length !== b.length) return false;
  return Buffer.compare(a, b) === 0;
}

function modelFor(guildId, period) {
  if (guildId !== ZEUS && guildId !== DEMO) return null;
  return fixtureModel({ period: period || "7d", sort: "", area: "home", tab: "" });
}

function seedState() {
  const users = [
    { id: ACTOR.member, displayName: MEMBER.name },
    { id: ACTOR.operator, displayName: "synthetic-operator" },
    { id: ACTOR.approver, displayName: "synthetic-approver" },
    { id: "u-lords-mem", displayName: "synthetic-lords-member" },
    { id: "u-lords-op", displayName: "synthetic-lords-operator" },
    { id: "u-lords-ap", displayName: "synthetic-lords-approver" },
    { id: "u-hit-mem", displayName: "synthetic-hit-member" },
    { id: "u-hit-op", displayName: "synthetic-hit-operator" },
    { id: "u-hit-ap", displayName: "synthetic-hit-approver" },
  ];
  const guilds = [
    { id: "g-zeus", label: "제우스", isDemo: false, game: "zeus" },
    { id: "g-lords", label: "로드나인", isDemo: false, game: "lordsnine" },
    { id: "g-hit", label: "히트2", isDemo: false, game: "hit2" },
    { id: DEMO, label: "데모", isDemo: true, game: "zeus" },
  ];
  const memberships = [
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
  };
}

export function createFixtureStore() {
  const state = seedState();
  let inviteSeq = 1;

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
    async recordAttendance({ guildId, actorId, boss, participants, saleMinor }) {
      state.attendance.push({
        id: randomUUID(),
        guildId,
        actorId,
        boss: boss || "",
        participants: Array.isArray(participants) ? participants.slice() : [],
        saleMinor: saleMinor || "",
        at: new Date().toISOString(),
      });
      return { ok: true };
    },
    async createInvite({ guildId, createdBy, role, characterId, expiresAt }) {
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
      state.users.push({ id: userId, displayName: "synthetic-invitee" });
      state.memberships.push({
        userId,
        guildId: invite.guildId,
        role: invite.role,
        characterId: invite.characterId || null,
      });
      invite.usedAt = new Date();
      invite.usedBy = userId;
      return { ok: true, userId, guildId: invite.guildId, role: invite.role };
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
      };
    },
  };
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
