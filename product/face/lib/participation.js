// 참여 내역 display helpers. Counts only.

export function ratioText(attended, events) {
  if (attended === null || attended === undefined) return "—";
  const n = Number(attended);
  const of = Number(events);
  if (!Number.isInteger(n) || !Number.isInteger(of) || n < 0 || of < 0) return "—";
  return `${n}/${of}`;
}

// Guild tab labels follow the viewer: staff record rosters, members read their history.
export function participationTabLabel(role) {
  return role === "operator" || role === "approver" ? "명단 기록" : "참여 내역";
}
