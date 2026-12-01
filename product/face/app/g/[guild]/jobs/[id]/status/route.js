import { resolveWriteAccess } from "../../../../../../lib/data/access";
import { cookieValue } from "../../../../../../lib/http";
import { jobStatusAnswer } from "../../../../../../lib/jobs/status-read";

// The 접수 작업 panel's light read while a job is queued or running. Staff only. It never wakes the job server (the
// page does that once when it opens) and carries no summary, issue or workbook text: state, step and two counters.
export async function GET(request, context) {
  const { guild, id } = await context.params;
  const url = new URL(request.url);
  const access = await resolveWriteAccess({
    guildId: guild,
    roleHint: url.searchParams.get("role") || "",
    cookieValue: cookieValue(request),
    roles: ["operator", "approver"],
  });
  const headers = { "cache-control": "private, no-store", "x-content-type-options": "nosniff" };
  if (!access.ok) return Response.json({ error: access.status === 401 ? "unauthorized" : "forbidden" }, { status: access.status === 401 ? 401 : 403, headers });
  const answer = await jobStatusAnswer({ access, guild, jobId: String(id || "") });
  return Response.json(answer.body, { status: answer.status, headers });
}
