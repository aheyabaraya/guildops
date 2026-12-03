import { SPLIT_METHODS } from "../../lib/data/splits.js";
import { formatNumber } from "../../lib/display.js";

export function runIdOf(run) {
  return run?.id || run?.runId || run?.run_id || "";
}

export function createdByMeOf(run) {
  return Boolean(run?.createdByMe || run?.createdBy === "me");
}

export function draftRuns(pendingRuns) {
  return (pendingRuns || []).filter((run) => run.status !== "approved");
}

export function methodLabelOf(run) {
  if (run?.basisLabel) return run.basisLabel;
  const found = SPLIT_METHODS.find((item) => item.id === run?.method);
  return found?.label || run?.method || "";
}

export function creditsFor(runLines, runId) {
  const pack = (runLines || []).find((row) => String(row.runId) === String(runId));
  if (!pack) return null;
  return (pack.lines || []).filter((line) => line.kind === "credit");
}

export function characterName(roster, characterId) {
  if (characterId == null || characterId === "") return "확인 전 캐릭터";
  return (roster || []).find((row) => String(row.id) === String(characterId))?.name || "확인 전 캐릭터";
}

const HANGUL_FIRST = 0xac00;
const HANGUL_LAST = 0xd7a3;

function authorNameOf(run) {
  const raw = run?.authorName ?? run?.author_name;
  if (raw == null) return "";
  return String(raw).trim();
}

// Korean subject particle after a name: 이/가. Latin letters and digits take 가;
// only a Hangul syllable with a final consonant takes 이.
function hasFinalConsonant(word) {
  const last = String(word || "").trim().slice(-1);
  const code = last.charCodeAt(0);
  if (!(code >= HANGUL_FIRST && code <= HANGUL_LAST)) return false;
  return (code - HANGUL_FIRST) % 28 !== 0;
}

function subjectOf(word) {
  return `${word}${hasFinalConsonant(word) ? "이" : "가"}`;
}

export function authorLine(run) {
  const name = authorNameOf(run);
  const who = createdByMeOf(run) ? "내가 만든 초안" : name ? `${subjectOf(name)} 만듦` : "총무가 만듦";
  return run?.date ? `${run.date} · ${who}` : who;
}

export function approveSummary(run, credits) {
  const total = formatNumber(run?.totalMinor ?? run?.budget);
  const remainder = formatNumber(run?.remainderMinor ?? run?.remainder);
  const method = methodLabelOf(run);
  const rest = [method, `길드 잔여 ${remainder}`].filter(Boolean).join(" · ");
  if (credits == null) return rest ? `${total} · ${rest}` : total;
  const n = credits.length;
  const same = n > 0 && credits.every((line) => line.amount === credits[0].amount) ? credits[0].amount : null;
  const each = same == null ? "" : ` 각 ${formatNumber(same)}`;
  return `${total} → ${n}명${each} · ${rest}`;
}

export function todoGroups({ role, inbox, pendingRuns, candidates }) {
  const box = inbox || {};
  const drafts = draftRuns(pendingRuns);
  const groups = [];
  if (role === "approver") {
    if (drafts.length) groups.push({ key: "approve", title: "승인할 초안", count: drafts.length, items: drafts });
    const confirms = [
      ...(box.withdrawals_unconfirmed || []).map((row) => ({ kind: "withdrawal", row })),
      ...(box.deliveries_done || []).filter((row) => !row.confirmed).map((row) => ({ kind: "delivery", row })),
    ];
    if (confirms.length) groups.push({ key: "confirm", title: "사후 확인", count: confirms.length, items: confirms });
    const batches = box.opening_batches || [];
    if (batches.length) groups.push({ key: "opening", title: "시작 잔액", count: batches.length, items: batches });
  }
  if (role === "operator") {
    const withdrawals = box.withdrawals_open || [];
    if (withdrawals.length) groups.push({ key: "withdrawals", title: "출금 요청", count: withdrawals.length, items: withdrawals });
    const deliveries = [
      ...(box.deliveries_open || []).map((row) => ({ kind: "open", row })),
      ...(box.deliveries_done || []).filter((row) => !row.confirmed).map((row) => ({ kind: "done", row })),
    ];
    if (deliveries.length) groups.push({ key: "deliveries", title: "아이템 전달", count: deliveries.length, items: deliveries });
    const auctions = box.auctions_to_close || [];
    if (auctions.length) groups.push({ key: "auctions", title: "마감할 경매", count: auctions.length, items: auctions });
    const sheet = Array.isArray(candidates) ? candidates : [];
    if (sheet.length) groups.push({ key: "candidates", title: "명단 후보", count: sheet.length, items: [{ n: sheet.length }] });
    if (drafts.length) groups.push({ key: "waiting", title: "승인 대기", count: drafts.length, items: drafts });
  }
  return groups;
}
