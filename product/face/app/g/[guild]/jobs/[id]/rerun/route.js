import { invalidateGuild } from "../../../../../../lib/cache";
import { badRequestResponse, gateWrite, redirectFace, refusalResponse } from "../../../../../../lib/http";
import { rerunMessage } from "../../../../../../lib/jobs/rerun";

// 다시 분류 (A19). Staff only. The job server answers 202 (queued), 409 (with a detail word), 404.
// The job server URL and token come from the environment only; they are never rendered.
const JOB_ID = /^[A-Za-z0-9-]{8,64}$/;

export async function POST(request, context) {
  const { guild, id } = await context.params;
  const gated = await gateWrite(request, guild, ["operator"]); // D100: rerunning a sheet analysis is part of 시트 넣기
  if (gated.error) return gated.error;
  const { access } = gated;
  const back = `/g/${guild}?area=intake`;
  if (!JOB_ID.test(String(id || ""))) return badRequestResponse("작업을 찾지 못했어요.", back);
  const base = process.env.GUILDOPS_JOB_URL || "";
  const token = process.env.GUILDOPS_JOB_TOKEN || "";
  if (!base || !token) return refusalResponse(503, rerunMessage(503), back);
  let res;
  let detail = "";
  try {
    res = await fetch(`${base}/jobs/${encodeURIComponent(id)}/rerun-classify`, {
      method: "POST",
      headers: { "content-type": "application/json", "x-job-token": token },
      body: JSON.stringify({ actor: String(access.session?.userId || access.role) }),
      cache: "no-store",
    });
    if (res.status !== 202) {
      try {
        detail = String((await res.json())?.detail || "");
      } catch {
        detail = "";
      }
    }
  } catch {
    return refusalResponse(503, rerunMessage(503), back);
  }
  if (res.status === 202) {
    await invalidateGuild(guild);
    return redirectFace(request, guild, { role: access.role, area: "intake", notice: "rerun-queued" });
  }
  return refusalResponse(res.status === 401 || res.status === 404 || res.status === 409 ? res.status : 503, rerunMessage(res.status, detail), back);
}
