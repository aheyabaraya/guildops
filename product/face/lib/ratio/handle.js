// POST /g/[guild]/ratio, without the HTTP wrapper (the route maps the result to a response). Testable with the fixture.
// propose: the operator starts a draft from what the guild has (lib/ratio/draft.js draftStart; the store decides again).
// approve: a different approver approves. A sheet draft is applied on the work server first (POST /policy/lift and
// /policy/apply); a template draft has nothing on the work server and records the approval directly.
// Nothing here computes an amount. The preview amount never reaches this handler (it stays in the browser form).
import { draftAppliedOnServer } from "./approve-flow.js";
import { approveDraftOnServer } from "./approve.js";
import { draftStart, readDraftFields } from "./draft.js";
import { applySheetDefault } from "./work-server.js";

export const RATIO_MESSAGES = {
  pct_not_100: "비율의 합이 100%가 아니에요. 다시 맞춰 주세요.",
  bad_percent: "퍼센트는 0부터 100까지의 정수로 적어 주세요.",
  not_adjustable: "이 비율은 조정할 수 없어요. 시트의 공식 안 숫자이거나, 고른 방식에 비율이 없어요.",
  derived_rate: "판매 합계에서 계산되는 비율은 직접 바꿀 수 없어요.",
  ratios_missing: "조정할 비율을 모두 적어 주세요.",
  duplicate_key: "같은 비율이 두 번 들어왔어요. 화면을 새로 고쳐 주세요.",
  draft_exists: "이미 검토 중인 초안이 있어요. 먼저 그 초안을 승인해 주세요.",
  method_unknown: "고를 수 있는 방식은 엔빵, 전투력, 참여·전투력 비율이에요.",
  method_fixed_by_sheet: "이 길드의 방식은 시트가 정해요. 비율만 조정할 수 있어요.",
  bad_sheet: "작업 서버의 시트 정책을 읽지 못했어요. 화면을 새로 고쳐 주세요.",
  cannot_draft: "지금은 초안을 만들 수 없어요.",
  no_policy: "아직 승인된 분배 비율이 없어요.",
  not_a_draft: "승인할 초안이 없어요. 화면을 새로 고쳐 주세요.",
  approver_must_differ: "초안을 만든 사람은 승인할 수 없어요. 다른 승인자가 승인해요.",
  no_calc_store: "작업 서버에 계산 정의가 없어요. 시트를 먼저 넣어 주세요.",
  no_change: "바뀐 비율이 없어요.",
};

function sayFor(err, fallback) {
  const code = err?.code || String(err?.message || "");
  const key = Object.keys(RATIO_MESSAGES).find((k) => code.includes(k));
  return key ? RATIO_MESSAGES[key] : fallback;
}

const denied = () => ({ ok: false, kind: "denied" });
const bad = (message) => ({ ok: false, kind: "bad", message });

// {store, guild, role, actorId, form, backend, env, fetchImpl} -> {ok: true} | {ok: false, kind, message?, status?}
export async function handleRatioPost({ store, guild, role, actorId, form, backend, env = process.env, fetchImpl = fetch }) {
  const action = String(form?.get?.("action") || "");
  if (action === "propose") {
    if (role !== "operator") return denied();
    const read = await store.distributionPolicyRead({ guildId: guild, userId: actorId });
    if (read?.draft) return bad(RATIO_MESSAGES.draft_exists);
    // The same start the page showed: the work server's sheet policy is read here, on the server, with its token.
    const ratio = await applySheetDefault(read || {}, guild, { staff: true, env, fetchImpl });
    const start = draftStart(ratio);
    if (!start.canDraft) return bad(start.reason);
    const fields = readDraftFields(start, form);
    if (!fields.ok) {
      if (fields.code === "pct_not_100") return bad(`비율의 합이 ${fields.total}%예요. 100%로 맞춰 주세요.`);
      return bad(RATIO_MESSAGES[fields.code] || RATIO_MESSAGES.bad_percent);
    }
    try {
      await store.proposeRatioDraft({
        guildId: guild,
        actorId,
        note: String(form.get("note") || "").slice(0, 200),
        method: fields.method,
        ratios: fields.ratios,
        sheet: start.basis === "sheet_server" ? ratio.sheet_doc || null : null,
      });
    } catch (err) {
      if (err?.code === "not_operator" || String(err?.message || "").includes("not_operator")) return denied();
      return bad(sayFor(err, "초안을 만들지 못했어요."));
    }
    return { ok: true };
  }
  if (action === "approve") {
    if (role !== "approver") return denied();
    const who = await store.distributionPolicyRead({ guildId: guild, userId: actorId });
    const draft = who?.draft;
    if (!draft) return bad(RATIO_MESSAGES.not_a_draft);
    if (draft.created_by_me) return bad(RATIO_MESSAGES.approver_must_differ);
    // A template draft (no sheet) has no policy file on the work server: nothing to lift or apply there.
    if (backend !== "fixture" && (draft.origin || "sheet") === "sheet") {
      const applied = await approveDraftOnServer({
        guild,
        proposerId: draft.created_by,
        approverId: actorId,
        ratios: draft.ratios.filter((row) => row.adjustable).map((row) => ({ key: row.key, pct: row.pct })),
        env,
        fetchImpl,
      });
      if (!applied.ok) return { ok: false, kind: "refusal", status: applied.status, message: applied.message };
    }
    try {
      await store.approveDistributionVersion({ guildId: guild, actorId, policyId: String(draft.id) });
    } catch (err) {
      if (err?.code === "not_approver" || String(err?.message || "").includes("not_approver")) return denied();
      return bad(sayFor(err, "승인하지 못했어요."));
    }
    return { ok: true };
  }
  return bad("알 수 없는 작업이에요.");
}

// GET /g/[guild]/ratio?view=state (QA 2026-12-01 #4): what the approve button reads again after a lost answer or a
// reload mid-way. Staff only (the route checks the role). No amounts and no ratios: the waiting draft's id and version,
// whether the work server already has its ratios, and the approved version.
export async function ratioState({ store, guild, userId, env = process.env, fetchImpl = fetch }) {
  const read = await store.distributionPolicyRead({ guildId: guild, userId });
  const draft = read?.draft || null;
  let applied = false;
  if (draft && (draft.origin || "sheet") === "sheet") {
    const ratio = await applySheetDefault(read, guild, { staff: true, env, fetchImpl });
    applied = draftAppliedOnServer(ratio);
  }
  return {
    ok: true,
    draft: draft ? { id: String(draft.id), version: draft.version, applied_on_server: applied } : null,
    approved_version: read?.approved?.version ?? null,
  };
}
