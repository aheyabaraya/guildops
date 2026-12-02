// Screenshot reading through the job server on Vercel (2026-12-02). These fail when the deployed face picks a backend
// that cannot read (off, or the API without a key), when it does not post the image to the job server's endpoint, when
// an answer outside the profile or roster gets through, when a non-image leaves the face, or when the face writes a
// second usage row for a call the job server already logged.
import assert from "node:assert/strict";
import { test } from "node:test";
import { deflateSync } from "node:zlib";

import { UploadRejected, screenshotBackend } from "./limits.js";
import { readScreenshots } from "./read.js";

const ROSTER = ["synthetic-alpha", "synthetic-bravo"];
const BASE = "https://jobs.synthetic.test";
const TOKEN = "synthetic-job-token";
const USER = "bbbbbbbb-0001-4000-8000-000000000001";

function crc32(buf) {
  let c = ~0;
  for (const byte of buf) {
    c ^= byte;
    for (let k = 0; k < 8; k += 1) c = (c >>> 1) ^ (0xedb88320 & -(c & 1));
  }
  return ~c >>> 0;
}

// a generated grayscale PNG (no real screenshot): width x height, a band of light pixels
function syntheticPng(width = 48, height = 16) {
  const chunk = (tag, data) => {
    const len = Buffer.alloc(4);
    len.writeUInt32BE(data.length);
    const body = Buffer.concat([Buffer.from(tag), data]);
    const crc = Buffer.alloc(4);
    crc.writeUInt32BE(crc32(body));
    return Buffer.concat([len, body, crc]);
  };
  const header = Buffer.alloc(13);
  header.writeUInt32BE(width, 0);
  header.writeUInt32BE(height, 4);
  header[8] = 8;
  const rows = [];
  for (let y = 0; y < height; y += 1) {
    const row = Buffer.alloc(width + 1, 20);
    row[0] = 0;
    if (y > 4 && y < 11) row.fill(230, 4, width - 4);
    rows.push(row);
  }
  return Buffer.concat([
    Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]),
    chunk("IHDR", header),
    chunk("IDAT", deflateSync(Buffer.concat(rows))),
    chunk("IEND", Buffer.alloc(0)),
  ]);
}

const IMAGE = syntheticPng();

function answer(overrides = {}) {
  return {
    kind: "loot",
    game: "zeus",
    boss_guess: "synthetic-boss",
    rows: [
      { text: "SYNTHETIC-RING", name_guess: "synthetic-alpha", item_grade: "영웅", item_category: "장신구", quantity: 1, combat_power: null, confidence: "sure" },
      { text: "SYNTHETIC-CAPE", name_guess: "not-in-roster", item_grade: "made-up", item_category: null, quantity: 1, combat_power: null, confidence: "sure" },
    ],
    usage: { input_tokens: 1540, output_tokens: 60, cache_read_tokens: 0, cache_write_tokens: 1500, model: "claude-haiku-5-5", backend: "anthropic_api", latency_ms: 900, ok: true, error_kind: null, logged: true },
    error_kind: null,
    read_disabled: false,
    pack_sha256: "0".repeat(64),
    ...overrides,
  };
}

function fakeFetch(reply = () => ({ status: 200, body: answer() })) {
  const calls = [];
  const fetchImpl = async (url, init) => {
    calls.push({ url, init, body: JSON.parse(init.body) });
    const { status, body } = reply(calls.at(-1));
    return { ok: status >= 200 && status < 300, status, json: async () => body };
  };
  return { calls, fetchImpl };
}

function usageSpy() {
  const rows = [];
  return { rows, store: { insertUsageLog: async (row) => rows.push(row) } };
}

const ENV = { GUILDOPS_JOB_URL: `${BASE}/`, GUILDOPS_JOB_TOKEN: TOKEN };

test("on Vercel with a job server the backend is job_server; off, local and the old API path stay as they were", () => {
  assert.equal(screenshotBackend({ VERCEL: "1", GUILDOPS_JOB_URL: BASE }), "job_server");
  assert.equal(screenshotBackend({ VERCEL: "1" }), "anthropic_api");
  assert.equal(screenshotBackend({}), "claude_cli");
  assert.equal(screenshotBackend({ GUILDOPS_JOB_URL: BASE }), "claude_cli");
  assert.equal(screenshotBackend({ VERCEL: "1", GUILDOPS_JOB_URL: BASE, GUILDOPS_SCREENSHOT_BACKEND: "off" }), "off");
  assert.equal(screenshotBackend({ GUILDOPS_SCREENSHOT_BACKEND: "job_server" }), "job_server");
  assert.equal(screenshotBackend({ GUILDOPS_SCREENSHOT_BACKEND: "fake" }), "fake");
  assert.equal(screenshotBackend({ VERCEL: "1", GUILDOPS_JOB_URL: BASE, GUILDOPS_SCREENSHOT_BACKEND: "nonsense" }), "job_server");
});

test("the Vercel default posts the image, game, roster and user to /screenshot/read with the job token", async () => {
  const saved = { ...process.env };
  Object.assign(process.env, { VERCEL: "1", ...ENV });
  delete process.env.GUILDOPS_SCREENSHOT_BACKEND;
  try {
    const { calls, fetchImpl } = fakeFetch();
    const { rows, store } = usageSpy();
    const result = await readScreenshots({
      files: [{ bytes: IMAGE, mediaType: "image/png" }],
      game: "zeus",
      rosterNames: ROSTER,
      kindHint: "loot",
      store,
      guildId: "g-synth",
      userId: USER,
      jobServer: { fetchImpl },
    });
    assert.equal(calls.length, 1);
    const [call] = calls;
    assert.equal(call.url, `${BASE}/screenshot/read`);
    assert.equal(call.init.method, "POST");
    assert.equal(call.init.headers["x-job-token"], TOKEN);
    assert.deepEqual(
      { guild: call.body.guild, game: call.body.game, kind_hint: call.body.kind_hint, roster_names: call.body.roster_names, user_id: call.body.user_id, media_type: call.body.media_type },
      { guild: "g-synth", game: "zeus", kind_hint: "loot", roster_names: ROSTER, user_id: USER, media_type: "image/png" },
    );
    assert.equal(call.body.image_b64, IMAGE.toString("base64"));
    // the answer passed the face's own checks: grade and name outside the profile/roster are dropped
    assert.equal(result.kind, "loot");
    assert.equal(result.rows[0].name_guess, "synthetic-alpha");
    assert.equal(result.rows[0].item_grade, "영웅");
    assert.equal(result.rows[1].name_guess, null);
    assert.equal(result.rows[1].item_grade, null);
    assert.equal(result.rows[1].confidence, "unsure");
    // one call, one row: the job server wrote it; the face writes none
    assert.equal(rows.length, 0);
    assert.equal(result.usage.length, 1);
    assert.equal(result.usage[0].loggedBy, "job_server");
    assert.equal(result.usage[0].inputTokens, 1540);
    assert.equal(result.errorKind, null);
  } finally {
    process.env = saved;
  }
});

test("three photos go side by side and each is one request", async () => {
  const { calls, fetchImpl } = fakeFetch();
  const files = [1, 2, 3].map((n) => ({ bytes: syntheticPng(40 + n, 16), mediaType: "image/png" }));
  const result = await readScreenshots({
    files, game: "zeus", rosterNames: ROSTER, kindHint: "loot", store: usageSpy().store, guildId: "g-synth", userId: USER,
    backend: "job_server", jobServer: { env: ENV, fetchImpl },
  });
  assert.equal(calls.length, 3);
  assert.equal(result.rows.length, 6);
});

test("a refusal from the job server (another guild, not the operator) is an empty read with its code", async () => {
  for (const [status, detail] of [[403, "not_operator"], [404, "unknown_guild"], [400, "game_mismatch"], [401, "bad_token"], [429, "screenshot_rate_limited"]]) {
    const { fetchImpl } = fakeFetch(() => ({ status, body: { detail } }));
    const { rows, store } = usageSpy();
    const result = await readScreenshots({
      files: [{ bytes: IMAGE, mediaType: "image/png" }], game: "zeus", rosterNames: ROSTER, kindHint: "loot", store,
      guildId: "g-synth", userId: USER, backend: "job_server", jobServer: { env: ENV, fetchImpl },
    });
    assert.deepEqual(result.rows, []);
    assert.equal(result.errorKind, detail);
    assert.equal(rows.length, 0);
  }
});

test("a non-image or an oversized image never leaves the face", async () => {
  const { calls, fetchImpl } = fakeFetch();
  await assert.rejects(
    readScreenshots({
      files: [{ bytes: Buffer.from("%PDF-1.7 synthetic"), mediaType: "image/png" }], game: "zeus", rosterNames: ROSTER,
      backend: "job_server", jobServer: { env: ENV, fetchImpl }, store: usageSpy().store, guildId: "g-synth",
    }),
    (err) => err instanceof UploadRejected && err.code === "media_type_refused",
  );
  const big = Buffer.concat([IMAGE, Buffer.alloc(5 * 1024 * 1024)]);
  await assert.rejects(
    readScreenshots({
      files: [{ bytes: big, mediaType: "image/png" }], game: "zeus", rosterNames: ROSTER,
      backend: "job_server", jobServer: { env: ENV, fetchImpl }, store: usageSpy().store, guildId: "g-synth",
    }),
    (err) => err instanceof UploadRejected && err.code === "image_too_large",
  );
  assert.equal(calls.length, 0);
});

test("job server without a key says reading is off; no token, a timeout or a dead server is a coded failure", async () => {
  const off = fakeFetch(() => ({ status: 200, body: answer({ kind: "unknown", rows: [], usage: null, error_kind: "read_disabled", read_disabled: true }) }));
  const disabled = await readScreenshots({
    files: [{ bytes: IMAGE, mediaType: "image/png" }], game: "zeus", rosterNames: ROSTER, store: usageSpy().store, guildId: "g-synth",
    backend: "job_server", jobServer: { env: ENV, fetchImpl: off.fetchImpl },
  });
  assert.equal(disabled.readDisabled, true);
  assert.equal(disabled.errorKind, "read_disabled");

  const none = fakeFetch();
  const unset = await readScreenshots({
    files: [{ bytes: IMAGE, mediaType: "image/png" }], game: "zeus", rosterNames: ROSTER, store: usageSpy().store, guildId: "g-synth",
    backend: "job_server", jobServer: { env: { GUILDOPS_JOB_URL: BASE }, fetchImpl: none.fetchImpl },
  });
  assert.equal(unset.errorKind, "job_server_unset");
  assert.equal(none.calls.length, 0);

  const dead = await readScreenshots({
    files: [{ bytes: IMAGE, mediaType: "image/png" }], game: "zeus", rosterNames: ROSTER, store: usageSpy().store, guildId: "g-synth",
    backend: "job_server", jobServer: { env: ENV, fetchImpl: async () => { throw new TypeError("fetch failed"); } },
  });
  assert.equal(dead.errorKind, "job_server_unreachable");

  const slow = await readScreenshots({
    files: [{ bytes: IMAGE, mediaType: "image/png" }], game: "zeus", rosterNames: ROSTER, store: usageSpy().store, guildId: "g-synth",
    backend: "job_server",
    jobServer: {
      env: ENV,
      timeoutMs: 20,
      fetchImpl: (url, init) => new Promise((_, reject) => init.signal.addEventListener("abort", () => reject(new Error("aborted")))),
    },
  });
  assert.equal(slow.errorKind, "job_server_timeout");
});
