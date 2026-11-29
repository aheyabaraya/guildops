// A person names the two cells a formula number came from: the sale total (T) and the distribution (D) of one tab.
// The work server proves it (POST /rates/evidence, stream A PR #40). The screen checks only the shape of what was typed
// (a group id, a whole tab number, two A1 addresses). The proof, the cut and the rounding are the server's: nothing here
// computes a share or a rate.
import { reasonSentence } from "../record/engine-reasons.js";

const TIMEOUT_MS = 5000;
const GROUP_RE = /^g[0-9]{1,3}$/;
const A1_RE = /^[A-Z]{1,3}[1-9][0-9]{0,5}$/;

export const EVIDENCE_MESSAGES = {
  group: "근거를 찾지 못한 그룹을 골라 주세요.",
  tab: "탭 순번은 1 이상 정수로 적어 주세요.",
  cell: "칸은 시트의 주소로 적어 주세요. 예: E2",
  same_cell: "합계 칸과 분배 칸은 서로 다른 칸이어야 해요.",
  off: "작업 서버가 꺼져 있어 근거를 확인할 수 없어요.",
  unavailable: "작업 서버에 연결하지 못했어요. 지금은 확인할 수 없어요.",
  workbook: "이 길드의 시트 파일을 찾지 못했어요. 시트를 다시 넣어 주세요.",
};

// The sentence for a check's or a request's refusal code: the screen's own codes first, then the reason map.
export function evidenceSentence(code) {
  if (code === "off") return EVIDENCE_MESSAGES.off;
  if (code === "unavailable") return EVIDENCE_MESSAGES.unavailable;
  if (code === "bad_workbook") return EVIDENCE_MESSAGES.workbook;
  return reasonSentence(code);
}

export function nominationInput({ group, tabIndex, totalCell, distributeCell }) {
  if (!GROUP_RE.test(String(group || ""))) return { ok: false, message: EVIDENCE_MESSAGES.group };
  const tab = Number(tabIndex);
  if (!Number.isInteger(tab) || tab < 1 || tab > 500) return { ok: false, message: EVIDENCE_MESSAGES.tab };
  const total = String(totalCell || "").trim().toUpperCase();
  const dist = String(distributeCell || "").trim().toUpperCase();
  if (!A1_RE.test(total) || !A1_RE.test(dist)) return { ok: false, message: EVIDENCE_MESSAGES.cell };
  if (total === dist) return { ok: false, message: EVIDENCE_MESSAGES.same_cell };
  return { ok: true, value: { group: String(group), tab_index: tab, total_cell: total, distribute_cell: dist } };
}

function serverBase(env) {
  return String(env.GUILDOPS_JOB_URL || "").replace(/\/+$/, "");
}

// The server's answer for one nomination. `dry_run` writes nothing and records no approval: approved_by is a placeholder
// (the server only needs it to differ from the actor).
export async function checkNomination({ guild, workbookRef, nomination, actor, env = process.env, fetchImpl = fetch }) {
  const base = serverBase(env);
  const token = String(env.GUILDOPS_JOB_TOKEN || "");
  if (!base || !token) return { ok: false, status: 503, code: "off", message: EVIDENCE_MESSAGES.off };
  if (!workbookRef) return { ok: false, status: 400, code: "bad_workbook", message: EVIDENCE_MESSAGES.workbook };
  let res;
  try {
    res = await fetchImpl(`${base}/rates/evidence`, {
      method: "POST",
      headers: { "content-type": "application/json", "x-job-token": token },
      body: JSON.stringify({
        guild, group: nomination.group, workbook_ref: workbookRef, tab_index: nomination.tab_index,
        total_cell: nomination.total_cell, distribute_cell: nomination.distribute_cell,
        actor, approved_by: "dry-run", dry_run: true,
      }),
      cache: "no-store",
      signal: AbortSignal.timeout(TIMEOUT_MS),
    });
  } catch {
    return { ok: false, status: 503, code: "unavailable", message: EVIDENCE_MESSAGES.unavailable };
  }
  if (res.status === 200) {
    const body = await res.json().catch(() => null);
    return { ok: true, result: body };
  }
  let detail = "";
  try {
    detail = String((await res.json())?.detail || "");
  } catch {
    detail = "";
  }
  return { ok: false, status: res.status, code: detail || "failed", message: reasonSentence(detail) };
}

// A fraction (0.2) as the percent the screen shows (20), without float noise.
function pctOf(cut) {
  return Math.round(Number(cut) * 100 * 1e6) / 1e6;
}

// The cut row an adoption adds to the policy, from the server's dry-run answer. The label is the screen's word for
// the cut; the sheet's own label is shown by the server's policy after the adoption.
export function cutRowFor(result, nomination) {
  const cut = Number(result?.cut);
  return {
    key: String(result?.cut_key || ""),
    role: "other",
    label: "뗄 비율",
    value: cut,
    pct: pctOf(cut),
    group: "cut",
    adjustable: true,
    readers: 1,
    groups: [nomination.group],
    source: { kind: "derived", tab_index: nomination.tab_index, cell: nomination.distribute_cell, total_cell: nomination.total_cell },
  };
}

// What the approver sees on the draft: where the numbers were named and what the cut becomes.
export function nominationSummary(evidence) {
  if (!evidence) return "";
  return `${evidence.group} · 탭 ${evidence.tab_index} · 합계 칸 ${evidence.total_cell} · 분배 칸 ${evidence.distribute_cell} · 뗄 비율 ${pctOf(evidence.cut)}%`;
}
