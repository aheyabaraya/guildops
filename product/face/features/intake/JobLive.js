"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { stepClockSeconds } from "../../lib/jobs/db-view.js";
import { liveLineText, pollUrl, startJobPoll } from "../../lib/jobs/live-poll.js";

// The app router, or null when the panel is drawn outside it (server markup in tests). Called on every render.
function useOptionalRouter() {
  try {
    return useRouter();
  } catch {
    return null;
  }
}

// 2026-12-01 hosted walkthrough: a queued job stayed on "대기 중" until the tester reloaded; the running job's step used
// to be the only thing that moved. While the job is queued or running this reads the job's state every few seconds
// (slower while nothing changes, paused while the tab is hidden, stopped when the job finished), counts the seconds
// on the page, and reloads the page's data only when the status changes (queued -> running, running -> finished).
// The step name and the clock move without a page load. `initialSeconds`: the server's count, for the first paint.
export function JobLive({ guild, role, jobId, status, step, startedAt, initialSeconds }) {
  const router = useOptionalRouter();
  const [now, setNow] = useState(null);
  // what the last read said: the step now, and the moment it began (this browser's clock, from the server's seconds)
  const [seen, setSeen] = useState(null);

  useEffect(() => setSeen(null), [status, step, startedAt]);

  useEffect(() => {
    setNow(Date.now());
    const clock = setInterval(() => setNow(Date.now()), 1000);
    const poller = startJobPoll({
      url: pollUrl(guild, role, jobId),
      status,
      step,
      isHidden: () => typeof document !== "undefined" && document.hidden,
      onRefresh: () => router?.refresh(),
      onSeen: (read) => {
        const seconds = status === "queued" ? read.queued_seconds : read.step_seconds;
        if (Number.isFinite(seconds)) setSeen({ step: read.step || null, startedAt: Date.now() - seconds * 1000 });
      },
    });
    const onVisibility = () => poller.visibilityChanged();
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      clearInterval(clock);
      poller.stop();
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, [guild, role, jobId, status, router]);

  const startedMs = seen?.startedAt ?? (startedAt ? Date.parse(startedAt) : null);
  const live = now == null || startedMs == null || Number.isNaN(startedMs) ? null : stepClockSeconds(new Date(startedMs).toISOString(), now);
  const text = liveLineText({ status, step: seen ? seen.step : step, seconds: live ?? initialSeconds });
  return (
    <p className="sub" id="jobs-step" data-status={status} aria-live="off">
      {text}
    </p>
  );
}
