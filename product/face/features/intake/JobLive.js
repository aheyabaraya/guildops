"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { liveClockText, pollUrl, startJobPoll } from "../../lib/jobs/live-poll.js";
import { clockSeconds, plainClockText } from "./live-words.js";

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
// `id` / `className`: the same line is drawn in two places (the line above the upload form, and inside the 접수 작업
// fold), so each place names its own element. `plain`: the intake step uses everyday words; the 기록 fold keeps node names.
export function JobLive({
  guild,
  role,
  jobId,
  status,
  step,
  startedAt,
  initialSeconds,
  id = "jobs-step",
  className = "sub",
  plain = false,
}) {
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

  const clock = { status, step, startedAt, seen, now, initialSeconds };
  const text = plain ? plainClockText(clock) : liveClockText(clock);
  const seconds = clockSeconds(clock);
  return (
    <p className={className} id={id} data-status={status} data-seconds={plain && seconds != null ? seconds : undefined} aria-live="off">
      {text}
    </p>
  );
}
