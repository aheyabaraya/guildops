import assert from "node:assert/strict";
import { test } from "node:test";

import { CONTENT_KINDS, contentKindLabel, parseContentKind } from "./content-kind.js";
import { contentKindLabel as displayLabel } from "./display.js";
import { createFixtureStore } from "./data/fixture.js";
import { emptyWizardState, setContentKind, toConfirmFields } from "./raid-wizard.js";

test("content kinds are exactly boss and siege (D84 one category)", () => {
  assert.deepEqual(CONTENT_KINDS, ["boss", "siege"]);
});

test("parseContentKind defaults to boss and refuses anything else", () => {
  assert.equal(parseContentKind(undefined), "boss");
  assert.equal(parseContentKind(""), "boss");
  assert.equal(parseContentKind("siege"), "siege");
  assert.equal(parseContentKind(["siege"]), "siege");
  assert.equal(parseContentKind("raid_x"), null);
  assert.equal(parseContentKind("SIEGE"), null);
  assert.equal(parseContentKind("loot"), null);
});

test("labels come from one place", () => {
  assert.equal(contentKindLabel("boss"), "보탐");
  assert.equal(contentKindLabel("siege"), "공성");
  assert.equal(contentKindLabel("other"), "—");
  assert.equal(displayLabel("siege"), "공성");
});

test("wizard defaults to boss, switches to siege, ignores unknown", () => {
  const start = emptyWizardState();
  assert.equal(start.contentKind, "boss");
  assert.equal(toConfirmFields(start).content_kind, "boss");
  const siege = setContentKind(start, "siege");
  assert.equal(toConfirmFields(siege).content_kind, "siege");
  assert.equal(setContentKind(siege, "nope").contentKind, "siege");
});

test("fixture store refuses an unknown content kind before writing", async () => {
  const store = createFixtureStore();
  const runs = store.state.runs.length;
  const events = store.state.attendance.length;
  await assert.rejects(
    store.recordAttendance({
      guildId: "g-zeus",
      actorId: "u-zeus-op",
      contentKind: "raid_x",
      participants: ["c-bravo"],
      saleMinor: "100",
    }),
    /content_kind_unknown/,
  );
  assert.equal(store.state.runs.length, runs);
  assert.equal(store.state.attendance.length, events);
});

test("siege and boss drafts use the identical split path (no siege-only rule)", async () => {
  const store = createFixtureStore();
  const base = { guildId: "g-zeus", actorId: "u-zeus-op", participants: ["c-alpha", "c-bravo", "c-charlie"], saleMinor: "100" };
  const boss = await store.recordAttendance({ ...base, contentKind: "boss" });
  const siege = await store.recordAttendance({ ...base, contentKind: "siege" });
  const bossRun = store.state.runs.find((row) => row.id === boss.runId);
  const siegeRun = store.state.runs.find((row) => row.id === siege.runId);
  assert.equal(bossRun.contentKind, "boss");
  assert.equal(siegeRun.contentKind, "siege");
  assert.equal(siegeRun.method, bossRun.method);
  assert.deepEqual(
    siegeRun.lines.map((line) => line.amount),
    bossRun.lines.map((line) => line.amount),
  );
});
