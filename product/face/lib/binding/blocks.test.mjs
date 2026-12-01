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

test("원본 보기 lists the confirmed binding's tabs when there are no intake tabs (QA 2026-12-01 #1)", async () => {
  const { bindingSourceTabs, sourceListMode, screenLabel } = await import("./blocks.js");
  const bound = {
    blocks: [
      { tab: "분배", screen: "bank/split" },
      { tab: "분배", screen: "guild/source" },
      { tab: "출석", screen: "guild/raids" },
      { tab: "", screen: "bank/split" },
    ],
    sourceOnly: ["메모장", "분배"],
  };
  const member = bindingSourceTabs(bound);
  assert.deepEqual(member.map((r) => [r.tab, r.kind, r.screens]), [
    ["분배", "result", ["bank/split", "guild/source"]],
    ["출석", "result", ["guild/raids"]],
  ]);
  const staff = bindingSourceTabs(bound, { staff: true });
  assert.deepEqual(staff.map((r) => [r.tab, r.kind]), [["분배", "result"], ["출석", "result"], ["메모장", "source_only"]]);
  // The bad case of the walkthrough: tables below, "열린 시트가 아직 없어요" above. With a binding the header lists it.
  assert.equal(sourceListMode([], member), "binding");
  assert.equal(sourceListMode([{ id: 1, tabName: "x" }], member), "intake");
  assert.equal(sourceListMode([], bindingSourceTabs(null)), "empty");
  assert.equal(sourceListMode(undefined, []), "empty");
  assert.equal(screenLabel("bank/split"), "은행관리 › 정산 내역");
  assert.equal(screenLabel("nowhere"), "");
});
