import { autoOpenGradedLoot } from "../bids/auto-open.js";

function rosterMap(roster) {
  const byName = new Map();
  const byId = new Map();
  for (const row of roster || []) {
    if (row?.name) byName.set(String(row.name), row);
    if (row?.id) byId.set(String(row.id), row);
  }
  return { byName, byId };
}

function knownCharacter(row, maps) {
  if (row?.characterId && maps.byId.has(String(row.characterId))) return maps.byId.get(String(row.characterId));
  if (row?.name_guess && maps.byName.has(String(row.name_guess))) return maps.byName.get(String(row.name_guess));
  return null;
}

// A participation name that is not on the roster is never invented as a character.
// It becomes a 신규 인원 후보 that only an operator can approve into the roster.
function unknownName(row, maps) {
  if (knownCharacter(row, maps)) return "";
  const name = String(row?.name_guess || row?.text || "").trim();
  return name.length >= 1 && name.length <= 40 ? name : "";
}

async function proposeUnknown({ store, guildId, actorId, eventId, names }) {
  if (typeof store.proposeCandidate !== "function" || !eventId) return 0;
  let count = 0;
  for (const name of [...new Set(names)].slice(0, 50)) {
    try {
      await store.proposeCandidate({ guildId, actorId, name, source: "screenshot", eventId });
      count += 1;
    } catch {
      /* exact same name already a member, or invalid: nothing to propose */
    }
  }
  return count;
}

function saleOf(rows, fallback) {
  if (fallback != null && String(fallback) !== "") return String(fallback);
  let total = 0n;
  for (const row of rows || []) {
    const raw = row?.sale_minor ?? row?.saleMinor;
    if (raw == null || raw === "") continue;
    try {
      total += BigInt(String(raw));
    } catch {
      /* skip */
    }
  }
  return String(total);
}

export async function confirmRead({
  store,
  guildId,
  actorId,
  kind,
  rows,
  boss,
  contentKind,
  saleMinor,
  splitMethod,
  splitPcts,
} = {}) {
  const roster = typeof store.listRoster === "function" ? await store.listRoster(guildId) : [];
  const maps = rosterMap(roster);
  const list = Array.isArray(rows) ? rows : [];

  if (kind === "combat_power") {
    const snapshots = [];
    for (const row of list) {
      const character = knownCharacter(row, maps);
      if (!character) continue;
      const value = Number(row.combat_power);
      if (!Number.isInteger(value) || value < 0) continue;
      const result = await store.insertCombatPowerSnapshot({
        guildId,
        characterId: character.id,
        value,
        source: "screenshot_read",
        confirmedBy: actorId,
        measuredAt: new Date().toISOString(),
      });
      if (result?.ok !== false) snapshots.push(result);
    }
    return { ok: true, kind, snapshots, skipped: list.length - snapshots.length };
  }

  if (kind === "raid") {
    const participants = [];
    const loot = [];
    const unknownNames = [];
    for (const row of list) {
      if (row?.row_kind === "loot") {
        const character = knownCharacter(row, maps);
        loot.push({
          itemName: row.text || row.item_name || "",
          grade: row.item_grade || null,
          category: row.item_category || null,
          quantity: row.quantity == null ? 1 : Number(row.quantity) || 1,
          saleMinor: row.sale_minor ?? row.saleMinor ?? "",
          characterId: character ? character.id : null,
          status: row.item_grade ? "recorded" : "unresolved",
        });
        continue;
      }
      if (row?.row_kind !== "participation") continue;
      const character = knownCharacter(row, maps);
      if (character && !participants.includes(character.id)) participants.push(character.id);
      const unknown = unknownName(row, maps);
      if (unknown) unknownNames.push(unknown);
    }
    const attendance = await store.recordAttendance({
      guildId,
      actorId,
      boss: boss || "",
      contentKind,
      participants,
      saleMinor: saleOf(
        list.filter((row) => row?.row_kind === "loot"),
        saleMinor,
      ),
      splitMethod,
      splitPcts,
      loot,
    });
    const candidates = await proposeUnknown({
      store,
      guildId,
      actorId,
      eventId: attendance?.eventId,
      names: unknownNames,
    });
    return finishConfirm({ store, guildId, actorId, kind, attendance, participants, loot, candidates });
  }

  const participants = [];
  const loot = [];
  const unknownNames = [];
  for (const row of list) {
    if (kind === "loot") {
      const character = knownCharacter(row, maps);
      loot.push({
        itemName: row.text || row.item_name || "",
        grade: row.item_grade || null,
        category: row.item_category || null,
        quantity: row.quantity == null ? 1 : Number(row.quantity) || 1,
        saleMinor: row.sale_minor ?? row.saleMinor ?? "",
        characterId: character ? character.id : null,
        status: row.item_grade ? "recorded" : "unresolved",
      });
      continue;
    }
    const character = knownCharacter(row, maps);
    if (character && !participants.includes(character.id)) participants.push(character.id);
    if (kind === "participation") {
      const unknown = unknownName(row, maps);
      if (unknown) unknownNames.push(unknown);
    }
  }

  const attendance = await store.recordAttendance({
    guildId,
    actorId,
    boss: boss || "",
    contentKind,
    participants,
    saleMinor: kind === "loot" ? saleOf(list, saleMinor) : saleMinor || "0",
    splitMethod,
    splitPcts,
    loot,
  });
  const candidates = await proposeUnknown({
    store,
    guildId,
    actorId,
    eventId: attendance?.eventId,
    names: unknownNames,
  });
  return finishConfirm({ store, guildId, actorId, kind, attendance, participants, loot, candidates });
}

async function finishConfirm({ store, guildId, actorId, kind, attendance, participants, loot, candidates = 0 }) {
  const auto = await autoOpenGradedLoot({
    store,
    guildId,
    actorId,
    eventId: attendance?.eventId,
    items: attendance?.loot || [],
  });
  return {
    ok: true,
    kind,
    ...attendance,
    participantCount: participants.length,
    candidateCount: candidates,
    lootCount: loot.length,
    auctionOpened: auto.opened,
    auctionFailed: auto.failed,
  };
}

export function rowsFromForm(fields) {
  const texts = fields.row_text || [];
  const rows = [];
  for (let index = 0; index < texts.length; index += 1) {
    rows.push({
      text: texts[index] || "",
      name_guess: (fields.row_name || [])[index] || null,
      characterId: (fields.row_character || [])[index] || null,
      item_grade: (fields.row_grade || [])[index] || null,
      item_category: (fields.row_category || [])[index] || null,
      quantity: (fields.row_qty || [])[index] || null,
      combat_power: (fields.row_power || [])[index] || null,
      confidence: (fields.row_confidence || [])[index] || "unsure",
      sale_minor: (fields.row_sale || [])[index] || "",
      row_kind: (fields.row_kind || [])[index] || null,
    });
  }
  return rows;
}
