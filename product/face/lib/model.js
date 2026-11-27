import {
  BANK_LINES,
  COMBAT,
  HISTORY,
  ITEMS,
  MEMBER,
  MEMOS,
  ROSTER,
  SOURCE_SHEETS,
  SPLITS,
} from "./fixture.js";
import { inPeriod } from "./query.js";

function figure(amount) {
  if (amount === null || amount === undefined || amount === "") return "—";
  return String(amount);
}

function combatCell(value) {
  if (!value || value === "아직 연결 전") return "아직 연결 전";
  return String(value);
}

function rateScore(rate) {
  const match = String(rate || "").match(/(\d+)/);
  return match ? Number(match[1]) : -1;
}

function combatScore(value) {
  const text = combatCell(value);
  if (text === "아직 연결 전") return -1;
  const number = Number(String(text).replace(/,/g, ""));
  return Number.isFinite(number) ? number : -1;
}

function sortRoster(rows, sort) {
  const copy = rows.slice();
  if (sort === "attend") {
    copy.sort((a, b) => rateScore(b.rate) - rateScore(a.rate));
  } else if (sort === "power") {
    copy.sort((a, b) => combatScore(b.combat) - combatScore(a.combat));
  }
  return copy;
}

function postedShare(rows) {
  let total = 0;
  let any = false;
  for (const row of rows) {
    if (!row.posted) continue;
    const value = Number(row.share);
    if (!Number.isFinite(value)) continue;
    total += value;
    any = true;
  }
  return any ? String(total) : MEMBER.share;
}

export function fixtureModel(view) {
  const raids = HISTORY.filter((row) => inPeriod(row.date, view.period));
  const bankLines = BANK_LINES.filter((row) => inPeriod(row.date, view.period));
  const splits = SPLITS.filter((row) => inPeriod(row.date, view.period));
  const attended = raids.filter((row) => row.attend === "참석").length;
  return {
    chips: {
      share: postedShare(raids),
      bank: MEMBER.bank,
      attendance: `${attended}회`,
      bids: `${MEMBER.bids}건`,
    },
    raids,
    items: ITEMS,
    bankLines,
    roster: sortRoster(ROSTER, view.sort),
    contribution: ROSTER.map((row) => ({ name: row.name, points: "—" })),
    sources: SOURCE_SHEETS,
    memos: MEMOS,
    splits,
    checks: [],
    support: [],
    warehouse: [],
    ledger: bankLines,
    combat: COMBAT,
    gaps: [],
    emptyFrame: false,
    people: ROSTER,
    me: MEMBER.name || ROSTER[0].name,
    gameLabel: "제우스",
  };
}

export function liveModel(frame, view) {
  const selfRows = (frame.self_status || []).filter((row) => inPeriod(row.day, view.period));
  const bankRows = (frame.bank || []).filter((row) => inPeriod(row.day, view.period));
  const roster = sortRoster(
    (frame.roster || []).map((row, index) => ({
      id: `live-${index}`,
      name: row.label,
      attend: "—",
      klass: "—",
      combat: combatCell(row.combat),
      rate: "—",
    })),
    view.sort,
  );
  const share = frame.posted_share === null || frame.posted_share === undefined ? "아직 없어요" : String(frame.posted_share);
  const bank = frame.posted_bank === null || frame.posted_bank === undefined ? "아직 없어요" : String(frame.posted_bank);
  const raids = selfRows.map((row) => ({
    event: row.label,
    date: row.day || "",
    share: figure(row.amount),
    attend: row.note || "",
    status: "반영됨",
    posted: true,
    sheet: row.sheet,
  }));
  return {
    chips: {
      share,
      bank,
      attendance: `${selfRows.length}회`,
      bids: "0건",
    },
    raids,
    items: selfRows
      .filter((row) => (row.note || "").includes("item") || (row.sheet || "").includes("아이템"))
      .map((row) => ({ name: row.label, state: "done", note: figure(row.amount) })),
    bankLines: [],
    roster,
    contribution: roster.map((row) => ({ name: row.name, points: "—" })),
    sources: frame.sheets || [],
    memos: (frame.memo || []).map((row) => ({
      title: row.label,
      day: row.day || "",
      sheet: row.sheet || "",
      visibility: "공개",
    })),
    splits: bankRows.map((row) => ({
      event: row.label,
      date: row.day || "",
      status: "반영됨",
      amount: figure(row.amount),
    })),
    checks: (frame.checks || []).map((row) => ({
      event: row.label,
      date: row.day || "",
      amount: figure(row.amount),
      sheet: row.sheet,
    })),
    support: (frame.support || []).map((row) => ({
      event: row.label,
      amount: figure(row.amount),
    })),
    warehouse: (frame.warehouse || []).map((row) => ({
      event: row.label,
      amount: figure(row.amount),
    })),
    ledger: bankRows
      .filter((row) => (row.note || "") === "입출금" || (row.note || "") === "")
      .map((row) => ({
        label: row.label,
        value: figure(row.amount),
        date: row.day || "",
      })),
    combat: frame.combat || COMBAT,
    gaps: frame.gaps || [],
    emptyFrame: Boolean(frame.empty_frame),
    people: roster,
    me: roster[0] ? roster[0].name : "아직 연결 전",
    gameLabel: frame.game_label || "길드",
  };
}
