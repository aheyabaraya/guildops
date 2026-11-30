// Wake the job server once after a job is queued (plan 23). The URL and token come from the environment only and
// are never rendered. The server drains the queue inside this request, so the face does not wait for the answer:
//   sent    - the server answered 2xx before the timeout (the queue was empty or drained quickly)
//   pending - no answer before the timeout (a cold start, or a drain in progress)
//   failed  - connection error or a non-2xx answer
//   off     - no job server configured
// In every case the job stays queued in the database; the next wake (another upload, the rerun button, or opening
// the intake panel while the job is unfinished) picks it up.
export const WAKE_TIMEOUT_MS = 2500;

export function jobServerConfigured(env = process.env) {
  return Boolean(env.GUILDOPS_JOB_URL && env.GUILDOPS_JOB_TOKEN);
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
