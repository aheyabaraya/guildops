import { createHash, randomBytes, randomUUID } from "node:crypto";

import { applyCancel, checkPlaceBid, decideAuction } from "../bids/rules.js";
import { listedLoot } from "../bids/auto-open.js";
import { bidEligibilityOf } from "../bids/eligibility.js";
import { ACTOR } from "../fixture.js";
import { auctionKey } from "../write-once.js";
import { recentGuard, rememberGuard } from "./once-fixture.js";

function fail(code) {
  const err = new Error(code);
  err.code = code;
  throw err;
}

function asHex(value) {
  if (value == null) return "";
  if (typeof value === "string") return value;
  return Buffer.from(value).toString("hex");
}

function ensure(state) {
  if (state.bidReady) return;
  state.bidReady = true;
  state.auctions = state.auctions || [];
  state.bidRows = state.bidRows || [];
  state.auctionResults = state.auctionResults || [];
  state.draws = state.draws || [];
  state.loot = state.loot || [];
  state.bidEvents = state.bidEvents || [];
  state.bidCharacters = state.bidCharacters || [];
  state.bidParticipations = state.bidParticipations || [];
  state.links = state.links || [];
  state.issues = state.issues || [];
  state.corrections = state.corrections || [];
  state.auctionExclusions = state.auctionExclusions || [];
  state.resultSeq = state.resultSeq || 1;
  for (const id of Object.keys(state.policies || {})) {
    if (state.policies[id].bidEligibility == null) {
      state.policies[id].bidEligibility = "participants";
    }
  }
  const closedSeed = Buffer.alloc(32, 1);
  state.bidEvents.push(
    { id: "e-open", guildId: "g-zeus", boss: "synthetic-open-boss" },
    { id: "e-sealed", guildId: "g-zeus", boss: "synthetic-sealed-boss" },
  );
  state.bidCharacters.push(
    { id: "c-alpha", guildId: "g-zeus", ownerUserId: ACTOR.member, className: "딜러" },
    { id: "c-bravo", guildId: "g-zeus", ownerUserId: ACTOR.operator, className: "딜러" },
    { id: "c-charlie", guildId: "g-zeus", ownerUserId: ACTOR.approver, className: "힐러" },
    { id: "c-alpha-alt", guildId: "g-zeus", ownerUserId: ACTOR.member, className: "딜러" },
  );
  state.bidParticipations.push(
    { eventId: "e-open", characterId: "c-alpha", status: "present" },
    { eventId: "e-open", characterId: "c-bravo", status: "present" },
    { eventId: "e-open", characterId: "c-charlie", status: "present" },
    { eventId: "e-sealed", characterId: "c-bravo", status: "present" },
  );
  state.loot.push({
    id: 1,
    guildId: "g-zeus",
    eventId: "e-open",
    itemName: "synthetic-loot-ring",
    grade: "희귀",
    category: "장신구",
  });
  state.itemCategoryRules = state.itemCategoryRules || [
    { guildId: "g-zeus", category: "synthetic-class-cat", rule: "class", ruleClasses: ["딜러"] },
  ];
  state.lootSeq = state.lootSeq || 2;
  const openSeed = randomBytes(32);
  const sealedSeed = randomBytes(32);
  state.auctions.push(
    {
      id: "a-open",
      guildId: "g-zeus",
      eventId: "e-open",
      itemName: "synthetic-open-item",
      grade: "희귀",
      category: "장신구",
      startMinor: 2000,
      qty: 1,
      unitMinor: 100,
      status: "open",
      rule: "none",
      ruleClasses: [],
      closesAt: new Date(Date.now() + 864e5).toISOString(),
      closedAt: null,
      seed: openSeed,
      seedHash: createHash("sha256").update(openSeed).digest(),
      createdBy: ACTOR.operator,
      lootId: 1,
    },
    {
      id: "a-sealed",
      guildId: "g-zeus",
      eventId: "e-sealed",
      itemName: "synthetic-sealed-item",
      grade: "영웅",
      category: "무기",
      startMinor: 2000,
      qty: 1,
      unitMinor: 100,
      status: "open",
      rule: "none",
      ruleClasses: [],
      closesAt: new Date(Date.now() + 864e5).toISOString(),
      closedAt: null,
      seed: sealedSeed,
      seedHash: createHash("sha256").update(sealedSeed).digest(),
      createdBy: ACTOR.operator,
      lootId: null,
    },
    {
      id: "a-closed",
      guildId: "g-zeus",
      eventId: "e-open",
      itemName: "synthetic-closed-item",
      grade: "희귀",
      category: "장신구",
      startMinor: 2000,
      qty: 1,
      unitMinor: 100,
      status: "closed",
      rule: "none",
      ruleClasses: [],
      closesAt: new Date(Date.now() - 3600e3).toISOString(),
      closedAt: new Date().toISOString(),
      seed: closedSeed,
      seedHash: createHash("sha256").update(closedSeed).digest(),
      createdBy: ACTOR.operator,
      lootId: null,
    },
  );
  state.bidRows.push(
    {
      auctionId: "a-closed",
      characterId: "c-alpha",
      min: 2500,
      max: 3200,
      at: "2026-11-24T00:00:00Z",
      withdrawn: false,
    },
    {
      auctionId: "a-closed",
      characterId: "c-bravo",
      min: 2600,
      max: 3000,
      at: "2026-11-24T00:00:01Z",
      withdrawn: false,
    },
  );
  state.auctionResults.push({
    id: state.resultSeq++,
    guildId: "g-zeus",
    auctionId: "a-closed",
    characterId: "c-alpha",
    priceMinor: 3100,
    rank: 1,
    decidedBy: "proxy",
    cancelled: false,
  });
}

function roleOf(state, userId, guildId) {
  return state.memberships.find((row) => row.userId === userId && row.guildId === guildId)?.role || "";
}

function ownedIds(state, userId, guildId) {
  return state.bidCharacters.filter((row) => row.ownerUserId === userId && row.guildId === guildId).map((row) => row.id);
}

function characterOf(state, characterId) {
  return state.bidCharacters.find((row) => row.id === characterId) || null;
}

function auctionOf(state, auctionId) {
  return state.auctions.find((row) => row.id === auctionId) || null;
}

function isClosed(auction) {
  return Boolean(auction.closedAt) || auction.status === "closed" || (auction.closesAt && Date.parse(auction.closesAt) <= Date.now());
}

function eligible(state, auction, characterId) {
  const policy = state.policies[auction.guildId] || {};
  const mode = policy.bidEligibility || "participants";
  if (mode === "members") {
    return Boolean(characterOf(state, characterId));
  }
  return state.bidParticipations.some(
    (row) => row.eventId === auction.eventId && row.characterId === characterId && row.status === "present",
  );
}

function balancesOf(state, guildId) {
  const out = {};
  for (const row of state.ledger || []) {
    if (row.guildId !== guildId || !row.characterId) continue;
    out[row.characterId] = (out[row.characterId] || 0) + Number(row.amount);
  }
  return out;
}

function powersOf(state) {
  return { ...(state.powers || {}) };
}

function classesOf(state, guildId) {
  const out = {};
  for (const row of state.bidCharacters) {
    if (row.guildId === guildId) out[row.id] = row.className;
  }
  return out;
}

function linksOf(state, guildId) {
  return (state.links || []).filter((row) => row.guildId === guildId).map((row) => [row.mainId, row.altId]);
}

function findLoot(state, lootId) {
  if (lootId == null || lootId === "") return null;
  return (
    (state.loot || []).find((row) => String(row.id) === String(lootId)) ||
    (state.lootRecords || []).find((row) => String(row.id) === String(lootId)) ||
    null
  );
}

function guildLoot(state, guildId) {
  const byId = new Map();
  for (const row of [...(state.loot || []), ...(state.lootRecords || [])]) {
    if (row.guildId !== guildId) continue;
    if (!byId.has(String(row.id))) byId.set(String(row.id), { ...row });
  }
  return [...byId.values()];
}

// Character name for the revealed bids and results; the id only when the fixture has no name.
function nameOf(state, characterId) {
  if (!characterId) return "";
  const row = (state.characters || []).find((item) => item.id === characterId);
  return row?.name || "";
}

function packAuction(state, auction, userId) {
  const closed = Boolean(auction.closedAt) || auction.status === "closed";
  // Item photo attached to this auction, while it lives (D70). Members see it too.
  const photo = (state.tempImages || []).find((row) => row.auctionId === auction.id && row.purpose === "item_photo" && new Date(row.expiresAt).getTime() > Date.now());
  const photoId = photo ? photo.id : null;
  const mine = ownedIds(state, userId, auction.guildId);
  const rows = state.bidRows.filter((row) => row.auctionId === auction.id);
  const visible = closed ? rows : rows.filter((row) => mine.includes(row.characterId));
  const myBid = rows.find((row) => mine.includes(row.characterId) && !row.withdrawn) || null;
  const results = state.auctionResults.filter((row) => row.auctionId === auction.id);
  const excluded = closed ? state.auctionExclusions.filter((row) => row.auctionId === auction.id) : [];
  const draw = state.draws.find((row) => row.auctionId === auction.id) || null;
  return {
    id: auction.id,
    photoId,
    item: auction.itemName,
    grade: auction.grade || "",
    category: auction.category || "",
    startMinor: auction.startMinor,
    qty: auction.qty,
    unitMinor: auction.unitMinor,
    status: auction.status,
    closesAt: auction.closesAt,
    closedAt: auction.closedAt,
    rule: auction.rule,
    ruleClasses: auction.ruleClasses || [],
    bidCount: rows.filter((row) => !row.withdrawn).length,
    // Seed and its hash stay out of every payload until close (D50-D60 public draw).
    seedHash: closed ? asHex(auction.seedHash) : "",
    seed: closed ? asHex(auction.seed) : null,
    myBid: myBid ? { min: myBid.min, max: myBid.max, characterId: myBid.characterId } : null,
    bids: visible.map((row) => ({
      characterId: row.characterId,
      name: nameOf(state, row.characterId),
      min: row.min,
      max: row.max,
      withdrawn: row.withdrawn,
    })),
    results: results.map((row) => ({
      id: row.id,
      characterId: row.characterId,
      name: nameOf(state, row.characterId),
      price: row.priceMinor,
      rank: row.rank,
      decidedBy: row.decidedBy,
      cancelled: row.cancelled,
      cancelReason: row.cancelReason || "",
      paidFromBank: Boolean(row.paidFromBank),
    })),
    excluded: excluded.map((row) => ({
      characterId: row.characterId,
      name: nameOf(state, row.characterId),
      reason: row.reason,
    })),
    draw: draw
      ? {
          seedCommit: asHex(draw.seedCommit),
          seedReveal: closed ? asHex(draw.seedReveal) : null,
          winnerId: draw.winnerCharacterId,
          drawnAt: draw.drawnAt,
        }
      : null,
    eventId: auction.eventId,
    lootId: auction.lootId,
  };
}

export function bidsFixtureMethods(state) {
  ensure(state);
  return {
    async listAuctions(guildId, userId) {
      const role = roleOf(state, userId, guildId);
      const auctions = state.auctions.filter((row) => row.guildId === guildId).map((row) => packAuction(state, row, userId));
      const loot =
        role === "operator" ? listedLoot(guildLoot(state, guildId), auctions) : [];
      const characterId = state.memberships.find((row) => row.userId === userId && row.guildId === guildId)?.characterId || "";
      return { auctions, loot, characterId, bidEligibility: bidEligibilityOf(state.policies?.[guildId]?.bidEligibility) };
    },
    // 입찰 자격 정책(participants 기본, members). 카드의 규칙 문장과 bid_not_eligible 거절 문장이 읽는다.
    async bidEligibility(guildId) {
      return bidEligibilityOf(state.policies?.[guildId]?.bidEligibility);
    },
    async auctionDetail(auctionId, userId) {
      const auction = auctionOf(state, auctionId);
      if (!auction) return null;
      return packAuction(state, auction, userId);
    },
    async openAuction({ guildId, eventId, lootId, item, category, qty, startMinor, actorId }) {
      if (roleOf(state, actorId, guildId) !== "operator") fail("not_operator");
      const policy = state.policies[guildId] || {};
      const loot = findLoot(state, lootId);
      const itemName = item || loot?.itemName || "";
      if (itemName === "synthetic-fail-open") fail("open_failed");
      if (lootId) {
        const existing = state.auctions.find((row) => String(row.lootId) === String(lootId));
        if (existing) return { ok: true, id: existing.id, duplicate: true };
      }
      // SQL 045 open_auction_once: the same item, kind and qty from the same operator within 60 seconds.
      const onceKey = auctionKey({ item: itemName, category, qty, lootId });
      const repeat = recentGuard(state, { guildId, actorId, action: "auction_open", key: onceKey });
      const live = repeat && state.auctions.find((row) => row.id === repeat.target && row.status === "open");
      if (live) return { ok: true, id: live.id, duplicate: true };
      let rule = "none";
      let ruleClasses = [];
      const found = (state.itemCategoryRules || []).find((row) => row.guildId === guildId && row.category === category);
      if (found) {
        rule = found.rule;
        ruleClasses = found.ruleClasses || [];
      } else if (String(category || "").includes("스킬")) {
        rule = "combat_power";
      }
      const seed = randomBytes(32);
      const row = {
        id: randomUUID(),
        guildId,
        eventId: eventId || loot?.eventId || "e-open",
        itemName,
        grade: loot?.grade || "",
        category: category || loot?.category || "",
        startMinor: Number(startMinor) || 0,
        qty: Number(qty) || 1,
        unitMinor: 100,
        status: "open",
        rule,
        ruleClasses,
        closesAt: new Date(Date.now() + 24 * 3600e3).toISOString(),
        closedAt: null,
        seed,
        seedHash: createHash("sha256").update(seed).digest(),
        createdBy: actorId,
        lootId: lootId || null,
      };
      void policy;
      state.auctions.push(row);
      rememberGuard(state, { guildId, actorId, action: "auction_open", key: onceKey, target: row.id });
      return { ok: true, id: row.id };
    },
    async placeBid({ auctionId, characterId, min, max, actorId }) {
      const auction = auctionOf(state, auctionId);
      if (!auction) fail("auction_missing");
      const character = characterOf(state, characterId);
      const role = roleOf(state, actorId, auction.guildId);
      if (!character || (character.ownerUserId !== actorId && role !== "operator")) fail("bid_not_eligible");
      const placed = checkPlaceBid({
        min,
        max,
        start: auction.startMinor,
        closed: isClosed(auction),
        eligible: eligible(state, auction, characterId),
      });
      const existing = state.bidRows.find((row) => row.auctionId === auctionId && row.characterId === characterId);
      if (existing) {
        existing.min = placed.min;
        existing.max = placed.max;
        existing.at = new Date().toISOString();
        existing.withdrawn = false;
      } else {
        state.bidRows.push({
          auctionId,
          characterId,
          min: placed.min,
          max: placed.max,
          at: new Date().toISOString(),
          withdrawn: false,
        });
      }
      return { ok: true };
    },
    async withdrawBid({ auctionId, characterId, actorId }) {
      const auction = auctionOf(state, auctionId);
      if (!auction) fail("auction_missing");
      if (isClosed(auction)) fail("auction_closed");
      const character = characterOf(state, characterId);
      const role = roleOf(state, actorId, auction.guildId);
      if (!character || (character.ownerUserId !== actorId && role !== "operator")) fail("bid_not_eligible");
      const existing = state.bidRows.find((row) => row.auctionId === auctionId && row.characterId === characterId);
      if (existing) existing.withdrawn = true;
      return { ok: true };
    },
    async closeAuction({ auctionId, actorId }) {
      const auction = auctionOf(state, auctionId);
      if (!auction) fail("auction_missing");
      if (roleOf(state, actorId, auction.guildId) !== "operator") fail("not_operator");
      if (auction.status === "closed" || auction.closedAt) {
        return { ok: true, count: state.auctionResults.filter((row) => row.auctionId === auctionId).length };
      }
      const decision = decideAuction({
        startMinor: auction.startMinor,
        unit: auction.unitMinor,
        qty: auction.qty,
        rule: auction.rule,
        ruleClasses: auction.ruleClasses,
        bids: state.bidRows
          .filter((row) => row.auctionId === auctionId)
          .map((row) => ({ c: row.characterId, min: row.min, max: row.max, at: row.at, withdrawn: row.withdrawn })),
        powers: powersOf(state),
        classes: classesOf(state, auction.guildId),
        links: linksOf(state, auction.guildId),
        balances: balancesOf(state, auction.guildId),
        seedHex: asHex(auction.seed),
        auctionId: auction.id,
      });
      auction.status = "closed";
      auction.closedAt = new Date().toISOString();
      for (const winner of decision.winners) {
        const id = state.resultSeq++;
        // D99 (062): the winner pays the price from the guild bank: one negative auction_payment ledger row.
        const paid = Boolean(winner.c) && Number(winner.price) > 0;
        state.auctionResults.push({
          id,
          guildId: auction.guildId,
          auctionId: auction.id,
          characterId: winner.c,
          priceMinor: winner.price,
          rank: winner.rank,
          decidedBy: winner.decidedBy,
          cancelled: false,
          paidFromBank: paid,
        });
        if (paid) {
          state.ledger.push({
            guildId: auction.guildId,
            characterId: winner.c,
            amount: -Number(winner.price),
            kind: "auction_payment",
            auctionResultId: id,
            at: new Date().toISOString(),
          });
        }
      }
      if (decision.draw && decision.winners.some((row) => row.c)) {
        state.draws.push({
          guildId: auction.guildId,
          auctionId: auction.id,
          seedCommit: auction.seedHash,
          seedReveal: auction.seed,
          // Same as close_auction: the draw's own pick, which B11 may have skipped afterwards.
          winnerCharacterId: decision.draw.winner ?? decision.winners[0]?.c,
          drawnAt: new Date().toISOString(),
        });
      }
      for (const row of decision.excluded || []) {
        state.auctionExclusions.push({ guildId: auction.guildId, auctionId: auction.id, characterId: row.c, reason: row.reason });
      }
      for (const detail of decision.issues || []) {
        state.issues.push({ guildId: auction.guildId, code: "queue_rule", detail, status: "open" });
      }
      return { ok: true, count: decision.winners.length };
    },
    async extendAuction({ auctionId, actorId, hours }) {
      const auction = auctionOf(state, auctionId);
      if (!auction) fail("auction_missing");
      if (roleOf(state, actorId, auction.guildId) !== "operator") fail("not_operator");
      if (isClosed(auction)) fail("auction_closed");
      const add = (Number(hours) || 24) * 3600e3;
      auction.closesAt = new Date(Date.parse(auction.closesAt || Date.now()) + add).toISOString();
      return { ok: true, closesAt: auction.closesAt };
    },
    async cancelAuctionResult({ resultId, reason, actorId }) {
      const row = state.auctionResults.find((item) => String(item.id) === String(resultId));
      if (!row) fail("result_missing");
      if (roleOf(state, actorId, row.guildId) !== "operator") fail("not_operator");
      const cancelled = applyCancel(state.auctionResults, resultId, reason);
      state.auctionResults = cancelled.results;
      state.corrections.push(cancelled.correction);
      // D99 (062): a cancelled award gives the price back to the winner's bank, once.
      const charge = state.ledger.find((item) => item.kind === "auction_payment" && String(item.auctionResultId) === String(resultId));
      const refunded = state.ledger.some((item) => item.kind === "auction_refund" && String(item.auctionResultId) === String(resultId));
      if (charge && !refunded) {
        state.ledger.push({ ...charge, amount: -Number(charge.amount), kind: "auction_refund", at: new Date().toISOString() });
      }
      return { ok: true };
    },
  };
}
