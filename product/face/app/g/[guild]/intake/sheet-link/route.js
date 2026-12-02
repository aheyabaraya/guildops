// 시트 넣기 by Google Sheets link (D108, min 2026-12-03; SQL 068). The operator only (D100).
//   POST JSON {url}          -> 202 {queued, job, wake} (the same answer as a file upload), or 200 {unchanged, job}
//   POST JSON {refetch:true} -> the same, for the guild's kept link (다시 가져오기)
// Same origin, a session cookie, operator of the guild, then the link's shape (lib/intake/sheet-link.js: only
// https://docs.google.com/spreadsheets/d/<id>/...; anything else is refused here, nothing is fetched or sent). The job
// server fetches the xlsx export, stores it like a chunked upload and queues the job; this route then wakes it the way
// the upload route does. D107: the showcase guild's daily sheet count and size cap apply (the cap goes to the job server
// as max_bytes, so a bigger export is never stored). No job server: 409 intake_sheet_link_off (the panel's file upload
// still works). The link is never logged.
import { NextResponse, after } from "next/server";

import { invalidateGuild } from "../../../../../lib/cache";
import { resolveWriteAccess } from "../../../../../lib/data/access";
import { sameOrigin } from "../../../../../lib/data/csrf";
import { readSession } from "../../../../../lib/data/session";
import { getStore } from "../../../../../lib/data/store";
import { cookieValue, csrfRejected, deniedResponse, unauthorizedResponse } from "../../../../../lib/http";
import { fetchSheetViaJobServer, parseSheetLink, sheetLinkRefusal } from "../../../../../lib/intake/sheet-link";
import { jobServerConfigured, wakeJobServerSoon } from "../../../../../lib/jobs/wake";
import { SHOWCASE_REFUSALS, isShowcaseGuild, showcaseLimits, showcaseModelGate } from "../../../../../lib/showcase";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";
export const maxDuration = 60;

const JSON_MAX = 4096;
const STAFF = ["operator"]; // D100: an approver gets 403

function fail(code, status = 400, extra = {}) {
  return NextResponse.json({ ok: false, code, ...extra }, { status });
}

async function readJson(request) {
  if (Number(request.headers.get("content-length") || 0) > JSON_MAX) return null;
  const text = await request.text().catch(() => "");
  if (text.length > JSON_MAX) return null;
  try {
    const body = JSON.parse(text);
    return body && typeof body === "object" ? body : null;
  } catch {
    return null;
  }
}

export async function POST(request, context) {
  const { guild } = await context.params;
  if (!sameOrigin(request)) return csrfRejected();
  const url = new URL(request.url);
  const store = getStore();
  const cookie = cookieValue(request);
  const access = await resolveWriteAccess({ guildId: guild, roleHint: url.searchParams.get("role") || "", cookieValue: cookie, roles: STAFF, store });
  if (!access.ok) return access.status === 401 ? unauthorizedResponse() : deniedResponse();
  const body = await readJson(request);
  if (!body) return fail("intake_sheet_link_bad");
  const refetch = body.refetch === true;
  const link = refetch ? null : parseSheetLink(body.url);
  if (!refetch && !link) return fail("intake_sheet_link_bad"); // not a Google Sheets link: nothing is fetched or sent
  if (!jobServerConfigured()) return fail("intake_sheet_link_off", 409);
  const userId = access.session?.userId;
  if (!userId) return unauthorizedResponse();

  // D107: the showcase guild counts this as one sheet analysis and caps the size (no-op for every other guild).
  const showcase = isShowcaseGuild(access.guild);
  const reason = await showcaseModelGate(store, { guildId: guild, session: access.session, readSessionFn: readSession, cookie, kind: "sheet" });
  if (reason) {
    const entry = SHOWCASE_REFUSALS[reason];
    return NextResponse.json({ ok: false, code: `showcase_${reason}`, message: entry.message }, { status: entry.status });
  }

  const out = await fetchSheetViaJobServer({
    guild,
    actor: userId,
    url: link?.url ?? null,
    refetch,
    maxBytes: showcase ? showcaseLimits().sheetBytes : undefined,
  });
  if (!out.ok) {
    if (out.detail === "file_too_large" && showcase) {
      const entry = SHOWCASE_REFUSALS.sheet_too_big;
      return NextResponse.json({ ok: false, code: "showcase_sheet_too_big", message: entry.message }, { status: entry.status });
    }
    const [code, status] = sheetLinkRefusal(out.detail);
    if (code === "intake_sheet_server") console.error(`[intake] sheet_link_failed ${String(out.detail).slice(0, 60)}`);
    return fail(code, status);
  }
  await invalidateGuild(guild);
  if (out.unchanged) {
    return NextResponse.json({ ok: true, unchanged: true, queued: false, job: out.jobId ? { id: out.jobId } : null });
  }
  const wake = await wakeJobServerSoon({ defer: after });
  return NextResponse.json({ ok: true, queued: true, job: { id: out.jobId, status: "queued" }, wake }, { status: 202 });
}
