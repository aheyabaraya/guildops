// P0-1 / P2-6 (D110): theme follows the system setting, §4 tokens in both schemes, 4.5:1 text contrast,
// Pretendard self-hosted under /fonts/ and allowed by the CSP.
import test from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync, readdirSync } from "node:fs";
import { checkContrast, themeTokens } from "../scripts/check-contrast.mjs";
import nextConfig from "../next.config.mjs";

const read = (rel) => readFileSync(new URL(rel, import.meta.url), "utf8");
const CSS = read("../app/globals.css");
const FONT_CSS = read("../app/pretendard.css");
const LAYOUT = read("../app/layout.js");

const SECTION4 = [
  "--bg", "--surface", "--surface-2", "--line", "--line-strong", "--text", "--text-2", "--text-3",
  "--accent", "--accent-hover", "--accent-soft", "--on-accent", "--focus",
  "--ok", "--ok-bg", "--wait", "--wait-bg", "--calc", "--calc-bg", "--risk", "--risk-bg",
  "--fs-meta", "--fs-body", "--fs-strong", "--fs-title", "--fs-figure", "--fw-regular", "--fw-strong", "--fw-bold",
  "--lh-body", "--ls-body", "--space-1", "--space-6", "--r-card", "--r-ctl", "--r-chip", "--shadow", "--shadow-panel",
  "--touch", "--row-h", "--font-sans",
];
const OLD_NAMES = [
  "--surface2", "--muted", "--nav", "--accent-ink", "--cta", "--cta-ink", "--cta-hover", "--ok-soft", "--ok-ink",
  "--wait-soft", "--wait-ink", "--warn", "--warn-soft", "--warn-ink", "--calc-soft", "--calc-ink",
];
const COLORS = SECTION4.filter((name) => /^--(bg|surface|line|text|accent|on-accent|focus|ok|wait|calc|risk)/.test(name));

test("light and dark schemes both define every §4 token and the older names still resolve", () => {
  const tokens = themeTokens(CSS);
  assert.ok(tokens.darkDeclared, "dark scheme comes from prefers-color-scheme");
  for (const scheme of ["light", "dark"]) {
    for (const name of [...SECTION4, ...OLD_NAMES]) {
      assert.ok(tokens[scheme][name], `${scheme} ${name}`);
    }
  }
  for (const name of COLORS) {
    assert.match(tokens.light[name], /^#[0-9a-f]{6}$/i, name);
    assert.match(tokens.dark[name], /^#[0-9a-f]{6}$/i, name);
    assert.notEqual(tokens.light[name].toLowerCase(), tokens.dark[name].toLowerCase(), `${name} differs per scheme`);
  }
  assert.equal(tokens.light["--muted"], tokens.light["--text-2"]);
  assert.equal(tokens.dark["--warn-ink"], tokens.dark["--risk"]);
  assert.equal(tokens.light["--fs-body"], "14px");
  assert.equal(tokens.light["--r-card"], "14px");
});

test("the theme follows the system: no manual toggle, color-scheme set per scheme", () => {
  assert.doesNotMatch(CSS, /data-theme/);
  assert.match(CSS, /@media \(prefers-color-scheme: dark\)\s*\{\s*:root\s*\{[^}]*color-scheme: dark;/);
  assert.match(LAYOUT, /colorScheme: "light dark"/);
});

test("every text pair is 4.5:1 or more and UI pairs 3:1 in both schemes", () => {
  const failed = checkContrast(CSS).filter((row) => !row.ok);
  assert.deepEqual(failed, []);
});

test("the contrast check fails a low-contrast token and a missing one", () => {
  const weak = CSS.replace("--text-3:#666D7A;", "--text-3:#8A919C;");
  assert.notEqual(weak, CSS);
  const rows = checkContrast(weak).filter((row) => !row.ok);
  assert.ok(rows.some((row) => row.scheme === "light" && row.fg === "--text-3"));
  const missing = checkContrast(CSS.replace("--risk-bg:#FBEAEA;", "")).filter((row) => !row.ok);
  assert.ok(missing.some((row) => row.scheme === "light" && row.bg === "--risk-bg"));
});

test("body text: Korean keeps words together, long names wrap, numbers are tabular", () => {
  const body = /\nbody \{([^}]*)\}/.exec(CSS)[1];
  assert.match(body, /word-break: keep-all;/);
  assert.match(body, /overflow-wrap: anywhere;/);
  assert.match(body, /var\(--font-sans\)/);
  assert.match(CSS, /font-variant-numeric: tabular-nums/);
  assert.doesNotMatch(/\.row \.main \{([^}]*)\}/.exec(CSS)[1], /ellipsis/);
  assert.match(CSS, /:focus-visible \{\s*outline: 2px solid var\(--focus\);/);
});

test("Pretendard is self-hosted: every @font-face url is a file under /fonts/, with the OFL license", () => {
  const urls = [...FONT_CSS.matchAll(/url\(([^)]+)\)/g)].map((m) => m[1].replace(/["']/g, ""));
  assert.equal(urls.length, 92);
  const files = new Set(readdirSync(new URL("../public/fonts/pretendard/", import.meta.url)));
  for (const url of urls) {
    assert.match(url, /^\/fonts\/pretendard\/[A-Za-z0-9.]+\.woff2$/, url);
    assert.ok(files.has(url.split("/").pop()), url);
  }
  assert.match(FONT_CSS, /font-display:swap/);
  assert.match(read("../public/fonts/pretendard/LICENSE.txt"), /SIL Open Font License, Version 1\.1/);
  assert.ok(existsSync(new URL("../public/fonts/pretendard/LICENSE.txt", import.meta.url)));
  assert.match(LAYOUT, /import "\.\/pretendard\.css";/);
  assert.match(CSS, /--font-sans:"Pretendard Variable"/);
});

test("the CSP allows fonts from this origin only", async () => {
  const routes = await nextConfig.headers();
  const csp = routes
    .flatMap((route) => route.headers)
    .find((header) => header.key === "Content-Security-Policy").value;
  const fontSrc = csp.split(";").map((part) => part.trim()).find((part) => part.startsWith("font-src"));
  assert.equal(fontSrc, "font-src 'self'");
  assert.match(csp, /default-src 'self'/);
  assert.doesNotMatch(csp, /https?:\/\/[^ ;]*font/i);
});
