import assert from "node:assert/strict";
import { test } from "node:test";

import {
  noteBody,
  reviewKindLabel,
  reviewSource,
  visibilityLabel,
  visibleMemoNotes,
} from "./display.js";

test("member memo list hides staff notes and keeps public titles", () => {
  const notes = [
    { title: "연합 규칙", visibility: "public" },
    { title: "운영 메모장", visibility: "staff" },
  ];
  const member = visibleMemoNotes(notes, "member");
  assert.deepEqual(
    member.map((row) => row.title),
    ["연합 규칙"],
  );
  const operator = visibleMemoNotes(notes, "operator");
  assert.equal(operator.length, 2);
  const approver = visibleMemoNotes(notes, "approver");
  assert.equal(approver.length, 2);
});

test("memo body and review source render only when supplied", () => {
  assert.equal(noteBody({ title: "연합 규칙", visibility: "public" }), "");
  assert.equal(noteBody({ title: "연합 규칙", body: "  공개 안내  " }), "공개 안내");
  assert.equal(reviewSource({ title: "수식", severity: "check" }), "");
  assert.equal(reviewSource({ title: "수식", source: "합성!E4" }), "합성!E4");
  assert.equal(reviewKindLabel("check"), "확인 필요");
  assert.equal(reviewKindLabel("info"), "안내");
  assert.equal(reviewKindLabel("blocked"), "처리 보류");
  assert.equal(visibilityLabel("staff"), "운영진");
  assert.equal(visibilityLabel("public"), "공개");
});
