#!/usr/bin/env node
// Contrast check for the theme tokens in app/globals.css (§4, D110, P2-6).
// Reads the light :root block and the prefers-color-scheme: dark :root block, resolves var() aliases, and checks
// every pair below in both schemes: text pairs 4.5:1 (WCAG AA body text), UI pairs 3:1 (focus ring, input border).
// Run: node scripts/check-contrast.mjs  (exit 1 when a pair fails). lib/theme-tokens.test.mjs calls checkContrast.
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

export const TEXT_PAIRS = [
  ["--text", "--bg"], ["--text", "--surface"], ["--text", "--surface-2"],
  ["--text-2", "--bg"], ["--text-2", "--surface"], ["--text-2", "--surface-2"],
  ["--text-3", "--bg"], ["--text-3", "--surface"], ["--text-3", "--surface-2"],
  ["--accent", "--bg"], ["--accent", "--surface"], ["--accent", "--surface-2"], ["--accent", "--accent-soft"],
  ["--on-accent", "--accent"], ["--on-accent", "--accent-hover"],
  ["--ok", "--ok-bg"], ["--ok", "--surface"],
  ["--wait", "--wait-bg"], ["--wait", "--surface"], ["--wait", "--bg"],
  ["--calc", "--calc-bg"], ["--calc", "--surface"],
  ["--risk", "--risk-bg"], ["--risk", "--surface"],
  // older names still used by screens styled before the redesign
  ["--muted", "--bg"], ["--muted", "--surface"], ["--muted", "--surface2"],
  ["--accent-ink", "--accent-soft"], ["--cta-ink", "--cta"], ["--cta-ink", "--cta-hover"],
  ["--ok-ink", "--ok-soft"], ["--wait-ink", "--wait-soft"], ["--warn-ink", "--warn-soft"], ["--calc-ink", "--calc-soft"],
];
export const UI_PAIRS = [
  ["--focus", "--bg"], ["--focus", "--surface"], ["--focus", "--surface-2"],
  ["--line-strong", "--bg"], ["--line-strong", "--surface"], ["--line-strong", "--surface-2"],
];

function block(css, opener) {
  const at = css.indexOf(opener);
  if (at < 0) return "";
  const open = css.indexOf("{", at);
  let depth = 0;
  for (let i = open; i < css.length; i += 1) {
    if (css[i] === "{") depth += 1;
    else if (css[i] === "}" && --depth === 0) return css.slice(open + 1, i);
  }
  return "";
}

function vars(text) {
  const out = {};
  for (const m of text.matchAll(/(--[a-z0-9-]+)\s*:\s*([^;}]+)/gi)) out[m[1].toLowerCase()] = m[2].trim();
  return out;
}

function resolve(table, name, seen = new Set()) {
  const value = table[name];
  if (value === undefined || seen.has(name)) return undefined;
  const ref = /^var\((--[a-z0-9-]+)\)$/i.exec(value);
  if (!ref) return value;
  seen.add(name);
  return resolve(table, ref[1].toLowerCase(), seen);
}

/** { light, dark }: every custom property on :root in each scheme, var() aliases resolved. */
export function themeTokens(css) {
  const clean = css.replace(/\/\*[\s\S]*?\*\//g, "");
  const light = vars(block(clean, ":root"));
  const darkMedia = block(clean, "@media (prefers-color-scheme: dark)");
  const dark = { ...light, ...vars(block(darkMedia, ":root")) };
  const out = {};
  for (const [scheme, table] of Object.entries({ light, dark })) {
    out[scheme] = {};
    for (const name of Object.keys(table)) out[scheme][name] = resolve(table, name);
  }
  out.darkDeclared = Boolean(darkMedia);
  return out;
}

function channel(c) {
  const v = c / 255;
  return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4;
}

export function luminance(hex) {
  let h = String(hex).trim().replace("#", "");
  if (h.length === 3) h = [...h].map((x) => x + x).join("");
  if (!/^[0-9a-f]{6}$/i.test(h)) throw new Error(`not a hex color: ${hex}`);
  const [r, g, b] = [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16));
  return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b);
}

export function contrast(a, b) {
  const [x, y] = [luminance(a), luminance(b)].sort((p, q) => q - p);
  return (x + 0.05) / (y + 0.05);
}

/** Every pair in both schemes: [{ scheme, fg, bg, ratio, min, ok }]. A missing token is a failing row. */
export function checkContrast(css) {
  const tokens = themeTokens(css);
  const rows = [];
  for (const scheme of ["light", "dark"]) {
    for (const [pairs, min] of [[TEXT_PAIRS, 4.5], [UI_PAIRS, 3]]) {
      for (const [fg, bg] of pairs) {
        const a = tokens[scheme][fg];
        const b = tokens[scheme][bg];
        const ratio = a && b ? contrast(a, b) : 0;
        rows.push({ scheme, fg, bg, ratio: Math.round(ratio * 100) / 100, min, ok: ratio >= min });
      }
    }
  }
  return rows;
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const css = readFileSync(new URL("../app/globals.css", import.meta.url), "utf8");
  const rows = checkContrast(css);
  for (const r of rows) console.log(`${r.ok ? "ok  " : "FAIL"} ${r.scheme.padEnd(5)} ${r.fg} on ${r.bg}  ${r.ratio.toFixed(2)} (min ${r.min})`);
  const failed = rows.filter((r) => !r.ok).length;
  console.log(failed ? `${failed} pair(s) below the minimum` : `all ${rows.length} pairs pass`);
  process.exit(failed ? 1 : 0);
}
