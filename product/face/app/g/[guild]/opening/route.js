import { invalidateGuild } from "../../../../lib/cache";
import { bankErrorCode, bankNotice, isDenied } from "../../../../lib/bank-routes";
import { badRequestResponse, deniedResponse, gateWrite, redirectFace } from "../../../../lib/http";

// 시작 잔액 (sheet balances → ledger). approve/reject: an approver who did not propose it.
const ROLES = { approve: ["approver"], reject: ["approver"] };

export async function POST(request, context) {
  const { guild } = await context.params;
  const peek = await request.clone().formData();
  const action = String(peek.get("action") || "");
  const roles = ROLES[action];
  if (!roles) return badRequestResponse("알 수 없는 작업이에요.", `/g/${guild}?area=tasks`);
  const gated = await gateWrite(request, guild, roles);
  if (gated.error) return gated.error;
  const { access, fields } = gated;
  if (!roles.includes(access.role)) return deniedResponse(undefined, `/g/${guild}?area=tasks`);
  if (!/^\d+$/.test(String(fields.item_id || ""))) return badRequestResponse("제안을 골라 주세요.", `/g/${guild}?area=tasks`);
  const back = (notice) =>
    redirectFace(request, guild, { role: access.role, area: "approve", period: fields.period, notice });
  try {
    await access.store.decideOpeningBalances({
      guildId: guild,
      actorId: access.session?.userId,
      batchId: Number(fields.item_id),
      approve: action === "approve",
    });
    await invalidateGuild(guild);
    return back(action === "approve" ? "opening-posted" : "opening-rejected");
  } catch (err) {
    const code = bankErrorCode(err);
    if (isDenied(code)) return deniedResponse(undefined, `/g/${guild}?area=tasks`);
    if (bankNotice(code)) return back(bankNotice(code));
    throw err;
  }
}
