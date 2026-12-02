// 시트 넣기 by Google Sheets link (D108, min 2026-12-03 "어차피 구글 시트 링크로만 받을 수 있게 하면 되잖아"; SQL 068).
// The face only reads the link's shape and asks the job server; it never fetches the sheet itself (a Vercel function
// has body and time limits, and the job server already stores uploads). The job server
// (ax-agent/jobserver/sheet_link.py, POST /intake/sheet-link) fetches the xlsx export from docs.google.com, stores it
// like a chunked upload (same sha256, same job) and answers queued or unchanged.
// The URL and token of the job server come from the environment only and are never rendered.

export const SHEET_HOST = "docs.google.com";
const SHEET_PATH = /^\/spreadsheets\/d\/([A-Za-z0-9_-]{20,128})(?:\/[^?#]*)?$/;
export const SHEET_LINK_TIMEOUT_MS = 55_000; // the route's maxDuration is 60 s

/**
 * The sheet id of a Google Sheets link, or null. Only https://docs.google.com/spreadsheets/d/<id>/... (gid, usp and the
 * path after the id are ignored); no other host, no userinfo, no port, id [A-Za-z0-9_-]{20,128}. No network.
 */
export function parseSheetLink(text) {
  const raw = String(text ?? "").trim();
  if (!raw || raw.length > 2048 || /\s/.test(raw)) return null;
  let url;
  try {
    url = new URL(raw);
  } catch {
    return null;
  }
  if (url.protocol !== "https:" || url.hostname.toLowerCase() !== SHEET_HOST) return null;
  if (url.username || url.password || (url.port && url.port !== "443")) return null;
  const found = SHEET_PATH.exec(url.pathname);
  if (!found) return null;
  return { sheetId: found[1], url: `https://${SHEET_HOST}/spreadsheets/d/${found[1]}` };
}

// job server refusal (detail) -> [face code, status]. Unknown answers become intake_sheet_server.
export const SHEET_LINK_REFUSALS = Object.freeze({
  not_sheet_link: ["intake_sheet_link_bad", 400],
  bad_sheet_link: ["intake_sheet_link_bad", 400],
  not_shared: ["intake_sheet_not_shared", 422],
  sheet_not_found: ["intake_sheet_not_found", 404],
  no_sheet_link: ["intake_sheet_link_missing", 404],
  file_too_large: ["intake_sheet_too_big", 413],
  file_empty: ["intake_sheet_not_xlsx", 415],
  not_xlsx: ["intake_sheet_not_xlsx", 415],
  fetch_failed: ["intake_sheet_fetch_failed", 502],
  not_staff: ["intake_forbidden", 403],
  actor_mismatch: ["intake_forbidden", 403],
  demo_guild: ["intake_forbidden", 403],
  unknown_guild: ["intake_not_found", 404],
  job_active: ["intake_job_active", 409],
  too_many_files: ["intake_too_many_files", 409],
  too_many_uploads: ["intake_too_many_uploads", 409],
  upload_hash_mismatch: ["intake_sheet_fetch_failed", 502],
  upload_incomplete: ["intake_sheet_fetch_failed", 502],
  upload_unknown: ["intake_sheet_fetch_failed", 502],
  bad_runner: ["intake_runner_unset", 503],
  sheet_link_off: ["intake_sheet_link_off", 409],
});

export function sheetLinkRefusal(detail) {
  return SHEET_LINK_REFUSALS[detail] || ["intake_sheet_server", 503];
}

function detailOf(body) {
  const detail = body && typeof body === "object" ? body.detail : null;
  return typeof detail === "string" && /^[a-z0-9_]{1,60}$/.test(detail) ? detail : null;
}

/**
 * Ask the job server to fetch the guild's sheet: `url` (a link parseSheetLink accepted) or `refetch` (the guild's kept
 * link). `actor` is the operator's user id the route checked; the job server's SQL checks it again. `maxBytes` is the
 * showcase cap (D107) or undefined. Returns {ok:true, queued, unchanged, jobId, sha256} or {ok:false, detail, status}.
 */
export async function fetchSheetViaJobServer({
  guild,
  actor,
  url = null,
  refetch = false,
  maxBytes,
  env = process.env,
  fetchImpl = globalThis.fetch,
  timeoutMs = SHEET_LINK_TIMEOUT_MS,
} = {}) {
  const base = String(env.GUILDOPS_JOB_URL || "").replace(/\/+$/, "");
  const token = String(env.GUILDOPS_JOB_TOKEN || "");
  if (!base || !token) return { ok: false, detail: "sheet_link_off", status: 0 };
  if (!refetch && !parseSheetLink(url)) return { ok: false, detail: "not_sheet_link", status: 0 }; // never sent
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const payload = { guild: String(guild || ""), actor: String(actor || ""), refetch: Boolean(refetch) };
    if (!refetch) payload.url = parseSheetLink(url).url;
    if (Number.isInteger(maxBytes) && maxBytes > 0) payload.max_bytes = maxBytes;
    const res = await fetchImpl(`${base}/intake/sheet-link`, {
      method: "POST",
      headers: { "content-type": "application/json", "x-job-token": token },
      cache: "no-store",
      signal: controller.signal,
      body: JSON.stringify(payload),
    });
    let body = null;
    try {
      body = await res.json();
    } catch {
      body = null;
    }
    if (!res.ok) return { ok: false, detail: detailOf(body) || `job_server_http_${res.status}`, status: res.status };
    if (!body || typeof body !== "object" || !body.ok) return { ok: false, detail: "job_server_unparsed", status: res.status };
    return {
      ok: true,
      queued: Boolean(body.queued),
      unchanged: Boolean(body.unchanged),
      jobId: typeof body.job_id === "string" ? body.job_id : null,
      sha256: typeof body.sha256 === "string" ? body.sha256 : null,
    };
  } catch {
    return { ok: false, detail: controller.signal.aborted ? "job_server_timeout" : "job_server_unreachable", status: 0 };
  } finally {
    clearTimeout(timer);
  }
}

/** The panel's view of the 068 read: whether a link is kept, when it was last fetched (ISO), how that ended. */
export function sheetLinkView(row) {
  if (!row || typeof row !== "object" || !row.fetched_at) return null;
  const at = new Date(row.fetched_at);
  if (Number.isNaN(at.getTime())) return null;
  return { fetchedAt: at.toISOString(), lastResult: row.last_result === "unchanged" ? "unchanged" : "queued" };
}

export function fetchedAtLabel(iso) {
  const at = new Date(iso);
  if (Number.isNaN(at.getTime())) return "";
  return at.toLocaleString("ko-KR", {
    timeZone: "Asia/Seoul",
    month: "numeric",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
}
