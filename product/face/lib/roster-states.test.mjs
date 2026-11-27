import assert from "node:assert/strict";
import { test } from "node:test";

import { createFixtureStore } from "./data/fixture.js";

const OP = "u-zeus-op";
const AP = "u-zeus-ap";

async function reward(store, participants, sale = "90") {
  return store.recordAttendance({
    guildId: "g-zeus",
    actorId: OP,
    boss: "합성 명단",
    contentKind: "boss",
    participants,
    saleMinor: sale,
    splitMethod: "equal_split",
  });
}

test("a draft roster blocks approval; confirming the roster allows it", async () => {
  const store = createFixtureStore();
  const { runId, eventId } = await reward(store, ["c-alpha", "c-bravo"]);
  const ledgerBefore = store.state.ledger.length;
  await assert.rejects(store.approveAndPost({ guildId: "g-zeus", actorId: AP, runId }), /roster_not_confirmed/);
  assert.equal(store.state.runs.find((row) => row.id === runId).status, "draft");
  assert.equal(store.state.ledger.length, ledgerBefore);
  await store.confirmRoster({ guildId: "g-zeus", actorId: OP, eventId });
  const posted = await store.approveAndPost({ guildId: "g-zeus", actorId: AP, runId });
  assert.equal(posted.ok, true);
});

test("editing a draft roster recalculates the unapproved draft with the same method and budget", async () => {
  const store = createFixtureStore();
  const { runId, eventId } = await reward(store, ["c-alpha", "c-bravo"], "90");
  const before = store.state.runs.find((row) => row.id === runId);
  assert.deepEqual(before.lines.filter((l) => l.kind === "credit").map((l) => l.amount), [45, 45]);
  const result = await store.setRoster({
    guildId: "g-zeus",
    actorId: OP,
    eventId,
    characterIds: ["c-alpha", "c-bravo", "c-charlie"],
  });
  assert.equal(result.recalculated, 1);
  assert.equal(store.state.runs.some((row) => row.id === runId), false);
  const next = store.state.runs.filter((row) => row.eventId === eventId);
  assert.equal(next.length, 1);
  assert.equal(next[0].method, before.method);
  assert.equal(next[0].budget, before.budget);
  const credits = next[0].lines.filter((l) => l.kind === "credit");
  assert.equal(credits.length, 3);
  assert.equal(credits.reduce((sum, l) => sum + l.amount, 0) + next[0].remainder, 90);
});

test("a confirmed roster is locked", async () => {
  const store = createFixtureStore();
  const { eventId } = await reward(store, ["c-alpha"]);
  await store.confirmRoster({ guildId: "g-zeus", actorId: OP, eventId });
  await assert.rejects(
    store.setRoster({ guildId: "g-zeus", actorId: OP, eventId, characterIds: ["c-alpha", "c-bravo"] }),
    /roster_confirmed/,
  );
  await assert.rejects(store.confirmRoster({ guildId: "g-zeus", actorId: OP, eventId }), /roster_not_draft/);
});

test("roster edits refuse unknown or other-guild characters and empty rosters", async () => {
  const store = createFixtureStore();
  const { eventId } = await reward(store, ["c-alpha"]);
  await assert.rejects(
    store.setRoster({ guildId: "g-zeus", actorId: OP, eventId, characterIds: ["c-lords-alpha"] }),
    /unknown_character/,
  );
  await assert.rejects(store.setRoster({ guildId: "g-zeus", actorId: OP, eventId, characterIds: [] }), /participants_required/);
});

test("a new member enters only by operator approval, exact names only", async () => {
  const store = createFixtureStore();
  const { eventId } = await reward(store, ["c-alpha"], "");
  const roster = () => store.state.characters.filter((row) => row.guildId === "g-zeus").map((row) => row.name);
  const { id } = await store.proposeCandidate({
    guildId: "g-zeus",
    actorId: AP,
    name: "synthetic-newcomer",
    source: "manual",
    eventId,
  });
  assert.equal(roster().includes("synthetic-newcomer"), false);
  const again = await store.proposeCandidate({ guildId: "g-zeus", actorId: OP, name: "synthetic-newcomer", source: "manual" });
  assert.equal(again.id, id);
  await assert.rejects(
    store.proposeCandidate({ guildId: "g-zeus", actorId: OP, name: "synthetic-alpha", source: "manual" }),
    /candidate_already_member/,
  );
  const decided = await store.decideCandidate({ guildId: "g-zeus", actorId: OP, candidateId: id, approve: true });
  assert.equal(roster().includes("synthetic-newcomer"), true);
  assert.equal(decided.addedToEvent, true);
  const event = store.state.attendance.find((row) => row.id === eventId);
  assert.ok(event.participants.includes(decided.characterId));
  await assert.rejects(
    store.decideCandidate({ guildId: "g-zeus", actorId: OP, candidateId: id, approve: true }),
    /candidate_not_pending/,
  );
});

test("a rejected candidate never becomes a character", async () => {
  const store = createFixtureStore();
  const { id } = await store.proposeCandidate({ guildId: "g-zeus", actorId: OP, name: "synthetic-drifter", source: "screenshot" });
  await store.decideCandidate({ guildId: "g-zeus", actorId: OP, candidateId: id, approve: false });
  assert.equal(store.state.characters.some((row) => row.name === "synthetic-drifter"), false);
});
