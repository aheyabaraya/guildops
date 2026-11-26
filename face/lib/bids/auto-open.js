export function startMinorFromSale(sale) {
  if (sale == null || sale === "") return 0;
  const n = Number(sale);
  if (!Number.isFinite(n) || n < 0) return 0;
  return n;
}

export function shouldAutoOpenLoot(item) {
  if (!item) return false;
  const status = item.status || (item.grade ? "recorded" : "unresolved");
  if (status === "unresolved") return false;
  return Boolean(item.grade);
}

export function auctionArgsFromLoot({ eventId, item } = {}) {
  const row = item || {};
  const qty = row.quantity == null ? 1 : Number(row.quantity);
  return {
    eventId: eventId || row.eventId || "",
    lootId: row.id,
    item: row.itemName || row.item_name || "",
    category: row.category || row.item_category || "",
    qty: Number.isFinite(qty) && qty > 0 ? qty : 1,
    startMinor: startMinorFromSale(row.saleMinor ?? row.sale_minor),
  };
}

export function listedLoot(loot, auctions) {
  const taken = new Set();
  for (const row of auctions || []) {
    if (row?.lootId == null || row.lootId === "") continue;
    taken.add(String(row.lootId));
  }
  return (loot || []).filter((row) => !taken.has(String(row.id)));
}

export function ruleBadgeLabel(rule) {
  if (rule === "combat_power") return "전투력 우선";
  if (rule === "class") return "클래스 우선";
  return "";
}

export async function autoOpenGradedLoot({ store, guildId, actorId, eventId, items } = {}) {
  const recorded = Array.isArray(items) ? items : [];
  let opened = 0;
  let failed = 0;
  if (typeof store?.openAuction !== "function") {
    return { opened, failed };
  }
  const taken = new Set();
  if (typeof store.listAuctions === "function") {
    try {
      const packed = await store.listAuctions(guildId, actorId);
      for (const row of packed?.auctions || []) {
        if (row?.lootId == null || row.lootId === "") continue;
        taken.add(String(row.lootId));
      }
    } catch {
      /* existing list is optional; openAuction still de-dupes */
    }
  }
  for (const item of recorded) {
    if (!shouldAutoOpenLoot(item)) continue;
    const lootId = item.id == null ? "" : String(item.id);
    if (lootId && taken.has(lootId)) continue;
    const args = auctionArgsFromLoot({ eventId: eventId || item.eventId, item });
    try {
      const result = await store.openAuction({
        guildId,
        actorId,
        ...args,
      });
      if (result?.duplicate) {
        if (lootId) taken.add(lootId);
        continue;
      }
      if (result?.ok === false) {
        failed += 1;
        console.error("[bids] auto_open_failed");
        continue;
      }
      opened += 1;
      if (lootId) taken.add(lootId);
    } catch {
      failed += 1;
      console.error("[bids] auto_open_failed");
    }
  }
  return { opened, failed };
}
