import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const DROP = readFileSync(join(here, "../components/ScreenshotDrop.js"), "utf8");
const STAFF = readFileSync(join(here, "../features/staff/view.js"), "utf8");
const CSS = readFileSync(join(here, "../app/globals.css"), "utf8");

test("screenshot drop keeps native multipart post and immediate submit", () => {
  assert.match(DROP, /method="post"/);
  assert.match(DROP, /encType="multipart\/form-data"/);
  assert.match(DROP, /action=\{`\/g\/\$\{guild\}\/screenshot`\}/);
  assert.match(DROP, /name="image"/);
  assert.match(DROP, /name="kind_hint"/);
  assert.match(DROP, /name="role"/);
  assert.match(DROP, /accept="image\/\*"/);
  assert.match(DROP, /multiple/);
  assert.match(DROP, /requestSubmit/);
  assert.match(DROP, /이 사진을 읽어요/);
  assert.match(DROP, /사진 올리기/);
  assert.equal(/fetch\s*\(/.test(DROP), false);
  assert.equal(/application\/json/.test(DROP), false);
  assert.equal(/createObjectURL/.test(DROP), false);
  assert.equal(/revokeObjectURL/.test(DROP), false);
  assert.equal(/previewUrl/.test(DROP), false);
  assert.equal(/shot-workspace/.test(DROP), false);
  assert.equal(/screenshot\/confirm/.test(DROP), false);
  assert.equal(/screenshot-ui/.test(DROP), false);
});

test("raid and power keep layout titles and native drop forms", () => {
  assert.match(STAFF, /id="screenshot-drop"/);
  assert.match(STAFF, /id="tonight"/);
  assert.match(STAFF, /id="tonight-manual"/);
  assert.match(STAFF, /id="split-preview"/);
  assert.match(STAFF, /id="power-snapshots"/);
  assert.match(STAFF, /kindHint="combat_power"/);
  assert.match(STAFF, /title="전투력 사진"/);
  assert.equal(/kindHint="participation"/.test(STAFF), false);
  assert.equal(/kindHint="loot"/.test(STAFF), false);
  assert.equal(/title="참여 사진"/.test(STAFF), false);
  assert.equal(/title="아이템 사진"/.test(STAFF), false);
  assert.match(STAFF, /보상 등록/);
  assert.match(STAFF, /전투력 올리기/);
  assert.match(STAFF, /RaidWizard/);
  assert.match(CSS, /\.shot-form/);
  assert.match(CSS, /\.drop-zone/);
  assert.match(CSS, /\.row\.unsure/);
  assert.match(CSS, /\.raid-area \.raid-wizard/);
  assert.equal(/shot-workspace/.test(CSS), false);
  assert.equal(/shot-original/.test(CSS), false);
  assert.equal(/shot-preview-image/.test(CSS), false);
  assert.equal(/5fr 7fr/.test(CSS), false);
});
