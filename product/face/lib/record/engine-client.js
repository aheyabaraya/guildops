// The face's client for the work server's record engine (POST /records/calc, POST /records/restore).
// Contract (A, record_layout): response {ok, lines:[{name, amount}], totals, remainder?, sum_check?, group,
// shape, restore, unresolved}. The client never writes; it only maps the answer. No server, no answer:
// the caller must make no draft (engine_off / engine_unavailable / engine_missing).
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
    return { ok: res.status === 200, reason: res.status === 200 ? "" : "engine_failed" };
  } catch {
    return { ok: false, reason: "engine_unavailable" };
  }
}
