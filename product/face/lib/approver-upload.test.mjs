// D100 (min 2026-12-02 "승인자라는 건 제외합니다"): the approver does not put sheets in. 시트 넣기 is the operator's
// alone: the chunked upload route (begin, chunk, finish, whole), the one-request intake upload and the job rerun answer
// 403 to an approver; the approver's nav and screen have no upload control. The operator still gets through.
// The routes are the shipped files (app/…/route.js) loaded through the test loader; the database is a fake that does
// what the 052/044 functions' actor check does with the actor subquery the store sends (lib/data/ingest-postgres.js).
// All names are synthetic.
import assert from "node:assert/strict";
import { createRequire, register } from "node:module";
import path from "node:path";
import { afterEach, beforeEach, test } from "node:test";

register("../features/operator-chat/client/test-support/jsx-loader.mjs", import.meta.url);

const { createElement: h } = await import("react");
const { renderToStaticMarkup } = await import("react-dom/server");
const upload = await import("../app/g/[guild]/intake/upload/route.js");
const intake = await import("../app/g/[guild]/intake/route.js");
const rerun = await import("../app/g/[guild]/jobs/[id]/rerun/route.js");
const { setSqlForTest } = await import("./data/postgres.js");
const { AreaNav } = await import("../features/shell/AreaNav.js");
const { cacheHooks } = await import("./cache.js");
cacheHooks.revalidateTag = async () => {}; // no Next request scope in node:test

const ExcelJS = createRequire(path.join(process.cwd(), "package.json"))("exceljs");
const book = new ExcelJS.Workbook();
book.addWorksheet("합성").addRow(["이름", "값"]);
const XLSX = Buffer.from(await book.xlsx.writeBuffer()); // a real zip, so the finish's tail check passes

const BASE = "http://127.0.0.1:3456";
const GUILD = "g-zeus";
const UPLOAD = "dddddddd-0100-4000-8000-000000000001";
const ENV_KEYS = ["GUILDOPS_FACE_BACKEND", "GUILDOPS_DATABASE_URL", "GUILDOPS_JOB_URL", "GUILDOPS_JOB_TOKEN", "GUILDOPS_JOB_RUNNER"];
const saved = Object.fromEntries(ENV_KEYS.map((key) => [key, process.env[key]]));
const realFetch = globalThis.fetch;

afterEach(() => {
  setSqlForTest(null);
  globalThis.fetch = realFetch;
  for (const key of ENV_KEYS) {
    if (saved[key] === undefined) delete process.env[key];
    else process.env[key] = saved[key];
  }
});

function req(path, { body = "", headers = {}, cookie = "" } = {}) {
  return new Request(`${BASE}${path}`, {
    method: "POST",
    body,
    headers: { origin: BASE, ...(cookie ? { cookie: `go_session=${cookie}` } : {}), ...headers },
  });
}
const ctx = (extra = {}) => ({ params: Promise.resolve({ guild: GUILD, ...extra }) });

// ---- fixture backend, no job server: the route's own role gate (dev role hint) ----

test("fixture path: an approver is refused 403 on every upload step; the operator passes the gate", async () => {
  process.env.GUILDOPS_FACE_BACKEND = "fixture";
  delete process.env.GUILDOPS_JOB_URL;
  delete process.env.GUILDOPS_JOB_TOKEN;
  for (const step of ["begin", "chunk", "finish", "whole"]) {
    const approver = await upload.POST(req(`/g/${GUILD}/intake/upload?step=${step}&role=approver`), ctx());
    assert.equal(approver.status, 403, `approver ${step}`);
    const operator = await upload.POST(req(`/g/${GUILD}/intake/upload?step=${step}&role=operator`), ctx());
    assert.equal(operator.status, 409, `operator ${step} reaches the no-chunks answer`);
    assert.equal((await operator.json()).code, "intake_chunks_off");
  }
});

test("fixture path: the one-request intake upload and the job rerun refuse the approver", async () => {
  process.env.GUILDOPS_FACE_BACKEND = "fixture";
  const form = new FormData();
  form.set("role", "approver");
  form.set("file", new Blob([Buffer.from("PK\x03\x04synthetic")]), "synthetic.xlsx");
  const refused = await intake.POST(req(`/g/${GUILD}/intake`, { body: form }), ctx());
  assert.equal(refused.status, 403);
  const again = new URLSearchParams({ role: "approver" });
  const rerunRefused = await rerun.POST(
    req(`/g/${GUILD}/jobs/x/rerun`, { body: again, headers: { "content-type": "application/x-www-form-urlencoded" } }),
    ctx({ id: "eeeeeeee-0100-4000-8000-000000000001" }),
  );
  assert.equal(rerunRefused.status, 403);
});

// ---- Postgres store with a job server: the session path, one batch per step ----

// The fake database: the session belongs to a user whose role in the guild is `role`. A step's actor is the subquery
// the store sends; like the SQL, it yields the user only when the user's role matches it, else NULL, and the 052/044
// function then refuses (actor_mismatch). The follow-up read answers the user's role.
function fakeDb(role) {
  const calls = [];
  const unsafe = async (text) => {
    calls.push(text);
    const session = [{ uid: "cccccccc-0100-4000-8000-000000000001" }];
    if (text.includes("select m.role, coalesce(g.is_demo")) return [[], session, [{ role, is_demo: false }]];
    const allows = text.includes("m.role = 'operator'")
      ? role === "operator"
      : text.includes("m.role in ('operator', 'approver')")
        ? ["operator", "approver"].includes(role)
        : false;
    if (!allows) throw new Error("actor_mismatch");
    if (text.includes("ingest_upload_begin")) return [[], session, [{ r: { upload_id: UPLOAD, chunk_bytes: 1048576, chunk_count: 1, size: 4 } }]];
    if (text.includes("ingest_upload_chunk")) return [[], session, [{ r: { seq: 0, received: 4, size: 4 } }]];
    if (text.includes("ingest_upload_tail")) return [[], session, [{ tail: XLSX, tail_offset: 0 }]];
    if (text.includes("ingest_upload_finish")) return [[], session, [{ r: { job_id: "j", file_id: "f", runner: "local" } }]];
    return [[], session, []];
  };
  return { calls, sql: { unsafe, begin: async () => assert.fail("no transaction expected") } };
}

function sessionEnv() {
  delete process.env.GUILDOPS_FACE_BACKEND;
  process.env.GUILDOPS_DATABASE_URL = "postgres://synthetic@localhost/none";
  process.env.GUILDOPS_JOB_URL = "http://jobs.test";
  process.env.GUILDOPS_JOB_TOKEN = "t";
  process.env.GUILDOPS_JOB_RUNNER = "local";
  globalThis.fetch = async () => new Response("{}", { status: 200 }); // the wake after finish
}

const steps = [
  ["begin", "", JSON.stringify({ name: "synthetic.xlsx", size: 4, sha256: "0".repeat(64) })],
  ["chunk", `&upload=${UPLOAD}&seq=0`, Buffer.from("PK\x03\x04")],
  ["finish", "", JSON.stringify({ upload: UPLOAD })],
];

test("session path: an approver's begin, chunk and finish are 403 and nothing is queued", async () => {
  sessionEnv();
  const db = fakeDb("approver");
  setSqlForTest(db.sql);
  for (const [step, extra, body] of steps) {
    const res = await upload.POST(req(`/g/${GUILD}/intake/upload?step=${step}${extra}`, { body, cookie: "synthetic-approver" }), ctx());
    assert.equal(res.status, 403, `approver ${step}`);
  }
  assert.ok(db.calls.every((text) => !text.includes("'approver')")), "the actor check names the operator only");
});

test("session path: the operator's begin, chunk and finish still go through", async () => {
  sessionEnv();
  setSqlForTest(fakeDb("operator").sql);
  const answers = [];
  for (const [step, extra, body] of steps) {
    const res = await upload.POST(req(`/g/${GUILD}/intake/upload?step=${step}${extra}`, { body, cookie: "synthetic-operator" }), ctx());
    answers.push(res.status);
  }
  assert.deepEqual(answers, [200, 200, 202]);
});

// ---- the approver's screen ----

test("the approver's nav has no 시트 넣기 link; the operator's has it", () => {
  const nav = (role) => renderToStaticMarkup(h(AreaNav, { guild: GUILD, role, state: {}, gameLabel: "합성 길드", character: null }));
  assert.doesNotMatch(nav("approver"), /시트 넣기/);
  assert.doesNotMatch(nav("approver"), /area=intake/);
  assert.match(nav("operator"), /시트 넣기/);
});
