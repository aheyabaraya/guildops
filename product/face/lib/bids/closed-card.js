import { DECIDED_BY_KO, EXCLUDED_KO } from "./rules.js";

// Lines for a closed auction card. Pure, so the face and the tests read the same thing.
// 2026-11-30 run 4: the card showed a revealed bid next to "입찰이 없어 미거래예요". The close now records why
// (042: decided_by no_payable, auction_exclusions), and this never says "no bids" while a valid bid is revealed.

export const LEGACY_NO_WINNER =
  "입찰은 있었지만 낙찰자가 정해지지 않아 미거래예요. 이 마감 기록에는 이유가 남아 있지 않아요.";
export const ALL_NO_POWER = "입찰자 모두 전투력 정보가 없어 전투력 우선 대신 일반 경매 규칙으로 정했어요.";

// D99 (062, min 2026-12-02 "B11 필수"): every award is paid from the winner's guild bank, priority awards too.
export function skippedLines(excluded) {
  const count = (reason) => new Set((excluded || []).filter((row) => row.reason === reason).map((row) => String(row.characterId))).size;
  const lines = [];
  const power = count("balance_short_power");
  const order = count("balance_short");
  if (power) lines.push(`전투력 우선 순서에서 은행 잔액이 시작가보다 적은 ${power}명을 건너뛰었어요.`);
  if (order) lines.push(`입찰 순서에서 은행 잔액이 낙찰가보다 적은 ${order}명을 건너뛰었어요.`);
  return lines;
}

export function paidLine(row, name) {
  if (!row.characterId || !(Number(row.price) > 0)) return "";
  if (!row.paidFromBank) {
    return `${name} · 은행 차감 규칙(2026-12-02) 전에 마감된 기록이라 낙찰가가 길드 은행에서 빠지지 않았어요.`;
  }
  if (row.cancelled) return `낙찰이 취소돼서 낙찰가를 ${name}의 길드 은행에 돌려줬어요 (+${row.price}).`;
  return `낙찰가는 ${name}의 길드 은행 잔액에서 빠졌어요 (−${row.price}).`;
}

function nameFor(auction, characterId) {
  if (!characterId) return "";
  const id = String(characterId);
  for (const list of [auction.bids, auction.results, auction.excluded]) {
    const row = (list || []).find((item) => String(item.characterId) === id && item.name);
    if (row) return row.name;
  }
  return id;
}

export function validBids(auction) {
  const start = Number(auction.startMinor) || 0;
  return (auction.bids || []).filter((bid) => !bid.withdrawn && Number(bid.max) >= start);
}

export function closedSummary(auction) {
  const excluded = auction.excluded || [];
  const valid = validBids(auction);
  const bids = (auction.bids || []).map((bid) => {
    const seen = new Set();
    const reasons = [];
    for (const row of excluded) {
      if (String(row.characterId) !== String(bid.characterId) || seen.has(row.reason)) continue;
      seen.add(row.reason);
      reasons.push({ code: row.reason, text: EXCLUDED_KO[row.reason] || row.reason });
    }
    return {
      key: String(bid.characterId),
      characterId: String(bid.characterId),
      line: `${nameFor(auction, bid.characterId)} · ${bid.min}–${bid.max}${bid.withdrawn ? " · 철회했어요" : ""}`,
      reasons,
    };
  });

  let outcome = "";
  const results = (auction.results || []).map((row) => {
    let decidedBy = row.decidedBy;
    let reason = DECIDED_BY_KO[decidedBy] || decidedBy;
    // A close recorded before 042 wrote no_bids even when B11 had skipped every bidder. Do not repeat "no bids"
    // next to a revealed valid bid; say the record has no reason instead of guessing one.
    if (decidedBy === "no_bids" && valid.length) {
      decidedBy = "no_winner_unrecorded";
      reason = LEGACY_NO_WINNER;
    }
    if (!outcome && !row.cancelled) outcome = row.characterId ? "sold" : decidedBy;
    const who = row.characterId ? nameFor(auction, row.characterId) : "미거래";
    return {
      key: `${row.id}-${row.rank}`,
      decidedBy,
      line: `${who} · ${row.price ?? "—"} · ${reason}${row.cancelled ? " · 취소됨" : ""}`,
    };
  });

  const notes = [];
  for (const row of auction.results || []) {
    const line = paidLine(row, nameFor(auction, row.characterId));
    if (line) notes.push(line);
  }
  notes.push(...skippedLines(excluded));
  if (auction.rule === "combat_power" && valid.length) {
    const noPower = new Set(excluded.filter((row) => row.reason === "no_power").map((row) => String(row.characterId)));
    if (valid.every((bid) => noPower.has(String(bid.characterId)))) notes.push(ALL_NO_POWER);
  }
  return { outcome: outcome || "none", bids, results, notes };
}
