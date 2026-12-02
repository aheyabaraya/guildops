// 시트 넣기 by Google Sheets link (D108, min 2026-12-03; SQL 068). The route is the shipped file (app/…/route.js); the
// job server is a fake fetch that records what it was sent. The real Google is never called: the face never fetches the
// sheet at all, the job server does (ax-agent/jobserver/test_sheet_link.py has its fetch tests).
// Bad cases that must fail: a link that is not a Google Sheets link reaching the job server; an approver or member
// reaching it; a private sheet passing without the share sentence; a refetch sending a link from the request; the link
// arriving at the job server with its gid/usp; a queued answer without the wake. All values are synthetic.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";
import { afterEach, test } from "node:test";

register("../../features/operator-chat/client/test-support/jsx-loader.mjs", import.meta.url);

import { fetchSheetViaJobServer, parseSheetLink, sheetLinkRefusal, sheetLinkView } from "./sheet-link.js";

const route = await import("../../app/g/[guild]/intake/sheet-link/route.js");
const { cacheHooks } = await import("../cache.js");
cacheHooks.revalidateTag = async () => {}; // no Next request scope in node:test

const SHEET = "1SyntheticSheetId_abcdefghij-0123456789";
const LINK = `https://docs.google.com/spreadsheets/d/${SHEET}/edit?gid=0#gid=0`;
const CANON = `https://docs.google.com/spreadsheets/d/${SHEET}`;
const BASE = "http://127.0.0.1:3456";
const GUILD = "g-zeus";
const ENV_KEYS = ["GUILDOPS_FACE_BACKEND", "GUILDOPS_DATABASE_URL", "GUILDOPS_JOB_URL", "GUILDOPS_JOB_TOKEN", "GUILDOPS_JOB_RUNNER"];
const saved = Object.fromEntries(ENV_KEYS.map((key) => [key, process.env[key]]));
const realFetch = globalThis.fetch;

afterEach(() => {
  globalThis.fetch = realFetch;
  for (const key of ENV_KEYS) {
    if (saved[key] === undefined) delete process.env[key];
    else process.env[key] = saved[key];
  }
});

const NOT_LINKS = [
  "",
  "not a link",
  `http://docs.google.com/spreadsheets/d/${SHEET}/edit`,
  `https://docs.google.com.evil.test/spreadsheets/d/${SHEET}`,
  `https://evil.test/docs.google.com/spreadsheets/d/${SHEET}`,
  `https://user@docs.google.com/spreadsheets/d/${SHEET}`,
  `https://docs.google.com@evil.test/spreadsheets/d/${SHEET}`,
  `https://docs.google.com:8443/spreadsheets/d/${SHEET}`,
  `https://drive.google.com/file/d/${SHEET}/view`,
  `https://docs.google.com/document/d/${SHEET}/edit`,
  "https://docs.google.com/spreadsheets/d/short/edit",
  `https://docs.google.com/spreadsheets/d/e/${SHEET}/pubhtml`,
  `https://docs.google.com/spreadsheets/d/${SHEET}%2F..%2Fx`,
  `https://127.0.0.1/spreadsheets/d/${SHEET}`,
  "javascript:alert(1)",
  "file:///etc/passwd",
];

test("a Google Sheets link gives its id and a link without gid/usp; anything else is null", () => {
  for (const link of [CANON, `${CANON}/`, `${CANON}/edit?usp=sharing`, LINK, `  https://DOCS.google.com/spreadsheets/d/${SHEET}/view `]) {
    assert.deepEqual(parseSheetLink(link), { sheetId: SHEET, url: CANON }, link);
  }
  for (const link of NOT_LINKS) assert.equal(parseSheetLink(link), null, link);
});

function jobServer(answer) {
  const calls = [];
  globalThis.fetch = async (url, init = {}) => {
    calls.push({ url: String(url), headers: init.headers || {}, body: init.body ? JSON.parse(init.body) : null });
    if (String(url).endsWith("/jobs/wake")) return new Response("{}", { status: 200 });
    const [status, body] = typeof answer === "function" ? answer() : answer;
    return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
  };
  return calls;
}

function env({ jobServerOn = true } = {}) {
  process.env.GUILDOPS_FACE_BACKEND = "fixture"; // the dev role hint stands in for the session
  if (jobServerOn) {
    process.env.GUILDOPS_JOB_URL = "http://jobs.test";
    process.env.GUILDOPS_JOB_TOKEN = "synthetic-token";
  } else {
    delete process.env.GUILDOPS_JOB_URL;
    delete process.env.GUILDOPS_JOB_TOKEN;
  }
}

function post(body, role = "operator", headers = {}) {
  return route.POST(
    new Request(`${BASE}/g/${GUILD}/intake/sheet-link?role=${role}`, {
      method: "POST",
      body: typeof body === "string" ? body : JSON.stringify(body),
      headers: { origin: BASE, "content-type": "application/json", ...headers },
    }),
    { params: Promise.resolve({ guild: GUILD }) },
  );
}

const QUEUED = [200, { ok: true, queued: true, unchanged: false, job_id: "eeeeeeee-0068-4000-8000-000000000001", sha256: "a".repeat(64), size: 100 }];

test("non-Google, malformed and other-host links are refused before anything is sent", async () => {
  env();
  const calls = jobServer(QUEUED);
  for (const link of NOT_LINKS) {
    const res = await post({ url: link });
    assert.equal(res.status, 400, link);
    assert.equal((await res.json()).code, "intake_sheet_link_bad");
  }
  const garbled = await post("{not json");
  assert.equal(garbled.status, 400);
  assert.equal(calls.length, 0, "the job server was never asked");
  const direct = await fetchSheetViaJobServer({ guild: GUILD, actor: "x", url: "https://evil.test/x" });
  assert.deepEqual([direct.ok, direct.detail], [false, "not_sheet_link"]);
  assert.equal(calls.length, 0);
});

test("an approver or a member cannot use it, and a cross-site post is refused", async () => {
  env();
  const calls = jobServer(QUEUED);
  for (const role of ["approver", "member"]) {
    const res = await post({ url: LINK }, role);
    assert.equal(res.status, 403, role);
  }
  const cross = await post({ url: LINK }, "operator", { origin: "https://evil.test" });
  assert.equal(cross.status, 403);
  assert.equal(calls.length, 0);
});

test("the operator's link goes to the job server without gid/usp, with the token, and the job is woken", async () => {
  env();
  const calls = jobServer(QUEUED);
  const res = await post({ url: LINK });
  assert.equal(res.status, 202);
  const body = await res.json();
  assert.equal(body.queued, true);
  assert.equal(body.job.id, QUEUED[1].job_id);
  const sent = calls.find((call) => call.url === "http://jobs.test/intake/sheet-link");
  assert.ok(sent, "asked the job server");
  assert.equal(sent.headers["x-job-token"], "synthetic-token");
  assert.equal(sent.body.url, CANON);
  assert.equal(sent.body.refetch, false);
  assert.equal(sent.body.guild, GUILD);
  assert.ok(sent.body.actor, "the operator's user id");
  assert.equal(sent.body.max_bytes, undefined, "no showcase cap for a regular guild");
  assert.ok(calls.some((call) => call.url === "http://jobs.test/jobs/wake"), "the queued job is woken like an upload");
});

test("다시 가져오기 sends refetch and no link, even if the request carries one", async () => {
  env();
  const calls = jobServer(QUEUED);
  const res = await post({ refetch: true, url: "https://evil.test/x" });
  assert.equal(res.status, 202);
  const sent = calls.find((call) => call.url.endsWith("/intake/sheet-link"));
  assert.equal(sent.body.refetch, true);
  assert.equal(sent.body.url, undefined);
});

test("the same content again answers unchanged and wakes nothing", async () => {
  env();
  const calls = jobServer([200, { ok: true, queued: false, unchanged: true, job_id: "eeeeeeee-0068-4000-8000-000000000002", sha256: "a".repeat(64) }]);
  const res = await post({ refetch: true });
  assert.equal(res.status, 200);
  const body = await res.json();
  assert.deepEqual([body.ok, body.unchanged, body.queued], [true, true, false]);
  assert.ok(!calls.some((call) => call.url.endsWith("/jobs/wake")));
});

test("a private sheet becomes the share sentence; other refusals keep their meaning", async () => {
  env();
  jobServer([403, { detail: "not_shared" }]);
  const res = await post({ url: LINK });
  assert.equal(res.status, 422);
  assert.equal((await res.json()).code, "intake_sheet_not_shared");
  const panel = readFileSync(new URL("../../components/IntakeScreen.js", import.meta.url), "utf8");
  assert.match(panel, /intake_sheet_not_shared: "[^"]*링크가 있는 사람 보기로 공유해 주세요\."/);
  assert.deepEqual(sheetLinkRefusal("file_too_large"), ["intake_sheet_too_big", 413]);
  assert.deepEqual(sheetLinkRefusal("not_xlsx"), ["intake_sheet_not_xlsx", 415]);
  assert.deepEqual(sheetLinkRefusal("not_staff"), ["intake_forbidden", 403]);
  assert.deepEqual(sheetLinkRefusal("job_active"), ["intake_job_active", 409]);
  assert.deepEqual(sheetLinkRefusal("no_sheet_link"), ["intake_sheet_link_missing", 404]);
  assert.deepEqual(sheetLinkRefusal("something_new")[0], "intake_sheet_server");
  for (const [, [code]] of Object.entries({ a: sheetLinkRefusal("not_shared"), b: sheetLinkRefusal("fetch_failed") })) {
    assert.match(panel, new RegExp(`${code}: "`), `the panel has words for ${code}`);
  }
});

test("no job server: 409 intake_sheet_link_off after the role check (the file upload still works)", async () => {
  env({ jobServerOn: false });
  const calls = jobServer(QUEUED);
  const res = await post({ url: LINK });
  assert.equal(res.status, 409);
  assert.equal((await res.json()).code, "intake_sheet_link_off");
  assert.equal((await post({ url: LINK }, "approver")).status, 403);
  assert.equal(calls.length, 0);
});

test("the panel: the link field is the main input, the file upload is folded under 파일로 올리기, 다시 가져오기 needs a kept link", () => {
  const panel = readFileSync(new URL("../../components/IntakeScreen.js", import.meta.url), "utf8");
  assert.match(panel, /id="intake-link"[\s\S]*type="url"/);
  assert.match(panel, /구글 시트 링크를 붙여 넣어요 · 링크가 있는 사람 보기 공유/);
  const fold = panel.indexOf('<details id="intake-file-fold"');
  assert.ok(fold > panel.indexOf('id="intake-link-form"'), "the file upload comes after the link");
  assert.ok(panel.indexOf('id="intake-file"') > fold, "the file input sits inside the fold");
  assert.match(panel, /<summary>파일로 올리기<\/summary>/);
  assert.match(panel, /\{sheetLink \? \([\s\S]*다시 가져오기/);
  assert.deepEqual(sheetLinkView({ fetched_at: "2026-12-03T01:02:03Z", last_result: "unchanged" }), {
    fetchedAt: "2026-12-03T01:02:03.000Z",
    lastResult: "unchanged",
  });
  assert.equal(sheetLinkView(null), null);
  assert.equal(sheetLinkView({ sheet_id: SHEET }), null, "no fetch time, no kept-link line");
});
