import { ROLES } from "../fixture.js";
import { getStore } from "./store.js";
import { allowDevRoleOverride, readSession, requireAdmin, requireGuildRole } from "./session.js";

const ALL_ROLES = ["member", "operator", "approver"];

export async function resolveGuildAccess({
  guildId,
  roleHint,
  cookieValue,
  store: givenStore,
} = {}) {
  const store = givenStore || getStore();
  let session = await readSession(store, cookieValue);
  const hint = ROLES.includes(roleHint) ? roleHint : "";
  if (!session && allowDevRoleOverride() && hint) {
    session = await store.sessionForRole(guildId, hint);
  }
  const guild = await store.getGuild(guildId, session?.userId);
  if (guild?.isDemo) {
    if (session) {
      const access = await requireGuildRole(store, session, guildId, ALL_ROLES);
      if (access.ok) {
        return {
          ok: true,
          status: 200,
          role: access.role,
          characterId: access.characterId,
          demo: true,
          readOnly: true,
          store,
          session,
          guild,
        };
      }
    }
    return {
      ok: true,
      status: 200,
      role: "member",
      characterId: null,
      demo: true,
      readOnly: true,
      store,
      session: null,
      guild,
    };
  }
  if (!session) {
    return { ok: false, status: 401, store, session: null, guild };
  }
  const access = await requireGuildRole(store, session, guildId, ALL_ROLES);
  if (!access.ok) {
    return { ok: false, status: access.status, store, session, guild };
  }
  return {
    ok: true,
    status: 200,
    role: access.role,
    characterId: access.characterId,
    demo: false,
    readOnly: false,
    store,
    session,
    guild,
  };
}

export async function resolveWriteAccess({
  guildId,
  roleHint,
  cookieValue,
  roles,
  store: givenStore,
} = {}) {
  const store = givenStore || getStore();
  let session = await readSession(store, cookieValue);
  const hint = ROLES.includes(roleHint) ? roleHint : "";
  if (!session && allowDevRoleOverride() && hint) {
    session = await store.sessionForRole(guildId, hint);
  }
  const guild = await store.getGuild(guildId, session?.userId);
  if (guild?.isDemo) {
    return { ok: false, status: 403, store, guild, session: null, demo: true };
  }
  const access = await requireGuildRole(store, session, guildId, roles);
  if (!access.ok) {
    return { ok: false, status: access.status, store, session, guild, demo: false };
  }
  return {
    ok: true,
    status: 200,
    role: access.role,
    characterId: access.characterId,
    store,
    session,
    guild,
    demo: false,
  };
}

export async function resolveAdminAccess({
  cookieValue,
  adminHint,
  roleHint,
  store: givenStore,
} = {}) {
  const store = givenStore || getStore();
  let session = await readSession(store, cookieValue);
  if (!session && allowDevRoleOverride()) {
    if (adminHint) {
      session = await store.sessionForAdmin();
    } else if (ROLES.includes(roleHint)) {
      session = await store.sessionForRole("g-zeus", roleHint);
    }
  }
  const access = await requireAdmin(store, session);
  if (!access.ok) {
    return { ok: false, status: 404, store, session };
  }
  return { ok: true, status: 200, store, session };
}
