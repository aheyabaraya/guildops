// D84: shared-content rewards. Boss raids and sieges are one category and share
// one record → draft → approval → ledger flow. The calculation rule is the guild
// calc definition (D72, D80) or the guild default method; there is no siege-only rule.

export const CONTENT_KINDS = ["boss", "siege"];

const LABELS = { boss: "보탐", siege: "공성" };

// Missing → boss. Anything outside the list → null (caller refuses).
export function parseContentKind(value) {
  const raw = Array.isArray(value) ? value[0] : value;
  if (raw == null || String(raw).trim() === "") return "boss";
  const key = String(raw).trim();
  return CONTENT_KINDS.includes(key) ? key : null;
}

export function contentKindLabel(kind) {
  return LABELS[kind] || "—";
}

export function contentKindError() {
  const err = new Error("content_kind_unknown");
  err.code = "content_kind_unknown";
  return err;
}

// 명단 기록: participation with no reward (no items, sale empty or 0) records the
// event and roster only. It never becomes a zero-amount settlement draft.
export function isRosterOnly({ rosterOnly, loot, saleMinor } = {}) {
  if (rosterOnly) return true;
  if (Array.isArray(loot) && loot.length) return false;
  const raw = String(saleMinor ?? "").trim();
  if (raw === "") return true;
  try {
    return BigInt(raw) === 0n;
  } catch {
    return false;
  }
}
