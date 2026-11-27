import assert from "node:assert/strict";
import { test } from "node:test";

import { liveAreaData } from "./live-payload.js";

test("live memo notes carry date and source without amount", () => {
  const data = liveAreaData(
    {
      ok: true,
      memo: [
        {
          label: "합성 메모 한 줄",
          day: "2026-11-22",
          sheet: "합성 작업시트",
          amount: 999,
          note: "frame:memo",
        },
      ],
      gaps: [],
    },
    { area: "memo" },
  );
  assert.equal(data.kind, "memo");
  assert.equal(data.notes.length, 1);
  assert.equal(data.notes[0].title, "합성 메모 한 줄");
  assert.equal(data.notes[0].date, "2026-11-22");
  assert.equal(data.notes[0].source, "합성 작업시트");
  assert.equal(Object.hasOwn(data.notes[0], "amount"), false);
  assert.equal(data.notes[0].amount, undefined);
});
