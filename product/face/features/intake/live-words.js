import { STALE_STEP_NOTE, elapsedText, isStaleStep, stepClockSeconds } from "../../lib/jobs/db-view.js";

export const NODE_WORDS = {
  frame: "시트 모양을 보는 중",
  evidence: "탭과 칸을 읽는 중",
  findings: "맞지 않는 칸을 찾는 중",
  options: "탭 자리를 고르는 중",
  structure: "탭 자리를 정리하는 중",
  human_packet: "확인할 것을 모으는 중",
  implement: "화면에 싣는 중",
  judge_result: "결과를 검사하는 중",
  handoff: "마무리하는 중",
};

export const NODE_ORDER = Object.keys(NODE_WORDS);

export function nodeProgress(step) {
  const index = NODE_ORDER.indexOf(step);
  if (index < 0) return { value: 0, max: NODE_ORDER.length };
  return { value: index + 1, max: NODE_ORDER.length };
}

export function clockSeconds({ startedAt, seen = null, now, initialSeconds = null } = {}) {
  const startedMs = seen?.startedAt ?? (startedAt ? Date.parse(startedAt) : null);
  const clock =
    now == null || startedMs == null || Number.isNaN(startedMs)
      ? null
      : stepClockSeconds(new Date(startedMs).toISOString(), now);
  const seconds = clock ?? initialSeconds;
  return Number.isFinite(seconds) ? Math.floor(seconds) : null;
}

export function plainLiveText({ status, step, seconds } = {}) {
  const elapsed = elapsedText(seconds);
  if (status === "queued") {
    return elapsed ? `작업 서버를 기다리는 중 · ${elapsed}` : "작업 서버를 기다리는 중";
  }
  const word = NODE_WORDS[step] || "읽는 중";
  const line = elapsed ? `${word} · ${elapsed}` : word;
  return isStaleStep(status, seconds) ? `${line} — ${STALE_STEP_NOTE}` : line;
}

export function plainClockText({ status, step, startedAt, seen = null, now, initialSeconds = null } = {}) {
  return plainLiveText({
    status,
    step: seen ? seen.step : step,
    seconds: clockSeconds({ startedAt, seen, now, initialSeconds }),
  });
}
