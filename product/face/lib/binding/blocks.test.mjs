import assert from "node:assert/strict";
import { test } from "node:test";

import { blocksForScreen, cleanBlock, screenKey } from "./blocks.js";
import { PACKET_FOLDER, loadBoundBlocks } from "./live.js";

test("screenKey is area or area/tab, home when nothing is set", () => {
  assert.equal(screenKey({ area: "guild", tab: "raids" }), "guild/raids");
  assert.equal(screenKey({ area: "bid", tab: "" }), "bid");
  assert.equal(screenKey(null), "home");
});

test("blocksForScreen keeps only the blocks of that screen", () => {
  const blocks = [{ screen: "guild/raids", id: "a" }, { screen: "bank/split", id: "b" }];
  assert.deepEqual(blocksForScreen(blocks, "guild/raids").map((b) => b.id), ["a"]);
  assert.deepEqual(blocksForScreen(null, "guild/raids"), []);
});

test("cleanBlock never passes a decision other than keep or combine, and drops odd fields", () => {
  const block = cleanBlock({ id: "x", screen: "bank/split", decision: "discard", tab: "T", cells: "A1:B2", header: "no", rows: [[1]], extra: "leak" });
  assert.equal(block.decision, "combine");
  assert.deepEqual(block.header, []);
  assert.equal("extra" in block, false);
});

test("loadBoundBlocks refuses a bad guild or role without running python", () => {
  assert.deepEqual(loadBoundBlocks({ guild: "../x", role: "member" }), { blocks: [], sourceOnly: [], unplaced: 0 });
  assert.deepEqual(loadBoundBlocks({ guild: "g-zeus", role: "root" }), { blocks: [], sourceOnly: [], unplaced: 0 });
});

test("every face guild maps to a packet folder; an unmapped guild draws nothing", () => {
  assert.equal(PACKET_FOLDER["g-lords"], "g-lordsnine");
  assert.equal(PACKET_FOLDER["g-hit"], "g-hit2");
  assert.deepEqual(loadBoundBlocks({ guild: "g-unknown", role: "member" }), { blocks: [], sourceOnly: [], unplaced: 0 });
});
