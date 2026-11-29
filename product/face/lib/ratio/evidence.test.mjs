import assert from "node:assert/strict";
import { test } from "node:test";

import { reasonSentence } from "../record/engine-reasons.js";
import { checkNomination, cutRowFor, evidenceSentence, nominationInput, nominationSummary } from "./evidence.js";

const ENV = { GUILDOPS_JOB_URL: "http://127.0.0.1:8790/", GUILDOPS_JOB_TOKEN: "test-token-not-real" };
const NOMINATION = { group: "g3", tab_index: 2, total_cell: "E2", distribute_cell: "F2" };

function fakeFetch(status, body) {
  const calls = [];
  const fn = async (url, init) => {
    calls.push({ url, init, body: init?.body ? JSON.parse(init.body) : undefined });
    if (body instanceof Error) throw body;
    return { status, json: async () => body };
  };
  fn.calls = calls;
  return fn;
}

test("a nomination is shape-checked on the screen: group, whole tab number, two different A1 cells", () => {
  const ok = nominationInput({ group: "g3", tabIndex: "2", totalCell: " e2 ", distributeCell: "F2" });
  assert.deepEqual(ok, { ok: true, value: NOMINATION });
  assert.equal(nominationInput({ group: "weights", tabIndex: 2, totalCell: "E2", distributeCell: "F2" }).ok, false);
  for (const tab of [0, 501, 1.5, "x", ""]) assert.equal(nominationInput({ group: "g3", tabIndex: tab, totalCell: "E2", distributeCell: "F2" }).ok, false, `tab ${tab}`);
  for (const cell of ["E", "2E", "E0", "A1B", ""]) assert.equal(nominationInput({ group: "g3", tabIndex: 2, totalCell: cell, distributeCell: "F2" }).ok, false, `cell ${cell}`);
  const same = nominationInput({ group: "g3", tabIndex: 2, totalCell: "E2", distributeCell: "e2" });
  assert.equal(same.ok, false);
  assert.equal(same.message, "합계 칸과 분배 칸은 서로 다른 칸이어야 해요.");
});

test("a check asks the work server for a dry run only, with the workbook it was given", async () => {
  const f = fakeFetch(200, { dry_run: true, group: "g3", cut: 0.2, cut_key: "r2", rounding: "trunc", digits: 2, pattern: "named_cells" });
  const got = await checkNomination({ guild: "g-test", workbookRef: "/uploads/book.xlsx", nomination: NOMINATION, actor: "op-1", env: ENV, fetchImpl: f });
  assert.equal(got.ok, true);
  assert.equal(got.result.cut_key, "r2");
  assert.equal(f.calls.length, 1);
  assert.equal(f.calls[0].url, "http://127.0.0.1:8790/rates/evidence");
  assert.equal(f.calls[0].body.dry_run, true);
  assert.equal(f.calls[0].body.workbook_ref, "/uploads/book.xlsx");
  assert.equal(f.calls[0].body.actor, "op-1");
  assert.notEqual(f.calls[0].body.approved_by, "op-1", "the server needs approved_by to differ from the actor");
  assert.equal(f.calls[0].init.headers["x-job-token"], ENV.GUILDOPS_JOB_TOKEN);
});

test("bad cases: a refusal keeps its code and says why in a sentence; nothing is checked without a workbook or a server", async () => {
  const refused = fakeFetch(409, { detail: "rate_named_proof_diff" });
  const got = await checkNomination({ guild: "g-test", workbookRef: "/uploads/book.xlsx", nomination: NOMINATION, actor: "op-1", env: ENV, fetchImpl: refused });
  assert.equal(got.ok, false);
  assert.equal(got.code, "rate_named_proof_diff");
  assert.equal(got.message, reasonSentence("rate_named_proof_diff"));

  const noBook = fakeFetch(200, {});
  const nb = await checkNomination({ guild: "g-test", workbookRef: "", nomination: NOMINATION, actor: "op-1", env: ENV, fetchImpl: noBook });
  assert.deepEqual([nb.ok, nb.code], [false, "bad_workbook"]);
  assert.equal(noBook.calls.length, 0);

  const off = await checkNomination({ guild: "g-test", workbookRef: "/x.xlsx", nomination: NOMINATION, actor: "op-1", env: {}, fetchImpl: fakeFetch(200, {}) });
  assert.deepEqual([off.ok, off.code], [false, "off"]);

  const down = await checkNomination({ guild: "g-test", workbookRef: "/x.xlsx", nomination: NOMINATION, actor: "op-1", env: ENV, fetchImpl: fakeFetch(200, new Error("refused")) });
  assert.deepEqual([down.ok, down.code], [false, "unavailable"]);
});

test("the drift and ambiguity reasons are sentences, not codes, and a drift is never silent", () => {
  assert.equal(reasonSentence("rate_drift"), "다시 올린 시트에서 이전 근거가 맞지 않아요. 확인 전까지 판매 합계 기록을 막아요.");
  assert.match(reasonSentence("rate_ambiguous"), /둘 이상/);
  assert.match(reasonSentence("rate_search_limit"), /범위/);
  assert.equal(evidenceSentence("bad_workbook"), "이 길드의 시트 파일을 찾지 못했어요. 시트를 다시 넣어 주세요.");
  assert.equal(evidenceSentence("rate_drift"), reasonSentence("rate_drift"));
});

test("the cut row a request adds is built from the server's answer, and the summary shows the percent", () => {
  const row = cutRowFor({ cut: 0.25, cut_key: "r2" }, NOMINATION);
  assert.deepEqual([row.key, row.group, row.pct, row.adjustable], ["r2", "cut", 25, true]);
  assert.deepEqual(row.source, { kind: "derived", tab_index: 2, cell: "F2", total_cell: "E2" });
  assert.equal(nominationSummary({ ...NOMINATION, cut: 0.25 }), "g3 · 탭 2 · 합계 칸 E2 · 분배 칸 F2 · 뗄 비율 25%");
});
