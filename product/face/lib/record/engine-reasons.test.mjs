import assert from "node:assert/strict";
import { test } from "node:test";

import { REASON_CODES, issueSentence, reasonSentence } from "./engine-reasons.js";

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

const RATE_REASONS = ["rate_no_evidence", "rate_literals", "rate_values_empty", "rate_ambiguous", "rate_search_limit", "rate_drift", "rate_proof_diff", "amount_not_whole"];

test("the rate reasons and the amount reason are Korean sentences that tell the person to check the sheet, never a bare code", () => {
  for (const code of RATE_REASONS) {
    const text = reasonSentence(code);
    assert.ok(/[가-힣]/.test(text), code);
    assert.notEqual(text, reasonSentence("unknown_code_xyz"), code);
    assert.doesNotMatch(text, /지정|칸을 골/, code);
  }
  assert.equal(reasonSentence("rate_drift"), "다시 올린 시트에서 이전 근거가 맞지 않아요. 확인 전까지 판매 합계 기록을 막아요.");
  assert.match(reasonSentence("rate_ambiguous"), /둘 이상/);
  // D105: game currency, never 원
  assert.match(reasonSentence("amount_not_whole"), /재화 1 단위/);
  assert.doesNotMatch(reasonSentence("amount_not_whole"), /원 단위|원단위/);
});

test("an issue code from the work server reads as a sentence; an unknown code keeps the server's own message", () => {
  assert.equal(issueSentence("rate_drift"), reasonSentence("rate_drift"));
  assert.match(issueSentence("rate_unexplained"), /총무가 시트를 확인/);
  assert.equal(issueSentence("policy_unknown_x", "서버 문장"), "서버 문장");
  assert.equal(issueSentence(undefined, "서버 문장"), "서버 문장");
});
