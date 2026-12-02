// 내 현황 line basis (P0-4): the head count of each event and the budget and method of each run, read from the reads
// the same viewer already has (face_read guild/raids and bank/split, settlement_run_basis). No new SQL and no other
// member's name: guild/raids gives counts to members (roster is null for them) and bank/split gives a member only
// posted budgets. A failed read leaves the lines without a formula; the screen still draws.

import { runIdsOf, withRunBasis } from "../../lib/ratio/reward.js";

function rowsOf(payload) {
  return Array.isArray(payload?.data?.rows) ? payload.data.rows : [];
}

// `read(area, tab)` returns a face_read payload for the same viewer and period. `bases(runIds)` returns
// settlement_run_basis rows (or [] when the store has none).
export async function loadHomeBasis({ read, bases }) {
  try {
    const [raids, split] = await Promise.all([read("guild", "raids"), read("bank", "split")]);
    const events = rowsOf(raids?.ok === false ? null : raids).map((row) => ({
      event_id: String(row?.event_id || ""),
      attendees: row?.attendees ?? null,
    }));
    let runs = rowsOf(split?.ok === false ? null : split).map((row) => ({
      id: row?.id,
      date: row?.date,
      label: row?.label,
      state: row?.state,
      amount_minor: row?.amount_minor ?? null,
      method: row?.method ?? null,
    }));
    const ids = runIdsOf(runs);
    if (ids.length && typeof bases === "function") {
      try {
        runs = withRunBasis(runs, await bases(ids));
      } catch {
        // method names only
      }
    }
    return { events, runs };
  } catch {
    return null;
  }
}

// The home payload with its basis next to it (the cached payload itself is not changed).
export function withHomeBasis(payload, basis) {
  if (!basis || !payload?.data) return payload;
  return { ...payload, data: { ...payload.data, line_basis: basis } };
}
