import { AREAS, BANK_TABS_ALL, GUILD_TABS, PERIODS } from "../../lib/query.js";
import { ROLE_PACK } from "./pack.js";

const SECRET_KEY = /token|hash|secret|cookie/i;
const TAB_LABELS = new Map([...GUILD_TABS, ...BANK_TABS_ALL]);

function stripSecrets(value) {
  if (Array.isArray(value)) return value.map(stripSecrets);
  if (value && typeof value === "object") {
    const out = {};
    for (const [key, child] of Object.entries(value)) {
      if (SECRET_KEY.test(key)) continue;
      out[key] = stripSecrets(child);
    }
    return out;
  }
  return value;
}

function trimArrays(node, maxRows) {
  if (Array.isArray(node)) {
    const next = node.length > maxRows ? node.slice(0, maxRows) : node.map((item) => trimArrays(item, maxRows));
    if (node.length > maxRows) {
      next.truncated = true;
    }
    return next;
  }
  if (node && typeof node === "object") {
    const out = {};
    let truncated = false;
    for (const [key, child] of Object.entries(node)) {
      const trimmed = trimArrays(child, maxRows);
      out[key] = trimmed;
      if (Array.isArray(child) && child.length > maxRows) truncated = true;
      if (trimmed && typeof trimmed === "object" && trimmed.truncated && !Array.isArray(trimmed)) truncated = true;
    }
    if (truncated) out.truncated = true;
    return out;
  }
  return node;
}

function largestArray(node, path = []) {
  let best = null;
  if (Array.isArray(node) && node.length > 0) {
    best = { path, size: node.length, node };
  }
  if (node && typeof node === "object") {
    for (const [key, child] of Object.entries(node)) {
      const found = largestArray(child, path.concat(key));
      if (found && (!best || found.size > best.size)) best = found;
    }
  }
  return best;
}

function setAt(root, path, value) {
  let cur = root;
  for (let i = 0; i < path.length - 1; i += 1) cur = cur[path[i]];
  cur[path[path.length - 1]] = value;
}

function shrinkTo(node, maxChars) {
  let out = node;
  while (JSON.stringify(out).length > maxChars) {
    const found = largestArray(out);
    if (!found || found.size <= 1) break;
    const next = found.node.slice(0, Math.max(1, Math.floor(found.size / 2)));
    next.truncated = true;
    if (found.path.length === 0) {
      out = next;
    } else {
      setAt(out, found.path, next);
      if (out && typeof out === "object" && !Array.isArray(out)) out.truncated = true;
    }
  }
  return out;
}

export function compactRead(payload, role) {
  const maxRows = Number(ROLE_PACK.max_rows_per_list) || 30;
  const maxChars = Number(ROLE_PACK.max_lookup_chars) || 12000;
  const data = stripSecrets(payload?.data ?? {});
  const range = payload?.range;
  const out = {
    area: payload?.area ?? null,
    tab: payload?.tab ?? null,
    period: payload?.period ?? null,
    me: { name: payload?.me?.name || null },
    data,
  };
  if (range?.start && range?.end) out.range = { start: range.start, end: range.end };
  if (role === "operator" || role === "approver") {
    const staff = payload?.staff;
    if (staff && typeof staff === "object") {
      out.staff = {};
      if (staff.pending_runs != null) out.staff.pending_runs = staff.pending_runs;
      if (staff.split_method_default != null) out.staff.split_method_default = staff.split_method_default;
    }
  }
  const trimmed = trimArrays(out, maxRows);
  return shrinkTo(trimmed, maxChars);
}

export function lookupLabel({ area, tab, period, weeks_ago } = {}) {
  const areaName = AREAS[area]?.label || area || "";
  const tabName = tab ? TAB_LABELS.get(tab) || tab : "";
  const head = tabName ? `${areaName} › ${tabName}` : areaName;
  const week = Number(weeks_ago) > 0 ? `${Number(weeks_ago)}주 전` : "";
  const periodName = PERIODS[period]?.label || period || "";
  return [head, week, periodName].filter(Boolean).join(" · ");
}

export function todayFor(weeksAgo = 0, now = new Date()) {
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Seoul",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).formatToParts(now);
  const pick = (type) => Number(parts.find((p) => p.type === type)?.value);
  const utc = Date.UTC(pick("year"), pick("month") - 1, pick("day"));
  const shifted = new Date(utc - Number(weeksAgo || 0) * 7 * 86400000);
  return shifted.toISOString().slice(0, 10);
}
