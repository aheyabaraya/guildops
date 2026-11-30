// G3 (043): what the screens say about the method and ratio version that made a run, and when 참여·전투력 비율 exists.
import assert from "node:assert/strict";
import { test } from "node:test";

import { evidenceDisplay } from "../bank-display.js";
import { splitWeightedPools } from "../data/splits.js";
import { RATIO_METHOD, approvedWeights, rewardMethodDefault, rewardMethods, runBasisLabel, runIdsOf, withRunBasis } from "./reward.js";

const TEMPLATE = {
  approved: {
    version: 1, method: "sheet_formula", origin: "template",
    ratios: [{ key: "w1", role: "participation", pct: 60 }, { key: "w2", role: "power", pct: 40 }],
  },
};

test("approved template weights exist only for an approved template sheet_formula version", () => {
  assert.deepEqual(approvedWeights(TEMPLATE), { version: 1, participation: 60, power: 40 });
  assert.equal(approvedWeights({ approved: { ...TEMPLATE.approved, origin: "sheet" } }), null, "a sheet version is the engine's");
  assert.equal(approvedWeights({ approved: { ...TEMPLATE.approved, method: "equal_split", ratios: [] } }), null);
  assert.equal(approvedWeights({ approved: null, draft: TEMPLATE.approved }), null, "a draft applies to nothing");
  assert.equal(approvedWeights({ approved: { ...TEMPLATE.approved, ratios: [{ role: "participation", pct: 60 }] } }), null);
});

test("the reward form starts on 참여·전투력 비율 only while weights are approved", () => {
  const weights = approvedWeights(TEMPLATE);
  assert.equal(rewardMethodDefault("sheet_formula", weights), RATIO_METHOD);
  assert.equal(rewardMethodDefault("combat_power", null), "combat_power");
  assert.equal(rewardMethodDefault("", null), "equal_split");
  const base = [{ id: "equal_split", label: "엔빵" }];
  assert.deepEqual(rewardMethods(base, null), base);
  assert.deepEqual(rewardMethods(base, weights)[0], { id: RATIO_METHOD, label: "참여·전투력 비율 (참여 60 / 전투력 40, 비율 버전 1)" });
});

test("a run says its method and ratio version, never a raw id", () => {
  assert.equal(runBasisLabel({ method: "sheet_formula", source: "ratio", ratio_version: 1, w_participation_pct: 60, w_power_pct: 40 }), "참여 60 / 전투력 40, 비율 버전 1");
  assert.equal(runBasisLabel({ method: "equal_split" }), "엔빵");
  assert.equal(runBasisLabel({ method: "combat_power" }), "전투력");
  assert.equal(runBasisLabel({ method: "sheet_formula", source: "calc" }), "시트 공식");
  assert.equal(runBasisLabel({ method: "sheet_formula", source: "ratio" }), "참여·전투력 비율 (버전 기록 없음)");
  assert.equal(evidenceDisplay({ method: "equal_split", note: null }), "엔빵", "정산 내역 근거 is not 'equal_split'");
  const id = "0b9c1c1e-0000-4000-8000-000000000001";
  const rows = withRunBasis([{ id, method: "sheet_formula", note: null }, { id: "split-0", method: "equal_split", note: null }], [
    { run_id: id, method: "sheet_formula", source: "ratio", ratio_version: 3, w_participation_pct: 70, w_power_pct: 30 },
  ]);
  assert.equal(evidenceDisplay(rows[0]), "참여 70 / 전투력 30, 비율 버전 3");
  assert.equal(evidenceDisplay(rows[1]), "엔빵");
  assert.deepEqual(runIdsOf(rows), [id], "only run ids go to the database");
});

test("weighted split: shares of the pot, remainder apart, missing power refused", () => {
  // By hand: 1000, 60/40, powers 100/200/300 -> 200 + 66.67, 200 + 133.33, 200 + 200 -> 266, 333, 400, remainder 1.
  const out = splitWeightedPools(1000n, 60, 40, [100, 200, 300]);
  assert.deepEqual(out.shares, [266n, 333n, 400n]);
  assert.equal(out.remainder, 1n);
  // 참여 100 / 전투력 0 needs no power: 100 / 3 = 33 each, 1 left.
  assert.deepEqual(splitWeightedPools(100n, 100, 0, [null, null, null]).shares, [33n, 33n, 33n]);
  assert.throws(() => splitWeightedPools(1000n, 60, 40, [100, null, 300]), /missing_power/);
  assert.throws(() => splitWeightedPools(1000n, 60, 40, [100, 0, 300]), /missing_power/);
  assert.throws(() => splitWeightedPools(1000n, 60, 30, [100]), /pct_not_100/);
});

test("the 정산 상세 drawer names the method (참여·전투력 비율), not the raw id", async () => {
  const { methodDisplay, publicBankRows } = await import("../bank-display.js");
  const id = "0b9c1c1e-0000-4000-8000-000000000002";
  const [row] = publicBankRows(withRunBasis([{ id, method: "sheet_formula", note: null, state: "posted" }], [
    { run_id: id, method: "sheet_formula", source: "ratio", ratio_version: 1, w_participation_pct: 60, w_power_pct: 40 },
  ]));
  assert.equal(methodDisplay(row), "참여·전투력 비율");
  assert.equal(evidenceDisplay(row), "참여 60 / 전투력 40, 비율 버전 1");
  assert.equal(methodDisplay({ method: "equal_split" }), "엔빵");
});
