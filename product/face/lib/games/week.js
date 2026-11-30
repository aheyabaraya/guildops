// Week ranges for 정산 내역. Asia/Seoul is a fixed +09:00 (no DST), so server and
// tests compute the same boundaries. Missing reset → Monday 00:00 KST, unverified.
const KST_MS = 9 * 3600 * 1000;
const DAY_MS = 24 * 3600 * 1000;
const DEFAULT_RESET = { weekday: 1, time: "00:00" };

// Shown above 정산 내역 while a game's weekly reset time is unknown (QA 2026-11-30: "패치 시각 미확인" was not clear).
export const WEEK_UNVERIFIED_NOTE =
  "패치 시각 미확인: 게임의 주간 초기화 시각을 아직 확인하지 못했어요. 월요일 00:00(한국 시간)으로 가정해서 주를 나눠요.";

function parseReset(reset) {
  const weekday = Number(reset?.weekday);
  const match = String(reset?.time || "").match(/^(\d{2}):(\d{2})$/);
  if (!Number.isInteger(weekday) || weekday < 1 || weekday > 7 || !match) return null;
  const hh = Number(match[1]);
  const mm = Number(match[2]);
  if (hh > 23 || mm > 59) return null;
  return { weekday, minutes: hh * 60 + mm };
}

function toMs(value) {
  if (value instanceof Date) return value.getTime();
  const text = String(value || "");
  if (/^\d{4}-\d{2}-\d{2}$/.test(text)) return Date.parse(`${text}T12:00:00+09:00`);
  return Date.parse(text);
}

function kstDate(ms) {
  return new Date(ms + KST_MS).toISOString().slice(0, 10);
}

export function weekRange(now, weeklyReset) {
  const parsed = parseReset(weeklyReset);
  const reset = parsed || parseReset(DEFAULT_RESET);
  const ms = toMs(now);
  if (!Number.isFinite(ms)) return null;
  const local = new Date(ms + KST_MS);
  const isoWeekday = ((local.getUTCDay() + 6) % 7) + 1; // Mon=1..Sun=7
  const minutes = local.getUTCHours() * 60 + local.getUTCMinutes();
  let back = isoWeekday - reset.weekday;
  if (back < 0 || (back === 0 && minutes < reset.minutes)) back += 7;
  const dayStartLocal = Date.UTC(local.getUTCFullYear(), local.getUTCMonth(), local.getUTCDate()) - back * DAY_MS;
  const start = dayStartLocal + reset.minutes * 60000 - KST_MS;
  const end = start + 7 * DAY_MS;
  return {
    start: new Date(start).toISOString(),
    end: new Date(end).toISOString(),
    key: kstDate(start),
    label: `${kstDate(start).slice(5).replace("-", "/")}–${kstDate(end - 1).slice(5).replace("-", "/")}`,
    unverified: !parsed || weeklyReset?.status !== "verified",
  };
}

export function weekOf(date, weeklyReset) {
  return weekRange(date, weeklyReset);
}

// Groups rows (each with a `date`) into weeks, newest first. Row order inside a week is kept.
export function groupByWeek(rows, weeklyReset) {
  const groups = new Map();
  for (const row of Array.isArray(rows) ? rows : []) {
    const range = weekRange(row?.date, weeklyReset);
    const key = range ? range.key : "unknown";
    if (!groups.has(key)) groups.set(key, { key, label: range ? range.label : "날짜 없음", rows: [] });
    groups.get(key).rows.push(row);
  }
  return [...groups.values()].sort((a, b) => (a.key < b.key ? 1 : a.key > b.key ? -1 : 0));
}
