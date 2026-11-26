import assert from "node:assert/strict";
import { test } from "node:test";

import {
  memoTitle,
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

test("memoTitle keeps Korean and mixed time text, hides id-like tokens", () => {
  assert.equal(memoTitle("연합 규칙"), "연합 규칙");
  assert.equal(memoTitle("11.24 점검"), "11.24 점검");
  assert.equal(memoTitle("13:20 시작"), "13:20 시작");
  assert.equal(memoTitle("이름 3"), "이름 3");
  assert.equal(memoTitle("synmemo01"), "이름 없는 줄");
  assert.equal(memoTitle("aaaaaaaa-bbbb-4ccc-9ddd-eeeeeeeeeeee"), "이름 없는 줄");
  assert.equal(memoTitle(""), "이름 없는 줄");
  assert.equal(memoTitle("   "), "이름 없는 줄");
  assert.equal(memoTitle(null), "이름 없는 줄");
});
