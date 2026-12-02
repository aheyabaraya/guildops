import { createHash } from "node:crypto";

export const DECIDED_BY_KO = {
  proxy: "대신 올려 낙찰했어요",
  single: "혼자 입찰해서 낙찰했어요",
  priority_power: "전투력 우선으로 낙찰했어요",
  priority_class: "클래스 우선으로 낙찰했어요",
  queue: "순번으로 낙찰했어요",
  draw: "공개 추첨으로 골랐어요",
  no_bids: "입찰이 없어 미거래예요",
  // B11: there were bids, but no bidder's bank balance covered their price. Never "입찰이 없어".
  no_payable: "입찰은 있었지만 은행 잔액이 낙찰가보다 적어 미거래예요",
  fallback_balance: "잔액이 부족해 다음 사람이 낙찰했어요",
  // D99 (062): B11 in the priority order too. Someone ahead by combat power could not pay the start price.
  fallback_power: "앞 순위의 은행 잔액이 부족해 다음 전투력 순으로 낙찰했어요",
};

// Why a bidder was left out at close (auction_exclusions.reason). Shown next to that bidder's revealed bid.
export const EXCLUDED_KO = {
  no_power: "전투력 정보가 없어 우선순위에서 빠졌어요",
  balance_short: "은행 잔액이 낙찰가보다 적어 다음 순위로 넘어갔어요",
  // D99 (062): skipped in the 전투력 우선 order (price = start price).
  balance_short_power: "은행 잔액이 시작가보다 적어 다음 전투력 순위로 넘어갔어요",
};

function asBuf(seedHex) {
  const hex = String(seedHex || "").replace(/^0x/i, "");
  if (!hex) return Buffer.alloc(0);
  return Buffer.from(hex.length % 2 ? `0${hex}` : hex, "hex");
}

/** Match SQL: ('x'||substr(encode(digest(seed||auction_id::text,'sha256'),'hex'),1,8))::bit(32)::bigint % n */
export function drawIndex(seedHex, auctionId, n) {
  const count = Number(n);
  if (!Number.isInteger(count) || count <= 0) return 0;
  const digest = createHash("sha256")
    .update(Buffer.concat([asBuf(seedHex), Buffer.from(String(auctionId || ""), "utf8")]))
    .digest("hex");
  const num = BigInt(`0x${digest.slice(0, 8)}`);
  return Number(num % BigInt(count));
}

export function pickDraw(ids, seedHex, auctionId, count = 1) {
  const ordered = [...ids].map((id) => String(id)).sort((a, b) => (a < b ? -1 : a > b ? 1 : 0));
  if (!ordered.length) return { winner: null, ordered, index: 0, picked: [] };
  const index = drawIndex(seedHex, auctionId, ordered.length);
  const take = Math.min(Number(count) || 1, ordered.length);
  const picked = [];
  for (let i = 0; i < take; i += 1) {
    picked.push(ordered[(index + i) % ordered.length]);
  }
  return { winner: picked[0], ordered, index, picked };
}

export function proxyPrice(bid, kthPlus1, start, unit) {
  const parts = [Number(bid.min), Number(start)];
  if (kthPlus1 != null) parts.push(Number(kthPlus1) + Number(unit));
  return Math.min(Number(bid.max), Math.max(...parts));
}

export function checkPlaceBid({ min, max, start, closed = false, eligible = true }) {
  if (closed) {
    const err = new Error("auction_closed");
    err.code = "auction_closed";
    throw err;
  }
  if (!eligible) {
    const err = new Error("bid_not_eligible");
    err.code = "bid_not_eligible";
    throw err;
  }
  const lo = Number(min);
  const hi = Number(max);
  if (lo > hi) {
    const err = new Error("bid_min_over_max");
    err.code = "bid_min_over_max";
    throw err;
  }
  if (hi < Number(start)) {
    const err = new Error("bid_below_start");
    err.code = "bid_below_start";
    throw err;
  }
  return { min: lo < Number(start) ? Number(start) : lo, max: hi };
}

export function applyCancel(results, resultId, reason) {
  const next = (results || []).map((row) =>
    String(row.id) === String(resultId) ? { ...row, cancelled: true, cancelReason: reason } : row,
  );
  return {
    results: next,
    correction: { kind: "correction", resultId, reason },
  };
}

function findRoot(parent, id) {
  const key = String(id);
  if (!parent.has(key)) parent.set(key, key);
  if (parent.get(key) !== key) parent.set(key, findRoot(parent, parent.get(key)));
  return parent.get(key);
}

function collapseLinks(bids, links) {
  const parent = new Map();
  for (const pair of links || []) {
    if (!pair || pair.length < 2) continue;
    const a = findRoot(parent, pair[0]);
    const b = findRoot(parent, pair[1]);
    if (a === b) continue;
    if (a < b) parent.set(b, a);
    else parent.set(a, b);
  }
  const groups = new Map();
  for (const bid of bids) {
    const key = parent.has(String(bid.c)) ? findRoot(parent, bid.c) : String(bid.c);
    const list = groups.get(key) || [];
    list.push(bid);
    groups.set(key, list);
  }
  const out = [];
  for (const list of groups.values()) {
    list.sort((a, b) => {
      const d = Number(b.max) - Number(a.max);
      if (d) return d;
      return String(a.at || "").localeCompare(String(b.at || ""));
    });
    out.push(list[0]);
  }
  return out;
}

// Same as close_auction: a character with no posted ledger rows has balance 0. Only a missing map
// (balances null/undefined: a rule-only vector) skips the B11 check.
function balanceOf(balances, id) {
  if (balances == null || typeof balances !== "object") return Number.MAX_SAFE_INTEGER;
  const value = balances[id] ?? balances[String(id)];
  return value == null ? 0 : Number(value);
}

function winnerSlate(pool, k, seedHex, auctionId) {
  if (k <= 0 || !pool.length) return { slots: [], draw: null };
  const ranked = [...pool].sort((a, b) => Number(b.max) - Number(a.max));
  const slots = [];
  let remaining = k;
  let i = 0;
  let draw = null;
  while (remaining > 0 && i < ranked.length) {
    const maxVal = Number(ranked[i].max);
    const group = [];
    while (i < ranked.length && Number(ranked[i].max) === maxVal) {
      group.push(ranked[i]);
      i += 1;
    }
    if (group.length <= remaining) {
      for (const bid of group) slots.push({ bid, fromDraw: false, tieMax: maxVal });
      remaining -= group.length;
      continue;
    }
    const picked = pickDraw(
      group.map((b) => b.c),
      seedHex,
      auctionId,
      remaining,
    );
    draw = picked;
    for (const id of picked.picked) {
      const bid = group.find((row) => String(row.c) === String(id));
      slots.push({ bid, fromDraw: true, tieMax: maxVal });
    }
    remaining = 0;
  }
  return { slots, draw };
}

function noBids() {
  return {
    winners: [{ c: null, price: null, decidedBy: "no_bids", rank: 1 }],
    issues: [],
    draw: null,
    excluded: [],
  };
}

function fillPaying({ pool, k, start, unit, balances, seedHex, auctionId, baseDecided, issues, excluded }) {
  const winners = [];
  let remainingPool = [...pool];
  let usedDraw = null;
  let usedFallback = false;
  let originalPass = true;

  while (winners.length < k && remainingPool.length) {
    const need = originalPass ? k : k - winners.length;
    const { slots, draw } = winnerSlate(remainingPool, need, seedHex, auctionId);
    if (draw && !usedDraw) usedDraw = draw;
    if (!slots.length) break;
    const rankedMax = [...remainingPool].map((b) => Number(b.max)).sort((a, b) => b - a);
    const kthPlus1 = rankedMax.length > need ? rankedMax[need] : null;
    let progressed = false;
    for (const slot of slots) {
      if (winners.length >= k) break;
      const price = slot.fromDraw ? slot.tieMax : proxyPrice(slot.bid, kthPlus1, start, unit);
      if (balanceOf(balances, slot.bid.c) < price) {
        excluded.push({ c: slot.bid.c, reason: "balance_short" });
        usedFallback = true;
        remainingPool = remainingPool.filter((b) => String(b.c) !== String(slot.bid.c));
        originalPass = false;
        progressed = true;
        break;
      }
      let decidedBy = "proxy";
      if (usedFallback) decidedBy = "fallback_balance";
      else if (slot.fromDraw) decidedBy = "draw";
      else if (baseDecided) decidedBy = baseDecided;
      else if (pool.length === 1) decidedBy = "single";
      winners.push({ c: slot.bid.c, price, decidedBy, rank: winners.length + 1 });
      remainingPool = remainingPool.filter((b) => String(b.c) !== String(slot.bid.c));
      progressed = true;
    }
    if (!progressed) break;
    if (winners.length) originalPass = false;
  }

  if (!winners.length) {
    // The pool had bids (decideAuction returns no_bids before this when it is empty), so nobody
    // won only because B11 skipped every bidder. Say that, not "no bids" (2026-11-30 run 4).
    return {
      winners: [{ c: null, price: null, decidedBy: "no_payable", rank: 1 }],
      issues,
      draw: usedDraw,
      excluded,
    };
  }
  return { winners, issues, draw: usedDraw, excluded };
}

export function decideAuction({
  startMinor,
  unit,
  qty,
  rule,
  ruleClasses,
  bids,
  powers,
  classes,
  links,
  balances,
  seedHex,
  auctionId,
}) {
  const start = Number(startMinor);
  const unitN = Number(unit);
  const k = Number(qty) || 1;
  const issues = [];
  let effective = (bids || []).filter((b) => !b.withdrawn && Number(b.max) >= start);
  effective = collapseLinks(effective, links || []);
  if (!effective.length) return noBids();

  const ruleName = rule || "none";
  const excluded = [];
  if (ruleName === "queue") {
    issues.push("queue rule not configured");
  }

  if (ruleName === "combat_power") {
    const withPower = effective.filter((b) => powers?.[b.c] != null && powers[b.c] !== "");
    // §05.3: a bidder without combat power drops out of the priority step. Record it so the result
    // screen can say so. If nobody has power, everyone is recorded and the auction falls to 05.2.
    for (const b of effective) {
      if (!withPower.includes(b)) excluded.push({ c: b.c, reason: "no_power" });
    }
    if (withPower.length) {
      // D99 (062): B11 in the priority order too. Candidates by power, high to low; a power tie is ordered by the
      // public draw (the drawn one, then the rotation after it). A candidate whose balance is below the start price
      // is skipped ('balance_short_power') and the next one is tried. Nobody with power can pay → no_payable.
      const powersDesc = [...new Set(withPower.map((b) => Number(powers[b.c])))].sort((a, b) => b - a);
      let draw = null;
      let skipped = false;
      for (const power of powersDesc) {
        const tied = withPower.filter((b) => Number(powers[b.c]) === power);
        let order = tied.map((b) => String(b.c));
        if (tied.length > 1) {
          const drawn = pickDraw(order, seedHex, auctionId, tied.length);
          if (!draw) draw = drawn;
          order = drawn.picked;
        }
        for (const id of order) {
          if (balanceOf(balances, id) < start) {
            excluded.push({ c: id, reason: "balance_short_power" });
            skipped = true;
            continue;
          }
          const c = tied.find((b) => String(b.c) === id).c;
          const decidedBy = skipped ? "fallback_power" : tied.length > 1 ? "draw" : "priority_power";
          return { winners: [{ c, price: start, decidedBy, rank: 1 }], issues, draw, excluded };
        }
      }
      return {
        winners: [{ c: null, price: null, decidedBy: "no_payable", rank: 1 }],
        issues,
        draw: null,
        excluded,
      };
    }
  }

  let working = effective;
  let baseDecided = "";
  if (ruleName === "class") {
    const wanted = ruleClasses || [];
    const matching = working.filter((b) => wanted.includes(classes?.[b.c]));
    if (matching.length) {
      working = matching;
      baseDecided = "priority_class";
    }
  }

  return fillPaying({
    pool: working,
    k,
    start,
    unit: unitN,
    balances,
    seedHex,
    auctionId,
    baseDecided,
    issues,
    excluded,
  });
}
