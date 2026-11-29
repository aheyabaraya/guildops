import { autoOpenGradedLoot } from "../bids/auto-open.js";

export const UNRESOLVED_PICK = "__unresolved__";

// byName은 이름마다 명단 행 목록을 든다. 같은 이름이 둘 이상이면 연결하지 않는다.
function rosterMap(roster) {
  const byName = new Map();
  const byId = new Map();
  for (const row of roster || []) {
    if (row?.name) byName.set(String(row.name), [...(byName.get(String(row.name)) || []), row]);
    if (row?.id) byId.set(String(row.id), row);
  }
  return { byName, byId };
}

// 읽은 이름이 명단 이름과 정확히 같고, 그 이름의 명단 사람이 한 명일 때만 연결한다.
// 비슷한 이름, 추정, 본문 글자로 맞추지 않는다. 맞지 않으면 미정으로 남고 총무가 확인 화면에서 고른다.
function exactMember(name, maps) {
  const hits = maps.byName.get(String(name || "").trim()) || [];
  return hits.length === 1 ? hits[0] : null;
}

function knownCharacter(row, maps) {
  if (row?.unresolved) return null;
  if (row?.characterId && maps.byId.has(String(row.characterId))) return maps.byId.get(String(row.characterId));
  return exactMember(row?.name_guess, maps);
}

// A participation name that is not on the roster is never invented as a character.
// It becomes a 신규 인원 후보 that only an operator can approve into the roster.
// A name that is on the roster twice is 미정, not a new person.
function unknownName(row, maps) {
  if (row?.unresolved) return "";
  if (knownCharacter(row, maps)) return "";
  const name = String(row?.name_guess || row?.text || "").trim();
  if (maps.byName.has(name)) return "";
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
  groupId,
  values,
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
      groupId,
      values,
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
    groupId,
    values,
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
      // 스크린샷 확인 화면: row_read = 읽은 이름, row_name = 총무가 고른 명단 id.
      // 레이드 마법사(같은 경로): row_name = 이름, row_character = id. 두 모양을 모두 받는다.
      // 모름(미확정)을 골랐으면 읽은 이름으로도 연결하지 않는다(UNRESOLVED_PICK).
      unresolved: (fields.row_name || [])[index] === UNRESOLVED_PICK,
      name_guess: (fields.row_name || [])[index] === UNRESOLVED_PICK ? null : (fields.row_read || [])[index] || (fields.row_name || [])[index] || null,
      characterId: (fields.row_name || [])[index] === UNRESOLVED_PICK ? null : (fields.row_character || [])[index] || (fields.row_name || [])[index] || null,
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
