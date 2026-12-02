// 2026-12-01 preview: the operator chat answered 500 on Vercel with "Cannot find module './boundary.json'". A JSON file
// read at runtime (createRequire / require) was not in the deployed function, even when listed for file tracing.
// Shipped face code imports its JSON statically (`import x from "./x.json" with { type: "json" }`) so the bundler builds
// it in; this test fails when a runtime JSON require comes back.
// 2026-12-02 preview: 보상 등록 answered 500 with ENOENT for ax-agent/.../screenshot-read/games/zeus.json. profile.js read
// the pack with readFileSync off import.meta.url; after bundling that path is not in the function. The pack now comes in
// through lib/screenshot/pack.generated.js; the second test fails when shipped code reads repo files from disk again.
import assert from "node:assert/strict";
import { mkdtempSync, readFileSync, readdirSync, rmSync, statSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, relative } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

const FACE = fileURLToPath(new URL("..", import.meta.url));
// scripts/ runs at build time (prebuild), not in the deployed function.
const SKIP = new Set(["node_modules", ".next", "test-support", "scripts"]);

function shippedJs(dir, out = []) {
  for (const name of readdirSync(dir)) {
    if (SKIP.has(name)) continue;
    const path = join(dir, name);
    if (statSync(path).isDirectory()) shippedJs(path, out);
    else if (/\.(m?js)$/.test(name) && !/\.test\.m?js$/.test(name)) out.push(path);
  }
  return out;
}

test("shipped face code never requires a JSON file at runtime", () => {
  const offenders = [];
  for (const file of shippedJs(FACE)) {
    const src = readFileSync(file, "utf8");
    if (/require\(\s*["'][^"']+\.json["']\s*\)/.test(src)) offenders.push(relative(FACE, file));
  }
  assert.deepEqual(offenders, []);
});

// A file read is a runtime repo read when it is located off the module URL or names a pack outside product/face.
const FS_READ = /\b(readFileSync|readFile|createReadStream)\b/;
const REPO_PATH = /import\.meta\.url|ax-agent|feature-context|screenshot-read|intake_rules/;

export function runtimeRepoReads(files) {
  const offenders = [];
  for (const file of files) {
    const src = readFileSync(file, "utf8");
    if (FS_READ.test(src) && REPO_PATH.test(src)) offenders.push(relative(FACE, file));
  }
  return offenders;
}

test("shipped face code never reads repo files (packs, schemas) from disk at runtime", () => {
  assert.deepEqual(runtimeRepoReads(shippedJs(FACE)), []);
});

test("the read check catches the old profile.js pattern", () => {
  const dir = mkdtempSync(join(tmpdir(), "face-read-"));
  try {
    const bad = join(dir, "profile.js");
    writeFileSync(
      bad,
      'import { readFileSync } from "node:fs";\n' +
        'const here = dirname(fileURLToPath(import.meta.url));\n' +
        'readFileSync(join(here, "../../../../ax-agent/feature-context/features/screenshot-read/games/zeus.json"));\n',
    );
    assert.equal(runtimeRepoReads([bad]).length, 1);
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

test("the operator chat's boundary and vectors load (static JSON imports)", async () => {
  const { BOUNDARY } = await import("../features/operator-chat/engine/boundary.js");
  assert.ok(Array.isArray(BOUNDARY.suspicious_patterns) && BOUNDARY.suspicious_patterns.length > 0);
  await import("../features/operator-chat/engine/redact.js");
});
