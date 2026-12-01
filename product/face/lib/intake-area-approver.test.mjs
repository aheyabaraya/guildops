import assert from "node:assert/strict";
import { test } from "node:test";

import { AREAS, MAIN_AREAS, faceHref, resolveView } from "./query.js";

// What the nav lists for a role (features/shell/AreaNav.js extrasForRole: JSX, so it cannot load under node:test).
function extrasForRole(role) {
  return Object.entries(AREAS).filter(([id, meta]) => !MAIN_AREAS.includes(id) && meta.roles.includes(role));
}

// QA 2026-12-01: an approver followed 시트 넣기 and landed on 내 현황 because the area was operator-only.
test("an approver who opens ?area=intake gets the intake screen, not 내 현황", () => {
  assert.equal(resolveView({ area: "intake" }, "approver", null).area, "intake");
});

test("the operator still gets it and a member is still sent home", () => {
  assert.equal(resolveView({ area: "intake" }, "operator", null).area, "intake");
  assert.equal(resolveView({ area: "intake" }, "member", null).area, "home");
});

test("every 시트 넣기 link the shell shows resolves to the screen it names, for each role", () => {
  for (const role of ["operator", "approver"]) {
    assert.ok(extrasForRole(role).some(([id]) => id === "intake"), `${role} nav lists 시트 넣기`);
    const href = faceHref("g-zeus", { area: "intake" });
    const area = new URL(href, "http://x").searchParams.get("area");
    assert.equal(resolveView({ area }, role, null).area, "intake", `${role} follows ${href}`);
  }
});

test("the nav and the resolver agree: an area listed for a role resolves to itself", () => {
  for (const role of ["operator", "approver", "member"]) {
    for (const [id] of extrasForRole(role)) {
      assert.equal(resolveView({ area: id }, role, null).area, id, `${role} ${id}`);
    }
  }
});
