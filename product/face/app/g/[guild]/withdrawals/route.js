import { invalidateGuild } from "../../../../lib/cache";
import { bankErrorCode, bankNotice, isDenied } from "../../../../lib/bank-routes";
import { badRequestResponse, deniedResponse, gateWrite, redirectFace } from "../../../../lib/http";

// 출금 요청 (F3, D76). request/cancel: any member for their own character.
// process/reject: operator (after paying in game). confirm: a different approver.
const ROLES = {
  request: ["member", "operator", "approver"],
  cancel: ["member", "operator", "approver"],
  process: ["operator"],
  reject: ["operator"],
  confirm: ["approver"],
};

export async function POST(request, context) {
  const { guild } = await context.params;
  const peek = await request.clone().formData();
  const action = String(peek.get("action") || "");
  const roles = ROLES[action];
  if (!roles) return badRequestResponse("알 수 없는 작업이에요.");
  const gated = await gateWrite(request, guild, roles);
  if (gated.error) return gated.error;
  const { access, fields } = gated;
  if (!roles.includes(access.role)) return deniedResponse();
  const store = access.store;
  const actorId = access.session?.userId;
  const target =
    action === "request" || action === "cancel"
      ? { area: "bank", tab: "personal" }
      : action === "confirm"
        ? { area: "approve" }
        : { area: "tasks" };
  const back = (notice) => redirectFace(request, guild, { role: access.role, period: fields.period, notice, ...target });
  try {
    if (action === "request") {
      const made = await store.requestWithdrawal({
        guildId: guild,
        actorId,
        characterId: access.characterId,
        receiveCharacterId: fields.receive_character || access.characterId,
        amountMinor: fields.amount_minor,
      });
      await invalidateGuild(guild);
      // 045: a second press within a minute gets the request already open, not a second one.
      return back(made?.duplicate ? "withdraw-repeat" : "withdraw-requested");
    }
    if (!/^\d+$/.test(String(fields.item_id || ""))) return badRequestResponse("요청을 골라 주세요.");
    const id = Number(fields.item_id);
    if (action === "cancel") await store.cancelWithdrawal({ guildId: guild, actorId, id });
    if (action === "process") await store.processWithdrawal({ guildId: guild, actorId, id });
    if (action === "reject") {
      if (!String(fields.reason || "").trim()) {
        return badRequestResponse("거절 이유를 적어 주세요.", `/g/${guild}?area=bank&tab=personal`);
      }
      await store.rejectWithdrawal({ guildId: guild, actorId, id, reason: fields.reason });
    }
    if (action === "confirm") await store.confirmWithdrawal({ guildId: guild, actorId, id });
    await invalidateGuild(guild);
    return back(
      {
        cancel: "withdraw-cancelled",
        process: "withdraw-processed",
        reject: "withdraw-rejected",
        confirm: "withdraw-confirmed",
      }[action],
    );
  } catch (err) {
    const code = bankErrorCode(err);
    if (isDenied(code)) return deniedResponse();
    if (bankNotice(code)) return back(bankNotice(code));
    throw err;
  }
}
