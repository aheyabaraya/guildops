import assert from "node:assert/strict";
import { test } from "node:test";

import { AREAS, MAIN_AREAS, faceHref, resolveView } from "./query.js";

// What the nav lists for a role (features/shell/AreaNav.js extrasForRole: JSX, so it cannot load under node:test).
function extrasForRole(role) {
  return Object.entries(AREAS).filter(([id, meta]) => !MAIN_AREAS.includes(id) && meta.roles.includes(role));
}

// D100 (min 2026-12-02 "승인자라는 건 제외합니다"): the approver does not put sheets in. 시트 넣기 is the operator's
// alone; an approver who opens ?area=intake is sent home (the upload routes answer 403 too).
test("an approver who opens ?area=intake is sent to 내 현황, not the upload screen", () => {
  assert.equal(resolveView({ area: "intake" }, "approver", null).area, "home");
  assert.equal(resolveView({ sheet: "off" }, "approver", null).area, "home");
});

test("the operator still gets it and a member is still sent home", () => {
  assert.equal(resolveView({ area: "intake" }, "operator", null).area, "intake");
  assert.equal(resolveView({ area: "intake" }, "member", null).area, "home");
});

test("only the operator's nav lists 시트 넣기, and its link resolves to the screen it names", () => {
  assert.ok(extrasForRole("operator").some(([id]) => id === "intake"), "operator nav lists 시트 넣기");
  const href = faceHref("g-zeus", { area: "intake" });
  const area = new URL(href, "http://x").searchParams.get("area");
  assert.equal(resolveView({ area }, "operator", null).area, "intake");
  for (const role of ["approver", "member"]) {
    assert.ok(!extrasForRole(role).some(([id]) => id === "intake"), `${role} nav has no 시트 넣기`);
  }
});

test("the approver keeps the read-only areas", () => {
  for (const area of ["home", "guild", "bank", "memo", "approve"]) {
    assert.equal(resolveView({ area }, "approver", null).area, area, area);
  }
});

test("the nav and the resolver agree: an area listed for a role resolves to itself", () => {
  for (const role of ["operator", "approver", "member"]) {
    for (const [id] of extrasForRole(role)) {
      assert.equal(resolveView({ area: id }, role, null).area, id, `${role} ${id}`);
    }
  }
});
