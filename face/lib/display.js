export function stateLabel(state) {
  if (state === "posted") return "반영됨";
  if (state === "pending") return "승인 대기";
  return "계산됨";
}

export function figureMinor(value) {
  if (value === null || value === undefined) return "—";
  return String(value);
}

export function combatText(combat) {
  if (!combat || combat.value === null || combat.value === undefined) return "아직 연결 전";
  return String(combat.value);
}

export function formatRange(range) {
  if (!range?.start) return "";
  if (range.start === range.end) return range.start;
  return `${range.start} – ${range.end}`;
}

export function attendRate(n, of) {
  return `${Number(n) || 0}/${Number(of) || 0}`;
}

export function chipCount(n, suffix) {
  return `${Number(n) || 0}${suffix}`;
}

export function visibilityLabel(value) {
  if (value === "staff" || value === "운영진") return "운영진";
  return "공개";
}

export function isStaffNote(row) {
  return row?.visibility === "staff" || row?.visibility === "운영진";
}

export function visibleMemoNotes(notes, role) {
  const rows = Array.isArray(notes) ? notes : [];
  if (role === "operator" || role === "approver") return rows;
  return rows.filter((row) => !isStaffNote(row));
}

export function noteBody(row) {
  const value = row?.body ?? row?.content ?? row?.text;
  if (value == null) return "";
  return String(value).trim();
}

export function reviewSource(row) {
  const value = row?.source ?? row?.origin ?? row?.ref;
  if (value == null) return "";
  return String(value).trim();
}

export function reviewKindLabel(severity) {
  if (severity === "check") return "확인 필요";
  if (severity === "blocked") return "처리 보류";
  if (severity === "info") return "안내";
  return "";
}

export function reviewBadgeClass(severity) {
  if (severity === "check") return "badge b-wait";
  if (severity === "blocked") return "badge b-warn";
  return "badge b-calc";
}
