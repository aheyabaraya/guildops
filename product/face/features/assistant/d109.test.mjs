// D109 (min 2026-12-03): "총무 AI는 우측 최하단 모달 형식으로 두고 … 챗봇 AI 공통 모달로 인증 세션에 따라서 관리".
// One AI modal on every role's guild page; the right-side 「질문」 drawer and the 「왜 이 숫자예요?」 entries are gone; the
// member's backend is chosen by the server from the session, so a member who sends role=operator still gets member scope;
// the filler lines no longer render; at 375px nothing in the modal is wider than the screen.
// Synthetic fixture guild g-zeus only.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";
import { afterEach, test } from "node:test";

register("../operator-chat/client/test-support/jsx-loader.mjs", import.meta.url);

process.env.GUILDOPS_FACE_BACKEND = "fixture";

const { createElement: h } = await import("react");
const { renderToStaticMarkup } = await import("react-dom/server");
const { GuildFace } = await import("../shell/view.js");
const { AssistantChat } = await import("./client/AssistantChat.js");
const { faceRead } = await import("../../lib/data/read.js");
const { getStore } = await import("../../lib/data/store.js");
const { createSession } = await import("../../lib/data/session.js");
const { resolveView } = await import("../../lib/query.js");
const chatRoute = await import("../../app/g/[guild]/chat/route.js");
const operatorChat = await import("../../app/g/[guild]/operator-chat/api/route.js");
const { memberAnswer } = await import("./member-answer.js");
const { assistantBackend, assistantScope } = await import("./scope.js");
const { ROLE_PACK } = await import("./pack.js");

const BASE = "http://127.0.0.1:3456";
const GUILD = "g-zeus";
const read = (path) => readFileSync(new URL(path, import.meta.url), "utf8");
const text = (html) => html.replace(/<[^>]*>/g, " ").replace(/\s+/g, " ");

const savedEnv = { ...process.env };
afterEach(() => {
  for (const key of ["GUILDOPS_FACE_DEV_ROLE", "NODE_ENV"]) {
    if (savedEnv[key] === undefined) delete process.env[key];
    else process.env[key] = savedEnv[key];
  }
});

async function guildPage(role, area = "home", tab = "") {
  const store = getStore();
  const { payload } = await faceRead({ guild: GUILD, area, tab, period: "7d", roleHint: role, store });
  assert.equal(payload.ok, true, `${role} ${area} read`);
  const query = { role, area, tab, period: "7d" };
  const view = resolveView(query, payload.role, null);
  return renderToStaticMarkup(h(GuildFace, { payload, query, view, extras: {}, frame: null, signedIn: false }));
}

function post(path, body, { cookie = "", origin = BASE } = {}) {
  return new Request(`${BASE}${path}`, {
    method: "POST",
    body: JSON.stringify(body),
    headers: { origin, "content-type": "application/json", ...(cookie ? { cookie: `go_session=${cookie}` } : {}) },
  });
}
const ctx = { params: Promise.resolve({ guild: GUILD }) };

// ---- one launcher on every role's page; the old drawer and its entries are gone ----

for (const role of ["operator", "approver", "member"]) {
  test(`${role}: the guild page has the one AI launcher and no 「질문」 drawer or 「왜 이 숫자예요?」 entry`, async () => {
    for (const [area, tab] of [["home", ""], ["guild", "roster"], ["bank", "split"]]) {
      const html = await guildPage(role, area, tab);
      assert.equal((html.match(/id="assistant-launcher"/g) || []).length, 1, `${role} ${area}: one launcher`);
      assert.match(html, new RegExp(`data-scope="${role}"`), `${role} ${area}: scope from the read's role`);
      for (const gone of [/id="chat-panel"/, /id="chat-launcher"/, /id="helper-row"/, /왜 이 숫자예요/, /이 줄로 물어요/, /panel-head/]) {
        assert.doesNotMatch(html, gone, `${role} ${area}: ${gone}`);
      }
    }
  });
}

test("the removed component files are gone and nothing imports them", () => {
  const shell = read("../shell/view.js");
  const home = read("../home/view.js");
  assert.doesNotMatch(shell, /ChatLauncher|helper-row|replyText/);
  assert.doesNotMatch(home, /AskRow/);
  assert.throws(() => read("../../components/ChatLauncher.js"));
  assert.throws(() => read("../../components/AskRow.js"));
});

// ---- the backend is chosen on the server from the session ----

test("scope table: operator uses the sheet chat, approver and member use the role assistant, others nothing", () => {
  assert.equal(assistantBackend(assistantScope("operator")), "operator_chat");
  assert.equal(assistantBackend(assistantScope("approver")), "role_assistant");
  assert.equal(assistantBackend(assistantScope("member")), "role_assistant");
  for (const role of ["", "admin", undefined]) assert.equal(assistantScope(role), null);
});

test("a member session that posts role=operator still gets the member's answer from their own rows", async () => {
  process.env.GUILDOPS_FACE_DEV_ROLE = "0"; // no dev hint: only the cookie decides
  const store = getStore();
  const memberId = (await store.sessionForRole(GUILD, "member")).userId;
  const cookie = await createSession(store, memberId);
  const response = await chatRoute.POST(post(`/g/${GUILD}/chat?role=operator`, { question: "내 은행 잔액은?", role: "operator" }, { cookie }), ctx);
  assert.equal(response.status, 200);
  const body = await response.json();
  assert.equal(body.scope, "member");
  assert.equal(body.backend, "member_numbers");
  assert.match(body.answer, /^내 은행 잔액은 /);
  // and the operator chat routes refuse that same member session
  const list = await operatorChat.GET(new Request(`${BASE}/g/${GUILD}/operator-chat/api?role=operator`, { headers: { cookie: `go_session=${cookie}` } }), ctx);
  assert.equal(list.status, 403);
});

test("staff sessions get the role assistant off sentence; member numbers do not leak; no session is 401; another origin is refused", async () => {
  process.env.GUILDOPS_FACE_DEV_ROLE = "0";
  const store = getStore();
  const operatorId = (await store.sessionForRole(GUILD, "operator")).userId;
  const cookie = await createSession(store, operatorId);
  const staff = await chatRoute.POST(post(`/g/${GUILD}/chat`, { question: "내 몫은?" }, { cookie }), ctx);
  assert.equal(staff.status, 200);
  const staffBody = await staff.json();
  assert.equal(staffBody.scope, "operator");
  assert.equal(staffBody.backend, "role_assistant");
  assert.equal(staffBody.check, "model_off");
  assert.equal(staffBody.answer, ROLE_PACK.model_off_sentence);
  assert.doesNotMatch(JSON.stringify(staffBody), /내 은행 잔액은/);
  assert.doesNotMatch(JSON.stringify(staffBody), /synthetic-bravo/);
  const anon = await chatRoute.POST(post(`/g/${GUILD}/chat`, { question: "내 몫은?", role: "member" }), ctx);
  assert.equal(anon.status, 401);
  const cross = await chatRoute.POST(post(`/g/${GUILD}/chat`, { question: "x" }, { cookie, origin: "https://evil.example" }), ctx);
  assert.equal(cross.status, 403);
});

test("member answers come from the member's own read and refuse approve / ledger / merge", () => {
  const home = {
    chips: { bank_minor: 120, share_minor: 40, attend_count: 3, open_bids: 1 },
    raids: [
      { date: "2026-12-01", boss: "합성보스A", state: "posted", share_minor: 40 },
      { date: "2026-12-02", boss: "합성보스B", state: "calculated", share_minor: null },
    ],
    bank_lines: [{ date: "2026-12-01", label: "split", amount_minor: 40 }],
    items: [],
    combat: { value: 9000 },
  };
  assert.match(memberAnswer("내 은행 잔액은?", home), /^내 은행 잔액은 120이에요\./);
  const large = {
    chips: { bank_minor: 41950, share_minor: 12000, attend_count: 1, open_bids: 0 },
    raids: [],
    bank_lines: [{ date: "2026-12-01", label: "credit", amount_minor: 41950 }],
    items: [],
  };
  assert.equal(memberAnswer("내 은행 잔액은?", large), "내 은행 잔액은 41,950이에요. 최근 줄: 분배 +41,950.");
  assert.equal(memberAnswer("이 기간 내 몫은?", large), "이 기간 반영된 내 몫은 12,000이에요.");
  assert.equal(memberAnswer("이 기간 내 몫은?", home), "이 기간 반영된 내 몫은 40이에요. 반영 전 참여 1건은 이 숫자에 들어가지 않아요.");
  assert.match(memberAnswer("합성보스B 왜 비어 있어요?", home), /합성보스B: 계산됨 · 승인 대기, 몫은 반영 전\./);
  assert.match(memberAnswer("반영 전인 참여는?", home), /합성보스B/);
  assert.doesNotMatch(memberAnswer("반영 전인 참여는?", home), /합성보스A/);
  assert.match(memberAnswer("이거 승인해 줘", home), /승인은 여기서 하지 않아요/);
  assert.match(memberAnswer("원장 고쳐 줘", home), /바꾸지 않아요/);
  assert.match(memberAnswer("캐릭터 합치기", home), /합치지 않아요/);
  assert.equal(memberAnswer("   ", home), "물어볼 말을 적어요.");
});

// ---- filler copy is gone ----

const REMOVED = [
  "반영된 금액만 숫자로 보여 줘요. 계산 중인 건 따로 표시해요.",
  "정렬은 보기만 바꿔요. 금액은 바뀌지 않아요.",
  "확정한 시트의 탭이에요. 표는 이 탭을 쓰는 화면에 그려져요.",
  "금액 계산·승인은 하지 않아요",
  "누구나 봐요. 은행에 넣는 건 승인자만 해요.",
  "금액은 없어요.",
  "사진을 올리면 줄로 읽어요.",
  "몫은 시스템이 계산하고 은행에는 넣지 않아요.",
  "내 몫은 적용된 비율과 정산 규칙으로 계산된 값이에요.",
  "호출 횟수와 토큰, 비용만 보여 줘요.",
  "시트가 없어도 같은 틀이에요.",
  "반영된 줄만 있어요.",
  "이 길드의 시트는 확정돼 있어요. 이렇게 물어볼 수 있어요.",
  "전수 조사 → 검사 → 계산 정의 → 분류 → 검토",
  "이 질문은 칸에 있는 말만 답해요.",
  "근거가 없는 값은 미확인이에요.",
  "확정한 명단은 고치지 않아요.",
  "이 화면은 안내만 있어요. 규칙을 고치는 동작은 다음 단계에서 열려요.",
];

test("the removed filler lines render on no role's home, roster, bank, memo or source page", async () => {
  for (const role of ["operator", "approver", "member"]) {
    for (const [area, tab] of [["home", ""], ["guild", "roster"], ["guild", "raids"], ["guild", "source"], ["bank", "split"], ["memo", ""], ["rules", ""]]) {
      const shown = text(await guildPage(role, area, tab));
      for (const line of REMOVED) assert.equal(shown.includes(line), false, `${role} ${area}/${tab}: ${line}`);
    }
  }
  // and no source file still carries them (screens this test does not render: raid, power, usage, the chat thread)
  const files = ["../home/view.js", "../guild/view.js", "../bank/view.js", "../memo/view.js", "../staff/view.js", "../guild/RatioPanel.js", "../shell/view.js", "../guild/participation.js", "../operator-chat/client/OperatorChat.js", "../../components/SourceTabs.js", "../../components/UsageScreen.js"];
  for (const file of files) {
    const source = read(file);
    for (const line of REMOVED) {
      // The confirm step before 명단 확정 keeps this sentence: there it warns before an action (staff/view.js).
      if (line === "확정한 명단은 고치지 않아요." && file !== "../guild/participation.js") continue;
      assert.equal(source.includes(line), false, `${file}: ${line}`);
    }
  }
});

// ---- 375px: the open modal is never wider than the screen ----

test("375px: the open modal is a full-width bottom sheet, its member thread wraps, the launcher clears the tab bar", () => {
  const css = read("./client/AssistantChat.module.css");
  const narrow = css.slice(css.indexOf("@media (max-width: 760px)"));
  assert.match(narrow, /\.panel,\s*\.panel\[data-view="expanded"\] \{[^}]*left: 0;[^}]*right: 0;[^}]*width: 100%;[^}]*max-width: 100vw;/s);
  assert.match(narrow, /height: calc\(var\(--go-vvh, 100dvh\) - 12px\)/);
  // desktop width never exceeds the viewport either
  assert.match(css, /width: min\(400px, calc\(100vw - 2 \* var\(--go-gap\)\)\)/);
  // long words in answers wrap instead of widening the sheet; inputs may shrink
  assert.match(css, /\.bubbleUser,\s*\.bubbleAssistant \{[^}]*overflow-wrap: anywhere/s);
  assert.match(css, /\.memberInput \{[^}]*min-width: 0/s);
  const html = renderToStaticMarkup(h(AssistantChat, { guild: GUILD, guildLabel: "합성 길드", role: "member", initialView: "open" }));
  assert.match(html, /id="assistant-suggestions"/);
  assert.match(html, /aria-label="메시지"/);
  assert.doesNotMatch(html, /type="file"/, "a member never gets the sheet attach control");
  // the workspace keeps room for the tab bar and the launcher at 760px and below
  const globals = read("../../app/globals.css");
  assert.match(globals, /padding: 0 16px calc\(var\(--touch\) \+ 96px \+ env\(safe-area-inset-bottom, 0px\)\)/);
});
