// Personal bank, withdrawals, item delivery, opening balances (F3, D76). Postgres store.
// Every check and every ledger row lives in product/db/v07/025_personal_bank.sql functions.

function jsonOf(value) {
  if (value == null) return null;
  return typeof value === "string" ? JSON.parse(value) : value;
}

export function bankPostgresMethods(asUser) {
  return {
    async bankPersonal(guildId, userId) {
      return asUser(userId, async (tx) => {
        const rows = await tx`select guildops_v07.bank_personal_read(${guildId}, ${userId}::uuid) as r`;
        return jsonOf(rows[0]?.r);
      });
    },
    async operatorInbox(guildId, userId) {
      return asUser(userId, async (tx) => {
        const rows = await tx`select guildops_v07.operator_inbox_read(${guildId}, ${userId}::uuid) as r`;
        return jsonOf(rows[0]?.r);
      });
    },
    async requestWithdrawal({ guildId, actorId, characterId, receiveCharacterId, amountMinor }) {
      return asUser(actorId, async (tx) => {
        // 045: the same amount to the same character within 60 seconds returns the request that is still open.
        const rows = await tx`
          select guildops_v07.request_withdrawal_once(
            ${guildId}, ${actorId}::uuid, ${characterId}::uuid,
            ${receiveCharacterId || characterId}::uuid, ${String(amountMinor ?? "")}::bigint
          ) as r
        `;
        const out = jsonOf(rows[0].r);
        return { ok: true, id: Number(out.id), duplicate: Boolean(out.duplicate) };
      });
    },
    async cancelWithdrawal({ guildId, actorId, id }) {
      return asUser(actorId, async (tx) => {
        await tx`select guildops_v07.cancel_withdrawal(${guildId}, ${actorId}::uuid, ${Number(id)}::bigint)`;
        return { ok: true };
      });
    },
    async processWithdrawal({ guildId, actorId, id }) {
      return asUser(actorId, async (tx) => {
        const rows = await tx`
          select guildops_v07.process_withdrawal(${guildId}, ${actorId}::uuid, ${Number(id)}::bigint) as entry
        `;
        return { ok: true, ledgerEntryId: Number(rows[0].entry) };
      });
    },
    async rejectWithdrawal({ guildId, actorId, id, reason }) {
      return asUser(actorId, async (tx) => {
        await tx`
          select guildops_v07.reject_withdrawal(${guildId}, ${actorId}::uuid, ${Number(id)}::bigint, ${reason || ""})
        `;
        return { ok: true };
      });
    },
    async confirmWithdrawal({ guildId, actorId, id }) {
      return asUser(actorId, async (tx) => {
        await tx`select guildops_v07.confirm_withdrawal(${guildId}, ${actorId}::uuid, ${Number(id)}::bigint)`;
        return { ok: true };
      });
    },
    async markItemDelivered({ guildId, actorId, auctionId }) {
      return asUser(actorId, async (tx) => {
        const rows = await tx`
          select guildops_v07.mark_item_delivered(${guildId}, ${actorId}::uuid, ${auctionId}::uuid) as id
        `;
        return { ok: true, id: Number(rows[0].id) };
      });
    },
    async undoItemDelivered({ guildId, actorId, deliveryId }) {
      return asUser(actorId, async (tx) => {
        await tx`select guildops_v07.undo_item_delivered(${guildId}, ${actorId}::uuid, ${Number(deliveryId)}::bigint)`;
        return { ok: true };
      });
    },
    async confirmItemDelivery({ guildId, actorId, deliveryId }) {
      return asUser(actorId, async (tx) => {
        await tx`select guildops_v07.confirm_item_delivery(${guildId}, ${actorId}::uuid, ${Number(deliveryId)}::bigint)`;
        return { ok: true };
      });
    },
    async proposeOpeningBalances({ guildId, actorId, source, lines }) {
      const payload = (lines || []).map((line) => ({
        character_id: String(line.characterId || line.character_id || ""),
        amount_minor: Number(line.amount ?? line.amount_minor),
      }));
      return asUser(actorId, async (tx) => {
        const rows = await tx`
          select guildops_v07.propose_opening_balances(
            ${guildId}, ${actorId}::uuid, ${source === "sheet" ? "sheet" : "manual"}, ${tx.json(payload)}::jsonb
          ) as id
        `;
        return { ok: true, id: Number(rows[0].id) };
      });
    },
    async decideOpeningBalances({ guildId, actorId, batchId, approve }) {
      return asUser(actorId, async (tx) => {
        await tx`
          select guildops_v07.decide_opening_balances(
            ${guildId}, ${actorId}::uuid, ${Number(batchId)}::bigint, ${Boolean(approve)}
          )
        `;
        return { ok: true };
      });
    },
  };
}
