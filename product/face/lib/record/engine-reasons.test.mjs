import assert from "node:assert/strict";
import { test } from "node:test";

import { REASON_CODES, reasonSentence } from "./engine-reasons.js";

const DERIVED = ["rate_unexplained", "total_not_accepted", "rate_not_lifted", "bad_total", "bad_value", "value_sum_zero", "no_policy", "no_cut", "bad_cut", "rate_zero"];

test("every derived refusal reason from the work server has a Korean sentence", () => {
  for (const code of DERIVED) {
    const text = reasonSentence(code);
    assert.ok(/[가-힣]/.test(text), code);
    assert.notEqual(text, reasonSentence("unknown_code_xyz"), code);
  }
});

test("an unknown reason falls back to the one sentence that says nothing was written", () => {
  assert.match(reasonSentence("unknown_code_xyz"), /초안을 만들지 않았어요/);
  assert.ok(REASON_CODES.includes("rate_not_lifted"));
});
