import { isJobId, jobStatusView } from "./db-view.js";

// GET /g/<guild>/jobs/<id>/status: the answer for an access already checked as staff of this guild (the route does the
// session check). Returns {status, body}. The read itself is one row through the 027 RLS.
export async function jobStatusAnswer({ access, guild, jobId, now = Date.now() }) {
  if (!isJobId(jobId)) return { status: 404, body: { error: "not_found" } };
  const store = access?.store;
  const userId = access?.session?.userId;
  if (!store || typeof store.ingestJobStatus !== "function" || !userId) return { status: 501, body: { error: "unsupported" } };
  let row;
  try {
    row = await store.ingestJobStatus({ guildId: guild, userId, jobId });
  } catch {
    return { status: 503, body: { error: "unavailable" } };
  }
  const view = jobStatusView(row, { now });
  return view ? { status: 200, body: view } : { status: 404, body: { error: "not_found" } };
}
