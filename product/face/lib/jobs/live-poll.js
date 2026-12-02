// How the 접수 작업 panel follows a job that is queued or running (2026-12-01 hosted walkthrough: the panel stayed on
// "대기 중 · 돌린 곳 아직 없음" until the tester reloaded). Pure: the client component
// (features/intake/JobLive.js) only adds timers and fetch around these rules.
import { STALE_STEP_NOTE, elapsedText, isStaleStep, stepClockSeconds } from "./db-view.js";

export const POLL_FIRST_MS = 3000; // the first read after the page was drawn, and after anything changed
export const POLL_MAX_MS = 15000; // the slowest it ever polls when nothing changes
const POLL_FACTOR = 1.5;

// The wait before the next read: starts fast, slows down while nothing changes, never beyond POLL_MAX_MS.
export function nextPollDelay(previousMs, changed) {
  if (changed || !Number.isFinite(previousMs) || previousMs <= 0) return POLL_FIRST_MS;
  return Math.min(POLL_MAX_MS, Math.round(previousMs * POLL_FACTOR));
}

// What one read means for the page that shows `shownStatus`:
//   refresh - the status changed (queued -> running, or the job finished): load the page data again
//   stay    - same status, keep counting (the step name may have moved), or the read failed (null)
//   stop    - the job is no longer unfinished and the page already shows that
export function pollAction(shownStatus, read) {
  if (!read || typeof read.status !== "string") return "stay";
  if (read.status !== shownStatus) return "refresh";
  return read.unfinished ? "stay" : "stop";
}

// The panel line for a job that is not finished. A step not yet written (just claimed) says so instead of staying silent.
// A running step that has not moved for the stale window (db-view.js JOB_STALE_MINUTES) says it is taking longer than
// usual and how a stopped job is restarted, instead of a counter that only grows (2026-12-02).
export function liveLineText({ status, step, seconds }) {
  const elapsed = elapsedText(seconds);
  if (status === "queued") return `작업 서버가 가져가기를 기다려요${elapsed ? ` · ${elapsed}` : ""}. 이 화면을 열어 두면 알아서 바뀌어요.`;
  const line = `지금 단계: ${[step || "시작하는 중", elapsed].filter(Boolean).join(" · ")}`;
  return isStaleStep(status, seconds) ? `${line} — ${STALE_STEP_NOTE}` : line;
}

// The line the page draws at this moment. The seconds come from the moment the job (queued) or its current step
// (running) began, read against `now`, so the same job drawn a second later reads one second more. `seen` is what the last
// poll said ({step, startedAt: ms}); before any poll the server's own moment (`startedAt`, ISO) and count are used.
// 2026-12-01 re-test: the always-visible 접수 line stayed "분석 중" for 21 s with no step and no seconds.
export function liveClockText({ status, step, startedAt, seen = null, now, initialSeconds = null }) {
  const startedMs = seen?.startedAt ?? (startedAt ? Date.parse(startedAt) : null);
  const clock = now == null || startedMs == null || Number.isNaN(startedMs) ? null : stepClockSeconds(new Date(startedMs).toISOString(), now);
  return liveLineText({ status, step: seen ? seen.step : step, seconds: clock ?? initialSeconds });
}

// The URL the panel polls. The role is only a hint where the dev override is on; the session cookie decides.
export function pollUrl(guild, role, jobId) {
  return `/g/${encodeURIComponent(guild)}/jobs/${encodeURIComponent(jobId)}/status?role=${encodeURIComponent(role || "")}`;
}

// The polling loop, with its clock and fetch passed in so a test can drive it with fake timers.
//   status/step    what the page shows now
//   onSeen(read)   called with each good read of the same status (step, step_seconds, queued_seconds)
//   onRefresh()    called when the status changed: the caller reloads the page's data
//   isHidden()     true while the tab is hidden: nothing is read until it shows again
// Returns {stop, visibilityChanged}. After a refresh it keeps polling (slower) until the page redraws with the new
// status and the caller restarts it, so a refresh that changed nothing cannot leave the panel stuck.
export function startJobPoll({
  url,
  status,
  step = null,
  onSeen = () => {},
  onRefresh = () => {},
  isHidden = () => false,
  fetchImpl = globalThis.fetch,
  setTimer = setTimeout,
  clearTimer = clearTimeout,
}) {
  let delay = POLL_FIRST_MS;
  let timer = null;
  let controller = null;
  let stopped = false;
  let lastStep = step || null;

  const schedule = () => {
    clearTimer(timer);
    timer = null;
    if (stopped || isHidden()) return;
    timer = setTimer(poll, delay);
  };

  async function poll() {
    timer = null;
    controller = typeof AbortController === "function" ? new AbortController() : null;
    let read = null;
    try {
      const res = await fetchImpl(url, { cache: "no-store", credentials: "same-origin", signal: controller?.signal });
      if (res.ok) read = await res.json();
    } catch {
      read = null; // offline, aborted or refused: keep the page as it is and try again, slower
    }
    if (stopped) return;
    const action = pollAction(status, read);
    if (action === "stop") return;
    if (action === "refresh") {
      onRefresh(read);
      delay = nextPollDelay(delay, false);
      return schedule();
    }
    // a moved step is a change (poll fast again); an unchanged one backs off
    const moved = Boolean(read) && (read.step || null) !== lastStep;
    if (read) {
      lastStep = read.step || null;
      onSeen(read);
    }
    delay = nextPollDelay(delay, moved);
    schedule();
  }

  schedule();
  return {
    stop() {
      stopped = true;
      clearTimer(timer);
      controller?.abort();
    },
    visibilityChanged() {
      if (stopped) return;
      clearTimer(timer);
      timer = null;
      if (isHidden()) {
        controller?.abort();
        return;
      }
      delay = POLL_FIRST_MS;
      poll();
    },
  };
}
