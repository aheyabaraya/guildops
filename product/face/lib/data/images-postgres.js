// Temporary images, Postgres store. Every rule lives in product/db/v07/029_images_loot_memo.sql.
export function imagesPostgresMethods(asUser) {
  return {
    async saveTempImage({ guildId, actorId, purpose, mediaType, bytes }) {
      return asUser(actorId, async (tx) => {
        const rows = await tx`
          select guildops_v07.save_temp_image(${guildId}, ${actorId}::uuid, ${purpose}, ${mediaType}, ${bytes}) as id
        `;
        // The table itself is closed to the app role (RLS), so the expiry is the 24-hour rule from now.
        return { id: rows[0]?.id, expiresAt: new Date(Date.now() + 24 * 3600e3).toISOString() };
      });
    },
    async readTempImage({ imageId, actorId }) {
      return asUser(actorId, async (tx) => {
        const rows = await tx`select mime, bytes, expires_at from guildops_v07.read_temp_image(${imageId}::uuid, ${actorId}::uuid)`;
        const row = rows[0];
        if (!row) return null;
        return { mediaType: row.mime, bytes: Buffer.from(row.bytes), expiresAt: new Date(row.expires_at).toISOString() };
      });
    },
    async attachTempImageToAuction({ imageId, auctionId, actorId }) {
      return asUser(actorId, async (tx) => {
        const rows = await tx`select guildops_v07.attach_temp_image_to_auction(${imageId}::uuid, ${auctionId}::uuid, ${actorId}::uuid) as until`;
        return { until: rows[0]?.until ? new Date(rows[0].until).toISOString() : null };
      });
    },
    async purgeExpiredTempImages() {
      return asUser(null, async (tx) => {
        const rows = await tx`select guildops_v07.purge_expired_temp_images() as n`;
        return Number(rows[0]?.n) || 0;
      });
    },
  };
}
