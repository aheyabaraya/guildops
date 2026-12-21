// Shared session helpers for the role assistant. Both /g/<guild>/chat (askAssistant)
// and the operator-chat turn route (postTurn) import these so the user key, read and
// step functions are one copy.
import { createHash } from "node:crypto";

import { faceRead } from "../../lib/data/read.js";
import { assistantStep, fakeAssistant, hasJobServer } from "./job-client.js";
import { compactRead } from "./lookup.js";

export function assistantUserKey(session, role) {
  if (session?.userId) return createHash("sha256").update(String(session.userId), "utf8").digest("hex").slice(0, 32);
  return `role:${role}`;
}

export function makeAssistantRead({ cookieValue: cookie, guild, access, store, role }) {
  return async ({ area, tab, period, today }) => {
    try {
      const { payload } = await faceRead({
        cookieValue: cookie,
        guild,
        area,
        tab: tab ?? null,
        period,
        today,
        skipCache: true,
        roleHint: access.session?.dev ? access.role : "",
        store,
      });
      if (!payload?.ok) return { error: "read_failed" };
      return compactRead(payload, role);
    } catch {
      return { error: "read_failed" };
    }
  };
}

export function makeAssistantStep({ env = process.env, fetchImpl = globalThis.fetch, script, step, signal } = {}) {
  if (typeof step === "function") return step;
  if (env.GUILDOPS_CHAT_BACKEND === "fake") return fakeAssistant(script);
  return (body) => assistantStep({ env, fetchImpl, body, signal });
}

export function roleAssistantEnabled(env = process.env, deps = {}) {
  return Boolean(deps.step || env.GUILDOPS_CHAT_BACKEND === "fake" || hasJobServer(env));
}

export function makeRoleAssistant({
  role,
  env = process.env,
  fetchImpl,
  script,
  step,
  read,
  cookieValue: cookie,
  guild,
  access,
  store,
  signal,
} = {}) {
  if (!roleAssistantEnabled(env, { step })) return null;
  return {
    role,
    userKey: assistantUserKey(access?.session, role),
    read: read || makeAssistantRead({ cookieValue: cookie, guild, access, store, role }),
    step: makeAssistantStep({ env, fetchImpl, script, step, signal }),
  };
}
