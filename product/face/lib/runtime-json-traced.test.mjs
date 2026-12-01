// 2026-12-01 preview: the operator chat answered 500 on Vercel with "Cannot find module './boundary.json'". JSON read at
// runtime through createRequire is invisible to Next's file tracer, so each such file must be listed in
// next.config.mjs outputFileTracingIncludes, or the deployed function ships without it.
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

test("every JSON loaded with createRequire in shipped face code is in outputFileTracingIncludes", () => {
  const config = readFileSync(join(FACE, "next.config.mjs"), "utf8");
  const missing = [];
  for (const file of shippedJs(FACE)) {
    const src = readFileSync(file, "utf8");
    if (!src.includes("createRequire")) continue;
    for (const m of src.matchAll(/require\(\s*["'](\.{1,2}\/[^"']+\.json)["']\s*\)/g)) {
      const target = "./" + relative(FACE, join(file, "..", m[1])).split("\\").join("/");
      if (!config.includes(`"${target}"`)) missing.push(target);
    }
  }
  assert.deepEqual(missing, []);
});
