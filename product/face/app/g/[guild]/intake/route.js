import { NextResponse } from "next/server";

import { invalidateGuild } from "../../../../lib/cache";
import { resolveGuildAccess, resolveWriteAccess } from "../../../../lib/data/access";
import { sameOrigin } from "../../../../lib/data/csrf";
import { allowDevRoleOverride, readSession } from "../../../../lib/data/session";
import { getStore } from "../../../../lib/data/store";
import { cookieValue, csrfRejected, deniedResponse, unauthorizedResponse } from "../../../../lib/http";
import { classifyCalcRoles } from "../../../../lib/intake/calc_graph";
import { MAX_REQUEST_BYTES, MAX_UPLOAD_BYTES, inspectQueuedWorkbook, parseWorkbook, rejectUpload, workbookHash } from "../../../../lib/intake/parse";
import { jobServerConfigured, wakeJobServer } from "../../../../lib/jobs/wake";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

function json(body, status = 200) {
  return NextResponse.json(body, { status });
}

function fail(code, status = 400) {
  return json({ ok: false, code }, status);
}

function storeError(err) {
  const code = err?.code || "";
  if (code === "intake_unplaced_tabs") return fail("intake_unplaced_tabs", 409);
  if (code === "intake_not_operator") return fail("intake_not_operator", 403);
  if (code === "intake_forbidden") return fail("intake_forbidden", 403);
  if (code === "intake_not_found" || code === "intake_missing") return fail("intake_not_found", 404);
  if (code === "intake_file_rejected") return fail("intake_file_rejected", 400);
  const text = String(err?.message || "");
  if (text.includes("intake_unplaced_tabs")) return fail("intake_unplaced_tabs", 409);
  if (text.includes("intake_not_operator")) return fail("intake_not_operator", 403);
  if (text.includes("intake_not_found") || text.includes("intake_missing")) {
    return fail("intake_not_found", 404);
  }
  return fail(code || "intake_failed", 400);
}

// 038 refusals -> the intake answer. The bytes never reach the old in-Node parser on this path.
const QUEUE_REFUSALS = {
  not_staff: ["intake_forbidden", 403],
  actor_mismatch: ["intake_forbidden", 403],
  demo_guild: ["intake_forbidden", 403],
  unknown_guild: ["intake_not_found", 404],
  job_active: ["intake_job_active", 409],
  too_many_files: ["intake_too_many_files", 409],
  file_empty: ["intake_file_rejected", 400],
  file_too_large: ["intake_file_rejected", 400],
  not_xlsx: ["intake_file_rejected", 400],
  runner_unset: ["intake_runner_unset", 503], // GUILDOPS_JOB_RUNNER is set but not a runner name (044): nothing queued
  bad_runner: ["intake_runner_unset", 503],
};

function queueError(err) {
  const [code, status] = QUEUE_REFUSALS[err?.code] || ["intake_failed", 400];
  return fail(code, status);
}

// Plan 23: with a job server configured and a store that can queue (Postgres), an upload is stored in ingest_files and
// queued for the job server. Otherwise (fixture backend, a preview before the job server is deployed) the old in-Node
// parse below runs as the fallback.
function queueMode(store) {
  return jobServerConfigured() && typeof store?.queueUpload === "function";
}

async function queueUpload(access, guild, file) {
  const buffer = Buffer.from(await file.arrayBuffer());
  if (buffer.length === 0 || buffer.length > MAX_UPLOAD_BYTES) return fail("intake_file_rejected");
  try {
    inspectQueuedWorkbook(buffer); // zip bomb and entry limits before anything is stored (the job server reads it)
  } catch {
    return fail("intake_file_rejected");
  }
  let queued;
  try {
    queued = await access.store.queueUpload({ guildId: guild, actorId: access.session?.userId, bytes: buffer });
  } catch (err) {
    return queueError(err);
  }
  const wake = await wakeJobServer();
  await invalidateGuild(guild);
  return json({ ok: true, queued: true, job: { id: queued.jobId, status: "queued" }, wake }, 202);
}

function classifyParsed(tabs) {
  const classified = classifyCalcRoles(tabs);
  return tabs.map((tab, index) => {
    const row = classified[index] || {};
    return {
      name: tab.name,
      rows: tab.rows,
      hash: tab.hash,
      tabIndex: index,
      area: row.area,
      proposedArea: row.area,
      calcRole: row.calc_role,
      bankTab: row.bank_tab,
      feeds: row.feeds || [],
      fedBy: row.fed_by || [],
      formulaCells: row.formula_cells || 0,
      literalCells: row.literal_cells || 0,
      evidence: row.evidence || [],
      flags: tab.truncated && !(row.flags || []).includes("truncated")
        ? [...(row.flags || []), "truncated"]
        : row.flags || [],
      status: row.status || "proposed",
      amountEffect: row.amount_effect || "none",
      truncated: Boolean(tab.truncated),
    };
  });
}

export async function GET(request, context) {
  const { guild } = await context.params;
  const url = new URL(request.url);
  const access = await resolveGuildAccess({
    guildId: guild,
    roleHint: url.searchParams.get("role") || "",
    cookieValue: cookieValue(request),
  });
  if (!access.ok) {
    return access.status === 401 ? unauthorizedResponse() : deniedResponse();
  }
  const view = url.searchParams.get("view") || "source";
  const userId = access.session?.userId;
  try {
    if (view === "preview") {
      const preview = await access.store.intakePreview(url.searchParams.get("intake_id"), userId, guild);
      return json({ ok: true, preview });
    }
    if (view === "tab") {
      const tab = await access.store.sourceTab(guild, url.searchParams.get("tab_id"), userId);
      return json({ ok: true, tab });
    }
    if (view === "roster") {
      const roster = await access.store.listRosterProposals(
        url.searchParams.get("intake_id"),
        userId,
        guild,
      );
      return json({ ok: true, roster });
    }
    const tabs = await access.store.listSourceTabs(guild, userId);
    return json({ ok: true, tabs });
  } catch (err) {
    return storeError(err);
  }
}

export async function POST(request, context) {
  const { guild } = await context.params;
  if (!sameOrigin(request)) return csrfRejected();
  // Who is asking comes before the body: without a session (and without the local dev role switch, whose role hint
  // travels inside the body) the answer is 401, whatever the body is.
  const store = getStore();
  const session = await readSession(store, cookieValue(request));
  if (!session && !allowDevRoleOverride()) return unauthorizedResponse();
  const declared = Number(request.headers.get("content-length") || 0);
  if (declared > MAX_REQUEST_BYTES) return fail("intake_file_rejected");
  let form;
  try {
    form = await request.formData();
  } catch {
    return fail("intake_file_rejected");
  }
  const roleHint = String(form.get("role") || "");
  const action = String(form.get("action") || "");
  const queued = !action && queueMode(store);
  const access = await resolveWriteAccess({
    guildId: guild,
    roleHint,
    cookieValue: cookieValue(request),
    // placing and committing tabs stay operator-only; a queued upload may come from the operator or the approver
    roles: queued ? ["operator", "approver"] : ["operator"],
    store,
  });
  if (!access.ok) {
    return access.status === 401 ? unauthorizedResponse() : deniedResponse();
  }
  const actorId = access.session?.userId;
  try {
    if (action === "place") {
      await access.store.setIntakeArea({
        intakeId: String(form.get("intake_id") || ""),
        tabIndex: Number(form.get("tab_index")),
        area: String(form.get("area") || ""),
        actorId,
        guildId: guild,
      });
      const preview = await access.store.intakePreview(String(form.get("intake_id") || ""), actorId, guild);
      await invalidateGuild(guild);
      return json({ ok: true, preview });
    }
    if (action === "commit") {
      await access.store.commitIntake({
        intakeId: String(form.get("intake_id") || ""),
        actorId,
        guildId: guild,
      });
      const preview = await access.store.intakePreview(String(form.get("intake_id") || ""), actorId, guild);
      await invalidateGuild(guild);
      return json({ ok: true, preview });
    }
    if (action === "decide") {
      const result = await access.store.decideRosterProposal({
        id: String(form.get("proposal_id") || ""),
        accept: String(form.get("accept") || "") === "1",
        actorId,
        guildId: guild,
      });
      await invalidateGuild(guild);
      return json({ ok: true, ...result });
    }
    if (action === "template") {
      const result = await access.store.startTemplate({ guildId: guild, actorId });
      await invalidateGuild(guild);
      return json({ ok: true, ...result });
    }
    const file = form.get("file");
    if (!file || typeof file === "string") return fail("intake_file_rejected");
    const rejected = rejectUpload({ name: file.name, size: file.size });
    if (rejected) return fail(rejected);
    if (queued) return await queueUpload(access, guild, file);
    const buffer = Buffer.from(await file.arrayBuffer());
    if (buffer.length > 10 * 1024 * 1024) return fail("intake_file_rejected");
    const parsed = await parseWorkbook(buffer);
    const tabs = classifyParsed(parsed);
    const preview = await access.store.createIntake({
      guildId: guild,
      actorId,
      fileName: file.name,
      workbookHash: workbookHash(buffer),
      tabs,
    });
    await invalidateGuild(guild);
    return json({ ok: true, preview });
  } catch (err) {
    return storeError(err);
  }
}
