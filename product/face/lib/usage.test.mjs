import assert from "node:assert/strict";
import { test } from "node:test";

import { USAGE_FIXTURE, createFixtureStore } from "./data/fixture.js";
import { recordModelCall } from "./usage.js";

const CLAUDE_JSON = {
  type: "result",
  is_error: false,
  duration_ms: 321,
  total_cost_usd: 0.001234,
  usage: {
    input_tokens: 12,
    output_tokens: 34,
    cache_read_input_tokens: 5,
    cache_creation_input_tokens: 7,
  },
  modelUsage: {
    "claude-haiku-5-5": {
      inputTokens: 12,
      outputTokens: 34,
    },
  },
};

const ANTHROPIC_USAGE = {
  input_tokens: 21,
  output_tokens: 43,
  cache_read_input_tokens: 8,
  cache_creation_input_tokens: 9,
};

test("recordModelCall maps claude json usage fields and stores a row", async () => {
  const store = createFixtureStore();
  const row = await recordModelCall(store, {
    feature: "screenshot_read",
    backend: "claude_cli",
    claudeJson: CLAUDE_JSON,
  });
  assert.equal(row.inputTokens, 12);
  assert.equal(row.outputTokens, 34);
  assert.equal(row.cacheReadTokens, 5);
  assert.equal(row.cacheWriteTokens, 7);
  assert.equal(row.costUsd, 0.001234);
  assert.equal(row.latencyMs, 321);
  assert.equal(row.model, "claude-haiku-5-5");
  assert.equal(row.ok, true);
  assert.equal(row.errorKind, null);
  assert.equal("prompt" in row, false);
  assert.equal("image" in row, false);
  assert.equal("result" in row, false);
  assert.equal(store.dump().usageLogs.length, USAGE_FIXTURE.length + 1);
});

test("recordModelCall maps Anthropic SDK usage", async () => {
  const store = createFixtureStore();
  const row = await recordModelCall(store, {
    feature: "dashboard_ask",
    backend: "anthropic_api",
    model: "claude-haiku-5-5",
    usage: ANTHROPIC_USAGE,
    costUsd: 0.002,
    latencyMs: 210,
    ok: true,
  });
  assert.equal(row.inputTokens, 21);
  assert.equal(row.outputTokens, 43);
  assert.equal(row.cacheReadTokens, 8);
  assert.equal(row.cacheWriteTokens, 9);
  assert.equal(row.costUsd, 0.002);
  assert.equal(row.latencyMs, 210);
});

test("recordModelCall with prompt or image throws", async () => {
  const store = createFixtureStore();
  await assert.rejects(
    () =>
      recordModelCall(store, {
        feature: "other",
        backend: "claude_cli",
        model: "synthetic-model",
        prompt: "nope",
      }),
    { message: "content_field_refused" },
  );
  await assert.rejects(
    () =>
      recordModelCall(store, {
        feature: "other",
        backend: "claude_cli",
        model: "synthetic-model",
        image: "nope",
      }),
    { message: "content_field_refused" },
  );
  await assert.rejects(
    () =>
      recordModelCall(store, {
        feature: "other",
        backend: "claude_cli",
        model: "synthetic-model",
        result: "nope",
      }),
    { message: "content_field_refused" },
  );
  await assert.rejects(
    () =>
      recordModelCall(store, {
        feature: "other",
        backend: "claude_cli",
        model: "synthetic-model",
        text: "nope",
      }),
    { message: "content_field_refused" },
  );
});
