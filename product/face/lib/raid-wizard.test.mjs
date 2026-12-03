import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

import {
  RAID_STEPS,
  bindParticipant,
  canAdvance,
  emptyWizardState,
  isUnknownName,
  mergeReads,
  photoChips,
  toConfirmFields,
} from "./raid-wizard.js";

const here = dirname(fileURLToPath(import.meta.url));
const WIZARD = readFileSync(join(here, "../features/staff/client/RaidWizard.js"), "utf8");
const STAFF = readFileSync(join(here, "../features/staff/view.js"), "utf8");
const CSS = readFileSync(join(here, "../app/globals.css"), "utf8");

const ROSTER = [
  { id: "c-alpha", name: "synthetic-alpha" },
  { id: "c-bravo", name: "synthetic-bravo" },
];

function participationResponse(names = ["synthetic-alpha"]) {
  return {
    ok: true,
    kind: "loot",
    rows: names.map((name) => ({
      text: name,
      name_guess: name,
      confidence: "sure",
    })),
    roster: ROSTER,
  };
}

function lootResponse(items = [{ text: "synthetic-ring", item_grade: "영웅", item_category: "장신구" }]) {
  return {
    ok: true,
    kind: "participation",
    rows: items.map((item) => ({
      text: item.text,
      name_guess: null,
      item_grade: item.item_grade,
      item_category: item.item_category,
      quantity: 1,
      confidence: "sure",
    })),
    grades: ["영웅", "희귀"],
    categories: ["장신구", "무기"],
    roster: ROSTER,
  };
}

test("mergeReads uses the toggle kind and accumulates the same kind", () => {
  let state = emptyWizardState({ roster: ROSTER });
  state = mergeReads(state, "participation", participationResponse(["synthetic-alpha"]), 1);
  assert.equal(state.participationPhotos, 1);
  assert.equal(state.lootPhotos, 0);
  assert.equal(state.participants.length, 1);
  assert.equal(state.participants[0].name, "synthetic-alpha");
  assert.equal(state.participants[0].characterId, "c-alpha");
  assert.equal(state.participants[0].unknown, false);
  assert.equal(state.participants[0].included, true);
  state = mergeReads(state, "participation", participationResponse(["synthetic-bravo"]), 2);
  assert.equal(state.participationPhotos, 3);
  assert.equal(state.participants.length, 2);
  assert.equal(state.participants[1].name, "synthetic-bravo");
  assert.deepEqual(photoChips(state), ["참여 사진 3장 · 2명"]);
});

test("mergeReads keeps participation and item reads independent of response.kind", () => {
  let state = emptyWizardState({ roster: ROSTER });
  state = mergeReads(state, "participation", participationResponse(["synthetic-alpha"]));
  state = mergeReads(state, "loot", lootResponse());
  assert.equal(state.participationPhotos, 1);
  assert.equal(state.lootPhotos, 1);
  assert.equal(state.participants.length, 1);
  assert.equal(state.items.length, 1);
  assert.equal(state.items[0].name, "synthetic-ring");
  assert.equal(state.items[0].grade, "영웅");
  assert.deepEqual(photoChips(state), ["참여 사진 1장 · 1명", "아이템 사진 1장 · 1개"]);
});

test("unknown names stay unknown and are not invented in confirm fields", () => {
  const state = mergeReads(
    emptyWizardState({ roster: ROSTER }),
    "participation",
    {
      rows: [{ text: "synthetic-unknown-nick", name_guess: "synthetic-unknown-nick", confidence: "sure" }],
      roster: ROSTER,
    },
  );
  assert.equal(state.participants[0].unknown, true);
  assert.equal(state.participants[0].included, false);
  assert.equal(state.participants[0].characterId, "");
  assert.equal(isUnknownName("synthetic-unknown-nick", ROSTER), true);
  assert.equal(isUnknownName("synthetic-alpha", ROSTER), false);
  const fields = toConfirmFields(state);
  assert.equal(fields.rows.length, 0);
  const forced = {
    ...state,
    participants: [{ ...state.participants[0], included: true }],
  };
  assert.equal(toConfirmFields(forced).rows.length, 0);
  const named = bindParticipant({ ...state.participants[0], name: "synthetic-bravo", included: true }, ROSTER);
  assert.equal(named.unknown, false);
  assert.equal(named.characterId, "c-bravo");
});

test("canAdvance enables next when a read exists or reading is off", () => {
  const empty = emptyWizardState();
  assert.equal(canAdvance(1, empty), false);
  assert.equal(canAdvance(1, { ...empty, readDisabled: true }), true);
  assert.equal(canAdvance(1, mergeReads(empty, "participation", participationResponse())), true);
  assert.equal(canAdvance(1, mergeReads(empty, "loot", lootResponse())), true);
  assert.equal(canAdvance(1, { ...empty, participationPhotos: 1 }), true);
  assert.equal(canAdvance(2, empty), true);
  assert.equal(canAdvance(3, empty), true);
  assert.equal(canAdvance(4, empty), false);
});

test("toConfirmFields ships row_kind and sale_minor and skips empty participation", () => {
  let state = emptyWizardState({
    roster: ROSTER,
    splitMethod: "equal_split",
    splitPcts: "40,40,20",
  });
  state = mergeReads(state, "participation", participationResponse(["synthetic-alpha", "synthetic-bravo"]));
  state = mergeReads(
    state,
    "loot",
    lootResponse([
      { text: "synthetic-ring", item_grade: "영웅", item_category: "장신구" },
      { text: "synthetic-gem", item_grade: "희귀", item_category: "무기" },
    ]),
  );
  state = {
    ...state,
    items: state.items.map((item, index) => ({ ...item, saleMinor: index === 0 ? "40" : "60" })),
    participants: state.participants.map((row, index) => ({ ...row, included: index === 0 })),
  };
  const fields = toConfirmFields(state);
  assert.equal(fields.kind, "raid");
  assert.equal(fields.sale_minor, "");
  assert.equal(fields.split_method, "equal_split");
  assert.equal(fields.rows.length, 3);
  assert.equal(fields.rows[0].row_kind, "participation");
  assert.equal(fields.rows[0].row_name, "synthetic-alpha");
  assert.equal(fields.rows[0].row_character, "c-alpha");
  assert.equal(fields.rows[1].row_kind, "loot");
  assert.equal(fields.rows[1].row_text, "synthetic-ring");
  assert.equal(fields.rows[1].row_sale, "40");
  assert.equal(fields.rows[2].row_kind, "loot");
  assert.equal(fields.rows[2].row_sale, "60");
  const empty = toConfirmFields(emptyWizardState());
  assert.equal(empty.kind, "raid");
  assert.equal(empty.rows.length, 0);
});

test("wizard client reads json over fetch and does not keep a photo preview", () => {
  assert.match(WIZARD, /"use client"/);
  assert.match(WIZARD, /screenshot\?format=json/);
  assert.match(WIZARD, /fetch\s*\(/);
  assert.match(WIZARD, /role="radiogroup"/);
  assert.match(WIZARD, /참여 명단/);
  assert.match(WIZARD, /분배 초안 만들기/);
  assert.match(WIZARD, /누구인지 몰라요/);
  assert.equal(/createObjectURL/.test(WIZARD), false);
  assert.equal(/revokeObjectURL/.test(WIZARD), false);
  assert.equal(/previewUrl/.test(WIZARD), false);
  assert.equal(/<img/.test(WIZARD), false);
  assert.equal(/recordAttendance/.test(WIZARD), false);
  assert.deepEqual(RAID_STEPS, ["사진 올리기", "정리 결과", "내판가", "결과 확인"]);
  assert.match(STAFF, /id="tonight-manual"/);
  assert.match(STAFF, /RaidWizard/);
  assert.equal(/title="참여 사진"/.test(STAFF), false);
  assert.equal(/title="아이템 사진"/.test(STAFF), false);
  assert.match(CSS, /\.raid-area \.raid-wizard/);
  assert.match(CSS, /\.raid-area \.raid-wizard-dropzone/);
});
