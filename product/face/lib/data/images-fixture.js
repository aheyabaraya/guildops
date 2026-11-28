// Temporary images (UI-16, D70·D77). Fixture store: same rules as product/db/v07/029_images_loot_memo.sql.
// Synthetic bytes only in tests. 24 hours after a screenshot is read; attached item photos live
// until 24 hours after the auction closes. Expired rows are never returned.
import { randomUUID } from "node:crypto";

export const TEMP_IMAGE_TTL_MS = 24 * 3600e3;
export const TEMP_IMAGE_MAX_BYTES = 2 * 1024 * 1024;
const MEDIA = new Set(["image/png", "image/jpeg", "image/webp"]);

function fail(code) {
  const err = new Error(code);
  err.code = code;
  throw err;
}

export function imagesFixtureMethods(state) {
  state.tempImages = state.tempImages || [];
  const roleOf = (guildId, userId) => state.memberships.find((row) => row.guildId === guildId && row.userId === userId)?.role || null;
  const live = (row, now = Date.now()) => new Date(row.expiresAt).getTime() > now;
  return {
    async saveTempImage({ guildId, actorId, purpose, mediaType, bytes, ttlMs }) {
      if (roleOf(guildId, actorId) !== "operator") fail("not_operator");
      if (purpose !== "raid_evidence") fail("purpose_refused");
      if (!MEDIA.has(mediaType)) fail("media_refused");
      if (!bytes || bytes.length === 0 || bytes.length > TEMP_IMAGE_MAX_BYTES) fail("temp_images_bytes_check");
      state.tempImages = state.tempImages.filter((row) => live(row));
      const now = Date.now();
      const row = {
        id: randomUUID(),
        guildId,
        uploadedBy: actorId,
        purpose,
        mime: mediaType,
        bytes: Buffer.from(bytes),
        createdAt: new Date(now).toISOString(),
        expiresAt: new Date(now + (ttlMs ?? TEMP_IMAGE_TTL_MS)).toISOString(),
        auctionId: null,
      };
      state.tempImages.push(row);
      return { id: row.id, expiresAt: row.expiresAt };
    },
    async readTempImage({ imageId, actorId, guildId }) {
      const row = state.tempImages.find((item) => item.id === imageId);
      if (!row || !live(row) || (guildId && row.guildId !== guildId)) return null;
      const role = roleOf(row.guildId, actorId);
      const allowed = row.purpose === "raid_evidence" ? role === "operator" || role === "approver" : Boolean(role);
      if (!allowed) return null;
      return { mediaType: row.mime, bytes: row.bytes, expiresAt: row.expiresAt };
    },
    async attachTempImageToAuction({ guildId, imageId, auctionId, actorId }) {
      if (roleOf(guildId, actorId) !== "operator") fail("not_operator");
      const auction = (state.auctions || []).find((row) => row.id === auctionId && row.guildId === guildId);
      if (!auction) fail("auction_missing");
      const row = state.tempImages.find((item) => item.id === imageId && item.guildId === guildId);
      if (!row || !live(row) || row.purpose !== "raid_evidence") fail("image_missing");
      const end = Math.max(Date.now(), Date.parse(auction.closedAt || auction.closesAt || 0) || Date.now());
      const until = end + TEMP_IMAGE_TTL_MS;
      row.purpose = "item_photo";
      row.auctionId = auctionId;
      row.expiresAt = new Date(Math.max(Date.parse(row.expiresAt), until)).toISOString();
      return { until: row.expiresAt };
    },
    // Staff only: the unexpired read photos that may be attached to an auction.
    async listRaidEvidence({ guildId, userId }) {
      const role = roleOf(guildId, userId);
      if (role !== "operator" && role !== "approver") return [];
      return state.tempImages
        .filter((row) => row.guildId === guildId && row.purpose === "raid_evidence" && live(row))
        .sort((a, b) => Date.parse(b.createdAt) - Date.parse(a.createdAt))
        .map((row) => ({ id: row.id, expiresAt: row.expiresAt }));
    },
    async purgeExpiredTempImages() {
      const before = state.tempImages.length;
      state.tempImages = state.tempImages.filter((row) => live(row));
      return before - state.tempImages.length;
    },
  };
}
