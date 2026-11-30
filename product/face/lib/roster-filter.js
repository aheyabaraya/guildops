import { combatText } from "./display.js";

const ROSTER_FIELDS = ["character_id", "name", "class", "role", "power", "attend_n", "attend_of"];

export function publicRosterRows(rows) {
  return (Array.isArray(rows) ? rows : []).map((row) => {
    const out = {};
    for (const key of ROSTER_FIELDS) {
      if (key === "class" || key === "role" || key === "power") {
        out[key] = row?.[key] ?? null;
      } else {
        out[key] = row?.[key];
      }
    }
    if (typeof row?.measured_at === "string" && row.measured_at.trim()) {
      out.measured_at = row.measured_at;
    }
    // 046: where the power came from, and why the newest sheet left it open (strings from lib/roster-power.js)
    for (const key of ["power_source", "power_gap"]) {
      if (typeof row?.[key] === "string" && row[key].trim()) out[key] = row[key];
    }
    return out;
  });
}

export function filterRoster(rows, query, selectedClass) {
  const needle = String(query || "").trim().toLowerCase();
  const klass = String(selectedClass || "");
  return (rows || []).filter((row) => {
    if (klass && row.class !== klass) return false;
    if (!needle) return true;
    return String(row.name || "").toLowerCase().includes(needle);
  });
}

export function classChoices(rows) {
  const seen = new Set();
  const out = [];
  for (const row of rows || []) {
    if (row?.class && !seen.has(row.class)) {
      seen.add(row.class);
      out.push(row.class);
    }
  }
  return out;
}

export function classDisplay(row) {
  const parts = [row?.class, row?.role].filter(Boolean);
  return parts.length ? parts.join(" · ") : "—";
}

export function powerDisplay(row) {
  const text = combatText({ value: row?.power });
  if (text === "아직 연결 전") return text;
  if (typeof row?.measured_at === "string" && row.measured_at.trim()) {
    return `${text} · ${row.measured_at}`;
  }
  return text;
}

export function attendDisplay(row) {
  if (row?.attend_n == null || row?.attend_of == null) return "아직 연결 전";
  const n = Number(row.attend_n);
  const of = Number(row.attend_of);
  if (!Number.isFinite(n) || !Number.isFinite(of)) return "아직 연결 전";
  return `${n}/${of}`;
}

export function attendRatio(row) {
  const of = Number(row?.attend_of);
  const n = Number(row?.attend_n);
  if (!Number.isFinite(of) || of <= 0 || !Number.isFinite(n) || n < 0) return null;
  return Math.min(1, n / of);
}

export function sortRosterRows(rows, sort) {
  const copy = (rows || []).slice();
  if (sort === "attend") {
    copy.sort((a, b) => attendScore(b) - attendScore(a));
  } else if (sort === "power") {
    copy.sort((a, b) => powerScore(b.power) - powerScore(a.power));
  }
  return copy;
}

function powerScore(power) {
  return power == null ? -1 : Number(power);
}

function attendScore(row) {
  if (row?.attend_of == null || Number(row.attend_of) === 0) return -1;
  return Number(row.attend_n) / Number(row.attend_of);
}
