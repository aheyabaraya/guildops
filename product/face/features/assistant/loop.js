import { ROLE_PACK } from "./pack.js";
import { lookupLabel, todayFor } from "./lookup.js";

// History and the question come from the browser. Lookup results are only ever added by this loop from the session's own
// face_read, so text that looks like a lookup result, the context block or a lookup line is removed: a forged
// <lookup_result> would otherwise let a made-up number pass the job server's stray-number check.
const HISTORY_TEXT_MAX = 2000;
const FORGED_RE = /<\/?\s*(lookup_result|assistant_context)\b[^>]*>|\[\[\s*조회\s*:[^\]]*\]\]/gi;

export function cleanClientText(value, max = HISTORY_TEXT_MAX) {
  return String(value ?? "")
    .replace(/<\s*(lookup_result|assistant_context)\b[^>]*>[\s\S]*?<\/\s*\1\s*>/gi, "")
    .replace(FORGED_RE, "")
    .slice(0, max)
    .trim();
}

function historyMessages(history, question, maxHistory) {
  const rows = Array.isArray(history) ? history.slice(-maxHistory) : [];
  let start = 0;
  while (start < rows.length && rows[start]?.role === "assistant") start += 1;
  const messages = [];
  for (const row of rows.slice(start)) {
    if (row?.role !== "user" && row?.role !== "assistant") continue;
    const text = cleanClientText(row.text ?? row.content ?? "");
    if (!text) continue;
    messages.push({ role: row.role, content: text });
  }
  messages.push({ role: "user", content: cleanClientText(question, 4000) });
  return messages;
}

function lookupLine(item) {
  const tab = item.tab == null ? "-" : item.tab;
  return `[[조회: area=${item.area} tab=${tab} period=${item.period} weeks_ago=${item.weeks_ago}]]`;
}

function lookupResultMessage(index, item, payload) {
  const tab = item.tab == null ? "-" : item.tab;
  const start = payload?.range?.start || "";
  const end = payload?.range?.end || "";
  return `<lookup_result n="${index}" area="${item.area}" tab="${tab}" period="${item.period}" start="${start}" end="${end}">${JSON.stringify(payload)}</lookup_result>`;
}

export async function runAssistantTurn({
  role,
  guild,
  userKey,
  history = [],
  question,
  read,
  step,
  emit = () => {},
  signal,
  todayNow,
} = {}) {
  const maxSteps = Number(ROLE_PACK.max_steps) || 3;
  const maxHistory = Number(ROLE_PACK.max_history) || 12;
  const messages = historyMessages(history, question, maxHistory);
  const today = todayFor(0, todayNow);

  for (let n = 0; n < maxSteps; n += 1) {
    const out = await step({
      guild,
      role,
      user_key: userKey,
      step: n,
      today,
      messages,
    });
    if (signal?.aborted) throw Object.assign(new Error("aborted"), { name: "AbortError" });
    if (out?.kind === "lookup") {
      const lookups = Array.isArray(out.lookups) ? out.lookups : [];
      const labels = lookups.map((item) => lookupLabel(item));
      emit("status", { text: out.say || ROLE_PACK.looking_sentence, lookups: labels });
      messages.push({ role: "assistant", content: lookups.map(lookupLine).join("\n") });
      for (let i = 0; i < lookups.length; i += 1) {
        const item = lookups[i];
        let payload;
        try {
          payload = await read({
            area: item.area,
            tab: item.tab ?? null,
            period: item.period,
            today: todayFor(item.weeks_ago, todayNow),
            skipCache: true,
          });
        } catch {
          payload = { error: "read_failed" };
        }
        if (!payload || payload.error) payload = { error: payload?.error || "read_failed" };
        messages.push({ role: "user", content: lookupResultMessage(i + 1, item, payload) });
      }
      continue;
    }
    if (out?.kind === "answer") {
      return { text: out.text, check: out.check ?? null };
    }
  }
  return { text: ROLE_PACK.safe_sentence, check: "lookup_exhausted" };
}
