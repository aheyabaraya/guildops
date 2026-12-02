import { bidEligibilityOf } from "../bids/eligibility.js";

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

function asHex(value) {
  if (value == null) return "";
  if (typeof value === "string") return value;
  return Buffer.from(value).toString("hex");
}

export function packRow(row, bids, results, draw, bidCount, excluded = []) {
  const closed = Boolean(row.closed_at);
  return {
    id: String(row.id),
    item: row.item_name,
    grade: row.grade || "",
    category: row.category || "",
    startMinor: Number(row.start_minor),
    qty: Number(row.qty) || 1,
    unitMinor: Number(row.unit_minor) || 100,
    status: row.status,
    closesAt: row.closes_at,
    closedAt: row.closed_at,
    rule: row.rule,
    ruleClasses: row.rule_classes || [],
    bidCount,
    // Seed and its hash stay out of every payload until close (D50-D60 public draw).
    seedHash: closed ? asHex(row.seed_hash) : "",
    seed: closed ? asHex(row.seed) : null,
    myBid: bids.find((item) => !item.withdrawn) || null,
    bids,
    results,
    // Why the close left a bidder out (042 auction_exclusions). Empty before close and for old closes.
    excluded: closed ? excluded : [],
    draw,
    eventId: row.event_id ? String(row.event_id) : "",
    lootId: row.loot_record_id == null ? null : Number(row.loot_record_id),
  };
}

export function bidsPostgresMethods(asUser) {
  return {
    // Read photos the operator may attach to an auction (unexpired; staff only).
    async listRaidEvidence({ guildId, userId }) {
      return asUser(userId, async (tx) => {
        const rows = await tx`select image_id, expires_at from guildops_v07.list_raid_evidence(${guildId}, ${userId || null}::uuid)`;
        return rows.map((row) => ({ id: String(row.image_id), expiresAt: new Date(row.expires_at).toISOString() }));
      });
    },
    async listAuctions(guildId, userId) {
      return asUser(userId, async (tx) => {
        const roleRows = await tx`
          select role from guildops_v07.memberships
          where user_id = ${userId || null}::uuid and guild_id = guildops_v07.guild_uuid(${guildId})
          limit 1
        `;
        const role = roleRows[0]?.role || "";
        const charRows = await tx`
          select id from guildops_v07.characters
          where owner_user_id = ${userId || null}::uuid and guild_id = guildops_v07.guild_uuid(${guildId})
          limit 1
        `;
        const auctions = await tx`
          select
            a.id, a.guild_id, a.event_id, a.item_name, a.start_minor, a.status,
            a.loot_record_id, a.qty, a.unit_minor, a.closes_at, a.rule, a.rule_classes,
            a.seed_hash, a.seed, a.closed_at, a.created_by, l.grade, l.category
          from guildops_v07.auctions_public a
          left join guildops_v07.loot_records l on l.id = a.loot_record_id
          where a.guild_id = guildops_v07.guild_uuid(${guildId})
          order by a.closes_at desc nulls last
        `;
        // Item photos (D70): the function returns only unexpired ones the actor may see.
        const photoRows = await tx`select auction_id, image_id from guildops_v07.auction_photo_ids(${guildId}, ${userId || null}::uuid)`;
        const photoBy = new Map(photoRows.map((item) => [String(item.auction_id), String(item.image_id)]));
        // 042 adds auction_exclusions. Read it only once it exists, so a face deployed before the SQL still works.
        const exclusionTable = await tx`select to_regclass('guildops_v07.auction_exclusions') is not null as ok`;
        const hasExclusions = Boolean(exclusionTable[0]?.ok);
        const packed = [];
        for (const row of auctions) {
          const countRows = await tx`select guildops_v07.auction_bid_count(${row.id}::uuid) as n`;
          // Names, not ids, on the revealed bids and results (run 4 showed a raw character uuid).
          const bidRows = await tx`
            select b.character_id, b.min_minor, b.max_minor, b.withdrawn, ch.name as character_name
            from guildops_v07.bids b
            left join guildops_v07.characters ch on ch.id = b.character_id
            where b.auction_id = ${row.id}::uuid
          `;
          const resultRows = await tx`
            select r.id, r.character_id, r.price_minor, r.rank, r.decided_by, r.cancelled, r.cancel_reason,
              -- 062 adds paid_from_bank; read through to_jsonb so a face deployed before the SQL still works.
              coalesce((to_jsonb(r) ->> 'paid_from_bank')::boolean, false) as paid_from_bank,
              ch.name as character_name
            from guildops_v07.auction_results r
            left join guildops_v07.characters ch on ch.id = r.character_id
            where r.auction_id = ${row.id}::uuid
            order by r.rank
          `;
          const exclusionRows =
            hasExclusions && row.closed_at
              ? await tx`
                  select e.character_id, e.reason, ch.name as character_name
                  from guildops_v07.auction_exclusions e
                  left join guildops_v07.characters ch on ch.id = e.character_id
                  where e.auction_id = ${row.id}::uuid
                  order by e.id
                `
              : [];
          const drawRows = await tx`
            select seed_commit, seed_reveal, winner_character_id, drawn_at
            from guildops_v07.draws
            where auction_id = ${row.id}::uuid
            order by id desc
            limit 1
          `;
          const bids = bidRows.map((item) => ({
            characterId: String(item.character_id),
            name: item.character_name || "",
            min: Number(item.min_minor),
            max: Number(item.max_minor),
            withdrawn: Boolean(item.withdrawn),
          }));
          packed.push(
            packRow(
              row,
              bids,
              resultRows.map((item) => ({
                id: Number(item.id),
                characterId: item.character_id ? String(item.character_id) : null,
                name: item.character_name || "",
                price: item.price_minor == null ? null : Number(item.price_minor),
                rank: Number(item.rank),
                decidedBy: item.decided_by,
                cancelled: Boolean(item.cancelled),
                cancelReason: item.cancel_reason || "",
                paidFromBank: Boolean(item.paid_from_bank),
              })),
              drawRows[0]
                ? {
                    seedCommit: asHex(drawRows[0].seed_commit),
                    seedReveal: row.closed_at ? asHex(drawRows[0].seed_reveal) : null,
                    winnerId: drawRows[0].winner_character_id ? String(drawRows[0].winner_character_id) : null,
                    drawnAt: drawRows[0].drawn_at,
                  }
                : null,
              Number(countRows[0]?.n || 0),
              exclusionRows.map((item) => ({
                characterId: String(item.character_id),
                name: item.character_name || "",
                reason: item.reason,
              })),
            ),
          );
        }
        for (const item of packed) item.photoId = photoBy.get(String(item.id)) || null;
        let loot = [];
        if (role === "operator") {
          const lootRows = await tx`
            select l.id, l.event_id, l.item_name, l.grade, l.status, l.sale_minor, l.category, l.quantity
            from guildops_v07.loot_records l
            where l.guild_id = guildops_v07.guild_uuid(${guildId})
              and not exists (
                select 1 from guildops_v07.auctions_public a
                where a.loot_record_id = l.id
              )
          `;
          loot = lootRows.map((item) => ({
            id: Number(item.id),
            eventId: String(item.event_id),
            itemName: item.item_name,
            grade: item.grade || "",
            status: item.status || "",
            category: item.category || "",
            quantity: Number(item.quantity) || 1,
            saleMinor: item.sale_minor == null ? "" : String(item.sale_minor),
            guildId,
          }));
        }
        const policyRows = await tx`
          select bid_eligibility from guildops_v07.guild_policies
          where guild_id = guildops_v07.guild_uuid(${guildId})
          limit 1
        `;
        return {
          auctions: packed,
          loot,
          characterId: charRows[0]?.id ? String(charRows[0].id) : "",
          bidEligibility: bidEligibilityOf(policyRows[0]?.bid_eligibility),
        };
      });
    },
    // 입찰 자격 정책(010 guild_policies.bid_eligibility, 없으면 place_bid와 같은 participants).
    async bidEligibility(guildId, userId) {
      return asUser(userId, async (tx) => {
        const rows = await tx`
          select bid_eligibility from guildops_v07.guild_policies
          where guild_id = guildops_v07.guild_uuid(${guildId})
          limit 1
        `;
        return bidEligibilityOf(rows[0]?.bid_eligibility);
      });
    },
    async auctionDetail(auctionId, userId) {
      const guildId = await asUser(userId, async (tx) => {
        const rows = await tx`
          select guild_id from guildops_v07.auctions_public
          where id = ${auctionId}::uuid
        `;
        return rows[0]?.guild_id ? String(rows[0].guild_id) : "";
      });
      if (!guildId) return null;
      const packed = await this.listAuctions(guildId, userId);
      return packed.auctions.find((item) => item.id === String(auctionId)) || null;
    },
    async openAuction({ guildId, eventId, lootId, item, category, qty, startMinor, actorId }) {
      return asUser(actorId, async (tx) => {
        // The manual form has no event to point at, so it sends none: use the guild's latest one. A made-up id
        // (the fixture's "e-open") would fail the uuid cast and the operator could never open an auction.
        let event = UUID.test(String(eventId || "")) ? String(eventId) : "";
        if (!event) {
          const latest = await tx`
            select id from guildops_v07.events
            where guild_id = guildops_v07.guild_uuid(${guildId})
            order by happened_at desc
            limit 1
          `;
          event = latest[0]?.id ? String(latest[0].id) : "";
        }
        if (!event) throw Object.assign(new Error("event_missing"), { code: "event_missing" });
        if (lootId) {
          const existing = await tx`
            select id from guildops_v07.auctions_public
            where loot_record_id = ${Number(lootId)}::bigint
            limit 1
          `;
          if (existing[0]) return { ok: true, id: String(existing[0].id), duplicate: true };
        }
        // 045: the same item, kind and qty from the same operator within 60 seconds returns the auction already open.
        const rows = await tx`
          select guildops_v07.open_auction_once(
            guildops_v07.guild_uuid(${guildId}),
            ${event}::uuid,
            ${lootId || null}::bigint,
            ${item || ""},
            ${category || ""},
            ${Number(qty) || 1}::int,
            ${Number(startMinor) || 0}::bigint,
            ${actorId || null}::uuid
          ) as r
        `;
        const out = typeof rows[0].r === "string" ? JSON.parse(rows[0].r) : rows[0].r;
        return { ok: true, id: String(out.id), duplicate: Boolean(out.duplicate) };
      });
    },
    async placeBid({ auctionId, characterId, min, max, actorId }) {
      return asUser(actorId, async (tx) => {
        await tx`
          select guildops_v07.place_bid(
            ${auctionId}::uuid,
            ${characterId}::uuid,
            ${Number(min)}::bigint,
            ${Number(max)}::bigint,
            ${actorId || null}::uuid
          )
        `;
        return { ok: true };
      });
    },
    async withdrawBid({ auctionId, characterId, actorId }) {
      return asUser(actorId, async (tx) => {
        await tx`
          select guildops_v07.withdraw_bid(
            ${auctionId}::uuid,
            ${characterId}::uuid,
            ${actorId || null}::uuid
          )
        `;
        return { ok: true };
      });
    },
    async closeAuction({ auctionId, actorId }) {
      return asUser(actorId, async (tx) => {
        const rows = await tx`
          select guildops_v07.close_auction(${auctionId}::uuid, ${actorId || null}::uuid) as n
        `;
        return { ok: true, count: Number(rows[0]?.n || 0) };
      });
    },
    async extendAuction({ auctionId, actorId, hours }) {
      return asUser(actorId, async (tx) => {
        const rows = await tx`
          select guildops_v07.extend_auction(
            ${auctionId}::uuid,
            ${Number(hours) || 24}::int,
            ${actorId || null}::uuid
          ) as closes_at
        `;
        return { ok: true, closesAt: rows[0]?.closes_at };
      });
    },
    async cancelAuctionResult({ resultId, reason, actorId }) {
      return asUser(actorId, async (tx) => {
        await tx`
          select guildops_v07.cancel_auction_result(
            ${Number(resultId)}::bigint,
            ${reason || ""},
            ${actorId || null}::uuid
          )
        `;
        return { ok: true };
      });
    },
  };
}
