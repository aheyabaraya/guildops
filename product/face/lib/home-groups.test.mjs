import assert from "node:assert/strict";
import { test } from "node:test";

import { splitVisibleRows } from "./home-groups.js";

test("splitVisibleRows with no rows leaves rest empty", () => {
  const rows = [];
  const { visible, rest } = splitVisibleRows(rows);
  assert.deepEqual(visible, []);
  assert.deepEqual(rest, []);
  assert.notEqual(visible, rows);
});

test("splitVisibleRows at or below the limit leaves rest empty", () => {
  const three = [{ id: 1 }, { id: 2 }, { id: 3 }];
  const five = [{ id: 1 }, { id: 2 }, { id: 3 }, { id: 4 }, { id: 5 }];
  const short = splitVisibleRows(three, 5);
  assert.deepEqual(
    short.visible.map((row) => row.id),
    [1, 2, 3],
  );
  assert.deepEqual(short.rest, []);
  const exact = splitVisibleRows(five);
  assert.equal(exact.visible.length, 5);
  assert.deepEqual(exact.rest, []);
});

test("splitVisibleRows above the limit keeps the extra rows in rest", () => {
  const rows = [{ id: 1 }, { id: 2 }, { id: 3 }, { id: 4 }, { id: 5 }, { id: 6 }, { id: 7 }];
  const { visible, rest } = splitVisibleRows(rows, 5);
  assert.deepEqual(
    visible.map((row) => row.id),
    [1, 2, 3, 4, 5],
  );
  assert.deepEqual(
    rest.map((row) => row.id),
    [6, 7],
  );
});

test("splitVisibleRows does not mutate the original rows", () => {
  const rows = [{ id: 1 }, { id: 2 }, { id: 3 }, { id: 4 }, { id: 5 }, { id: 6 }];
  const before = rows.map((row) => row.id);
  const { visible, rest } = splitVisibleRows(rows, 5);
  visible.push({ id: 99 });
  rest.pop();
  assert.equal(rows.length, 6);
  assert.deepEqual(
    rows.map((row) => row.id),
    before,
  );
});
