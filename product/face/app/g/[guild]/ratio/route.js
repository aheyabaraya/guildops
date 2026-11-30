import { invalidateGuild } from "../../../../lib/cache";
import { badRequestResponse, deniedResponse, gateWrite, redirectFace, refusalResponse } from "../../../../lib/http";
import { backendName } from "../../../../lib/data/session.js";
import { handleRatioPost } from "../../../../lib/ratio/handle.js";

// 분배 비율 (B ratio). The operator starts a draft from what the guild has (sheet or default method); a different
// approver approves; a sheet draft records only after the work server applied it. Members never write.
// The rules are in lib/ratio/handle.js (tested) and the store (SQL 041). Amounts never travel in this request.
const BACK = (guild) => `/g/${guild}?area=guild&tab=ratio`;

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
  const done = { propose: "ratio-drafted", approve: "ratio-approved" }[String(fields.form?.get?.("action") || "")] || "ok";
  return redirectFace(request, guild, { role: access.role, area: "guild", tab: "ratio", notice: done });
}
