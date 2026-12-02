// QA 2026-12-01: a brand-new guild (no sheet yet) showed "이 길드 칸은 아직 이 면에 없어요" to its operator,
// so the first sheet could never go in. Staff get the page and a way to 시트 넣기; members still get the empty notice.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { guildGate } from "./fresh-guild.js";

const NEW = { guild: "g-fresh-test", live: false, hasBound: false };

test("an operator or approver of a guild with no sheet gets the page", () => {
  assert.equal(guildGate({ ...NEW, role: "operator" }), "fresh");
  assert.equal(guildGate({ ...NEW, role: "approver" }), "fresh");
});

test("a member of a guild with no sheet still gets the empty notice", () => {
  assert.equal(guildGate({ ...NEW, role: "member" }), "empty");
});

test("a guild with confirmed sheet results or a LIVE frame is ready for everyone", () => {
  assert.equal(guildGate({ ...NEW, role: "member", hasBound: true }), "ready");
  assert.equal(guildGate({ ...NEW, role: "member", live: true }), "ready");
  assert.equal(guildGate({ guild: "g-zeus", role: "member", live: false, hasBound: false }), "ready");
});

test("the shell uses the gate and points a fresh guild's staff to 시트 넣기", () => {
  const view = readFileSync(new URL("../features/shell/view.js", import.meta.url), "utf8");
  assert.match(view, /guildGate\(/);
  assert.match(view, /gate === "empty"\) return <EmptyGuild \/>/);
  // D100: only the operator's banner links to 시트 넣기
  assert.match(view, /<FreshBanner href=\{role === "operator" \? faceHref\(guild, \{[^}]*area: "intake"[^}]*\}\) : null\}/);
});
