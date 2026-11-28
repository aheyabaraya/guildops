import { csvFilename, toCsv } from "../../../../lib/export/csv.js";
import { EXPORT_KINDS, isExportKind } from "../../../../lib/export/spec.js";
import { resolveWriteAccess } from "../../../../lib/data/access";
import { cookieValue, deniedResponse, refusalResponse, unauthorizedResponse } from "../../../../lib/http";

// CSV download (B5). Members get their own rows; operators and approvers get the guild.
// Five thousand rows at most; more sets X-Truncated: 1 and the screen says so.
const MAX_ROWS = 5000;
const PERIODS = new Set(["1d", "7d", "30d", "all"]);

export async function GET(request, context) {
  const { guild } = await context.params;
  const url = new URL(request.url);
  const kind = url.searchParams.get("kind") || "";
  const period = PERIODS.has(url.searchParams.get("period")) ? url.searchParams.get("period") : "7d";
  const back = `/g/${guild}`;
  if (!isExportKind(kind)) return refusalResponse(400, "내려받을 종류를 고르지 않았어요.", back);
  const access = await resolveWriteAccess({
    guildId: guild,
    roleHint: url.searchParams.get("role") || "",
    cookieValue: cookieValue(request),
    roles: ["member", "operator", "approver"],
  });
  if (!access.ok) {
    if (access.status === 401) return unauthorizedResponse();
    return deniedResponse();
  }
  if (typeof access.store.exportRows !== "function") {
    return refusalResponse(501, "이 저장소에서는 아직 내려받을 수 없어요.", back);
  }
  const rows = await access.store.exportRows(guild, access.session?.userId, kind, period);
  const truncated = rows.length > MAX_ROWS;
  const body = toCsv(EXPORT_KINDS[kind], rows.slice(0, MAX_ROWS));
  const headers = {
    "content-type": "text/csv; charset=utf-8",
    "content-disposition": `attachment; filename="${csvFilename(guild, kind)}"`,
    "cache-control": "private, no-store",
    "x-content-type-options": "nosniff",
  };
  if (truncated) headers["x-truncated"] = "1";
  return new Response(body, { status: 200, headers });
}
