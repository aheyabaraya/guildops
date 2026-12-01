// Wake the job server once after a job is queued (plan 23). The URL and token come from the environment only and
// are never rendered. The server drains the queue inside this request, so the face does not wait for the answer:
//   sent    - the server answered 2xx before the timeout (the queue was empty or drained quickly)
//   pending - no answer before the timeout (a cold start, or a drain in progress)
//   failed  - connection error or a non-2xx answer
//   off     - no job server configured
// In every case the job stays queued in the database; the next wake (another upload, the rerun button, or opening
// the intake panel while the job is unfinished) picks it up.
export const WAKE_TIMEOUT_MS = 2500;
// How long an upload answer waits for the wake (speed, 2026-12-01). The server drains the queue inside the wake
// request, so with a job just queued it never answers within WAKE_TIMEOUT_MS: every upload used to wait the full
// 2.5 s for "pending". Now the answer waits this long; the wake itself goes on after the answer (Next `after`).
export const WAKE_ANSWER_MS = 300;

export function jobServerConfigured(env = process.env) {
  return Boolean(env.GUILDOPS_JOB_URL && env.GUILDOPS_JOB_TOKEN);
}

// The runner of the job server this face wakes (044, G4): an upload is queued for that server only, so another server
// watching the same queue (the deployed Modal app next to a local one) never takes it. GUILDOPS_JOB_RUNNER names it; the
// default is `modal` on Vercel and `local` elsewhere (product/bin/guildops-remote-run sets `local`), the same names the
// job servers use. A set value that is not a runner name gives "" and the upload is refused, never queued for any server.
const RUNNER = /^[a-z0-9_-]{1,20}$/;

export function isRunner(value) {
  return typeof value === "string" && RUNNER.test(value);
}

export function jobRunner(env = process.env) {
  const raw = String(env.GUILDOPS_JOB_RUNNER ?? "").trim();
  if (raw) return isRunner(raw) ? raw : "";
  return env.VERCEL ? "modal" : "local";
}

export async function wakeJobServer({ env = process.env, fetchImpl = globalThis.fetch, timeoutMs = WAKE_TIMEOUT_MS } = {}) {
  const base = String(env.GUILDOPS_JOB_URL || "").replace(/\/+$/, "");
  const token = String(env.GUILDOPS_JOB_TOKEN || "");
  if (!base || !token) return "off";
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const res = await fetchImpl(`${base}/jobs/wake`, {
      method: "POST",
      headers: { "x-job-token": token },
      cache: "no-store",
      signal: controller.signal,
    });
    try {
      await res.body?.cancel?.();
    } catch {
      // the answer body is not needed
    }
    return res.ok ? "sent" : "failed";
  } catch {
    return controller.signal.aborted ? "pending" : "failed";
  } finally {
    clearTimeout(timer);
  }
}

// The wake for an upload answer: "sent" if the server answered within budgetMs, else "pending" at once while the same
// wake request finishes in the background (defer = Next's after(); without it the promise simply runs on).
export async function wakeJobServerSoon({ budgetMs = WAKE_ANSWER_MS, defer = null, ...options } = {}) {
  const wake = wakeJobServer(options);
  let timer;
  const quick = await Promise.race([wake, new Promise((resolve) => (timer = setTimeout(() => resolve(null), budgetMs)))]);
  clearTimeout(timer);
  if (quick) return quick;
  try {
    defer?.(() => wake);
  } catch {
    // outside a request (tests): the wake runs on by itself
  }
  return "pending";
}
