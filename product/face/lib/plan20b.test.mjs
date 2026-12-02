import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

import { cacheHooks, guildCacheTag, invalidateGuild } from "./cache.js";
import { auctionLiveRead, noStoreJson } from "./data/auction-live.js";
import { createFixtureStore } from "./data/fixture.js";

const FACE = join(dirname(fileURLToPath(import.meta.url)), "..");

const WRITE_ROUTES = [
  "app/g/[guild]/tonight/route.js",
  "app/g/[guild]/approve/route.js",
  "lib/connect-flow.js",
  "app/g/[guild]/intake/route.js",
  "app/g/[guild]/screenshot/confirm/route.js",
  "app/g/[guild]/bids/route.js",
  "app/g/[guild]/auctions/route.js",
  "lib/member-link-routes.js", // /invites and /members (059); the route files call it
];

const NAV_FILES = [
  "features/shell/AreaNav.js",
  "features/shell/TabNav.js",
  "features/shell/PeriodNav.js",
];

function readFace(rel) {
  return readFileSync(join(FACE, rel), "utf8");
}

test("vercel.json pins functions to sin1 and keeps nextjs", () => {
  const vercel = JSON.parse(readFace("vercel.json"));
  assert.deepEqual(vercel.regions, ["sin1"]);
  assert.equal(vercel.framework, "nextjs");
});

test("area nav and tabs use next/link with data-nav markers", () => {
  for (const rel of NAV_FILES) {
    const src = readFace(rel);
    assert.match(src, /from "next\/link"/);
    assert.match(src, /data-nav=/);
    assert.equal(/<a[\s>]/.test(src), false, rel);
  }
  const page = readFace("app/g/[guild]/page.js");
  assert.match(page, /faceRead/);
  assert.equal(page.includes("getFaceState"), false);
  assert.equal(page.includes("getGuild"), false);
  assert.equal(page.includes("staffExtras"), false);
});

test("period and tab links disable prefetch; area links do not force true", () => {
  const period = readFace("features/shell/PeriodNav.js");
  const tabs = readFace("features/shell/TabNav.js");
  const area = readFace("features/shell/AreaNav.js");
  const top = readFace("features/shell/view.js");
  assert.match(period, /prefetch=\{false\}/);
  assert.match(tabs, /prefetch=\{false\}/);
  assert.equal(/prefetch=\{true\}/.test(area), false);
  assert.equal(/\sprefetch[\s/>]/.test(area), false);
  assert.equal(/prefetch=\{true\}/.test(top), false);
});

test("write routes call revalidateTag via invalidateGuild", async () => {
  const seen = [];
  const prev = cacheHooks.revalidateTag;
  cacheHooks.revalidateTag = async (tag) => {
    seen.push(tag);
  };
  try {
    await invalidateGuild("g-zeus");
    assert.deepEqual(seen, [guildCacheTag("g-zeus")]);
  } finally {
    cacheHooks.revalidateTag = prev;
  }
  for (const rel of WRITE_ROUTES) {
    const src = readFace(rel);
    assert.match(src, /invalidateGuild/, rel);
  }
});

test("auction live route sends Cache-Control no-store and is force-dynamic", async () => {
  const src = readFace("app/g/[guild]/auctions/[id]/live/route.js");
  assert.match(src, /force-dynamic/);
  assert.match(src, /noStoreJson/);
  assert.equal(src.includes("unstable_cache"), false);
  assert.match(readFace("lib/data/auction-live.js"), /Cache-Control": "no-store"|Cache-Control': 'no-store'/);
  const store = createFixtureStore();
  const payload = await auctionLiveRead({
    store,
    guild: "g-zeus",
    auctionId: "a-open",
    roleHint: "member",
  });
  assert.equal(payload.ok, true);
  assert.equal(payload.status, "open");
  const res = noStoreJson(payload);
  assert.equal(res.headers.get("Cache-Control"), "no-store");
});

test("router cache staleTimes and authenticated HTML headers are set", () => {
  const config = readFace("next.config.mjs");
  assert.match(config, /staleTimes:\s*\{\s*dynamic:\s*30,\s*static:\s*180/);
  assert.match(config, /Cache-Control[\s\S]*no-store/);
  assert.match(config, /private, no-store/);
  assert.equal(config.includes("serverActions"), false);
  assert.match(config, /frame-ancestors 'none'/);
  assert.match(config, /X-Content-Type-Options/);
  assert.match(config, /Permissions-Policy/);
  assert.match(config, /Strict-Transport-Security/);
});
