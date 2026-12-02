// The face's client for the work server's record engine (POST /records/calc, POST /records/restore).
// Contract (A, record_layout): response {ok, lines:[{name, amount}], totals, remainder?, sum_check?, group,
// shape, restore, unresolved}. The client never writes; it only maps the answer. No server, no answer:
// the caller must make no draft (engine_off / engine_unavailable / engine_missing / job_running: a sheet job of the
// guild is running on the work server, 064).
const TIMEOUT_MS = 5000;

export function engineBase(env = process.env) {
  return String(env.GUILDOPS_JOB_URL || "").replace(/\/+$/, "");
}

export async function callRecordCalc({ guild, record, roster, actor }, { env = process.env, fetchImpl = fetch } = {}) {
  const base = engineBase(env);
  const token = String(env.GUILDOPS_JOB_TOKEN || "");
  if (!base || !token) return { status: "engine_off" };
  let res;
  try {
    res = await fetchImpl(`${base}/records/calc`, {
      method: "POST",
      headers: { "content-type": "application/json", "x-job-token": token },
      body: JSON.stringify({ guild, record, roster: roster.map((row) => row.name ?? row), actor }),
      cache: "no-store",
      signal: AbortSignal.timeout(TIMEOUT_MS),
    });
  } catch {
    return { status: "engine_unavailable" };
  }
  // 404 before the endpoint exists on the server: the same as no engine, so no draft is made.
  if (res.status === 404) return { status: "engine_missing" };
  // 409 (064): a sheet job of this guild runs (job_running) or started during the write (job_started, undone on the
  // server). Nothing was written; the record is taken again after the analysis.
  if (res.status === 409) return { status: "job_running" };
  if (res.status !== 200) return { status: "engine_failed" };
  let body;
  try {
    body = await res.json();
  } catch {
    return { status: "engine_failed" };
  }
  if (!body || body.ok !== true) {
    return { status: "unresolved", unresolved: Array.isArray(body?.unresolved) ? body.unresolved : ["engine_failed"] };
  }
  return {
    status: "ok",
    lines: (Array.isArray(body.lines) ? body.lines : []).map((line) => ({ name: String(line.name), amount: Number(line.amount) })),
    totals: body.totals ?? null,
    remainder: body.remainder ?? null,
    sumCheck: body.sum_check ?? null,
    group: body.group ?? null,
    shape: body.shape ?? null,
    restore: Array.isArray(body.restore) ? body.restore : [],
    derived: body.derived ?? null,
  };
}

export async function callRecordRestore({ guild, restore, actor }, { env = process.env, fetchImpl = fetch } = {}) {
  const base = engineBase(env);
  const token = String(env.GUILDOPS_JOB_TOKEN || "");
  if (!base || !token) return { ok: false, reason: "engine_off" };
  try {
    const res = await fetchImpl(`${base}/records/restore`, {
      method: "POST",
      headers: { "content-type": "application/json", "x-job-token": token },
      body: JSON.stringify({ guild, restore, actor }),
      cache: "no-store",
      signal: AbortSignal.timeout(TIMEOUT_MS),
    });
    return { ok: res.status === 200, reason: res.status === 200 ? "" : res.status === 409 ? "job_running" : "engine_failed" };
  } catch {
    return { ok: false, reason: "engine_unavailable" };
  }
}

// GET /records/layout/{guild} (A, 2026-11-29): the groups the screen chooses from. Ids (g1, g2…) follow the
// sheet's tab and result-column order and can change on a re-run, so the screen reads this list every time.
// Returns {status:'ok', defaultGroup, groups:[{id, shape, content, tabIndex, tab, rows, fields, hasTotal}]},
// or {status:'no_layout'} (404), or {status:'engine_off' | 'engine_unavailable' | 'engine_failed'}.
export async function readRecordLayout(guild, { env = process.env, fetchImpl = fetch } = {}) {
  const base = engineBase(env);
  const token = String(env.GUILDOPS_JOB_TOKEN || "");
  if (!base || !token) return { status: "engine_off" };
  let res;
  try {
    res = await fetchImpl(`${base}/records/layout/${encodeURIComponent(guild)}`, {
      headers: { "x-job-token": token },
      cache: "no-store",
      signal: AbortSignal.timeout(TIMEOUT_MS),
    });
  } catch {
    return { status: "engine_unavailable" };
  }
  if (res.status === 404) return { status: "no_layout" };
  if (res.status !== 200) return { status: "engine_failed" };
  let body;
  try {
    body = await res.json();
  } catch {
    return { status: "engine_failed" };
  }
  const groups = (Array.isArray(body?.groups) ? body.groups : []).map((g) => ({
    id: String(g.id),
    shape: String(g.shape || ""),
    content: String(g.content || "other"),
    tabIndex: Number(g.tab_index) || 0,
    tab: String(g.tab || ""),
    rows: Number(g.rows) || 0,
    fields: Array.isArray(g.fields) ? g.fields.map(String) : [],
    hasTotal: Boolean(g.has_total),
    acceptsTotal: Boolean(g.accepts_total),
    rate: g.rate === "derived" || g.rate === "fixed" ? g.rate : "fixed",
    rateReason: String(g.rate_reason || ""),
    peopleRows: Number(g.people_rows) || 0,
  }));
  return { status: "ok", defaultGroup: body?.default_group ?? null, groups };
}
