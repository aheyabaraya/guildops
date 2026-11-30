import assert from "node:assert/strict";
import { test } from "node:test";

import { applyCancel, checkPlaceBid, decideAuction, pickDraw } from "./rules.js";
import { VECTORS } from "./vectors.mjs";

function matchWinner(got, expect) {
  if (expect.among) {
    assert.equal(got.decidedBy, expect.decidedBy);
    assert.equal(got.price, expect.price);
    assert.equal(expect.among.includes(got.c), true, `${got.c} not in ${expect.among}`);
    return;
  }
  assert.equal(got.c, expect.c);
  assert.equal(got.price, expect.price);
  assert.equal(got.decidedBy, expect.decidedBy);
}

for (const vector of VECTORS) {
  test(vector.name, () => {
    if (vector.kind === "place") {
      if (vector.expectPlaceError) {
        assert.throws(() => checkPlaceBid(vector.place), { message: vector.expectPlaceError });
        return;
      }
      assert.deepEqual(checkPlaceBid(vector.place), vector.expectPlace);
      return;
    }

    const got = decideAuction(vector);
    const expected = vector.expect.winners;
    assert.equal(got.winners.length, expected.length);
    for (let i = 0; i < expected.length; i += 1) {
      matchWinner(got.winners[i], expected[i]);
    }

    if (vector.expect.excluded) {
      assert.deepEqual(got.excluded, vector.expect.excluded);
    }
    // A closed auction that had valid bids is never reported as "no bids".
    const valid = (vector.bids || []).filter((b) => !b.withdrawn && Number(b.max) >= Number(vector.startMinor));
    if (valid.length) {
      assert.equal(got.winners.some((row) => row.decidedBy === "no_bids"), false, "no_bids with valid bids");
    }

    if (vector.name.startsWith("B12")) {
      const again = decideAuction(vector);
      assert.equal(again.winners[0].c, got.winners[0].c);
      const drawn = pickDraw(["A", "B", "C"], vector.seedHex, vector.auctionId, 1);
      assert.equal(got.winners[0].c, drawn.winner);
    }

    if (vector.kind === "cancel") {
      const rows = got.winners.map((row, index) => ({
        id: index + 1,
        ...row,
        cancelled: false,
      }));
      const cancelled = applyCancel(rows, vector.cancel.resultId, vector.cancel.reason);
      assert.equal(cancelled.results[0].cancelled, true);
      assert.equal(cancelled.results.length, 1);
      assert.equal(cancelled.correction.kind, "correction");
      assert.equal(cancelled.correction.reason, vector.cancel.reason);
    }

    if (vector.participants) {
      assert.equal(vector.participants.includes(got.winners[0].c), true);
    }
  });
}
