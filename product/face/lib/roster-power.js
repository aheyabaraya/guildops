// 046 (H1): where each roster power came from. The guild sheet's equipment-score column (source sheet: tab, cell and
// header), a screenshot reading, or a manual row; and, when the newest sheet left a character's cell open (blank, 0,
// text ...), why. Pure: the page joins `combat_power_roster` (SQL 046 / fixture) onto the face_read roster rows.

export const POWER_SOURCE_LABEL = {
  sheet: "시트",
  screenshot_read: "사진",
  manual: "직접 입력",
};

export const POWER_GAP_TEXT = {
  blank: "시트 칸이 비어 있어요",
  zero: "시트 값이 0이에요",
  not_number: "시트 값이 숫자가 아니에요",
  not_whole: "시트 값이 정수가 아니에요",
  negative: "시트 값이 0보다 작아요",
  duplicate_row: "시트에 두 번 적혀 있어요",
  unknown_character: "명단에 없는 이름이에요",
  ambiguous_character: "같은 이름의 캐릭터가 여럿이에요",
};

function short(text, max = 60) {
  const value = typeof text === "string" ? text.trim() : "";
  return value.length > max ? `${value.slice(0, max)}…` : value;
}

export function sheetRef(tab, cell, column) {
  const where = [short(tab), short(cell, 12)].filter(Boolean).join("!");
  const head = short(column);
  if (!where) return "";
  return head ? `${where} (${head})` : where;
}

// "시트 · 길드원!C2 (장비 점수)", "사진", "" when the power has no recorded source.
export function powerSourceText(source, ref) {
  const label = POWER_SOURCE_LABEL[source] || "";
  if (!label) return "";
  return source === "sheet" && ref ? `${label} · ${ref}` : label;
}

// One short sentence on what the power number is, from the source text a row carries (powerSourceText).
// "" when the row has no recorded source (nothing is claimed). Item 3 of the 2026-11-30 QA: the column says
// 전투력 but the sheet value is its 장비 점수.
export function powerSourceHint(sourceText) {
  const text = typeof sourceText === "string" ? sourceText : "";
  if (text.startsWith(POWER_SOURCE_LABEL.sheet)) return "시트의 장비 점수예요";
  if (text.startsWith(POWER_SOURCE_LABEL.screenshot_read)) return "올린 사진에서 읽은 값이에요";
  if (text.startsWith(POWER_SOURCE_LABEL.manual)) return "직접 적은 값이에요";
  return "";
}

// The table caption: the hints of the sources that appear in these rows, e.g. "전투력 출처: 시트의 장비 점수예요".
export function powerCaption(rows) {
  const hints = [];
  for (const row of Array.isArray(rows) ? rows : []) {
    const hint = powerSourceHint(row?.power_source);
    if (hint && !hints.includes(hint)) hints.push(hint);
  }
  return hints.length ? `전투력은 ${hints.join(" · ")}` : "";
}

export function powerGapText(gap) {
  if (!gap || !POWER_GAP_TEXT[gap.reason]) return "";
  const ref = sheetRef(gap.sheet_tab, gap.sheet_cell, "");
  return ref ? `${POWER_GAP_TEXT[gap.reason]} · ${ref}` : POWER_GAP_TEXT[gap.reason];
}

// face_read roster rows + combat_power_roster -> the same rows with power_source / power_gap strings.
export function withRosterPower(rows, power) {
  const byId = new Map();
  for (const row of power?.characters || []) {
    if (row?.character_id) byId.set(String(row.character_id), row);
  }
  return (Array.isArray(rows) ? rows : []).map((row) => {
    const info = byId.get(String(row?.character_id || ""));
    if (!info) return row;
    const source = powerSourceText(info.source, sheetRef(info.sheet_tab, info.sheet_cell, info.sheet_column));
    const gap = powerGapText(info.gap);
    return {
      ...row,
      ...(source ? { power_source: source } : {}),
      ...(gap ? { power_gap: gap } : {}),
    };
  });
}

// Names the newest sheet had that match no character of this guild (staff only; SQL returns [] to members).
export function unmatchedPowerRows(power) {
  return (power?.unmatched || [])
    .filter((row) => row && typeof row.sheet_name === "string" && row.sheet_name.trim())
    .slice(0, 50)
    .map((row) => ({
      name: short(row.sheet_name),
      text: powerGapText({ reason: row.reason, sheet_tab: row.sheet_tab, sheet_cell: row.sheet_cell }),
    }));
}

// 2026-12-01 walkthrough #6 (D97): a name the operator excluded stays out of the unmatched list too. SQL 055 leaves it
// out for staff; this keeps the operator's screen right where 055 is not applied yet (the operator has the list).
export function withoutExcludedNames(rows, excluded) {
  const names = new Set((Array.isArray(excluded) ? excluded : []).map((row) => short(row?.name)).filter(Boolean));
  return (Array.isArray(rows) ? rows : []).filter((row) => !names.has(row?.name));
}

// QA 2026-12-01 #5: the newest confirmed sheet had no power column (job summary power.status none / ambiguous), and
// 명단 and 내 현황 said nothing about why every power was empty. One sentence; the operator gets the photo upload link
// (전투력 올리기 is the operator's), everyone else a note. Nothing when the column was found or nothing is known.
// 2026-12-01 walkthrough #3: a column that is there but empty (status `empty`, the Hit2 shape) said "열을 찾지 못했어요"
// on 명단 while the intake item said the column is empty. One sentence per status, shared by 명단, 내 현황 and the
// intake item (lib/jobs/actions.js), so the screens say the same thing.
export const POWER_COLUMN_MISSING_TEXT = "시트에서 전투력(장비점수·스펙 등) 열을 찾지 못했어요.";
export const POWER_COLUMN_TEXT = {
  none: POWER_COLUMN_MISSING_TEXT,
  ambiguous: "시트에 전투력처럼 보이는 열이 여러 개라 하나로 정하지 못했어요.",
  empty: "시트의 전투력 칸은 찾았지만 비어 있어요.",
};

export function powerColumnText(status) {
  return POWER_COLUMN_TEXT[status] || "";
}

export function powerColumnNote(sheetPower, role) {
  const status = typeof sheetPower?.status === "string" ? sheetPower.status : "";
  if (!status || status === "found") return null;
  const text = powerColumnText(status) || POWER_COLUMN_MISSING_TEXT;
  if (role === "operator") return { text, action: "전투력 사진 올리기", link: true };
  return { text: `${text} 총무가 전투력 사진으로 넣으면 여기에 보여요.`, action: "", link: false };
}

// The empty column (status `empty`) stores no power and no per-character gap (046 stores only a found column), so the
// rows said only "아직 연결 전". A row with no power, no source and no gap of its own gets the blank-cell reason, the
// same words the Zeus shape shows per row ("시트 칸이 비어 있어요").
export function withSheetPowerStatus(rows, sheetPower) {
  const list = Array.isArray(rows) ? rows : [];
  if (sheetPower?.status !== "empty") return list;
  return list.map((row) =>
    row && row.power == null && !row.power_gap && !row.power_source ? { ...row, power_gap: POWER_GAP_TEXT.blank } : row,
  );
}
