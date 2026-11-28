import { invalidateGuild } from "../../../../lib/cache";
import { bankErrorCode, bankNotice, isDenied } from "../../../../lib/bank-routes";
import { badRequestResponse, deniedResponse, gateWrite, redirectFace } from "../../../../lib/http";

// 아이템 전달 (F3). done/undo: operator after handing the item over in game.
// confirm: a different approver. No ledger change.
const ROLES = { done: ["operator"], undo: ["operator"], confirm: ["approver"] };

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
  const store = access.store;
  const actorId = access.session?.userId;
  const target = action === "confirm" ? { area: "approve" } : { area: "tasks", tab: "deliveries" };
  const back = (notice) => redirectFace(request, guild, { role: access.role, period: fields.period, notice, ...target });
  try {
    if (action === "done") {
      if (!fields.auction_id) return badRequestResponse("경매를 골라 주세요.", `/g/${guild}?area=tasks`);
      await store.markItemDelivered({ guildId: guild, actorId, auctionId: fields.auction_id });
    } else {
      if (!/^\d+$/.test(String(fields.item_id || ""))) return badRequestResponse("전달 줄을 골라 주세요.", `/g/${guild}?area=tasks`);
      const deliveryId = Number(fields.item_id);
      if (action === "undo") await store.undoItemDelivered({ guildId: guild, actorId, deliveryId });
      else await store.confirmItemDelivery({ guildId: guild, actorId, deliveryId });
    }
    await invalidateGuild(guild);
    return back({ done: "delivered", undo: "delivery-undone", confirm: "delivery-confirmed" }[action]);
  } catch (err) {
    const code = bankErrorCode(err);
    if (isDenied(code)) return deniedResponse(undefined, `/g/${guild}?area=tasks`);
    if (bankNotice(code)) return back(bankNotice(code));
    throw err;
  }
}
