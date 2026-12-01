// 2026-12-01 preview: the operator chat answered 500 on Vercel with "Cannot find module './boundary.json'". A JSON file
// read at runtime (createRequire / require) was not in the deployed function, even when listed for file tracing.
// Shipped face code imports its JSON statically (`import x from "./x.json" with { type: "json" }`) so the bundler builds
// it in; this test fails when a runtime JSON require comes back.
import assert from "node:assert/strict";
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join, relative } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

const FACE = fileURLToPath(new URL("..", import.meta.url));
const SKIP = new Set(["node_modules", ".next", "test-support"]);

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

test("the operator chat's boundary and vectors load (static JSON imports)", async () => {
  const { BOUNDARY } = await import("../features/operator-chat/engine/boundary.js");
  assert.ok(Array.isArray(BOUNDARY.suspicious_patterns) && BOUNDARY.suspicious_patterns.length > 0);
  await import("../features/operator-chat/engine/redact.js");
});
