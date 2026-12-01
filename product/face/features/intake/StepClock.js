"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { elapsedText, stepClockSeconds } from "../../lib/jobs/db-view.js";

const REFRESH_EVERY_S = 10;

// The app router, or null when the panel is drawn outside it (server markup in tests). Called on every render.
function useOptionalRouter() {
  try {
    return useRouter();
  } catch {
    return null;
  }
}

// 2026-12-01 walkthrough #5: the running job's step said "방금 시작" and never counted. This keeps counting the
// current step's seconds after the server drew the page, and reloads the page's data every 10 seconds so the next
// step (and the end of the job) shows without a manual refresh. `initialSeconds`: the server's count, for the first
// paint and for a row with no usable start time.
export function StepClock({ step, startedAt, initialSeconds }) {
  const router = useOptionalRouter();
  const [now, setNow] = useState(null);

  useEffect(() => {
    setNow(Date.now());
    let ticks = 0;
    const id = setInterval(() => {
      setNow(Date.now());
      ticks += 1;
      if (router && ticks % REFRESH_EVERY_S === 0) router.refresh();
    }, 1000);
    return () => clearInterval(id);
  }, [router, startedAt]);

  const live = now == null ? null : stepClockSeconds(startedAt, now);
  const elapsed = elapsedText(live ?? initialSeconds);
  return (
    <p className="sub" id="jobs-step" aria-live="off">
      {`지금 단계: ${[step || "시작하는 중", elapsed].filter(Boolean).join(" · ")}`}
    </p>
  );
}
