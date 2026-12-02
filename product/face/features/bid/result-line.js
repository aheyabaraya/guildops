import { DECIDED_BY_KO } from "../../lib/bids/rules.js";
import { LEGACY_NO_WINNER, validBids } from "../../lib/bids/closed-card.js";

// P0-5 (UI redesign 2026-12-03 §3.11): a closed auction card leads with one sentence — who won, at what price, and
// what left the winner's guild bank — and, when B11 (D99) skipped someone, one more sentence naming who and why.
// Pure: reads the same packed auction as closedSummary, decides nothing, and never changes a server rule.

const HANGUL_FIRST = 0xac00;
const HANGUL_LAST = 0xd7a3;

// Korean subject/topic particle after a name: 이/가, 은/는. Names ending in a Latin letter or a digit read as no
// final consonant (가/는); only a Hangul syllable with a final consonant takes 이/은.
function hasFinalConsonant(word) {
  const last = String(word || "").trim().slice(-1);
  const code = last.charCodeAt(0);
  if (!(code >= HANGUL_FIRST && code <= HANGUL_LAST)) return false;
  return (code - HANGUL_FIRST) % 28 !== 0;
}

export function subjectOf(word) {
  return `${word}${hasFinalConsonant(word) ? "이" : "가"}`;
}

export function topicOf(word) {
  return `${word}${hasFinalConsonant(word) ? "은" : "는"}`;
}

function nameFor(auction, characterId) {
  const id = String(characterId || "");
  if (!id) return "";
  for (const list of [auction.bids, auction.results, auction.excluded]) {
    const row = (list || []).find((item) => String(item.characterId) === id && item.name);
    if (row) return row.name;
  }
  return id;
}

function winnerPhrase(auction, row) {
  return `${subjectOf(nameFor(auction, row.characterId))} ${row.price}에 낙찰`;
}

/** The one result sentence of a closed auction. */
export function resultSentence(auction) {
  const results = auction.results || [];
  const winners = results.filter((row) => row.characterId && !row.cancelled && Number(row.price) > 0);
  if (winners.length) {
    const head = winners.map((row) => winnerPhrase(auction, row)).join(", ");
    const drew = winners.some((row) => row.decidedBy === "draw") ? " · 공개 추첨" : "";
    if (winners.length === 1) {
      const [row] = winners;
      const bank = row.paidFromBank ? `길드 은행에서 −${row.price}` : "은행 차감 규칙 전 기록이라 길드 은행에서 빠지지 않았어요";
      return `${head}${drew} · ${bank}`;
    }
    const paid = winners.every((row) => row.paidFromBank);
    return `${head}${drew} · ${paid ? "각자 길드 은행에서 낙찰가가 빠졌어요" : "은행 차감 규칙 전 기록이 섞여 있어요"}`;
  }
  const cancelled = results.filter((row) => row.characterId && row.cancelled && Number(row.price) > 0);
  if (cancelled.length) {
    const [row] = cancelled;
    const back = row.paidFromBank ? ` · ${nameFor(auction, row.characterId)}의 길드 은행에 +${row.price} 돌려줬어요` : "";
    return `낙찰을 취소했어요${back}`;
  }
  const open = results.find((row) => !row.cancelled) || results[0];
  if (!open) return "마감했지만 낙찰 기록이 아직 없어요";
  if (open.decidedBy === "no_bids" && validBids(auction).length) return LEGACY_NO_WINNER.replace(/\.$/, "");
  return DECIDED_BY_KO[open.decidedBy] || open.decidedBy || "미거래예요";
}

const SKIP_WHY = {
  balance_short_power: "은행 잔액이 시작가보다 적어 전투력 우선 순서에서 건너뛰었어요",
  balance_short: "은행 잔액이 낙찰가보다 적어 입찰 순서에서 건너뛰었어요",
};

/** D99 / B11: who the close skipped for a short guild-bank balance, and why. One sentence per reason. */
export function skipSentences(auction) {
  const out = [];
  for (const reason of ["balance_short_power", "balance_short"]) {
    const ids = [];
    for (const row of auction.excluded || []) {
      const id = String(row.characterId || "");
      if (row.reason === reason && id && !ids.includes(id)) ids.push(id);
    }
    if (!ids.length) continue;
    const names = ids.map((id) => nameFor(auction, id));
    const last = names[names.length - 1];
    const list = names.length > 1 ? `${names.slice(0, -1).join(", ")}, ${last}` : last;
    out.push({ reason, text: `${topicOf(list)} ${SKIP_WHY[reason]}.` });
  }
  return out;
}

/** First 8 hex characters of the published seed hash: what the card shows before the draw fold is opened. */
export function shortHash(hex) {
  return String(hex || "").slice(0, 8);
}
