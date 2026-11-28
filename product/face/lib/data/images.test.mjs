import assert from "node:assert/strict";
import { test } from "node:test";

import { createFixtureStore } from "./fixture.js";
import { TEMP_IMAGE_MAX_BYTES } from "./images-fixture.js";
import { sniffImage, sniffMediaType } from "../screenshot/limits.js";

// Synthetic 8-byte PNG header only. Never a real screenshot.
const PNG = Buffer.from("89504e470d0a1a0a", "hex");
const OPERATOR = "u-zeus-op";
const MEMBER = "u-zeus-mem";
const APPROVER = "u-zeus-ap";
const OTHER_GUILD_OPERATOR = "u-lords-op";

test("only the operator saves, and only raid_evidence, PNG/JPEG/WebP, up to 2 MB", async () => {
  const store = createFixtureStore();
  await assert.rejects(store.saveTempImage({ guildId: "g-zeus", actorId: MEMBER, purpose: "raid_evidence", mediaType: "image/png", bytes: PNG }), { code: "not_operator" });
  await assert.rejects(store.saveTempImage({ guildId: "g-zeus", actorId: OPERATOR, purpose: "item_photo", mediaType: "image/png", bytes: PNG }), { code: "purpose_refused" });
  await assert.rejects(store.saveTempImage({ guildId: "g-zeus", actorId: OPERATOR, purpose: "raid_evidence", mediaType: "image/gif", bytes: PNG }), { code: "media_refused" });
  await assert.rejects(store.saveTempImage({ guildId: "g-zeus", actorId: OPERATOR, purpose: "raid_evidence", mediaType: "image/png", bytes: Buffer.alloc(TEMP_IMAGE_MAX_BYTES + 1) }), { code: "temp_images_bytes_check" });
  const saved = await store.saveTempImage({ guildId: "g-zeus", actorId: OPERATOR, purpose: "raid_evidence", mediaType: "image/png", bytes: PNG });
  assert.ok(saved.id);
  assert.ok(Date.parse(saved.expiresAt) > Date.now() + 23 * 3600e3, "24 hours from the read");
});

test("a member or an other-guild operator cannot read raid evidence; the operator and approver can", async () => {
  const store = createFixtureStore();
  const { id } = await store.saveTempImage({ guildId: "g-zeus", actorId: OPERATOR, purpose: "raid_evidence", mediaType: "image/png", bytes: PNG });
  assert.equal(await store.readTempImage({ imageId: id, actorId: MEMBER, guildId: "g-zeus" }), null);
  assert.equal(await store.readTempImage({ imageId: id, actorId: OTHER_GUILD_OPERATOR, guildId: "g-zeus" }), null);
  assert.equal((await store.readTempImage({ imageId: id, actorId: OPERATOR, guildId: "g-zeus" })).mediaType, "image/png");
  assert.ok(await store.readTempImage({ imageId: id, actorId: APPROVER, guildId: "g-zeus" }));
});

test("an expired image is refused for everyone, the same as a missing one", async () => {
  const store = createFixtureStore();
  const { id } = await store.saveTempImage({ guildId: "g-zeus", actorId: OPERATOR, purpose: "raid_evidence", mediaType: "image/png", bytes: PNG, ttlMs: -1000 });
  assert.equal(await store.readTempImage({ imageId: id, actorId: OPERATOR, guildId: "g-zeus" }), null);
  assert.equal(await store.readTempImage({ imageId: "00000000-0000-4000-8000-000000000000", actorId: OPERATOR, guildId: "g-zeus" }), null);
});

test("purge removes only the expired rows and returns how many", async () => {
  const store = createFixtureStore();
  // A save also purges (upload-time purge), so the expired row is written last and survives its own save.
  const fresh = await store.saveTempImage({ guildId: "g-zeus", actorId: OPERATOR, purpose: "raid_evidence", mediaType: "image/png", bytes: PNG });
  const old = await store.saveTempImage({ guildId: "g-zeus", actorId: OPERATOR, purpose: "raid_evidence", mediaType: "image/png", bytes: PNG, ttlMs: -1000 });
  assert.equal(await store.purgeExpiredTempImages(), 1);
  assert.equal(await store.readTempImage({ imageId: old.id, actorId: OPERATOR, guildId: "g-zeus" }), null);
  assert.equal((await store.readTempImage({ imageId: fresh.id, actorId: OPERATOR, guildId: "g-zeus" })).mediaType, "image/png");
});

test("an attached item photo is readable by a member of the guild and outlives the auction by 24 hours", async () => {
  const store = createFixtureStore();
  const { id } = await store.saveTempImage({ guildId: "g-zeus", actorId: OPERATOR, purpose: "raid_evidence", mediaType: "image/png", bytes: PNG });
  const auctionId = "a-open";
  const { until } = await store.attachTempImageToAuction({ guildId: "g-zeus", imageId: id, auctionId, actorId: OPERATOR });
  assert.ok(Date.parse(until) > Date.now() + 24 * 3600e3);
  assert.equal((await store.readTempImage({ imageId: id, actorId: MEMBER, guildId: "g-zeus" })).mediaType, "image/png");
  await assert.rejects(store.attachTempImageToAuction({ guildId: "g-zeus", imageId: id, auctionId, actorId: MEMBER }), { code: "not_operator" });
});

test("an image is only shown when it really is a PNG, JPEG or WebP: SVG, GIF and text are refused", () => {
  assert.equal(sniffMediaType(Buffer.from("<svg xmlns='http://www.w3.org/2000/svg'></svg>")), null);
  assert.equal(sniffMediaType(Buffer.from("GIF89a....", "utf8")), null);
  assert.throws(() => sniffImage(Buffer.from("<svg></svg>")), { code: "media_type_refused" });
});

test("an attached item photo shows on the auction for members; the picker lists kept read photos to staff only", async () => {
  const store = createFixtureStore();
  const { id } = await store.saveTempImage({ guildId: "g-zeus", actorId: OPERATOR, purpose: "raid_evidence", mediaType: "image/png", bytes: PNG });
  assert.equal((await store.listRaidEvidence({ guildId: "g-zeus", userId: MEMBER })).length, 0, "a member has no picker");
  assert.equal((await store.listRaidEvidence({ guildId: "g-zeus", userId: OPERATOR })).length, 1);
  await store.attachTempImageToAuction({ guildId: "g-zeus", imageId: id, auctionId: "a-open", actorId: OPERATOR });
  const forMember = await store.listAuctions("g-zeus", MEMBER);
  assert.equal(forMember.auctions.find((row) => row.id === "a-open").photoId, id, "the member sees the item photo");
  assert.equal((await store.listRaidEvidence({ guildId: "g-zeus", userId: OPERATOR })).length, 0, "an attached photo leaves the picker");
});

test("an expired read photo cannot be attached to an auction", async () => {
  const store = createFixtureStore();
  const { id } = await store.saveTempImage({ guildId: "g-zeus", actorId: OPERATOR, purpose: "raid_evidence", mediaType: "image/png", bytes: PNG, ttlMs: 60e3 });
  await store.attachTempImageToAuction({ guildId: "g-zeus", imageId: id, auctionId: "a-open", actorId: OPERATOR });
  const before = await store.listAuctions("g-zeus", OPERATOR);
  assert.equal(before.auctions.find((row) => row.id === "a-open").photoId, id);
  // The photo is kept until the auction closes plus 24h; an expired row must not show.
  const later = createFixtureStore();
  const fresh = await later.saveTempImage({ guildId: "g-zeus", actorId: OPERATOR, purpose: "raid_evidence", mediaType: "image/png", bytes: PNG, ttlMs: -1000 });
  await assert.rejects(later.attachTempImageToAuction({ guildId: "g-zeus", imageId: fresh.id, auctionId: "a-open", actorId: OPERATOR }), { code: "image_missing" });
});
