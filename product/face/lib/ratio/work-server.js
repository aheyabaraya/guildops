// The sheet default from the work server (GET /policy/{guild}, stream A's contract). Read only, staff only.
// When the server is off, has no policy file for the guild, or fails, the default is the store's first sheet
// version, and the panel says which one it used. The token is sent in a header and never returned.
const TIMEOUT_MS = 3000;

function serverBase(env) {
  return String(env.GUILDOPS_JOB_URL || "").replace(/\/+$/, "");
}

// Keeps what the sheet-default table and a first sheet draft need; the server's proof stays on the server.
// A row whose number is written inside a formula has pct null: it is listed (not adjustable), never dropped.
export function mapServerRatios(ratios) {
  return (Array.isArray(ratios) ? ratios : [])
    .filter((row) => row && typeof row.key === "string" && (typeof row.pct === "number" || row.pct == null))
    .map((row) => ({
      key: row.key,
      label: row.label || row.key,
      role: row.role || "unknown",
      group: row.group || "weights",
      pct: typeof row.pct === "number" ? row.pct : null,
      value: typeof row.value === "number" ? row.value : null,
      adjustable: Boolean(row.adjustable),
      ...(row.derived_by ? { derived_by: String(row.derived_by) } : {}),
      ...(row.reason ? { reason: String(row.reason) } : {}),
      source: row.source ? { kind: row.source.kind, tab_index: row.source.tab_index, cell: row.source.cell } : null,
    }));
}

// The policy fields a first sheet draft keeps (SQL 041 propose_ratio_draft p_sheet). Read on the app server only.
export function mapServerDoc(body) {
  const list = (value) => (Array.isArray(value) ? value : []);
  return {
    method: typeof body?.method === "string" ? body.method : "sheet_formula",
    params: body?.params && typeof body.params === "object" && !Array.isArray(body.params) ? body.params : {},
    ratios: mapServerRatios(body?.ratios),
    text_conflicts: list(body?.text_conflicts),
    unresolved: list(body?.unresolved),
  };
}

// Returns {source: 'work_server', ratios, doc} or {source: 'off' | 'no_policy' | 'unavailable'}.
export async function readSheetPolicy(guild, { env = process.env, fetchImpl = fetch } = {}) {
  const base = serverBase(env);
  const token = String(env.GUILDOPS_JOB_TOKEN || "");
  if (!base || !token) return { source: "off" };
  let res;
  try {
    res = await fetchImpl(`${base}/policy/${encodeURIComponent(guild)}`, {
      headers: { "x-job-token": token },
      cache: "no-store",
      signal: AbortSignal.timeout(TIMEOUT_MS),
    });
  } catch {
    return { source: "unavailable" };
  }
  if (res.status === 404) return { source: "no_policy" };
  if (res.status !== 200) return { source: "unavailable" };
  let body;
  try {
    body = await res.json();
  } catch {
    return { source: "unavailable" };
  }
  const doc = mapServerDoc(body);
  return { source: "work_server", ratios: doc.ratios, doc };
}

// The page's ratio view. For staff only: the sheet default comes from the server when it can be read.
// `ratio.sheet_default` keeps the store's version number, so the "조정됨" check still compares versions.
export async function applySheetDefault(ratio, guild, { staff, env = process.env, fetchImpl = fetch } = {}) {
  if (!ratio || !staff) return ratio;
  const read = await readSheetPolicy(guild, { env, fetchImpl });
  if (read.source !== "work_server") {
    return {
      ...ratio,
      sheetSource: ratio.sheet_default ? "db_first_version" : "none",
      sheetSourceReason: read.source,
    };
  }
  return {
    ...ratio,
    sheet_default: { version: ratio.sheet_default?.version ?? null, ratios: read.ratios, from: "work_server" },
    sheet_doc: read.doc,
    sheetSource: "work_server",
    sheetSourceReason: "",
  };
}
