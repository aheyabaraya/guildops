import { invalidateGuild } from "../../../../lib/cache";
import { badRequestResponse, cookieValue, deniedResponse, gateWrite, redirectFace, refusalResponse, unauthorizedResponse } from "../../../../lib/http";
import { backendName } from "../../../../lib/data/session.js";
import { handleRatioPost, ratioState } from "../../../../lib/ratio/handle.js";
import { resolveGuildAccess } from "../../../../lib/data/access";

// 분배 비율 (B ratio). The operator reviews the ratios and applies them in one press (D95: no second approver for
// ratios); a sheet draft records only after the work server applied it. Approvers and members never write here.
// The rules are in lib/ratio/handle.js (tested) and the store (SQL 041). Amounts never travel in this request.
const BACK = (guild) => `/g/${guild}?area=guild&tab=ratio`;

// GET ?view=state: the apply button reads the draft state again (QA 2026-12-01 #4). Staff only, no amounts.
export async function GET(request, context) {
  const { guild } = await context.params;
  const url = new URL(request.url);
  const access = await resolveGuildAccess({ guildId: guild, roleHint: url.searchParams.get("role") || "", cookieValue: cookieValue(request) });
  if (!access.ok) return access.status === 401 ? unauthorizedResponse() : deniedResponse();
  if (access.role !== "operator" && access.role !== "approver") return deniedResponse();
  const userId = access.session?.userId || "";
  const state = userId ? await ratioState({ store: access.store, guild, userId }) : { ok: true, draft: null, approved_version: null };
  return new Response(JSON.stringify(state), { headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" } });
}

export async function POST(request, context) {
  const { guild } = await context.params;
  const gated = await gateWrite(request, guild, ["operator", "approver"]);
  if (gated.error) return gated.error;
  const { access, fields } = gated;
  const out = await handleRatioPost({
    store: access.store,
    guild,
    role: access.role,
    actorId: access.session?.userId,
    form: fields.form,
    backend: backendName(),
  });
  if (!out.ok) {
    if (out.kind === "denied") return deniedResponse();
    if (out.kind === "refusal") return refusalResponse(out.status, out.message, BACK(guild));
    return badRequestResponse(out.message, BACK(guild));
  }
  await invalidateGuild(guild);
  // G2: say what happened (the form's own action), so the press has a visible result.
  const done = { propose: "ratio-drafted", apply: "ratio-applied", approve: "ratio-applied" }[String(fields.form?.get?.("action") || "")] || "ok";
  return redirectFace(request, guild, { role: access.role, area: "guild", tab: "ratio", notice: done });
}
