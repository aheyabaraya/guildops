// 보내기 실패가 쓴 글을 지우지 않는지(2026-12-01 배포 화면 500). 출시 훅(useOperatorChat)이 부르는 runSubmit을 그대로 부른다.
import assert from "node:assert/strict";
import { test } from "node:test";

import { CREATE_FAILED, KEPT_NOTE, SEND_FAILED, failureMessage, runSubmit } from "./send.js";

function harness({ conv = { id: "c1" }, created = { id: "c2" }, echoed = false, notice = "" } = {}) {
  const state = { text: "T01 몫 알려 줘", file: { name: "a.xlsx" }, notice, sent: [] };
  const deps = {
    text: state.text,
    file: state.file,
    conv,
    createConversation: async () => created,
    sendTurn: async (fields, id, report) => {
      state.sent.push({ fields, id });
      if (state.notice === "" && !echoed) state.notice = "대화 저장소(작업 서버)에 닿지 못했어요. 잠시 뒤 다시 보내 주세요.";
      if (echoed) report.echoed = true;
      return echoed;
    },
    setText: (v) => {
      state.text = v;
    },
    clearFile: () => {
      state.file = null;
    },
    restoreFile: (f) => {
      state.file = f;
    },
    setNotice: (v) => {
      state.notice = typeof v === "function" ? v(state.notice) : v;
    },
  };
  return { state, deps };
}

test("a send the server did not take keeps the typed text and file, with the server's Korean reason", async () => {
  const { state, deps } = harness();
  const out = await runSubmit(deps);
  assert.deepEqual(out, { sent: false, kept: true });
  assert.equal(state.text, "T01 몫 알려 줘");
  assert.deepEqual(state.file, { name: "a.xlsx" });
  assert.match(state.notice, /작업 서버/);
  assert.ok(state.notice.endsWith(KEPT_NOTE));
});

test("a send the server stored clears the box", async () => {
  const { state, deps } = harness({ echoed: true });
  assert.deepEqual(await runSubmit(deps), { sent: true, kept: false });
  assert.equal(state.text, "");
  assert.equal(state.file, null);
  assert.equal(state.notice, "");
});

test("a conversation that could not be created leaves the text and says so", async () => {
  const { state, deps } = harness({ conv: null, created: null });
  assert.deepEqual(await runSubmit(deps), { sent: false, kept: true });
  assert.equal(state.text, "T01 몫 알려 줘");
  assert.equal(state.sent.length, 0);
  assert.equal(state.notice, `${CREATE_FAILED} ${KEPT_NOTE}`);
});

test("a raw platform 500 (not JSON) is a plain Korean sentence; a server message is used as is", async () => {
  const html = new Response("<html>Internal Server Error</html>", { status: 500 });
  assert.equal(await failureMessage(html), SEND_FAILED);
  const coded = new Response(JSON.stringify({ error: "chat_store_off", message: "대화를 저장할 곳이 없어요." }), { status: 503 });
  assert.equal(await failureMessage(coded), "대화를 저장할 곳이 없어요.");
  const bare = new Response(JSON.stringify({ error: "x", message: "x" }), { status: 500 });
  assert.equal(await failureMessage(bare), SEND_FAILED);
});
