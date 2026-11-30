import { resolveGuildAccess } from "./access.js";
import { backendName, hash } from "./session.js";
import { getSql, wrapSql } from "./postgres.js";
import { getStore } from "./store.js";

export function noStoreJson(body, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: {
      "content-type": "application/json",
      "Cache-Control": "no-store",
    },
  });
}

function liveFromPacked(packed) {
  if (!packed) return null;
  const closed = Boolean(packed.closedAt) || packed.status === "closed";
  const first = packed.results?.[0];
  return {
    status: packed.status,
    closes_at: packed.closesAt || null,
    bid_count: Number(packed.bidCount) || 0,
    my_bid: packed.myBid ? { min: packed.myBid.min, max: packed.myBid.max } : null,
    rule: packed.rule || "none",
    seed_hash: closed ? packed.seedHash || null : null,
    result: closed && first
      ? {
          character_id: first.characterId || null,
          price_minor: first.price ?? null,
          decided_by: first.decidedBy || null,
        }
      : null,
    closed,
  };
}

export async function postgresAuctionLive({ sql, cookieValue, guild, auctionId } = {}) {
  const client = sql ? wrapSql(sql) : getSql();
  const tokenHash = cookieValue ? hash(cookieValue) : null;
  const rows = await client`select guildops_v07.auction_live(${tokenHash}, ${guild}, ${auctionId}) as r`;
  const raw = rows?.[0]?.r ?? rows?.[0];
  if (raw && typeof raw === "string") return JSON.parse(raw);
  return raw;
}

export async function fixtureAuctionLive(store, { cookieValue, guild, auctionId, roleHint } = {}) {
  const access = await resolveGuildAccess({
    guildId: guild,
    cookieValue,
    roleHint,
    store,
  });
  if (!access.ok) return { ok: false, status: access.status };
  const row = (store.state?.auctions || []).find((item) => item.id === auctionId);
  if (!row || row.guildId !== guild) return { ok: false, status: 404 };
  if (typeof store.auctionDetail !== "function") return { ok: false, status: 404 };
  const packed = await store.auctionDetail(auctionId, access.session?.userId || "");
  const live = liveFromPacked(packed);
  if (!live) return { ok: false, status: 404 };
  return { ok: true, status: 200, ...live };
}

export async function auctionLiveRead(opts = {}) {
  const store = opts.store || getStore();
  const backend = opts.backend || store.name || backendName();
  if (backend === "postgres") {
    const payload = await postgresAuctionLive({
      sql: opts.sql,
      cookieValue: opts.cookieValue,
      guild: opts.guild,
      auctionId: opts.auctionId,
    });
    if (!payload) return { ok: false, status: 404 };
    if (payload.ok === false) return payload;
    const closed = payload.status === "closed";
    // The read model returns the hash early; the screen payload keeps it (and the seed) until close.
    const { seed_hash: hashAll, seed: seedAll, ...rest } = payload;
    return {
      ok: true,
      status: 200,
      ...rest,
      seed_hash: closed ? hashAll ?? null : null,
      ...(closed && seedAll ? { seed: seedAll } : {}),
    };
  }
  return fixtureAuctionLive(store, opts);
}
