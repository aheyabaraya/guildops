// D107 (min 2026-12-02): the public showcase. A visitor from the portfolio opens /try, picks 총무 / 승인자 / 구성원 and
// gets a short session for one fixed showcase user of the one synthetic guild `g-showcase` (SQL 067). No invite.
// D56: sessionless entry is for synthetic data only, so real guilds stay invite-only. The users are members of
// g-showcase only, so every other guild answers 401/403 through the usual membership check.
import {
  clientIpHash,
  hash,
  isProduction,
  newToken,
  sessionCookieName,
} from "./data/session.js";

export const SHOWCASE = "g-showcase";
export const SHOWCASE_ROLES = ["operator", "approver", "member"];
export const SHOWCASE_ROLE_LABEL = { operator: "총무", approver: "승인자", member: "구성원" };
// Short sessions: two hours at most (the SQL clamps it again).
export const SHOWCASE_SESSION_MAX_AGE = 2 * 3600;

function envInt(name, fallback, max) {
  const raw = process.env[name];
  const n = raw == null || raw === "" ? fallback : Number(raw);
  if (!Number.isInteger(n) || n < 0) return fallback;
  return Math.min(n, max);
}

// Caps (env names in the PR body). Defaults keep one public day well under a few dollars of model calls.
export function showcaseLimits() {
  return {
    sessionsPerIp: envInt("GUILDOPS_SHOWCASE_SESSIONS_PER_IP", 20, 200),
    sessionsPerDay: envInt("GUILDOPS_SHOWCASE_SESSIONS_PER_DAY", 500, 5000),
    sheet: envInt("GUILDOPS_SHOWCASE_SHEETS_PER_DAY", 5, 1000),
    chat: envInt("GUILDOPS_SHOWCASE_CHAT_PER_DAY", 40, 1000),
    screenshot: envInt("GUILDOPS_SHOWCASE_SCREENSHOTS_PER_DAY", 10, 1000),
    sheetBytes: envInt("GUILDOPS_SHOWCASE_SHEET_BYTES", 1024 * 1024, 10 * 1024 * 1024),
  };
}

export const SHOWCASE_REFUSALS = {
  rate_limited: { status: 429, message: "이 기기에서 오늘 샘플 길드를 너무 많이 열었어요. 내일 다시 열어 주세요." },
  showcase_full: { status: 429, message: "오늘 샘플 길드 입장이 다 찼어요. 내일 다시 열어 주세요." },
  showcase_off: { status: 503, message: "샘플 길드를 준비 중이에요. 잠시 뒤에 다시 열어 주세요." },
  showcase_role: { status: 400, message: "총무, 승인자, 구성원 중 하나를 골라 주세요." },
  quota: { status: 429, message: "샘플 길드에서 오늘 쓸 수 있는 AI 횟수를 다 썼어요. 이미 만든 결과는 그대로 볼 수 있어요." },
  sheet_too_big: { status: 413, message: "샘플 길드에는 1MB 이하 시트만 넣을 수 있어요. 샘플 시트를 내려받아 넣어 보세요." },
  blocked: { status: 403, message: "샘플 길드에서는 이 기능을 막아 두었어요. 실제 길드에서는 총무가 할 수 있어요." },
};

export function isShowcaseGuild(guild) {
  return Boolean(guild && (guild.isShowcase || guild.is_showcase));
}

export function isShowcaseSession(session) {
  return session?.provider === "showcase";
}

/** Cookie options of a showcase session: the regular session cookie, two hours long. */
export function showcaseCookie(token) {
  const parts = [`${sessionCookieName()}=${encodeURIComponent(token)}`, "Path=/", `Max-Age=${SHOWCASE_SESSION_MAX_AGE}`, "HttpOnly"];
  if (isProduction()) parts.push("Secure");
  parts.push("SameSite=Lax");
  return parts.join("; ");
}

/**
 * Make a session for the fixed showcase user of `role`. Returns {ok, token, guildId, expiresAt} or {ok:false, reason}.
 * The store applies the per-IP and per-day caps in one transaction.
 */
export async function createShowcaseSession(store, { role, request, now = Date.now() } = {}) {
  if (!SHOWCASE_ROLES.includes(role)) return { ok: false, reason: "showcase_role" };
  if (typeof store?.createShowcaseSession !== "function") return { ok: false, reason: "showcase_off" };
  const limits = showcaseLimits();
  const token = newToken();
  const out = await store.createShowcaseSession({
    role,
    sessionHash: hash(token),
    expiresAt: new Date(now + SHOWCASE_SESSION_MAX_AGE * 1000),
    ipHash: clientIpHash(request),
    ipDayLimit: limits.sessionsPerIp,
    dayLimit: limits.sessionsPerDay,
  });
  if (!out?.ok) return { ok: false, reason: out?.reason || "showcase_off" };
  return { ok: true, token, guildId: out.guildId || SHOWCASE, userId: out.userId, expiresAt: out.expiresAt };
}

/**
 * One model call in a showcase guild. Any other guild: always ok and nothing is counted. `kind` is sheet, chat or
 * screenshot. A store without the 067 function answers ok only for non-showcase guilds (fail closed for the showcase).
 */
export async function takeShowcaseQuota(store, { guild, guildId, userId, kind }) {
  if (!isShowcaseGuild(guild)) return { ok: true, showcase: false };
  if (typeof store?.showcaseQuotaTake !== "function") return { ok: false, showcase: true, reason: "quota" };
  const limit = showcaseLimits()[kind];
  if (!Number.isInteger(limit)) return { ok: false, showcase: true, reason: "quota" };
  const out = await store.showcaseQuotaTake({ guildId: guildId || guild.id, userId, kind, limit });
  return out?.ok ? { ok: true, showcase: true, used: out.used, limit } : { ok: false, showcase: true, reason: "quota", limit };
}

// Actions that would break the shared showcase for the next visitor (everyone with the same role shares one user).
export const SHOWCASE_BLOCKED_ACTIONS = new Set(["logout_all", "invite", "member_link", "member_unlink"]);

export function showcaseBlocks(guild, action) {
  return isShowcaseGuild(guild) && SHOWCASE_BLOCKED_ACTIONS.has(action);
}

// The showcase guild's fixed id (067). The check below runs only for these refs: 067's constraint keeps the flag on
// the slug g-showcase alone, so every other guild skips the extra reads.
export const SHOWCASE_GUILD_UUID = "bbbbbbbb-0001-4000-8000-0000000000a1";

export function maybeShowcaseRef(guildId) {
  const ref = String(guildId || "").toLowerCase();
  return ref === SHOWCASE || ref === SHOWCASE_GUILD_UUID;
}

/**
 * Before a model call: null when the call may go ahead, else a SHOWCASE_REFUSALS key ("quota", "sheet_too_big").
 * Not the showcase guild → null without reading anything. No session → null (the route's own checks answer 401).
 */
export async function showcaseModelGate(store, { guildId, session, readSessionFn, cookie, kind, size } = {}) {
  if (!maybeShowcaseRef(guildId)) return null;
  const who = session || (readSessionFn && cookie ? await readSessionFn(store, cookie) : null);
  if (!who?.userId) return null;
  const guild = typeof store?.getGuild === "function" ? await store.getGuild(guildId, who.userId) : null;
  if (!isShowcaseGuild(guild)) return null;
  if (kind === "sheet" && size != null && Number(size) > showcaseLimits().sheetBytes) return "sheet_too_big";
  const out = await takeShowcaseQuota(store, { guild, guildId, userId: who.userId, kind });
  return out.ok ? null : "quota";
}
