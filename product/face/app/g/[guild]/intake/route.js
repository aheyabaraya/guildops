import { NextResponse } from "next/server";

import { invalidateGuild } from "../../../../lib/cache";
import { resolveGuildAccess, resolveWriteAccess } from "../../../../lib/data/access";
import { sameOrigin } from "../../../../lib/data/csrf";
import { cookieValue, csrfRejected, deniedResponse, unauthorizedResponse } from "../../../../lib/http";
import { classifyCalcRoles } from "../../../../lib/intake/calc_graph";
import { MAX_REQUEST_BYTES, parseWorkbook, rejectUpload, workbookHash } from "../../../../lib/intake/parse";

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
  const declared = Number(request.headers.get("content-length") || 0);
  if (declared > MAX_REQUEST_BYTES) return fail("intake_file_rejected");
  let form;
  try {
    form = await request.formData();
  } catch {
    return fail("intake_file_rejected");
  }
  const roleHint = String(form.get("role") || "");
  const access = await resolveWriteAccess({
    guildId: guild,
    roleHint,
    cookieValue: cookieValue(request),
    roles: ["operator"],
  });
  if (!access.ok) {
    return access.status === 401 ? unauthorizedResponse() : deniedResponse();
  }
  const actorId = access.session?.userId;
  const action = String(form.get("action") || "");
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
