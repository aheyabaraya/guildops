import { inPeriod, normalizePeriod, PERIODS } from "../query.js";

export const GROUP_BY = {
  day: { key: "day", label: "일" },
  feature: { key: "feature", label: "기능" },
  model: { key: "model", label: "모델" },
  backend: { key: "backend", label: "백엔드" },
  guild: { key: "guild", label: "길드" },
};

export function normalizeGroupBy(value) {
  return GROUP_BY[value] ? value : "day";
}

export function periodWindow(period) {
  return PERIODS[normalizePeriod(period)];
}

export function rowDay(row) {
  return String(row.createdAt || "").slice(0, 10);
}

export function rowInPeriod(row, period) {
  return inPeriod(rowDay(row), period);
}

export function groupKey(row, groupBy) {
  switch (normalizeGroupBy(groupBy)) {
    case "feature":
      return row.feature || "—";
    case "model":
      return row.model || "—";
    case "backend":
      return row.backend || "—";
    case "guild":
      return row.guildId || "—";
    default:
      return rowDay(row) || "—";
  }
}

export function emptyTotals() {
  return {
    calls: 0,
    inputTokens: 0,
    outputTokens: 0,
    costUsd: 0,
    errors: 0,
    errorRate: 0,
  };
}

export function summarize(rows) {
  const totals = emptyTotals();
  for (const row of rows) {
    totals.calls += 1;
    totals.inputTokens += Number(row.inputTokens) || 0;
    totals.outputTokens += Number(row.outputTokens) || 0;
    totals.costUsd += Number(row.costUsd) || 0;
    if (!row.ok) totals.errors += 1;
  }
  totals.errorRate = totals.calls ? totals.errors / totals.calls : 0;
  return totals;
}

export function usageTotalsFromRows(rows, { period, groupBy } = {}) {
  const picked = (rows || []).filter((row) => rowInPeriod(row, period));
  const totals = summarize(picked);
  const buckets = new Map();
  const g = normalizeGroupBy(groupBy);
  for (const row of picked) {
    const key = groupKey(row, g);
    if (!buckets.has(key)) buckets.set(key, []);
    buckets.get(key).push(row);
  }
  const groups = [...buckets.entries()]
    .map(([key, list]) => ({ key, ...summarize(list) }))
    .sort((a, b) => String(b.key).localeCompare(String(a.key)));
  return { totals, groups };
}

export function usageRowsFromRows(rows, { period, limit } = {}) {
  const picked = (rows || []).filter((row) => rowInPeriod(row, period));
  picked.sort((a, b) => String(b.createdAt).localeCompare(String(a.createdAt)));
  const cap = Number(limit) > 0 ? Number(limit) : 50;
  return picked.slice(0, cap);
}
