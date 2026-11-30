import assert from "node:assert/strict";
import test from "node:test";

import { bidsPostgresMethods } from "./bids-postgres.js";
import { refusalFor } from "../bids/refusal.js";

const EVENT = "11111111-2222-4333-8444-555555555555";
const OTHER = "99999999-2222-4333-8444-555555555555";

// A tagged-template stand-in for the postgres client: records each statement and its values.
function fakeStore({ events = [{ id: EVENT }] } = {}) {
  const calls = [];
  const tx = async (strings, ...values) => {
    const text = strings.join("?").replace(/\s+/g, " ");
    calls.push({ text, values });
    if (text.includes("from guildops_v07.events")) return events;
    // 045: the manual open goes through open_auction_once, which says whether it was a repeat.
    if (text.includes("open_auction_once")) return [{ r: { id: "auction-1", duplicate: false } }];
    return [];
  };
  const methods = bidsPostgresMethods(async (_userId, fn) => fn(tx));
  return { methods, calls };
}

const base = { guildId: "g-zeus", lootId: "", item: "synthetic-blade", category: "", qty: "1", startMinor: "1500", actorId: "u-1" };

test("manual open with the fixture's made-up event id uses the guild's latest event, not the uuid cast of it", async () => {
  const { methods, calls } = fakeStore();
  const out = await methods.openAuction({ ...base, eventId: "e-open" });
  assert.deepEqual(out, { ok: true, id: "auction-1", duplicate: false });
  const open = calls.find((call) => call.text.includes("open_auction_once"));
  assert.ok(open.values.includes(EVENT));
  assert.ok(!calls.some((call) => call.values.includes("e-open")));
});

test("manual open with no event id also takes the latest event", async () => {
  const { methods, calls } = fakeStore();
  await methods.openAuction({ ...base, eventId: "" });
  assert.ok(calls.find((call) => call.text.includes("open_auction")).values.includes(EVENT));
});

test("a real event id is used as given and the events table is not read", async () => {
  const { methods, calls } = fakeStore();
  await methods.openAuction({ ...base, eventId: OTHER });
  assert.ok(calls.find((call) => call.text.includes("open_auction")).values.includes(OTHER));
  assert.ok(!calls.some((call) => call.text.includes("from guildops_v07.events")));
});

test("a guild with no event at all is refused with a sentence the operator can read, and opens nothing", async () => {
  const { methods, calls } = fakeStore({ events: [] });
  await assert.rejects(methods.openAuction({ ...base, eventId: "e-open" }), (err) => {
    assert.equal(err.code, "event_missing");
    assert.match(refusalFor(err, "fallback"), /보스 일정/);
    return true;
  });
  assert.ok(!calls.some((call) => call.text.includes("open_auction")));
});
