// Applying ratios in the browser (QA 2026-12-01 #4; D94: the operator applies alone, no second approver for ratios). On a real workbook POST /policy/apply recalculates ~25k cells
// (about 75 s); the page showed "처리 중…" and nothing else, the general submit lock gave up after 45 s, and a reload
// mid-way could show "승인 대기" for a draft the work server had already applied. Now:
//   - the press shows "적용 중이에요 · 큰 시트는 1–2분 걸려요" with the seconds, and a second press is not sent;
//   - the answer (applied / refused with the reason) shows without a reload; the request waits up to SUBMIT_TIMEOUT_MS;
//   - a lost answer, or a page loaded while an approval is on its way, reads the state again (GET ?view=state)
//     instead of trusting what the page was rendered with.
// Pure functions: the component (features/guild/client/RatioApply.js) wires them to the DOM.
import { isRefusalStatus, refusalMessage } from "../refusal.js";
import { LOCATION_HEADER, SUBMIT_HEADER } from "../submit-lock.js";

export const APPLYING_TEXT = "적용 중이에요 · 큰 시트는 1–2분 걸려요";
// The route waits up to two minutes for the work server (lib/ratio/approve.js WRITE_TIMEOUT_MS) plus the record.
export const SUBMIT_TIMEOUT_MS = 150_000;
export const POLL_MS = 3000;
export const POLL_LIMIT_MS = 150_000;
export const SENT_KEY = "guildops:ratio-approve";
export const DONE_TEXT = "분배 비율을 적용했어요.";
export const LOST_TEXT = "응답이 끊겼어요. 서버 상태를 다시 읽고 있어요.";
export const SERVER_APPLIED_TEXT = "작업 서버에는 이미 적용됐어요. 적용 기록을 확인하고 있어요.";
export const STILL_OPEN_TEXT = "아직 적용 기록이 없어요. 아래 버튼으로 기록을 마쳐요. 작업 서버에 이미 적용된 비율은 다시 계산하지 않아요.";
export const FAILED_TEXT = "적용하지 못했어요.";

export function elapsedText(ms) {
  const seconds = Math.max(0, Math.floor(Number(ms) / 1000) || 0);
  return `${APPLYING_TEXT} · ${seconds}초`;
}

// GET /g/[guild]/ratio?view=state -> what the page should say. `draftId` is the waiting draft the press applies (null
// when the press makes the draft from the form); `approvedVersion` is the version the page was rendered with.
//   applied: a newer version is applied, or the watched draft is no longer waiting -> load the result;
//   server_applied: a draft still waits here, but the work server already has its ratios -> the record is on its way;
//   waiting: nothing has happened yet.
export function stateOutcome(state, { draftId = null, approvedVersion = null } = {}) {
  if (!state || state.ok !== true) return "unknown";
  const draft = state.draft || null;
  const newer = state.approved_version != null && state.approved_version !== approvedVersion;
  if (newer && !draft) return "applied";
  if (draftId != null && (!draft || String(draft.id) !== String(draftId))) return "applied";
  if (draft && draft.applied_on_server) return "server_applied";
  return "waiting";
}

// One 적용해요 press. deps: fetch, url, body (FormData), timer {set, clear}. Returns
// {kind: "done", location, notice} | {kind: "refused", message} | {kind: "lost", timeout: bool}.
// The browser's setTimeout/clearTimeout must be called unbound ("Illegal invocation" as methods of another object).
const DEFAULT_TIMER = { set: (fn, ms) => setTimeout(fn, ms), clear: (id) => clearTimeout(id) };

export async function sendApprove({ fetch, url, body, timer = DEFAULT_TIMER, timeoutMs = SUBMIT_TIMEOUT_MS }) {
  const controller = typeof AbortController === "function" ? new AbortController() : null;
  const cutoff = controller ? timer.set(() => controller.abort(), timeoutMs) : null;
  let res;
  try {
    res = await fetch(url, {
      method: "POST",
      body,
      credentials: "same-origin",
      headers: { [SUBMIT_HEADER]: "1" },
      ...(controller ? { signal: controller.signal } : {}),
    });
  } catch (err) {
    return { kind: "lost", timeout: err?.name === "AbortError" };
  } finally {
    if (cutoff != null) timer.clear(cutoff);
  }
  if (isRefusalStatus(res.status)) {
    let text = "";
    try {
      text = await res.text();
    } catch {
      text = "";
    }
    return { kind: "refused", message: refusalMessage(text) || FAILED_TEXT };
  }
  const location = String(res.headers?.get?.(LOCATION_HEADER) || "");
  if (res.ok && location.startsWith("/") && !location.startsWith("//")) {
    let notice = "";
    try {
      notice = (await res.json())?.notice || "";
    } catch {
      notice = "";
    }
    return { kind: "done", location, notice: notice || DONE_TEXT };
  }
  return res.ok ? { kind: "done", location: "", notice: DONE_TEXT } : { kind: "refused", message: FAILED_TEXT };
}

// The tab remembers an approval it sent (draft id + time), so a reload mid-way reads the state instead of offering the
// button again. storage: sessionStorage or null (private mode); every call is guarded.
export function rememberSent(storage, draftId, now = Date.now()) {
  try {
    storage?.setItem(SENT_KEY, JSON.stringify({ id: String(draftId), at: now }));
  } catch {
    /* no storage: the server state still decides */
  }
}

export function forgetSent(storage) {
  try {
    storage?.removeItem(SENT_KEY);
  } catch {
    /* ignore */
  }
}

export function sentRecently(storage, draftId, now = Date.now()) {
  try {
    const raw = JSON.parse(storage?.getItem(SENT_KEY) || "null");
    return Boolean(raw && String(raw.id) === String(draftId) && now - Number(raw.at) < POLL_LIMIT_MS + 30_000);
  } catch {
    return false;
  }
}

// Server side (page and GET ?view=state): the draft's adjustable ratios are already the work server's current policy.
// `ratio` is the page's ratio after applySheetDefault (sheet_doc = GET /policy/{guild}, the current policy file).
export function draftAppliedOnServer(ratio) {
  const draft = ratio?.draft;
  if (!draft || (draft.origin || "sheet") !== "sheet" || ratio?.sheetSource !== "work_server") return false;
  const wanted = (Array.isArray(draft.ratios) ? draft.ratios : []).filter((row) => row?.adjustable && typeof row.pct === "number");
  if (!wanted.length) return false;
  const current = new Map((ratio.sheet_doc?.ratios || []).map((row) => [row.key, row]));
  return wanted.every((row) => {
    const now = current.get(row.key);
    return now && !now.derived_by && typeof now.pct === "number" && Math.abs(now.pct - row.pct) < 1e-9;
  });
}
