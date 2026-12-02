import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { afterEach, test } from "node:test";
import { fileURLToPath } from "node:url";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";

import { InviteForm } from "../features/shell/InviteForm.js";
import nextConfig from "../next.config.mjs";
import { connectPost } from "./connect-flow.js";
import { inviteGet, invitePost } from "./invite-flow.js";
import {
  readCachedPayload,
  resetPayloadCache,
  writeCachedPayload,
} from "./cache.js";
import { pythonConvertEnv, connectDisabled } from "./connect-env.js";
import { ACTOR } from "./fixture.js";
import { createFixtureStore, resetFixtureStore } from "./data/fixture.js";
import { extrasFromStaff } from "./data/staff.js";
import { getStore } from "./data/store.js";
import { inviteRoleOptions } from "./invite-roles.js";
import { filesFromForm, jpegHeader } from "./screenshot/limits.js";

const FACE = join(dirname(fileURLToPath(import.meta.url)), "..");
const ORIG_VERCEL = process.env.VERCEL;

afterEach(() => {
  if (ORIG_VERCEL === undefined) delete process.env.VERCEL;
  else process.env.VERCEL = ORIG_VERCEL;
  resetPayloadCache();
});

function fakeRequest(url, { method = "GET", headers = {} } = {}) {
  return new Request(url, { method, headers });
}

function cookieHeader(response, name) {
  const list =
    typeof response.headers.getSetCookie === "function"
      ? response.headers.getSetCookie()
      : [response.headers.get("set-cookie") || ""];
  for (const item of list) {
    const piece = String(item).split(";")[0].trim();
    if (piece.startsWith(name + "=")) return piece;
  }
  return "";
}

test("GET /invite does not redeem and HTML has no token; POST needs the invite cookie", async () => {
  resetFixtureStore();
  const store = getStore();
  const created = await store.createInvite({
    guildId: "g-zeus",
    createdBy: ACTOR.operator,
    role: "member",
  });
  const getReq = fakeRequest(`http://127.0.0.1:3456/invite/${created.token}`);
  const getRes = await inviteGet(getReq, { params: Promise.resolve({ token: created.token }) });
  const html = await getRes.text();
  assert.equal(getRes.status, 200);
  assert.equal(html.includes(created.token), false);
  assert.match(html, />들어가요<\/button>/);
  assert.equal(store.state.invites[0].usedAt, null);
  assert.ok(cookieHeader(getRes, "go_invite") || cookieHeader(getRes, "__Host-go_invite"));

  const bare = fakeRequest("http://127.0.0.1:3456/invite", {
    method: "POST",
    headers: { origin: "http://127.0.0.1:3456" },
  });
  const refused = await invitePost(bare);
  assert.equal(refused.status, 403);
  assert.equal(store.state.invites[0].usedAt, null);

  const cookieName = cookieHeader(getRes, "go_invite") ? "go_invite" : "__Host-go_invite";
  const withCookie = fakeRequest("http://127.0.0.1:3456/invite", {
    method: "POST",
    headers: {
      origin: "http://127.0.0.1:3456",
      cookie: `${cookieName}=${created.token}`,
    },
  });
  const ok = await invitePost(withCookie);
  assert.equal(ok.status, 303);
  const setCookie = [
    ...(typeof ok.headers.getSetCookie === "function" ? ok.headers.getSetCookie() : []),
    ok.headers.get("set-cookie") || "",
  ].join(" ");
  assert.match(setCookie, /go_session=|__Host-go_session=/);
  assert.ok(store.state.invites[0].usedAt);
  assert.equal(ok.headers.get("location")?.includes("/g/g-zeus"), true);
});

test("next headers include CSP frame-ancestors none, nosniff, Permissions-Policy, HSTS", async () => {
  const list = await nextConfig.headers();
  const joined = JSON.stringify(list);
  assert.match(joined, /frame-ancestors 'none'/);
  assert.match(joined, /nosniff/);
  assert.match(joined, /Permissions-Policy/);
  assert.match(joined, /max-age=63072000; includeSubDomains/);
  const pkg = JSON.parse(readFileSync(join(FACE, "package.json"), "utf8"));
  assert.equal(pkg.dependencies.next, "15.5.29");
});

test("operator invite form has no staff roles; admin form does", () => {
  assert.deepEqual(
    inviteRoleOptions(false).map((row) => row.value),
    ["member"],
  );
  assert.ok(inviteRoleOptions(true).some((row) => row.value === "approver"));
  const operatorHtml = renderToStaticMarkup(
    createElement(InviteForm, { guild: "g-zeus", role: "operator", isAdmin: false }),
  );
  assert.equal(/<option value="approver"/.test(operatorHtml), false);
  assert.equal(/<option value="operator"/.test(operatorHtml), false);
  assert.match(operatorHtml, /<option value="member"/);
  const adminHtml = renderToStaticMarkup(
    createElement(InviteForm, { guild: "g-zeus", role: "operator", isAdmin: true }),
  );
  assert.match(adminHtml, /<option value="approver"/);
  assert.match(adminHtml, /<option value="operator"/);
});

test("intake action with another guild's intake_id is not found", async () => {
  const store = createFixtureStore();
  const preview = await store.createIntake({
    guildId: "g-zeus",
    actorId: ACTOR.operator,
    fileName: "synthetic.xlsx",
    workbookHash: Buffer.from("ab", "hex"),
    tabs: [{ name: "길드원 정보", rows: [[{ v: "synthetic-delta", f: null }]], hash: Buffer.from("aa", "hex") }],
  });
  await assert.rejects(() => store.intakePreview(preview.id, ACTOR.operator, "g-lords"), {
    code: "intake_not_found",
  });
  await assert.rejects(
    () =>
      store.setIntakeArea({
        intakeId: preview.id,
        tabIndex: 0,
        area: "guild",
        actorId: ACTOR.operator,
        guildId: "g-lords",
      }),
    { code: "intake_not_found" },
  );
});

test("connect is 404 on Vercel and spawned env has no unexpected keys", async () => {
  assert.equal(connectDisabled({ VERCEL: "1" }), true);
  assert.equal(connectDisabled({}), false);
  const env = pythonConvertEnv({
    PATH: "/bin",
    HOME: "/tmp",
    PYTHONPATH: "/opt",
    GUILDOPS_FACE_BACKEND: "fixture",
    SECRET: "nope",
    NODE_ENV: "production",
    VERCEL: "1",
  });
  assert.deepEqual(Object.keys(env).sort(), ["GUILDOPS_FACE_BACKEND", "HOME", "PATH", "PYTHONPATH"]);
  process.env.VERCEL = "1";
  const req = fakeRequest("http://127.0.0.1:3456/g/g-zeus/connect", { method: "POST" });
  const res = await connectPost(req, { params: Promise.resolve({ guild: "g-zeus" }) });
  assert.equal(res.status, 404);
});

test("operator extras map pending runs from payload.staff", async () => {
  const store = createFixtureStore();
  const extras = await extrasFromStaff(
    {
      role: "operator",
      staff: {
        split_method_default: "equal_split",
        pending_runs: [
          {
            run_id: "run-seed-draft",
            date: "2026-11-23",
            boss: "침공",
            method: "equal_split",
            state: "calculated",
            total_minor: 100,
            remainder_minor: 0,
            created_by_me: true,
          },
        ],
      },
    },
    { store, guild: "g-zeus" },
  );
  assert.equal(extras.pendingRuns[0].run_id, "run-seed-draft");
  assert.ok(extras.roster.some((row) => row.name === "synthetic-bravo"));
  assert.ok(extras.splitPreview);
});

test("payload cache skips errors and staff payloads", () => {
  resetPayloadCache();
  assert.equal(writeCachedPayload("err", { status: 404, staff: null }), false);
  assert.equal(readCachedPayload("err"), null);
  assert.equal(
    writeCachedPayload("staff", {
      status: 200,
      staff: { split_method_default: "equal_split", pending_runs: [] },
    }),
    false,
  );
  assert.equal(readCachedPayload("staff"), null);
  assert.equal(writeCachedPayload("ok", { status: 200, staff: null }), true);
  assert.deepEqual(readCachedPayload("ok"), { status: 200, staff: null });
});

test("a png-named jpeg file is stored as jpeg", async () => {
  const file = new File([jpegHeader({ width: 4, height: 4 })], "shot.png", { type: "image/png" });
  const form = new FormData();
  form.set("image", file);
  const files = await filesFromForm(form);
  assert.equal(files[0].mediaType, "image/jpeg");
});
