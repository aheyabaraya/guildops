import assert from "node:assert/strict";
import test from "node:test";

import { MAX_ATTACHMENT_BYTES } from "../engine/conversation.js";
import { MAX_CLIENT_BYTES, parseSseChunk } from "./sse.js";

test("sse parser keeps an unfinished event for the next chunk", () => {
  const first = parseSseChunk('event: delta\ndata: {"id":"a","text":"안"}\n\nevent: delta\ndata: {"id":"a",');
  assert.deepEqual(first.events, [{ type: "delta", data: { id: "a", text: "안" } }]);
  const second = parseSseChunk(first.rest + '"text":"녕"}\n\nevent: end\ndata: {}\n\n');
  assert.deepEqual(second.events.map((e) => e.type), ["delta", "end"]);
  assert.equal(second.rest, "");
});

test("client attachment limit matches the server limit", () => {
  assert.equal(MAX_CLIENT_BYTES, MAX_ATTACHMENT_BYTES);
});
