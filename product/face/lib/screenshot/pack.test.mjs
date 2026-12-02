// The screenshot-read pack is the single source (D65); pack.generated.js is its built-in copy for the deployed face.
// These tests fail when the copy drifts from the pack or when profile.js stops serving the pack's values.
import assert from "node:assert/strict";
import { cpSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";

import { OUT_FILE, PACK_DIR, renderPackModule } from "../../scripts/sync-screenshot-pack.mjs";
import { GAMES, instructionSection, loadGameProfile, schemaJson } from "./profile.js";

test("pack.generated.js matches the screenshot-read pack (run npm run sync-pack when it fails)", () => {
  assert.equal(readFileSync(OUT_FILE, "utf8"), renderPackModule());
});

test("every face game profile comes from the pack's games/<game>.json", () => {
  for (const game of GAMES) {
    const want = JSON.parse(readFileSync(join(PACK_DIR, "games", `${game}.json`), "utf8"));
    assert.deepEqual(loadGameProfile(game), want);
    assert.equal(loadGameProfile(game).game, game);
  }
});

test("an unknown game is refused, not served from another profile", () => {
  assert.throws(() => loadGameProfile("nope"), /game_profile_missing/);
  assert.throws(() => loadGameProfile("__proto__"), /game_profile_missing/);
});

test("instruction section and schema body come from the pack", () => {
  const readme = readFileSync(join(PACK_DIR, "README.md"), "utf8");
  const section = instructionSection();
  assert.ok(section.startsWith("## 지시 (모델에게 그대로 준다)"));
  assert.ok(readme.includes(section));
  const want = JSON.parse(readFileSync(join(PACK_DIR, "schema.json"), "utf8"));
  delete want.$schema;
  assert.deepEqual(JSON.parse(schemaJson()), want);
});

test("an edit to a pack game file makes the committed module stale", () => {
  const dir = mkdtempSync(join(tmpdir(), "pack-"));
  try {
    cpSync(PACK_DIR, dir, { recursive: true });
    const zeus = join(dir, "games", "zeus.json");
    writeFileSync(zeus, readFileSync(zeus, "utf8").replace('"game": "zeus"', '"game": "zeus-edited"'));
    assert.notEqual(renderPackModule(dir), readFileSync(OUT_FILE, "utf8"));
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});
