import assert from "node:assert/strict";
import { test } from "node:test";

import { canRerun, rerunMessage } from "./rerun.js";

test("the button needs review, a job id and the rerun flag from the view", () => {
  assert.equal(canRerun({ can_rerun: true, job_id: "job-1" }), true);
  assert.equal(canRerun({ can_rerun: true, job_id: null }), false);
  assert.equal(canRerun({ can_rerun: false, job_id: "job-1" }), false);
  assert.equal(canRerun(null), false);
});

test("409 detail words become sentences; unknown details get the general sentence", () => {
  assert.match(rerunMessage(409, "not_waiting_for_review"), /검토 대기 상태가 아니라서/);
  assert.match(rerunMessage(409, "model_off"), /모델 호출이 꺼져 있어요/);
  assert.match(rerunMessage(409, "job_active"), /진행 중인 작업/);
  assert.match(rerunMessage(409, "something_new"), /지금은 다시 분류할 수 없어요/);
});

test("404 asks for a reload; 503 and an unknown status say the job server is not reachable or failed", () => {
  assert.match(rerunMessage(404), /새로 고쳐/);
  assert.match(rerunMessage(503), /작업 서버에 연결하지 못했어요/);
  assert.match(rerunMessage(500), /처리하지 못했어요/);
});
