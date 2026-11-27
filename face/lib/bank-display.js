import { figureMinor } from "./display.js";

export function postedAmountMinor(row) {
  if (!row || row.state !== "posted") return null;
  if (row.amount_minor === null || row.amount_minor === undefined || row.amount_minor === "") {
    return null;
  }
  return row.amount_minor;
}

export function publicBankRows(rows, options = {}) {
  const includeAmounts = options.includeAmounts !== false;
  return (Array.isArray(rows) ? rows : []).map((row) => ({
    id: row?.id,
    date: row?.date || "",
    label: row?.label || "",
    state: row?.state || "calculated",
    amount_minor: includeAmounts ? postedAmountMinor(row) : null,
    method: row?.method ?? null,
    note: row?.note ?? null,
    ...(row?.content_kind === "boss" || row?.content_kind === "siege"
      ? { content_kind: row.content_kind }
      : {}),
    ...(row?.week_label ? { week_label: String(row.week_label) } : {}),
  }));
}

export function amountDisplay(row) {
  return figureMinor(postedAmountMinor(row));
}

export function fieldOrMissing(value) {
  if (value === null || value === undefined) return "누락";
  const text = String(value).trim();
  return text ? text : "누락";
}

export function evidenceDisplay(row) {
  const note = row?.note;
  if (note !== null && note !== undefined && String(note).trim() !== "") return String(note);
  const method = row?.method;
  if (method !== null && method !== undefined && String(method).trim() !== "") return String(method);
  return "누락";
}

export function hasBankTotals(totals) {
  return Boolean(totals) && typeof totals === "object";
}
