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
  if (value === "staff") return "운영진";
  return "공개";
}
