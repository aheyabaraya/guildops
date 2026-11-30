import { createHash } from "node:crypto";

import { drawIndex, pickDraw } from "./rules.js";

// What a member may verify about the public tie-break draw (D50-D60).
// Nothing is returned before the auction closes: the seed and its hash stay out of every
// screen payload until then, so no one can pre-compute who a draw would pick.

function hexOf(value) {
  return String(value || "").replace(/^0x/i, "").toLowerCase();
}

export function isClosedAuction(auction) {
  return Boolean(auction && (auction.closedAt || auction.status === "closed"));
}

/** The steps a member repeats by hand. Same wording on every game. */
export const DRAW_RECIPE = [
  "같은 최댓값으로 겨룬 입찰자를 캐릭터 번호 순서로 줄 세워요.",
  "시드와 경매 번호를 이어 붙여 SHA-256을 구해요.",
  "그 결과의 앞 8자리(16진수)를 숫자로 바꿔 후보 수로 나눈 나머지가 순번이에요. 0번이 맨 앞이에요.",
];

/**
 * Pure view model for the draw-verification block, or null while the auction is open.
 * `auction` is a packed auction from either data backend.
 */
export function drawVerification(auction) {
  if (!isClosedAuction(auction)) return null;
  const seed = hexOf(auction.draw?.seedReveal || auction.seed);
  const seedHash = hexOf(auction.draw?.seedCommit || auction.seedHash);
  const base = {
    auctionId: String(auction.id),
    seed,
    seedHash,
    hashOk: null,
    drawn: false,
    candidates: null,
    index: null,
    picked: null,
    recipe: DRAW_RECIPE,
  };
  if (seed && seedHash) {
    base.hashOk = createHash("sha256").update(Buffer.from(seed.length % 2 ? `0${seed}` : seed, "hex")).digest("hex") === seedHash;
  }
  const drawWinners = (auction.results || [])
    .filter((row) => row.decidedBy === "draw" && !row.cancelled && row.characterId)
    .map((row) => String(row.characterId));
  base.drawn = drawWinners.length > 0;
  if (!base.drawn || !seed) return base;

  // Rebuild the tied group from the public bids: active bids with the winners' own max.
  const active = (auction.bids || []).filter((row) => !row.withdrawn);
  const winnerBid = active.find((row) => String(row.characterId) === drawWinners[0]);
  if (!winnerBid) return base;
  const tied = active.filter((row) => Number(row.max) === Number(winnerBid.max)).map((row) => String(row.characterId));
  const slots = drawWinners.length;
  const pick = pickDraw(tied, seed, auction.id, slots);
  // Only claim a recomputation that reproduces the recorded winners; otherwise show the recipe only.
  const same = pick.picked.length === slots && pick.picked.every((id, i) => id === drawWinners[i]);
  if (!same) return base;
  base.candidates = pick.ordered;
  base.index = drawIndex(seed, auction.id, pick.ordered.length);
  base.picked = pick.picked;
  return base;
}
