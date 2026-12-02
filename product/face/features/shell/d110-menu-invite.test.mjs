// D110 (UI redesign 2026-12-03) P1-1 menu, P0-6 invite sheet, P2-5 invite landing. Each test fails on the code before
// this change: the menu listed 처리함 / 반영 대기 / 입찰 / 길드 규칙 as their own entries, every area page carried the
// invite form at the bottom, and the landing / first screen named nothing.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { after, before, beforeEach, test } from "node:test";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";

import { INVITE_SHEET_ID, RosterInvite } from "../guild/MemberLinks.js";
import { menuFor, resolveView } from "../../lib/query.js";
import { badgeText, todoCount } from "./todo-count.js";
import { welcomeLine, withRo } from "./welcome-line.js";
import { cacheHooks } from "../../lib/cache.js";
import { ACTOR } from "../../lib/fixture.js";
import { resetFixtureStore } from "../../lib/data/fixture.js";
import { getStore } from "../../lib/data/store.js";
import { inviteGet, invitePost } from "../../lib/invite-flow.js";
import { invitesPost } from "../../lib/member-link-routes.js";

const HERE = dirname(fileURLToPath(import.meta.url));
const ORIGIN = "http://127.0.0.1:3456";
const revalidate = cacheHooks.revalidateTag;
const savedDb = process.env.GUILDOPS_DATABASE_URL;

before(() => {
  cacheHooks.revalidateTag = async () => {};
  delete process.env.GUILDOPS_DATABASE_URL; // the fixture store, with the dev role hint
});
after(() => {
  cacheHooks.revalidateTag = revalidate;
  if (savedDb !== undefined) process.env.GUILDOPS_DATABASE_URL = savedDb;
});
beforeEach(() => resetFixtureStore());

const labels = (menu) => [...menu.record, ...(menu.todo ? [menu.todo] : []), ...menu.main].map(([, label]) => label);

// ---------------------------------------------------------------- P1-1 menu

test("operator menu: 할 일 and ＋ 기록하기 (보상 등록 · 시트 넣기 · 전투력 올리기 · 입찰 열기)", () => {
  const menu = menuFor("operator");
  assert.deepEqual(menu.todo, ["tasks", "할 일"]);
  assert.deepEqual(menu.record.map(([, label]) => label), ["보상 등록", "시트 넣기", "전투력 올리기", "입찰 열기"]);
  assert.deepEqual(menu.main.map(([id]) => id), ["home", "guild", "bank", "memo"]);
});

test("approver menu: 할 일 (its own 반영 대기 area), no 기록하기", () => {
  const menu = menuFor("approver");
  assert.deepEqual(menu.todo, ["approve", "할 일"]);
  assert.deepEqual(menu.record, []);
});

test("member menu: the four areas only, neither 할 일 nor 기록하기", () => {
  const menu = menuFor("member");
  assert.equal(menu.todo, null);
  assert.deepEqual(menu.record, []);
  assert.deepEqual(labels(menu), ["내 현황", "길드관리", "은행관리", "기타메모"]);
});

test("no role's menu has 입찰, 길드 규칙, 처리함 or 반영 대기 as an entry", () => {
  for (const role of ["operator", "approver", "member"]) {
    const shown = labels(menuFor(role));
    for (const gone of ["입찰", "길드 규칙", "처리함", "반영 대기"]) assert.equal(shown.includes(gone), false, `${role}: ${gone}`);
  }
});

test("every menu entry resolves to the screen it names", () => {
  for (const role of ["operator", "approver", "member"]) {
    const menu = menuFor(role);
    for (const [id] of [...menu.record, ...(menu.todo ? [menu.todo] : []), ...menu.main]) {
      assert.equal(resolveView({ area: id }, role, null).area, id, `${role} ${id}`);
    }
  }
});

test("old links still resolve: area=tasks / approve open each staff role's 할 일, bid and rules stay reachable", () => {
  assert.equal(resolveView({ area: "tasks" }, "operator", null).area, "tasks");
  assert.equal(resolveView({ area: "approve" }, "operator", null).area, "tasks");
  assert.equal(resolveView({ area: "approve" }, "approver", null).area, "approve");
  assert.equal(resolveView({ area: "tasks" }, "approver", null).area, "approve");
  for (const area of ["tasks", "approve", "raid", "intake", "power", "rules"]) {
    assert.equal(resolveView({ area }, "member", null).area, "home", `member ${area}`);
  }
  for (const role of ["operator", "approver", "member"]) assert.equal(resolveView({ area: "bid" }, role, null).area, "bid");
  assert.equal(resolveView({ area: "rules" }, "operator", null).area, "rules");
});

test("할 일 badge: what each staff role can act on now; nothing for a member or a failed read", () => {
  const inbox = {
    withdrawals_open: [{ id: 1 }],
    deliveries_open: [{ auction_id: 2 }],
    auctions_to_close: [{ auction_id: 3 }],
    withdrawals_unconfirmed: [{ id: 4, processed_by_me: false }, { id: 5, processed_by_me: true }],
    deliveries_done: [{ id: 6, confirmed: false, delivered_by_me: false }, { id: 7, confirmed: true }],
    opening_batches: [{ id: 8 }],
  };
  assert.equal(todoCount("operator", { inbox, candidates: [{}, {}] }), 5);
  const runs = [
    { status: "draft", rosterStatus: "confirmed", createdBy: "other" },
    { status: "draft", rosterStatus: "confirmed", createdBy: "me" }, // D16: someone else approves it
    { status: "draft", rosterStatus: "draft", createdBy: "other" }, // roster not confirmed yet
    { status: "approved", rosterStatus: "confirmed", createdBy: "other" },
  ];
  assert.equal(todoCount("approver", { inbox, pendingRuns: runs }), 4);
  assert.equal(todoCount("member", { inbox }), null);
  assert.equal(todoCount("operator", { inbox: null }), null);
  assert.equal(badgeText(0), "");
  assert.equal(badgeText(null), "");
  assert.equal(badgeText(3), "3");
  assert.equal(badgeText(120), "99+");
});

test("375px top bar is one line: the shell module keeps it nowrap and drops the range and area name on a phone", () => {
  const css = readFileSync(join(HERE, "shell.module.css"), "utf8").replace(/\s+/g, " ");
  const phone = css.slice(css.indexOf("@media (max-width: 760px)"));
  assert.match(phone, /\.bar\.bar \{[^}]*flex-wrap: nowrap;/);
  assert.match(phone, /\.range, \.placeArea \{ display: none; \}/);
  assert.match(css, /\.place \{[^}]*text-overflow: ellipsis;/);
  const view = readFileSync(join(HERE, "view.js"), "utf8");
  assert.equal(/loc-mobile|top-extra/.test(view), false, "no second row of pills in the top bar");
});

// ---------------------------------------------------------------- P0-6 invite

test("the shell no longer puts the invite form under every area; 명단 draws the 초대 sheet", () => {
  const view = readFileSync(join(HERE, "view.js"), "utf8");
  assert.equal(/invite-fold|<InviteForm/.test(view), false);
  assert.match(view, /view\.tab === "roster" \? \(\s*<InviteSheet/);
});

test("명단 「초대」 opens a sheet with the invite form, operator only", () => {
  const characters = [{ characterId: "c-new", name: "synthetic-new", power: null }];
  const html = renderToStaticMarkup(createElement(RosterInvite, { guild: "g-zeus", role: "operator", characters, selected: "c-new" }));
  assert.match(html, new RegExp(`<button[^>]*popoverTarget="${INVITE_SHEET_ID}"[^>]*>초대</button>`));
  assert.match(html, new RegExp(`id="${INVITE_SHEET_ID}" popover="auto" role="dialog"`));
  assert.match(html, /action="\/g\/g-zeus\/invites"/);
  assert.match(html, /<option value="c-new" selected="">/); // opened from that character's 「연결 안 됨」
  assert.match(html, /한 번만 들어올 수 있어요/);
  for (const role of ["approver", "member"]) {
    assert.equal(renderToStaticMarkup(createElement(RosterInvite, { guild: "g-zeus", role, characters })), "");
  }
});

function post(path, fields) {
  const body = new FormData();
  for (const [key, value] of Object.entries(fields)) body.set(key, value);
  return new Request(`${ORIGIN}${path}`, { method: "POST", body, headers: { origin: ORIGIN, host: "127.0.0.1:3456" } });
}
const ctx = (guild) => ({ params: Promise.resolve({ guild }) });

test("approver and member still get 403 from POST /invites; the operator's link page leads back to 명단", async () => {
  const store = getStore();
  for (const role of ["approver", "member"]) {
    const res = await invitesPost(post("/g/g-zeus/invites", { role, invite_role: "member" }), ctx("g-zeus"));
    assert.equal(res.status, 403, role);
  }
  assert.equal(store.state.invites.length, 0);
  const ok = await invitesPost(post("/g/g-zeus/invites", { role: "operator", invite_role: "member" }), ctx("g-zeus"));
  assert.equal(ok.status, 200);
  const html = await ok.text();
  assert.match(html, /한 번만 들어올 수 있어요/);
  assert.match(html, /href="\/g\/g-zeus\?area=guild&amp;tab=roster"/);
});

// ---------------------------------------------------------------- P2-5 landing and first screen

test("invite landing: three short lines and 들어가요; joining lands on 내 현황 with the one-time hint", async () => {
  const store = getStore();
  const created = await store.createInvite({ guildId: "g-zeus", createdBy: ACTOR.operator, role: "member" });
  const page = await inviteGet(new Request(`${ORIGIN}/invite/${created.token}`), { params: Promise.resolve({ token: created.token }) });
  const html = await page.text();
  const main = html.slice(html.indexOf('id="invite-confirm"'));
  assert.equal((main.match(/<p>/g) || []).length, 3);
  assert.match(main, />들어가요<\/button>/);
  assert.equal(/미리보기 화면이/.test(main), false);
  const joined = await invitePost(
    new Request(`${ORIGIN}/invite`, { method: "POST", headers: { origin: ORIGIN, host: "127.0.0.1:3456", cookie: `go_invite=${created.token}` } }),
  );
  assert.equal(joined.status, 303);
  assert.equal(joined.headers.get("location"), "/g/g-zeus?welcome=1");
});

test("first-visit line names the character, guild and role; an unlinked member is told what comes next", () => {
  assert.deepEqual(welcomeLine({ character: "alpha", guildName: "합성 길드", role: "member" }), {
    lead: "alpha로 들어왔어요.",
    rest: " 합성 길드 · 구성원 · 반영된 몫이 여기에 보여요.",
  });
  assert.equal(welcomeLine({ character: "아직 연결 전", guildName: "합성 길드", role: "member" }).lead, "합성 길드 · 구성원으로 들어왔어요.");
  assert.match(welcomeLine({ character: "", role: "member" }).rest, /총무가 캐릭터를 연결하면/);
  assert.equal(welcomeLine({ character: "", guildName: "", role: "approver" }).lead, "승인자로 들어왔어요.");
  assert.equal(withRo("구성원"), "구성원으로");
  assert.equal(withRo("총무"), "총무로");
  assert.equal(withRo("길"), "길로");
  const view = readFileSync(join(HERE, "view.js"), "utf8");
  assert.match(view, /one\(query\.welcome\) === "1" && view\.area === "home"/);
});
