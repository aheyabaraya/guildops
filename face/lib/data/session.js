import { createHash, randomBytes } from "node:crypto";

export const COOKIE = "go_session";
export const SESSION_MAX_AGE = 30 * 86400;

export function hash(token) {
  return createHash("sha256").update(String(token || ""), "utf8").digest();
}

export function newToken() {
  return randomBytes(32).toString("base64url");
}

export function backendName() {
  if (process.env.GUILDOPS_FACE_BACKEND === "fixture") return "fixture";
  if (process.env.GUILDOPS_DATABASE_URL && process.env.GUILDOPS_FACE_BACKEND !== "fixture") {
    return "postgres";
  }
  return "fixture";
}

export function allowDevRoleOverride() {
  if (backendName() !== "fixture") return false;
  if (process.env.GUILDOPS_FACE_DEV_ROLE === "0") return false;
  if (process.env.NODE_ENV === "production" && process.env.GUILDOPS_FACE_DEV_ROLE !== "1") {
    return false;
  }
  return true;
}

export function sessionCookieOptions() {
  return {
    httpOnly: true,
    secure: process.env.NODE_ENV === "production" && process.env.GUILDOPS_FACE_DEV_ROLE !== "1",
    sameSite: "lax",
    path: "/",
    maxAge: SESSION_MAX_AGE,
  };
}

export async function createSession(store, userId, provider = "invite") {
  const token = newToken();
  await store.insertSession({
    userId,
    tokenHash: hash(token),
    provider,
    expiresAt: new Date(Date.now() + SESSION_MAX_AGE * 1000),
  });
  return token;
}

export async function readSession(store, cookieValue) {
  if (!cookieValue) return null;
  const row = await store.findSession(hash(cookieValue));
  if (!row) return null;
  if (row.revokedAt) return null;
  const expires = row.expiresAt instanceof Date ? row.expiresAt : new Date(row.expiresAt);
  if (Number.isNaN(expires.getTime()) || expires.getTime() <= Date.now()) return null;
  return row;
}

export async function revokeSession(store, session) {
  if (!session?.id) return;
  await store.revokeSession(session.id);
}

export async function requireGuildRole(store, session, guildId, roles) {
  if (!session) return { ok: false, status: 401 };
  const membership = await store.membership(session.userId, guildId);
  if (!membership || !roles.includes(membership.role)) {
    return { ok: false, status: 403 };
  }
  return { ok: true, role: membership.role, characterId: membership.characterId || null };
}

export async function requireAdmin(store, session) {
  if (!session) return { ok: false, status: 404 };
  if (!(await store.isAdmin(session.userId))) {
    return { ok: false, status: 404 };
  }
  return { ok: true };
}
