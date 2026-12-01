// 2026-12-01 QA #2: after a confirmed upload the chat said "아직 시트가 업로드되지 않아…", because the turn's
// <sheet_structure> came only from a sheet attached in the chat. When nothing is attached, the turn carries the guild's
// newest confirmed job id; the job server reads that job again by guild and builds the context (status, masked tab ids,
// counts). Nothing from the sheet is read here: only the job id from the staff job list (027 RLS: this guild's staff).
const JOB_ID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

// store: the face data store (Postgres: ingestJobs). null when the store has no job list, the reader is not known,
// or no job of the guild is confirmed.
export async function latestConfirmedJobId(store, { guild, userId }) {
  if (!store || typeof store.ingestJobs !== "function" || !guild || !userId) return null;
  let read;
  try {
    read = await store.ingestJobs({ guildId: guild, userId });
  } catch {
    return null; // the chat still answers; it just does not know about the sheet
  }
  const rows = Array.isArray(read?.list) ? read.list : [];
  const hit = rows.find((row) => row && row.status === "confirmed" && JOB_ID_RE.test(String(row.id || "")));
  return hit ? String(hit.id).toLowerCase() : null;
}

// Only a conversation with nothing attached asks for the guild's sheet; an attached sheet is the subject.
export function wantsGuildSheet(conv) {
  return !conv?.structure && !(conv?.run?.source === "queue" && conv.run.job_id);
}
