import { parseContentKind } from "./content-kind.js";

export const RAID_STEPS = ["사진 올리기", "정리 결과", "내판가", "결과 확인"];

export function emptyWizardState(overrides = {}) {
  return {
    participationPhotos: 0,
    lootPhotos: 0,
    participants: [],
    items: [],
    roster: [],
    grades: [],
    categories: [],
    splitMethod: "equal_split",
    splitPcts: "",
    bossName: "침공",
    contentKind: "boss",
    readDisabled: false,
    nextId: 1,
    ...overrides,
  };
}

export function setContentKind(state, kind) {
  const next = parseContentKind(kind);
  if (!next) return state;
  return { ...state, contentKind: next };
}

export function isUnknownName(name, roster) {
  if (name == null || String(name).trim() === "") return true;
  const needle = String(name);
  return !(roster || []).some((row) => {
    if (typeof row === "string") return row === needle;
    return row?.name === needle || String(row?.id || "") === needle;
  });
}

export function bindParticipant(row, roster) {
  const name = row?.name || row?.name_guess || row?.text || "";
  const byId = (roster || []).find((item) => item?.id && item.id === row?.characterId);
  const byName = (roster || []).find((item) => item?.name && item.name === name);
  const hit = byId || byName;
  if (hit) {
    return {
      ...row,
      name: hit.name,
      characterId: hit.id,
      unknown: false,
    };
  }
  return {
    ...row,
    name,
    characterId: "",
    unknown: true,
  };
}

function takeId(state, prefix) {
  const n = Number(state.nextId) > 0 ? Number(state.nextId) : 1;
  return { id: `${prefix}-${n}`, nextId: n + 1 };
}

function asRoster(response, state) {
  if (Array.isArray(response?.roster) && response.roster.length) return response.roster;
  return state.roster || [];
}

function participantFromRead(row, roster, id) {
  const bound = bindParticipant(
    {
      id,
      text: row?.text || "",
      name: row?.name_guess || row?.name || row?.text || "",
      characterId: row?.characterId || "",
      included: true,
      unknown: true,
    },
    roster,
  );
  return { ...bound, included: !bound.unknown };
}

function itemFromRead(row, id) {
  return {
    id,
    name: row?.text || row?.item_name || row?.name || "",
    grade: row?.item_grade || "",
    category: row?.item_category || "",
    quantity: row?.quantity == null || row?.quantity === "" ? 1 : Number(row.quantity) || 1,
    saleMinor: row?.sale_minor ?? row?.saleMinor ?? "",
  };
}

export function mergeReads(state, kind, response, photoCount = 1) {
  const base = emptyWizardState(state || {});
  const next = {
    ...base,
    participants: [...(base.participants || [])],
    items: [...(base.items || [])],
  };
  const rows = Array.isArray(response?.rows) ? response.rows : [];
  const roster = asRoster(response, next);
  next.roster = roster;
  if (Array.isArray(response?.grades) && response.grades.length) next.grades = response.grades;
  if (Array.isArray(response?.categories) && response.categories.length) next.categories = response.categories;
  if (response?.readDisabled) next.readDisabled = true;
  if (response?.boss_guess && !next.bossName) next.bossName = String(response.boss_guess);
  const count = Number(photoCount);
  const photos = Number.isFinite(count) && count > 0 ? Math.trunc(count) : 1;
  if (kind === "loot") {
    next.lootPhotos = (next.lootPhotos || 0) + photos;
    for (const row of rows) {
      const taken = takeId(next, "i");
      next.nextId = taken.nextId;
      next.items.push(itemFromRead(row, taken.id));
    }
    return next;
  }
  next.participationPhotos = (next.participationPhotos || 0) + photos;
  for (const row of rows) {
    const taken = takeId(next, "p");
    next.nextId = taken.nextId;
    next.participants.push(participantFromRead(row, roster, taken.id));
  }
  return next;
}

export function canAdvance(step, state) {
  const current = emptyWizardState(state || {});
  if (step === 1) {
    if (current.readDisabled) return true;
    if ((current.participants || []).length > 0) return true;
    if ((current.items || []).length > 0) return true;
    if ((current.participationPhotos || 0) > 0) return true;
    if ((current.lootPhotos || 0) > 0) return true;
    return false;
  }
  if (step === 2 || step === 3) return true;
  return false;
}

export function photoChips(state) {
  const current = emptyWizardState(state || {});
  const chips = [];
  if ((current.participationPhotos || 0) > 0) {
    chips.push(`참여 사진 ${current.participationPhotos}장 · ${current.participants.length}명`);
  }
  if ((current.lootPhotos || 0) > 0) {
    chips.push(`아이템 사진 ${current.lootPhotos}장 · ${current.items.length}개`);
  }
  return chips;
}

export function toConfirmFields(state) {
  const current = emptyWizardState(state || {});
  const roster = current.roster || [];
  const rows = [];
  for (const row of current.participants || []) {
    if (!row?.included) continue;
    const bound = bindParticipant(row, roster);
    if (bound.unknown) continue;
    rows.push({
      row_kind: "participation",
      row_text: bound.text || bound.name || "",
      row_name: bound.name || "",
      row_character: bound.characterId || "",
      row_grade: "",
      row_category: "",
      row_qty: "",
      row_sale: "",
      row_confidence: "sure",
      row_power: "",
    });
  }
  for (const item of current.items || []) {
    rows.push({
      row_kind: "loot",
      row_text: item?.name || "",
      row_name: "",
      row_character: "",
      row_grade: item?.grade || "",
      row_category: item?.category || "",
      row_qty: item?.quantity == null ? 1 : item.quantity,
      row_sale: item?.saleMinor ?? "",
      row_confidence: "sure",
      row_power: "",
    });
  }
  return {
    kind: "raid",
    content_kind: parseContentKind(current.contentKind) || "boss",
    boss_name: current.bossName || "침공",
    split_method: current.splitMethod || "",
    split_pcts: current.splitPcts || "",
    sale_minor: "",
    rows,
  };
}
