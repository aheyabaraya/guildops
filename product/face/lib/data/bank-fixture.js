// Personal bank, withdrawals, item delivery, opening balances (F3, D76). Fixture store.
// Same rules and error codes as product/db/v07/025_personal_bank.sql. Balances are ledger
// sums only; a processed withdrawal is one negative `withdrawal` ledger row.

import { withdrawalKey } from "../write-once.js";
import { recentGuard, rememberGuard } from "./once-fixture.js";

// D99 (062): an auction price comes out of the bank (auction_payment) and a cancelled award puts it back.
const BALANCE_KINDS = new Set(["credit", "adjustment", "withdrawal", "opening", "auction_payment", "auction_refund"]);

function fail(code) {
  const err = new Error(code);
  err.code = code;
  throw err;
}

function today() {
  return new Date().toISOString().slice(0, 10);
}

export function ensureBankState(state) {
  if (state.bankSeeded) return;
  state.bankSeeded = true;
  state.withdrawals = state.withdrawals || [];
  state.itemDeliveries = state.itemDeliveries || [];
  state.openingBatches = state.openingBatches || [];
  state.characterLinks = state.characterLinks || [];
  state.bankSeq = state.bankSeq || 1;
  // Synthetic posted distribution so members have a balance (legacy, no event).
  state.runs.push({
    id: "run-seed-posted",
    guildId: "g-zeus",
    event: "합성 지난 분배",
    contentKind: "boss",
    status: "posted",
    method: "equal_split",
    budget: 500,
    remainder: 0,
    createdBy: "u-zeus-op",
    approvedBy: "u-zeus-ap",
    postedIdemKey: "run-seed-posted",
    ledgerCount: 2,
    lines: [
      { characterId: "c-alpha", amount: 300, kind: "credit" },
      { characterId: "c-bravo", amount: 200, kind: "credit" },
    ],
  });
  // The display history's posted row (home "일 침공 +33", bank split "일 침공 반영됨 33") as a real posted run,
  // so the figures read from the ledger agree with the rows the screens list.
  state.runs.push({
    id: "run-seed-display",
    guildId: "g-zeus",
    event: "일 침공",
    contentKind: "boss",
    status: "posted",
    method: "equal_split",
    budget: 33,
    remainder: 0,
    createdBy: "u-zeus-op",
    approvedBy: "u-zeus-ap",
    postedIdemKey: "run-seed-display",
    ledgerCount: 1,
    lines: [{ characterId: "c-alpha", amount: 33, kind: "credit" }],
  });
  state.ledger.push(
    { id: state.bankSeq++, runId: "run-seed-posted", guildId: "g-zeus", characterId: "c-alpha", amount: 300, kind: "credit", at: "2026-11-20" },
    { id: state.bankSeq++, runId: "run-seed-posted", guildId: "g-zeus", characterId: "c-bravo", amount: 200, kind: "credit", at: "2026-11-20" },
    { id: state.bankSeq++, runId: "run-seed-display", guildId: "g-zeus", characterId: "c-alpha", amount: 33, kind: "credit", at: "2026-11-23" },
  );
  // Synthetic opening-balance draft (from a sheet) waiting for a different approver.
  state.openingBatches.push({
    id: state.bankSeq++,
    guildId: "g-zeus",
    status: "draft",
    source: "sheet",
    createdBy: "u-zeus-op",
    approvedBy: null,
    lines: [{ characterId: "c-charlie", amount: 150 }],
  });
}

function roleOf(state, guildId, userId) {
  return state.memberships.find((row) => row.guildId === guildId && row.userId === userId)?.role || null;
}

function myCharacter(state, guildId, userId) {
  return state.memberships.find((row) => row.guildId === guildId && row.userId === userId)?.characterId || null;
}

function nameOf(state, characterId) {
  return state.characters.find((row) => row.id === characterId)?.name || "이름 없음";
}

export function personalBalance(state, guildId, characterId) {
  return (state.ledger || [])
    .filter((row) => row.guildId === guildId && row.characterId === characterId && BALANCE_KINDS.has(row.kind))
    .reduce((sum, row) => sum + Number(row.amount || 0), 0);
}

function openRequested(state, guildId, characterId) {
  return state.withdrawals
    .filter((row) => row.guildId === guildId && row.characterId === characterId && row.status === "requested")
    .reduce((sum, row) => sum + row.amount, 0);
}

function linked(state, guildId, a, b) {
  return (state.characterLinks || []).some(
    (row) => row.guildId === guildId && ((row.mainId === a && row.altId === b) || (row.mainId === b && row.altId === a)),
  );
}

function positiveInt(value) {
  const n = Number(String(value ?? "").trim());
  return Number.isSafeInteger(n) && n > 0 ? n : null;
}

function winnerOf(state, guildId, auctionId) {
  const auction = (state.auctions || []).find((row) => row.id === auctionId && row.guildId === guildId);
  if (!auction || !(auction.closedAt || auction.status === "closed")) return null;
  const result = (state.auctionResults || []).find(
    (row) => row.auctionId === auctionId && Number(row.rank) === 1 && !row.cancelled && row.characterId,
  );
  return result ? { auction, characterId: result.characterId } : null;
}

// The day a split run belongs to: its event's day, else the day of the ledger rows it posted.
export function dateOfRun(state, run) {
  const event = run.eventId ? (state.attendance || []).find((row) => row.id === run.eventId) : null;
  const at = event?.at || (state.ledger || []).find((row) => row.runId === run.id && row.at)?.at || "";
  return String(at).slice(0, 10);
}

export function bankFixtureMethods(state, bump) {
  ensureBankState(state);
  const touch = () => (typeof bump === "function" ? bump() : undefined);
  return {
    // B5 export rows for one guild, filtered by role here (members: own character only).
    // Split rows carry the date of their event (or, for a legacy run without one, of its ledger rows);
    // ledger rows carry their own date. Same shape as export_rows on Postgres.
    async exportRows(guildId, userId, kind, period) {
      const role = roleOf(state, guildId, userId);
      if (!role) fail("not_member");
      const staff = role === "operator" || role === "approver";
      const me = myCharacter(state, guildId, userId);
      const mine = (characterId) => staff || (me && characterId === me);
      const windowMs = { "1d": 86400e3, "7d": 7 * 86400e3, "30d": 30 * 86400e3 }[period];
      const cutoff = windowMs ? Date.now() - windowMs : null;
      if (kind === "participation") {
        return state.attendance
          .filter((row) => row.guildId === guildId && row.rosterStatus === "confirmed")
          .filter((row) => !cutoff || Date.parse(row.at) >= cutoff)
          .flatMap((row) =>
            row.participants
              .filter((characterId) => mine(characterId))
              .map((characterId) => ({
                date: String(row.at || "").slice(0, 10),
                content: row.contentKind === "siege" ? "공성" : "보탐",
                boss: row.boss || "",
                character: nameOf(state, characterId),
                present: 1,
              })),
          );
      }
      if (kind === "splits") {
        return state.runs
          .filter((run) => run.guildId === guildId && (staff || run.status === "posted"))
          .flatMap((run) =>
            run.lines
              .filter((line) => (line.characterId ? mine(line.characterId) : staff))
              .map((line) => ({
                date: dateOfRun(state, run),
                content: run.contentKind === "siege" ? "공성" : "보탐",
                boss: run.event || "",
                method: run.method || "",
                character: line.characterId ? nameOf(state, line.characterId) : "길드 잔여",
                amount: Number(line.amount),
                status: run.status === "posted" ? "반영됨" : "계산됨",
              })),
          );
      }
      if (kind === "ledger") {
        return state.ledger
          .filter((row) => row.guildId === guildId && BALANCE_KINDS.has(row.kind) && mine(row.characterId))
          .map((row) => ({
            date: String(row.at || "").slice(0, 10),
            kind: row.kind,
            character: nameOf(state, row.characterId),
            amount: Number(row.amount),
            confirmed: "",
          }));
      }
      if (kind === "balances") {
        const ids = [...new Set(state.characters.filter((row) => row.guildId === guildId).map((row) => row.id))].filter((id) => mine(id));
        return ids.map((characterId) => ({
          character: nameOf(state, characterId),
          balance: state.ledger
            .filter((row) => row.guildId === guildId && row.characterId === characterId && BALANCE_KINDS.has(row.kind))
            .reduce((sum, row) => sum + Number(row.amount), 0),
          requested: state.withdrawals
            .filter((row) => row.guildId === guildId && row.characterId === characterId && row.status === "requested")
            .reduce((sum, row) => sum + Number(row.amount), 0),
        }));
      }
      fail("bad_export_kind");
    },
    async bankPersonal(guildId, userId) {
      const role = roleOf(state, guildId, userId);
      if (!role) fail("not_member");
      const me = myCharacter(state, guildId, userId);
      const staff = role === "operator" || role === "approver";
      const entries = me
        ? state.ledger
            .filter((row) => row.guildId === guildId && row.characterId === me && BALANCE_KINDS.has(row.kind))
            .slice()
            .reverse()
            .slice(0, 50)
            .map((row) => ({
              id: row.id ?? 0,
              date: row.at || today(),
              kind: row.kind,
              amount_minor: Number(row.amount),
              confirmed:
                row.kind === "withdrawal"
                  ? Boolean(state.withdrawals.find((w) => w.id === row.withdrawalId)?.confirmedAt)
                  : true,
            }))
        : [];
      const characters = state.characters.filter((row) => row.guildId === guildId);
      return {
        role,
        me: me
          ? {
              character_id: me,
              name: nameOf(state, me),
              balance_minor: personalBalance(state, guildId, me),
              open_request_minor: openRequested(state, guildId, me),
              entries,
            }
          : null,
        requests: state.withdrawals
          .filter((row) => row.guildId === guildId && row.requestedBy === userId)
          .slice()
          .reverse()
          .map((row) => ({
            id: row.id,
            amount_minor: row.amount,
            receive_name: nameOf(state, row.receiveCharacterId),
            status: row.status,
            reason: row.rejectReason || null,
            confirmed: Boolean(row.confirmedAt),
            date: row.requestedAt.slice(0, 10),
          })),
        receivable: me
          ? characters
              .filter((row) => row.id === me || linked(state, guildId, me, row.id))
              .map((row) => ({ character_id: row.id, name: row.name }))
          : [],
        members: staff
          ? characters.slice(0, 300).map((row) => ({
              character_id: row.id,
              name: row.name,
              balance_minor: personalBalance(state, guildId, row.id),
              open_request_minor: openRequested(state, guildId, row.id),
            }))
          : null,
      };
    },
    async operatorInbox(guildId, userId) {
      const role = roleOf(state, guildId, userId);
      if (role !== "operator" && role !== "approver") fail("not_staff");
      const now = Date.now();
      const active = state.itemDeliveries.filter((row) => row.guildId === guildId && !row.undoneAt);
      return {
        withdrawals_open: state.withdrawals
          .filter((row) => row.guildId === guildId && row.status === "requested")
          .map((row) => ({
            id: row.id,
            name: nameOf(state, row.characterId),
            receive_name: nameOf(state, row.receiveCharacterId),
            amount_minor: row.amount,
            date: row.requestedAt.slice(0, 10),
          })),
        withdrawals_unconfirmed: state.withdrawals
          .filter((row) => row.guildId === guildId && row.status === "processed" && !row.confirmedAt)
          .map((row) => ({
            id: row.id,
            name: nameOf(state, row.characterId),
            amount_minor: row.amount,
            processed_by_me: row.processedBy === userId,
            date: (row.processedAt || "").slice(0, 10),
          })),
        deliveries_open: (state.auctions || [])
          .filter((auction) => auction.guildId === guildId)
          .map((auction) => ({ auction, won: winnerOf(state, guildId, auction.id) }))
          .filter(({ auction, won }) => won && !active.some((row) => row.auctionId === auction.id))
          .map(({ auction, won }) => ({
            auction_id: auction.id,
            item: auction.itemName,
            winner: nameOf(state, won.characterId),
          })),
        deliveries_done: active.map((row) => ({
          id: row.id,
          item: (state.auctions || []).find((a) => a.id === row.auctionId)?.itemName || "",
          winner: nameOf(state, row.characterId),
          confirmed: Boolean(row.confirmedAt),
          delivered_by_me: row.deliveredBy === userId,
        })),
        auctions_to_close: (state.auctions || [])
          .filter(
            (a) =>
              a.guildId === guildId &&
              a.status === "open" &&
              !a.closedAt &&
              a.closesAt &&
              Date.parse(a.closesAt) <= now,
          )
          .map((a) => ({ auction_id: a.id, item: a.itemName })),
        opening_batches: state.openingBatches
          .filter((row) => row.guildId === guildId && row.status === "draft")
          .map((row) => ({
            id: row.id,
            source: row.source,
            lines: row.lines.length,
            total_minor: row.lines.reduce((sum, line) => sum + line.amount, 0),
            created_by_me: row.createdBy === userId,
          })),
      };
    },
    async requestWithdrawal({ guildId, actorId, characterId, receiveCharacterId, amountMinor }) {
      const me = myCharacter(state, guildId, actorId);
      if (!me || me !== characterId) fail("not_own_character");
      const receive = receiveCharacterId || characterId;
      if (receive !== characterId && !linked(state, guildId, characterId, receive)) fail("receive_not_linked");
      const amount = positiveInt(amountMinor);
      if (!amount) fail("amount_invalid");
      // SQL 045 request_withdrawal_once: the same amount to the same character within 60 seconds.
      const onceKey = withdrawalKey({ characterId, receiveCharacterId: receive, amountMinor: amount });
      const repeat = recentGuard(state, { guildId, actorId, action: "withdrawal_request", key: onceKey });
      const live = repeat && state.withdrawals.find((w) => w.id === repeat.target && w.status === "requested");
      if (live) return { ok: true, id: live.id, duplicate: true };
      if (amount > personalBalance(state, guildId, characterId) - openRequested(state, guildId, characterId)) {
        fail("insufficient_balance");
      }
      const row = {
        id: state.bankSeq++,
        guildId,
        characterId,
        receiveCharacterId: receive,
        amount,
        status: "requested",
        rejectReason: null,
        requestedBy: actorId,
        requestedAt: new Date().toISOString(),
        processedBy: null,
        processedAt: null,
        confirmedBy: null,
        confirmedAt: null,
      };
      state.withdrawals.push(row);
      rememberGuard(state, { guildId, actorId, action: "withdrawal_request", key: onceKey, target: row.id });
      touch();
      return { ok: true, id: row.id };
    },
    async cancelWithdrawal({ guildId, actorId, id }) {
      const row = state.withdrawals.find((w) => w.guildId === guildId && w.id === Number(id));
      if (!row || row.requestedBy !== actorId || row.status !== "requested") fail("withdrawal_not_open");
      row.status = "cancelled";
      touch();
      return { ok: true };
    },
    async processWithdrawal({ guildId, actorId, id }) {
      if (roleOf(state, guildId, actorId) !== "operator") fail("not_operator");
      const row = state.withdrawals.find((w) => w.guildId === guildId && w.id === Number(id));
      if (!row || row.status !== "requested") fail("withdrawal_not_open");
      if (row.amount > personalBalance(state, guildId, row.characterId)) fail("insufficient_balance");
      const entry = {
        id: state.bankSeq++,
        runId: null,
        guildId,
        characterId: row.characterId,
        amount: -row.amount,
        kind: "withdrawal",
        withdrawalId: row.id,
        createdBy: actorId,
        at: today(),
      };
      state.ledger.push(entry);
      row.status = "processed";
      row.processedBy = actorId;
      row.processedAt = new Date().toISOString();
      row.ledgerEntryId = entry.id;
      touch();
      return { ok: true, ledgerEntryId: entry.id };
    },
    async rejectWithdrawal({ guildId, actorId, id, reason }) {
      if (roleOf(state, guildId, actorId) !== "operator") fail("not_operator");
      const text = String(reason || "").trim();
      if (!text) fail("reason_required");
      const row = state.withdrawals.find((w) => w.guildId === guildId && w.id === Number(id));
      if (!row || row.status !== "requested") fail("withdrawal_not_open");
      row.status = "rejected";
      row.rejectReason = text.slice(0, 200);
      row.processedBy = actorId;
      row.processedAt = new Date().toISOString();
      touch();
      return { ok: true };
    },
    async confirmWithdrawal({ guildId, actorId, id }) {
      if (roleOf(state, guildId, actorId) !== "approver") fail("not_approver");
      const row = state.withdrawals.find((w) => w.guildId === guildId && w.id === Number(id));
      if (!row || row.status !== "processed") fail("withdrawal_not_processed");
      if (row.processedBy === actorId) fail("approver_must_differ");
      if (!row.confirmedAt) {
        row.confirmedBy = actorId;
        row.confirmedAt = new Date().toISOString();
      }
      touch();
      return { ok: true };
    },
    async markItemDelivered({ guildId, actorId, auctionId }) {
      if (roleOf(state, guildId, actorId) !== "operator") fail("not_operator");
      const won = winnerOf(state, guildId, auctionId);
      if (!won) fail("task_not_ready");
      const existing = state.itemDeliveries.find((row) => row.guildId === guildId && row.auctionId === auctionId && !row.undoneAt);
      if (existing) return { ok: true, id: existing.id, duplicate: true };
      const row = {
        id: state.bankSeq++,
        guildId,
        auctionId,
        characterId: won.characterId,
        deliveredBy: actorId,
        deliveredAt: new Date().toISOString(),
        confirmedBy: null,
        confirmedAt: null,
        undoneAt: null,
      };
      state.itemDeliveries.push(row);
      touch();
      return { ok: true, id: row.id };
    },
    async undoItemDelivered({ guildId, actorId, deliveryId }) {
      if (roleOf(state, guildId, actorId) !== "operator") fail("not_operator");
      const row = state.itemDeliveries.find((d) => d.guildId === guildId && d.id === Number(deliveryId));
      if (!row || row.undoneAt || row.confirmedAt) fail("delivery_not_open");
      row.undoneAt = new Date().toISOString();
      row.undoneBy = actorId;
      touch();
      return { ok: true };
    },
    async confirmItemDelivery({ guildId, actorId, deliveryId }) {
      if (roleOf(state, guildId, actorId) !== "approver") fail("not_approver");
      const row = state.itemDeliveries.find((d) => d.guildId === guildId && d.id === Number(deliveryId) && !d.undoneAt);
      if (!row) fail("delivery_not_open");
      if (row.deliveredBy === actorId) fail("approver_must_differ");
      if (!row.confirmedAt) {
        row.confirmedBy = actorId;
        row.confirmedAt = new Date().toISOString();
      }
      touch();
      return { ok: true };
    },
    async proposeOpeningBalances({ guildId, actorId, source, lines }) {
      if (roleOf(state, guildId, actorId) !== "operator") fail("not_operator");
      if (state.openingBatches.some((row) => row.guildId === guildId && (row.status === "draft" || row.status === "posted"))) {
        fail("opening_already_posted");
      }
      const clean = (lines || [])
        .map((line) => ({ characterId: String(line.characterId || line.character_id || ""), amount: Number(line.amount ?? line.amount_minor) }))
        .filter((line) => line.characterId && Number.isSafeInteger(line.amount));
      if (!clean.length) fail("opening_lines_required");
      const row = {
        id: state.bankSeq++,
        guildId,
        status: "draft",
        source: source === "sheet" ? "sheet" : "manual",
        createdBy: actorId,
        approvedBy: null,
        lines: clean,
      };
      state.openingBatches.push(row);
      touch();
      return { ok: true, id: row.id };
    },
    async decideOpeningBalances({ guildId, actorId, batchId, approve }) {
      if (roleOf(state, guildId, actorId) !== "approver") fail("not_approver");
      const row = state.openingBatches.find((b) => b.guildId === guildId && b.id === Number(batchId));
      if (!row || row.status !== "draft") fail("opening_not_draft");
      if (row.createdBy === actorId) fail("approver_must_differ");
      row.approvedBy = actorId;
      if (approve) {
        for (const line of row.lines) {
          state.ledger.push({
            id: state.bankSeq++,
            runId: null,
            guildId,
            characterId: line.characterId,
            amount: line.amount,
            kind: "opening",
            openingBatchId: row.id,
            createdBy: actorId,
            at: today(),
          });
        }
        row.status = "posted";
      } else {
        row.status = "rejected";
      }
      touch();
      return { ok: true };
    },
  };
}
