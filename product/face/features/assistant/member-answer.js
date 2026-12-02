// D109: the member's assistant explains the member's own numbers. No model is called: the answer is built by code
// from the member's own 내 현황 read (face_read, area home), which already holds only that member's rows (D96, SQL 061).
// So the answer cannot name another member or a number the member cannot see on 내 현황.
import { chipCount, combatText, figureMinor, raidStateLabel } from "../../lib/display.js";
import { ledgerKindLabel } from "../../lib/labels.js";

export const MEMBER_QUESTION_MAX = 300;

export const MEMBER_SUGGESTIONS = Object.freeze(["내 은행 잔액은?", "이 기간 내 몫은?", "반영 전인 참여는?"]);

const REFUSALS = [
  [/승인/, "승인은 여기서 하지 않아요. 승인자가 승인 화면에서 해요."],
  [/원장|고쳐|수정/, "원장과 금액은 여기서 바꾸지 않아요. 틀려 보이면 총무에게 알려요."],
  [/병합|합치/, "캐릭터는 여기서 합치지 않아요. 총무에게 알려요."],
];

function amount(value) {
  if (value === null || value === undefined || value === "") return "아직 없어요";
  return String(value);
}

function raidsOf(home) {
  return Array.isArray(home?.raids) ? home.raids : [];
}

function raidLine(row) {
  const label = raidStateLabel(row.state).text;
  const date = String(row.date || "").slice(5);
  const share = row.state === "posted" && row.share_minor != null ? `내 몫 ${figureMinor(row.share_minor)}` : "몫은 반영 전";
  return `${date ? `${date} ` : ""}${row.boss || "기록"}: ${label}, ${share}.`;
}

function bankAnswer(home) {
  const lines = Array.isArray(home?.bank_lines) ? home.bank_lines.slice(0, 3) : [];
  const head = `내 은행 잔액은 ${amount(home?.chips?.bank_minor)}이에요.`;
  if (!lines.length) return head;
  const recent = lines
    .map((row) => `${ledgerKindLabel(row.label)} ${row.amount_minor >= 0 ? `+${row.amount_minor}` : String(row.amount_minor)}`)
    .join(", ");
  return `${head} 최근 줄: ${recent}.`;
}

function shareAnswer(home) {
  const waiting = raidsOf(home).filter((row) => row.state !== "posted").length;
  const head = `이 기간 반영된 내 몫은 ${amount(home?.chips?.share_minor)}이에요.`;
  return waiting ? `${head} 반영 전 참여 ${waiting}건은 이 숫자에 들어가지 않아요.` : head;
}

function attendAnswer(home) {
  const raids = raidsOf(home);
  const posted = raids.filter((row) => row.state === "posted").length;
  const head = `이 기간 참여는 ${chipCount(home?.chips?.attend_count, "회")}예요.`;
  if (!raids.length) return head;
  return `${head} 반영됨 ${posted}건, 반영 전 ${raids.length - posted}건.`;
}

function pendingAnswer(home) {
  const waiting = raidsOf(home).filter((row) => row.state !== "posted");
  if (!waiting.length) return "반영 전인 참여가 없어요.";
  return waiting.slice(0, 5).map(raidLine).join(" ");
}

function bidAnswer(home) {
  const items = Array.isArray(home?.items) ? home.items.length : 0;
  return `진행 중 입찰은 ${chipCount(home?.chips?.open_bids, "건")}, 내 아이템·입찰 줄은 ${items}건이에요.`;
}

// question: what the member typed. home: the member's own face_read home data.
export function memberAnswer(question, home) {
  const text = String(question || "").trim().slice(0, MEMBER_QUESTION_MAX);
  if (!text) return "물어볼 말을 적어요.";
  for (const [pattern, reply] of REFUSALS) if (pattern.test(text)) return reply;
  const raid = raidsOf(home).find((row) => row.boss && text.includes(String(row.boss)));
  if (raid) return raidLine(raid);
  if (/반영 ?전|대기|계산 ?중/.test(text)) return pendingAnswer(home);
  if (/은행|잔액/.test(text)) return bankAnswer(home);
  if (/몫|분배|정산/.test(text)) return shareAnswer(home);
  if (/참여|출석|참석/.test(text)) return attendAnswer(home);
  if (/입찰|경매|아이템/.test(text)) return bidAnswer(home);
  if (/전투력/.test(text)) return `내 전투력은 ${combatText(home?.combat)}이에요.`;
  return [bankAnswer(home), shareAnswer(home), attendAnswer(home)].join(" ");
}
