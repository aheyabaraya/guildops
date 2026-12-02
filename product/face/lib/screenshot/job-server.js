// Screenshot reading through the job server (2026-12-02; D53, D61, D65, D70). The deployed face (Vercel) has no model
// key; the key lives in the job server's secret, where the sheet analysis and the operator chat call the model too
// (D90, D92). So on Vercel `read.js` (backend `job_server`) sends one image here and the job server
// (ax-agent/jobserver/screenshot.py, POST /screenshot/read) checks the guild, calls Haiku 5.5 with the screenshot-read
// pack and writes the model_usage_logs row (065). This face keeps the session gate, the roster, the D70 temporary image
// store and validateOutput. The URL and token come from the environment only and are never rendered.
export const JOB_READ_TIMEOUT_MS = 50_000; // the route's maxDuration is 60 s; a cold start of the job server fits

function detailOf(body) {
  const detail = body && typeof body === "object" ? body.detail : null;
  return typeof detail === "string" && /^[a-z0-9_]{1,60}$/.test(detail) ? detail : null;
}

export async function readViaJobServer({
  bytes,
  mediaType,
  game,
  rosterNames,
  kindHint,
  guildId,
  userId,
  env = process.env,
  fetchImpl = globalThis.fetch,
  timeoutMs = JOB_READ_TIMEOUT_MS,
} = {}) {
  const base = String(env.GUILDOPS_JOB_URL || "").replace(/\/+$/, "");
  const token = String(env.GUILDOPS_JOB_TOKEN || "");
  if (!base || !token) return { ok: false, errorKind: "job_server_unset", output: null, usage: null };
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const res = await fetchImpl(`${base}/screenshot/read`, {
      method: "POST",
      headers: { "content-type": "application/json", "x-job-token": token },
      cache: "no-store",
      signal: controller.signal,
      body: JSON.stringify({
        guild: String(guildId || ""),
        game: String(game || ""),
        kind_hint: kindHint || "",
        roster_names: Array.isArray(rosterNames) ? rosterNames.map((name) => String(name)) : [],
        user_id: userId ? String(userId) : null,
        media_type: mediaType || "",
        image_b64: Buffer.from(bytes).toString("base64"),
      }),
    });
    let body = null;
    try {
      body = await res.json();
    } catch {
      body = null;
    }
    if (!res.ok) {
      return { ok: false, errorKind: detailOf(body) || `job_server_http_${res.status}`, output: null, usage: null };
    }
    if (!body || typeof body !== "object") {
      return { ok: false, errorKind: "job_server_unparsed", output: null, usage: null };
    }
    return {
      ok: !body.error_kind,
      errorKind: body.error_kind || null,
      readDisabled: Boolean(body.read_disabled),
      output: { kind: body.kind, game: body.game, boss_guess: body.boss_guess ?? null, rows: body.rows || [] },
      usage: body.usage || null,
    };
  } catch {
    return { ok: false, errorKind: controller.signal.aborted ? "job_server_timeout" : "job_server_unreachable", output: null, usage: null };
  } finally {
    clearTimeout(timer);
  }
}
